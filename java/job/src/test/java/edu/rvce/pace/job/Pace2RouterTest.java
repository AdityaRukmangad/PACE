package edu.rvce.pace.job;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertNotEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

/**
 * PACE-2's Flink router against the Python router (tests/golden/pace2_router.tsv, written by
 * sim/golden_router.py), plus its event-time epoch behaviour.
 */
class Pace2RouterTest {
  private static final Path GOLDEN = Path.of("..", "..", "tests", "golden", "pace2_router.tsv");

  /** Every decision of 120 random cases equals the Python decision, record by record. */
  @Test
  void matchesPythonRouterDecisionForDecision() throws IOException {
    List<String> lines = Files.readAllLines(GOLDEN, StandardCharsets.UTF_8);
    int cases = 0;
    long records = 0;
    long escalated = 0;
    int i = 0;
    while (i < lines.size()) {
      String[] head = lines.get(i++).split("\t");
      if (!head[0].equals("case")) {
        continue;
      }
      int p = Integer.parseInt(head[2]);
      int s = Integer.parseInt(head[3]);
      Map<String, int[]> table = new HashMap<>();
      Map<String, Double> cost = new HashMap<>();
      List<String[]> recs = new ArrayList<>();
      for (String[] t = lines.get(i++).split("\t");
          !t[0].equals("end");
          t = lines.get(i++).split("\t")) {
        switch (t[0]) {
          case "hold" -> {
            String[] ws = t[2].split(",");
            int[] w = new int[ws.length];
            for (int j = 0; j < ws.length; j++) {
              w[j] = Integer.parseInt(ws[j]);
            }
            table.put(t[1], w);
          }
          case "cost" -> cost.put(t[1], Double.parseDouble(t[2]));
          case "rec" -> recs.add(t);
          default -> throw new IllegalStateException("bad line " + String.join("\t", t));
        }
      }
      Map<Long, Double> thr =
          head[4].equals("inf") ? Map.of() : Map.of(0L, Double.parseDouble(head[4]));
      Routers.Pace2Router[] src = new Routers.Pace2Router[s];
      for (int j = 0; j < s; j++) {
        src[j] = new Routers.Pace2Router(p, s, 1000, Map.of(0L, table), thr, cost);
      }
      for (int r = 0; r < recs.size(); r++) {
        String[] t = recs.get(r);
        int got = src[r % s].route(t[1], 0);
        assertEquals(Integer.parseInt(t[2]), got, "case " + head[1] + " record " + r + " " + t[1]);
      }
      for (Routers.Pace2Router x : src) {
        escalated += x.escalations();
      }
      cases++;
      records += recs.size();
    }
    assertEquals(120, cases);
    assertTrue(records > 40_000, "records " + records);
    assertTrue(escalated > 1_000, "escalation path exercised: " + escalated);
  }

  /** Per-key counts and loads reset at an event-time epoch boundary. */
  @Test
  void escalationStateResetsAtTheEpochBoundary() {
    String key = "hot";
    int home = WorkerTokens.hashWorker(key, 4);
    Map<Long, Double> thr = Map.of(0L, 3.0, 1000L, 3.0);
    Routers.Pace2Router r = new Routers.Pace2Router(4, 1, 1000, Map.of(), thr, Map.of());
    for (int i = 0; i < 3; i++) {
      assertEquals(home, r.route(key, 10 + i), "below threshold in epoch 0");
    }
    r.route(key, 20); // 4th record: 4 × 1 > 3, escalated
    assertEquals(1, r.escalations());
    assertEquals(home, r.route(key, 1000), "first record of epoch 1 counts from zero");
  }

  /** A late record of an earlier epoch continues that epoch's state, not the current one. */
  @Test
  void lateRecordUsesItsOwnEpochState() {
    String key = "hot";
    int home = WorkerTokens.hashWorker(key, 4);
    Map<Long, Double> thr = Map.of(0L, 2.0, 1000L, 2.0);
    Routers.Pace2Router r = new Routers.Pace2Router(4, 1, 1000, Map.of(), thr, Map.of());
    r.route(key, 0);
    r.route(key, 1);
    assertEquals(home, r.route(key, 1000), "epoch 1, first record");
    int late = r.route(key, 999); // epoch 0, third record: 3 > 2, escalated
    assertNotEquals(home, late, "late record escalates on epoch 0's count");
    assertEquals(home, r.route(key, 1001), "epoch 1, second record: 2 > 2 is false");
  }
}
