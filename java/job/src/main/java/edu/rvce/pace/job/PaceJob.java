package edu.rvce.pace.job;

import edu.rvce.pace.aggregates.Acc;
import edu.rvce.pace.common.Event;
import java.io.BufferedWriter;
import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.time.Duration;
import java.util.HashMap;
import java.util.Map;
import org.apache.flink.api.common.eventtime.WatermarkStrategy;
import org.apache.flink.api.common.typeinfo.Types;
import org.apache.flink.configuration.Configuration;
import org.apache.flink.streaming.api.datastream.DataStream;
import org.apache.flink.streaming.api.datastream.SingleOutputStreamOperator;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.util.CloseableIterator;

/**
 * Windowed per-key aggregation over a trace (TSV export), run embedded (MiniCluster).
 *
 * <pre>
 * single (B1):  read → keyBy(key) → SingleAgg
 * two-stage:    read → rebalance → RouteAssigner[S] → keyBy(token) → PartialAgg[P]
 *                    → keyBy(key) → FinalAgg[P]          (side output: per-subtask counts)
 * </pre>
 *
 * Output lines: "R\tkey\twindowEnd\tcount\tsum\tdistinct\tp50\tp99" and
 * "C\tsubtask\twindowEnd\trecords\tkeys". Usage: PaceJob trace.tsv out.tsv policy P S windowMs
 * [oooMs] [plan.tsv] [epochs.tsv [cost.tsv]] with policy ∈ {single, hash, shuffle, pkg, plan,
 * pace2}. pace2 reads the plan's holders plus, per epoch, its escalation threshold
 * ("epochStart\tthreshold") and optional per-key cost weights ("key\tweight").
 */
public final class PaceJob {
  private PaceJob() {}

  public record Config(
      String policy,
      int p,
      int sources,
      long windowMs,
      long oooMs,
      Map<Long, Map<String, int[]>> plan,
      Map<Long, Double> threshold,
      Map<String, Double> cost,
      Stages.Measure measure) {
    /** Unmeasured (every run but the T09 measurement harness). */
    public Config(
        String policy,
        int p,
        int sources,
        long windowMs,
        long oooMs,
        Map<Long, Map<String, int[]>> plan,
        Map<Long, Double> threshold,
        Map<String, Double> cost) {
      this(policy, p, sources, windowMs, oooMs, plan, threshold, cost, Stages.Measure.OFF);
    }

    /** Without PACE-2 inputs (every policy but pace2). */
    public Config(
        String policy,
        int p,
        int sources,
        long windowMs,
        long oooMs,
        Map<Long, Map<String, int[]>> plan) {
      this(policy, p, sources, windowMs, oooMs, plan, Map.of(), Map.of());
    }
  }

  public static DataStream<String> build(
      StreamExecutionEnvironment env, DataStream<String> lines, Config c) {
    return buildEvents(env, lines.map(Event::parseTsv).setParallelism(1), c);
  }

  /** As {@link #build} from parsed events (the paced source of the measurement harness). */
  public static DataStream<String> buildEvents(
      StreamExecutionEnvironment env, DataStream<Event> parsed, Config c) {
    env.getConfig().registerTypeWithKryoSerializer(Acc.class, AccKryoSerializer.class);
    DataStream<Event> events =
        parsed
            .assignTimestampsAndWatermarks(
                WatermarkStrategy.<Event>forBoundedOutOfOrderness(Duration.ofMillis(c.oooMs()))
                    .withTimestampAssigner((e, ts) -> e.eventTime))
            .setParallelism(1);
    if (c.policy().equals("single")) {
      return events
          .keyBy(e -> e.key, Types.STRING)
          .process(new Stages.SingleAgg(c.windowMs()))
          .setParallelism(c.p())
          .map(s -> "R\t" + s)
          .setParallelism(c.p());
    }
    SingleOutputStreamOperator<Partial> partials =
        events
            .rebalance()
            .map(
                new Stages.RouteAssigner(
                    c.policy(), c.p(), c.windowMs(), c.plan(), c.threshold(), c.cost()))
            .setParallelism(c.sources())
            .keyBy(r -> r.token, Types.INT)
            .process(new Stages.PartialAgg(c.windowMs(), c.measure()))
            .setParallelism(c.p());
    DataStream<String> results =
        partials
            .keyBy(x -> x.key, Types.STRING)
            .process(new Stages.FinalAgg())
            .setParallelism(c.p())
            .map(s -> "R\t" + s)
            .setParallelism(c.p());
    DataStream<String> counts = partials.getSideOutput(Stages.COUNTS).map(s -> "C\t" + s);
    if (c.measure().sampleEvery() > 0) {
      return results.union(counts, partials.getSideOutput(Stages.SAMPLES).map(s -> "S\t" + s));
    }
    return results.union(counts);
  }

  /** Plan file: "epochStart\tkey\tw1,w2,..." per line (written by experiments/fidelity). */
  public static Map<Long, Map<String, int[]>> readPlan(Path file) throws IOException {
    Map<Long, Map<String, int[]>> out = new HashMap<>();
    for (String line : Files.readAllLines(file)) {
      if (line.isBlank()) {
        continue;
      }
      String[] t = line.split("\t");
      String[] ws = t[2].split(",");
      int[] w = new int[ws.length];
      for (int i = 0; i < ws.length; i++) {
        w[i] = Integer.parseInt(ws[i]);
      }
      out.computeIfAbsent(Long.parseLong(t[0]), k -> new HashMap<>()).put(t[1], w);
    }
    return out;
  }

  /** Two-column TSV "key\tvalue" (epoch thresholds or per-key cost weights). */
  static <K> Map<K, Double> readPairs(Path file, java.util.function.Function<String, K> key)
      throws IOException {
    Map<K, Double> out = new HashMap<>();
    for (String line : Files.readAllLines(file)) {
      if (!line.isBlank()) {
        String[] t = line.split("\t");
        out.put(key.apply(t[0]), Double.parseDouble(t[1]));
      }
    }
    return out;
  }

  @SuppressWarnings("deprecation")
  public static void main(String[] args) throws Exception {
    Path trace = Path.of(args[0]);
    Path out = Path.of(args[1]);
    Config c =
        new Config(
            args[2],
            Integer.parseInt(args[3]),
            Integer.parseInt(args[4]),
            Long.parseLong(args[5]),
            args.length > 6 ? Long.parseLong(args[6]) : 0L,
            args.length > 7 ? readPlan(Path.of(args[7])) : Map.of(),
            args.length > 8 ? readPairs(Path.of(args[8]), Long::parseLong) : Map.of(),
            args.length > 9 ? readPairs(Path.of(args[9]), k -> k) : Map.of());
    Configuration conf = new Configuration();
    conf.setString("taskmanager.memory.process.size", "3g");
    StreamExecutionEnvironment env =
        StreamExecutionEnvironment.createLocalEnvironment(Math.max(c.p(), c.sources()), conf);
    DataStream<String> lines = env.readTextFile(trace.toString()).setParallelism(1);
    long t0 = System.nanoTime();
    try (CloseableIterator<String> it =
            build(env, lines, c).executeAndCollect("pace-" + c.policy());
        BufferedWriter w = Files.newBufferedWriter(out)) {
      while (it.hasNext()) {
        w.write(it.next());
        w.newLine();
      }
    }
    System.out.printf("done %s P=%d in %.1fs%n", c.policy(), c.p(), (System.nanoTime() - t0) / 1e9);
  }
}
