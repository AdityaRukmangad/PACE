package edu.rvce.pace.job;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.Random;
import java.util.TreeMap;
import org.apache.flink.runtime.testutils.MiniClusterResourceConfiguration;
import org.apache.flink.streaming.api.environment.StreamExecutionEnvironment;
import org.apache.flink.test.junit5.MiniClusterExtension;
import org.apache.flink.util.CloseableIterator;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.RegisterExtension;

/**
 * Prop 4, empirically: two-stage aggregation under any routing (hash, shuffle, PKG, a random split
 * plan, PACE-2's per-record router) gives the single-stage result exactly for count, sum and HLL,
 * and t-digest quantiles within tolerance. Also checks that the reported per-subtask counts add up.
 */
class TwoStageCorrectnessTest {
  private static final int P = 4;
  private static final long WINDOW = 1000;

  @RegisterExtension
  static final MiniClusterExtension CLUSTER =
      new MiniClusterExtension(
          new MiniClusterResourceConfiguration.Builder()
              .setNumberTaskManagers(1)
              .setNumberSlotsPerTaskManager(8)
              .build());

  private static List<String> lines;
  private static Map<Long, Map<String, int[]>> plan;
  private static Map<Long, Double> threshold;

  @BeforeAll
  static void data() {
    Random r = new Random(42);
    lines = new ArrayList<>();
    for (int i = 0; i < 40_000; i++) {
      // skewed keys: k0 is ~30 % of the stream
      int k = r.nextDouble() < 0.3 ? 0 : (int) Math.floor(Math.pow(r.nextDouble(), 3) * 500);
      long t = i / 8; // 8 events per ms → 5 windows
      lines.add(
          i + "\t" + t + "\tk" + k + "\t1.0\t" + (1 + r.nextInt(100)) + "\t0\t" + r.nextInt(3000));
    }
    plan = new HashMap<>();
    threshold = new HashMap<>();
    for (long e = 0; e < 5_000; e += WINDOW) {
      threshold.put(e, 300.0); // PACE-2 escalation: ~2 000 records per worker per window
      Map<String, int[]> tab = new HashMap<>();
      tab.put("k0", new int[] {(int) (e / WINDOW) % P, 3, 1});
      tab.put("k1", new int[] {2});
      plan.put(e, tab);
    }
  }

  private static List<String> run(String policy) throws Exception {
    StreamExecutionEnvironment env = StreamExecutionEnvironment.getExecutionEnvironment();
    env.setParallelism(P);
    PaceJob.Config c =
        new PaceJob.Config(policy, P, 3, WINDOW, 0, plan, threshold, Map.of("k0", 2.0, "k7", 0.5));
    List<String> out = new ArrayList<>();
    try (CloseableIterator<String> it =
        PaceJob.build(env, env.fromData(lines), c).executeAndCollect()) {
      it.forEachRemaining(out::add);
    }
    return out;
  }

  private static TreeMap<String, String[]> results(List<String> out) {
    TreeMap<String, String[]> m = new TreeMap<>();
    for (String s : out) {
      String[] t = s.split("\t");
      if (t[0].equals("R")) {
        m.put(t[1] + "@" + t[2], t);
      }
    }
    return m;
  }

  @Test
  void everyRoutingGivesTheSingleStageResult() throws Exception {
    TreeMap<String, String[]> want = results(run("single"));
    assertTrue(want.size() > 1000);
    for (String policy : List.of("hash", "shuffle", "pkg", "plan", "pace2")) {
      List<String> out = run(policy);
      TreeMap<String, String[]> got = results(out);
      assertEquals(want.keySet(), got.keySet(), policy + ": (key, window) set");
      for (Map.Entry<String, String[]> e : want.entrySet()) {
        String[] w = e.getValue();
        String[] g = got.get(e.getKey());
        String id = policy + " " + e.getKey();
        assertEquals(w[3], g[3], id + " count");
        assertEquals(w[4], g[4], id + " sum");
        assertEquals(w[5], g[5], id + " HLL");
        double tol = 0.05 * 100; // t-digest: 5 % of the value range
        assertEquals(Double.parseDouble(w[6]), Double.parseDouble(g[6]), tol, id + " p50");
        assertEquals(Double.parseDouble(w[7]), Double.parseDouble(g[7]), tol, id + " p99");
      }
      long records = 0;
      for (String s : out) {
        if (s.startsWith("C\t")) {
          records += Long.parseLong(s.split("\t")[3]);
        }
      }
      assertEquals(lines.size(), records, policy + ": subtask counts");
    }
  }

  @Test
  void hashRoutingLandsWhereKeyByWould() throws Exception {
    List<String> out = run("hash");
    Map<Integer, Long> perSubtask = new HashMap<>();
    for (String s : out) {
      if (s.startsWith("C\t")) {
        String[] t = s.split("\t");
        perSubtask.merge(Integer.parseInt(t[1]), Long.parseLong(t[3]), Long::sum);
      }
    }
    Map<Integer, Long> want = new HashMap<>();
    for (String l : lines) {
      want.merge(WorkerTokens.hashWorker(l.split("\t")[2], P), 1L, Long::sum);
    }
    assertEquals(want, perSubtask);
  }
}
