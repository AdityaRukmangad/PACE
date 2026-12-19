package edu.rvce.pace.job;

import java.io.Serializable;
import java.nio.charset.StandardCharsets;
import java.util.HashMap;
import java.util.Map;
import org.apache.flink.shaded.guava31.com.google.common.hash.HashFunction;
import org.apache.flink.shaded.guava31.com.google.common.hash.Hashing;

/** Routing policies run inside RouteAssigner, one instance per source subtask. */
public final class Routers {
  private Routers() {}

  /** Chooses the partial-stage subtask of a record. */
  public interface Router extends Serializable {
    int route(String key, long eventTime);
  }

  /** B1: Flink's own key-group assignment of the key. */
  public static Router hash(int p) {
    return (key, t) -> WorkerTokens.hashWorker(key, p);
  }

  /** B3: round-robin per source subtask. */
  public static Router shuffle(int p, int sourceIndex) {
    return new Router() {
      private int next = sourceIndex % p;

      @Override
      public int route(String key, long t) {
        int w = next;
        next = (next + 1) % p;
        return w;
      }
    };
  }

  /**
   * PKG (Nasir et al., ICDE 2015, §4), as the authors' Storm code (gdfm/partial-key-grouping):
   * murmur3_128 with seeds 13 and 17 over the key's UTF-8 bytes, {@code Math.abs(asLong()) % p};
   * the choice with the lower local count wins, ties to the first.
   */
  public static Router pkg(int p) {
    return new Router() {
      private final long[] local = new long[p];
      private transient HashFunction h1;
      private transient HashFunction h2;

      @Override
      public int route(String key, long t) {
        if (h1 == null) {
          h1 = Hashing.murmur3_128(13);
          h2 = Hashing.murmur3_128(17);
        }
        byte[] raw = key.getBytes(StandardCharsets.UTF_8);
        int a = (int) (Math.abs(h1.hashBytes(raw).asLong()) % p);
        int b = (int) (Math.abs(h2.hashBytes(raw).asLong()) % p);
        int w = local[a] > local[b] ? b : a;
        local[w]++;
        return w;
      }
    };
  }

  /**
   * PACE-2's per-record routing (C holder choice, E in-window escalation) over a replayed plan.
   * Mirrors sim.policies.route_records; tests/golden/pace2_router.tsv pins the two together.
   *
   * <p>The plan (holders per key) and the escalation threshold per epoch come from the simulator's
   * PACE-2 on the same trace: this is plan replay with in-band per-record decisions, not a live
   * forecaster or SLO controller. Each source subtask keeps its own cost-weighted send counts and
   * per-key counts per event-time epoch (a late record uses the state of its own epoch). A split
   * key's record goes to the holder with the lowest local load (ties: first in plan order). A
   * single-holder key goes to its planned or hash worker, unless its local count times the number
   * of sources exceeds the epoch's threshold; then it goes to the least-loaded worker (ties: lowest
   * index).
   *
   * @param threshold per epoch start: escalation threshold in records (escalate × forecast records
   *     per worker); epochs without an entry do not escalate
   * @param cost per key: cost weight of one record (keys without an entry weigh 1)
   */
  public static Router pace2(
      int p,
      int sources,
      long epochMs,
      Map<Long, Map<String, int[]>> tables,
      Map<Long, Double> threshold,
      Map<String, Double> cost) {
    return new Pace2Router(p, sources, epochMs, tables, threshold, cost);
  }

  /** Per-source state of {@link #pace2}; package-private for tests. */
  static final class Pace2Router implements Router {
    private static final int KEEP_EPOCHS = 4; // late records older than this start fresh state
    private final int p;
    private final int sources;
    private final long epochMs;
    private final Map<Long, Map<String, int[]>> tables;
    private final Map<Long, Double> threshold;
    private final Map<String, Double> cost;
    private final java.util.TreeMap<Long, EpochState> states = new java.util.TreeMap<>();
    private long escalations;

    Pace2Router(
        int p,
        int sources,
        long epochMs,
        Map<Long, Map<String, int[]>> tables,
        Map<Long, Double> threshold,
        Map<String, Double> cost) {
      this.p = p;
      this.sources = sources;
      this.epochMs = epochMs;
      this.tables = tables;
      this.threshold = threshold;
      this.cost = cost;
    }

    /** Send counts and per-key counts of one source in one epoch. */
    private static final class EpochState implements Serializable {
      final double[] load;
      final Map<String, Long> seen = new HashMap<>();

      EpochState(int p) {
        load = new double[p];
      }
    }

    private EpochState state(long epoch) {
      EpochState s = states.get(epoch);
      if (s == null) {
        s = new EpochState(p);
        states.put(epoch, s);
        while (states.size() > KEEP_EPOCHS) {
          states.pollFirstEntry();
        }
      }
      return s;
    }

    /** Records this source spread because of escalation (E), for reporting. */
    long escalations() {
      return escalations;
    }

    @Override
    public int route(String key, long t) {
      long epoch = Math.floorDiv(t, epochMs) * epochMs;
      EpochState s = state(epoch);
      Map<String, int[]> tab = tables.get(epoch);
      int[] holders = tab == null ? null : tab.get(key);
      int w;
      if (holders != null && holders.length > 1) {
        w = holders[0];
        for (int h : holders) {
          if (s.load[h] < s.load[w]) {
            w = h;
          }
        }
      } else {
        w = holders != null ? holders[0] : WorkerTokens.hashWorker(key, p);
        Double thr = threshold.get(epoch);
        if (thr != null) {
          long seen = s.seen.merge(key, 1L, Long::sum);
          if ((double) seen * sources > thr) {
            int best = 0;
            for (int i = 1; i < p; i++) {
              if (s.load[i] < s.load[best]) {
                best = i;
              }
            }
            if (best != w) {
              escalations++;
            }
            w = best;
          }
        }
      }
      s.load[w] += cost.getOrDefault(key, 1.0);
      return w;
    }
  }

  /**
   * Plan replay: per epoch, the keys the planner split or moved and their workers (computed by the
   * simulator's policy on the same trace). Pieces of a key are used round-robin per source subtask;
   * all other keys go to their hash worker.
   */
  public static Router plan(int p, long epochMs, Map<Long, Map<String, int[]>> tables) {
    return new Router() {
      private final Map<String, Integer> rr = new HashMap<>();

      @Override
      public int route(String key, long t) {
        Map<String, int[]> tab = tables.get(Math.floorDiv(t, epochMs) * epochMs);
        int[] ws = tab == null ? null : tab.get(key);
        if (ws == null) {
          return WorkerTokens.hashWorker(key, p);
        }
        int i = rr.merge(key, 1, Integer::sum) - 1;
        return ws[i % ws.length];
      }
    };
  }
}
