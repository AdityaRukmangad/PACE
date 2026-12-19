package edu.rvce.pace.job;

import edu.rvce.pace.aggregates.Acc;
import edu.rvce.pace.common.Event;
import java.util.HashMap;
import java.util.Map;
import org.apache.flink.api.common.functions.OpenContext;
import org.apache.flink.api.common.functions.RichMapFunction;
import org.apache.flink.api.common.state.MapState;
import org.apache.flink.api.common.state.MapStateDescriptor;
import org.apache.flink.api.common.typeinfo.TypeHint;
import org.apache.flink.api.common.typeinfo.TypeInformation;
import org.apache.flink.api.common.typeinfo.Types;
import org.apache.flink.streaming.api.functions.KeyedProcessFunction;
import org.apache.flink.util.Collector;
import org.apache.flink.util.OutputTag;

/** Operators of the single-stage (B1) and two-stage (routed) aggregation jobs. */
public final class Stages {
  private Stages() {}

  /** Side output of the partial stage: "subtask\twindowEnd\trecords" per subtask and window. */
  public static final OutputTag<String> COUNTS = new OutputTag<>("subtask-counts", Types.STRING);

  /**
   * Side output of the measured partial stage (T09), one line per timed record: "subtask\tid\tkey
   * \twork\tserviceNs\tlatencyNs\tdoneNs\tbit". serviceNs times the record's synthetic work plus
   * its state update; latencyNs runs from the record's scheduled ingestion to the end of that
   * update (no window waiting); doneNs is the System.nanoTime at the end; bit is one bit of the
   * synthetic work's result, emitted only so the JIT keeps the loop.
   */
  public static final OutputTag<String> SAMPLES = new OutputTag<>("timing-samples", Types.STRING);

  /**
   * Measurement settings for the partial stage. {@code unitIters}: iterations of a fixed integer
   * loop per synthetic work unit (record cost = f0 work units; 0 = no synthetic work). A record is
   * timed when {@code id % sampleEvery == 0} and {@code id >= warmupId} (records before warmupId
   * are JVM/pipeline warm-up). {@code sampleEvery} 0 = no timing.
   */
  public record Measure(long unitIters, long warmupId, int sampleEvery)
      implements java.io.Serializable {
    public static final Measure OFF = new Measure(0, Long.MAX_VALUE, 0);

    boolean sampled(long id) {
      return sampleEvery > 0 && id >= warmupId && id % sampleEvery == 0;
    }
  }

  /**
   * Synthetic CPU work (labelled synthetic): {@code iters} xorshift64 steps seeded by the record id
   * (≈ 1.6 ns per step on the test machine). The result is returned so the JIT cannot drop the
   * loop; xorshift is used because C2 collapses a plain LCG loop to near-zero cost.
   */
  static long burn(long seed, long iters) {
    long x = seed | 1;
    for (long i = 0; i < iters; i++) {
      x ^= x << 13;
      x ^= x >>> 7;
      x ^= x << 17;
    }
    return x;
  }

  static long windowEnd(long t, long w) {
    return Math.floorDiv(t, w) * w + w;
  }

  static String result(String key, long windowEnd, Acc a) {
    return String.join(
        "\t",
        key,
        Long.toString(windowEnd),
        Long.toString(a.count()),
        Double.toString(a.sum()),
        Double.toString(a.distinct()),
        Double.toString(a.quantile(0.5)),
        Double.toString(a.quantile(0.99)));
  }

  /** Writes the routing decision into the record (rule 3): target subtask and its keyBy token. */
  public static class RouteAssigner extends RichMapFunction<Event, Routed> {
    private final String policy;
    private final int p;
    private final long epochMs;
    private final Map<Long, Map<String, int[]>> tables;
    private final Map<Long, Double> threshold;
    private final Map<String, Double> cost;
    private transient Routers.Router router;
    private transient int[] tokens;

    public RouteAssigner(String policy, int p, long epochMs, Map<Long, Map<String, int[]>> tables) {
      this(policy, p, epochMs, tables, Map.of(), Map.of());
    }

    public RouteAssigner(
        String policy,
        int p,
        long epochMs,
        Map<Long, Map<String, int[]>> tables,
        Map<Long, Double> threshold,
        Map<String, Double> cost) {
      this.policy = policy;
      this.p = p;
      this.epochMs = epochMs;
      this.tables = tables;
      this.threshold = threshold;
      this.cost = cost;
    }

    @Override
    public void open(OpenContext ctx) {
      int src = getRuntimeContext().getTaskInfo().getIndexOfThisSubtask();
      int sources = getRuntimeContext().getTaskInfo().getNumberOfParallelSubtasks();
      tokens = WorkerTokens.tokens(p);
      router =
          switch (policy) {
            case "hash" -> Routers.hash(p);
            case "shuffle" -> Routers.shuffle(p, src);
            case "pkg" -> Routers.pkg(p);
            case "plan" -> Routers.plan(p, epochMs, tables);
            case "pace2" -> Routers.pace2(p, sources, epochMs, tables, threshold, cost);
            default -> throw new IllegalArgumentException("unknown policy " + policy);
          };
    }

    @Override
    public Routed map(Event e) {
      Routed r = new Routed();
      r.target = router.route(e.key, e.eventTime);
      r.token = tokens[r.target];
      r.key = e.key;
      r.eventTime = e.eventTime;
      r.value = e.f1;
      r.distinct = (long) e.f3;
      r.id = e.id;
      r.work = e.f0;
      r.ingestNs = e.ingestNs;
      return r;
    }
  }

  /** Partial stage: per (key, window) accumulators in keyed state, flushed by event-time timers. */
  public static class PartialAgg extends KeyedProcessFunction<Integer, Routed, Partial> {
    private final long window;
    private final Measure measure;
    private transient MapState<Long, HashMap<String, Acc>> byWindow;
    private transient MapState<Long, Long> records;
    private transient long sink;

    public PartialAgg(long window) {
      this(window, Measure.OFF);
    }

    public PartialAgg(long window, Measure measure) {
      this.window = window;
      this.measure = measure;
    }

    @Override
    public void open(OpenContext ctx) {
      byWindow =
          getRuntimeContext()
              .getMapState(
                  new MapStateDescriptor<>(
                      "acc",
                      Types.LONG,
                      TypeInformation.of(new TypeHint<HashMap<String, Acc>>() {})));
      records =
          getRuntimeContext().getMapState(new MapStateDescriptor<>("n", Types.LONG, Types.LONG));
    }

    @Override
    public void processElement(Routed r, Context ctx, Collector<Partial> out) throws Exception {
      boolean timed = measure.sampled(r.id);
      long t0 = timed ? System.nanoTime() : 0;
      if (measure.unitIters() > 0) {
        sink ^= burn(r.id, Math.round(r.work * measure.unitIters()));
      }
      long we = windowEnd(r.eventTime, window);
      HashMap<String, Acc> m = byWindow.get(we);
      if (m == null) {
        m = new HashMap<>();
        ctx.timerService().registerEventTimeTimer(we - 1);
      }
      m.computeIfAbsent(r.key, k -> new Acc()).add(r.value, r.distinct);
      byWindow.put(we, m);
      Long n = records.get(we);
      records.put(we, n == null ? 1L : n + 1);
      if (timed) {
        long t1 = System.nanoTime();
        int sub = getRuntimeContext().getTaskInfo().getIndexOfThisSubtask();
        ctx.output(
            SAMPLES,
            sub
                + "\t"
                + r.id
                + "\t"
                + r.key
                + "\t"
                + r.work
                + "\t"
                + (t1 - t0)
                + "\t"
                + (r.ingestNs == 0 ? -1 : t1 - r.ingestNs)
                + "\t"
                + t1
                + "\t"
                + (sink & 1));
      }
    }

    @Override
    public void onTimer(long ts, OnTimerContext ctx, Collector<Partial> out) throws Exception {
      long we = ts + 1;
      HashMap<String, Acc> m = byWindow.get(we);
      if (m != null) {
        for (Map.Entry<String, Acc> e : m.entrySet()) {
          out.collect(new Partial(e.getKey(), we, e.getValue().toBytes()));
        }
        byWindow.remove(we);
      }
      int sub = getRuntimeContext().getTaskInfo().getIndexOfThisSubtask();
      Long n = records.get(we);
      ctx.output(
          COUNTS, sub + "\t" + we + "\t" + (n == null ? 0 : n) + "\t" + (m == null ? 0 : m.size()));
      records.remove(we);
    }
  }

  /** Final stage: merges the partials of each (key, window). */
  public static class FinalAgg extends KeyedProcessFunction<String, Partial, String> {
    private transient MapState<Long, Acc> merged;

    @Override
    public void open(OpenContext ctx) {
      merged =
          getRuntimeContext()
              .getMapState(
                  new MapStateDescriptor<>("m", Types.LONG, TypeInformation.of(Acc.class)));
    }

    @Override
    public void processElement(Partial p, Context ctx, Collector<String> out) throws Exception {
      Acc a = merged.get(p.windowEnd);
      if (a == null) {
        a = new Acc();
        ctx.timerService().registerEventTimeTimer(p.windowEnd - 1);
      }
      merged.put(p.windowEnd, a.merge(Acc.fromBytes(p.acc)));
    }

    @Override
    public void onTimer(long ts, OnTimerContext ctx, Collector<String> out) throws Exception {
      Acc a = merged.get(ts + 1);
      if (a != null) {
        out.collect(result(ctx.getCurrentKey(), ts + 1, a));
        merged.remove(ts + 1);
      }
    }
  }

  /** B1 single stage: keyBy(key), one accumulator per (key, window). */
  public static class SingleAgg extends KeyedProcessFunction<String, Event, String> {
    private final long window;
    private transient MapState<Long, Acc> accs;

    public SingleAgg(long window) {
      this.window = window;
    }

    @Override
    public void open(OpenContext ctx) {
      accs =
          getRuntimeContext()
              .getMapState(
                  new MapStateDescriptor<>("a", Types.LONG, TypeInformation.of(Acc.class)));
    }

    @Override
    public void processElement(Event e, Context ctx, Collector<String> out) throws Exception {
      long we = windowEnd(e.eventTime, window);
      Acc a = accs.get(we);
      if (a == null) {
        a = new Acc();
        ctx.timerService().registerEventTimeTimer(we - 1);
      }
      a.add(e.f1, (long) e.f3);
      accs.put(we, a);
    }

    @Override
    public void onTimer(long ts, OnTimerContext ctx, Collector<String> out) throws Exception {
      Acc a = accs.get(ts + 1);
      if (a != null) {
        out.collect(result(ctx.getCurrentKey(), ts + 1, a));
        accs.remove(ts + 1);
      }
    }
  }
}
