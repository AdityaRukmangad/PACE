package edu.rvce.pace.policies;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.util.HashMap;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Random;
import net.jqwik.api.ForAll;
import net.jqwik.api.Property;
import net.jqwik.api.constraints.IntRange;
import net.jqwik.api.constraints.LongRange;

/** Planner invariants for random inputs and settings (the golden test checks exact values). */
class PacePlannerPropertiesTest {

  @Property(tries = 300)
  void plansAreValidDeterministicAndConserveLoad(
      @ForAll @LongRange(min = 0, max = 1_000_000) long seed,
      @ForAll @IntRange(min = 1, max = 64) int p,
      @ForAll @IntRange(min = 1, max = 80) int n) {
    Random r = new Random(seed);
    double cap = 0.5 + 0.5 * r.nextDouble();
    double fill = 0.1 + 1.3 * r.nextDouble(); // > 1: infeasible
    double hot = fill * p * cap * (0.2 + 0.7 * r.nextDouble());
    double[] raw = new double[n];
    double rawSum = 0;
    for (int i = 0; i < n; i++) {
      raw[i] = Math.pow(1 - r.nextDouble(), -1 / (0.6 + 1.4 * r.nextDouble())) - 1 + 1e-3;
      rawSum += raw[i];
    }
    LinkedHashMap<String, Double> loads = new LinkedHashMap<>();
    Map<String, Integer> hw = new HashMap<>();
    for (int i = 0; i < n; i++) {
      loads.put("k" + i, raw[i] / rawSum * hot);
      hw.put("k" + i, r.nextInt(p));
    }
    double[] cold = new double[p];
    double coldSum = 0;
    for (int w = 0; w < p; w++) {
      cold[w] = r.nextDouble() * Math.max(0, fill * p * cap - hot) / p * 2;
      coldSum += cold[w];
    }
    PlannerParams prm =
        new PlannerParams(
            new double[] {0.05, 0.1, 0.3}[r.nextInt(3)],
            r.nextBoolean() ? 0.05 : 0.0,
            new double[] {0.0, 0.2, 1.0}[r.nextInt(3)],
            0.05,
            r.nextBoolean(),
            r.nextBoolean());
    Plan prev = r.nextBoolean() ? PacePlanner.plan(loads, cold, p, cap, null, hw, prm, null) : null;

    Plan a = PacePlanner.plan(loads, cold, p, cap, prev, hw, prm, null);
    Plan b = PacePlanner.plan(loads, cold, p, cap, prev, hw, prm, null);
    assertEquals(a.workers(), b.workers(), "deterministic");
    assertEquals(loads.keySet(), a.workers().keySet(), "every hot key has holders");
    for (Map.Entry<String, List<Integer>> e : a.workers().entrySet()) {
      List<Integer> ws = e.getValue();
      assertTrue(!ws.isEmpty() && ws.size() <= p, e.getKey() + " split count");
      assertEquals(ws.size(), new HashSet<>(ws).size(), e.getKey() + " distinct holders");
      for (int w : ws) {
        assertTrue(w >= 0 && w < p, e.getKey() + " worker index");
      }
    }
    double predSum = 0;
    for (double v : a.predLoads()) {
      predSum += v;
    }
    assertEquals(hot + coldSum, predSum, 1e-9 * Math.max(1, hot + coldSum), "load conserved");
    assertTrue(a.cap() >= cap - 1e-12, "cap only rises");
    if (!a.atRisk() && !a.shortOfCap()) {
      for (double v : a.predLoads()) {
        assertTrue(v <= a.cap() + 1e-9, "feasible plan respects the cap");
      }
    }
  }
}
