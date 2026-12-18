package edu.rvce.pace.policies;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import org.junit.jupiter.api.Test;

/** The Java planner must reproduce the Python planner exactly on every golden case. */
class PacePlannerGoldenTest {
  private static final Path CASES = Path.of("..", "..", "tests", "golden", "planner_cases.txt");

  private static List<Integer> ws(String s) {
    List<Integer> out = new ArrayList<>();
    for (String x : s.split(",")) {
      out.add(Integer.parseInt(x));
    }
    return out;
  }

  @Test
  void matchesPythonOnAllCases() throws IOException {
    List<String> lines = Files.readAllLines(CASES);
    int cases = 0;
    String[] head = null;
    double[] cold = null;
    LinkedHashMap<String, Double> loads = new LinkedHashMap<>();
    Map<String, Integer> hw = new HashMap<>();
    LinkedHashMap<String, List<Integer>> prev = new LinkedHashMap<>();
    LinkedHashMap<String, List<Integer>> want = new LinkedHashMap<>();
    String[] meta = null;
    for (String line : lines) {
      String[] t = line.split(" ");
      switch (t[0]) {
        case "case" -> {
          head = t;
          loads = new LinkedHashMap<>();
          hw = new HashMap<>();
          prev = new LinkedHashMap<>();
          want = new LinkedHashMap<>();
        }
        case "cold" ->
            cold = Arrays.stream(t, 1, t.length).mapToDouble(Double::parseDouble).toArray();
        case "load" -> {
          loads.put(t[1], Double.parseDouble(t[2]));
          hw.put(t[1], Integer.parseInt(t[3]));
        }
        case "prev" -> prev.put(t[1], ws(t[2]));
        case "want" -> want.put(t[1], ws(t[2]));
        case "wantmeta" -> meta = t;
        case "end" -> {
          int p = Integer.parseInt(head[2]);
          PlannerParams prm =
              new PlannerParams(
                  Double.parseDouble(head[4]),
                  Double.parseDouble(head[5]),
                  Double.parseDouble(head[6]),
                  Double.parseDouble(head[7]),
                  head[9].equals("1"),
                  head[10].equals("1"));
          Double total = head[8].equals("none") ? null : Double.parseDouble(head[8]);
          Plan prevPlan =
              prev.isEmpty() ? null : new Plan(prev, 0, false, false, new double[p]);
          Plan got =
              PacePlanner.plan(
                  loads, cold, p, Double.parseDouble(head[3]), prevPlan, hw, prm, total);
          String id = "case " + head[1];
          assertEquals(want, new LinkedHashMap<>(got.workers()), id + " workers");
          assertEquals(
              new ArrayList<>(want.keySet()), new ArrayList<>(got.workers().keySet()), id);
          assertEquals(Double.parseDouble(meta[1]), got.cap(), 0.0, id + " cap");
          assertEquals(meta[2].equals("1"), got.atRisk(), id + " atRisk");
          assertEquals(meta[3].equals("1"), got.shortOfCap(), id + " short");
          double[] rho = got.predLoads();
          for (int i = 0; i < p; i++) {
            assertEquals(Double.parseDouble(meta[4 + i]), rho[i], 1e-12, id + " rho " + i);
          }
          cases++;
        }
        default -> throw new IllegalStateException("bad line: " + line);
      }
    }
    assertTrue(cases >= 100, "too few golden cases: " + cases);
  }
}
