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
