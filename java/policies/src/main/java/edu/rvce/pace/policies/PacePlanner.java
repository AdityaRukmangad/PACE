package edu.rvce.pace.policies;

import java.util.ArrayList;
import java.util.Comparator;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;

/**
 * PACE-PLAN (spec §4.1), a line-by-line port of {@code sim/planner.py}. Pure and deterministic: the
 * same inputs give the same plan (ties broken by Java String hash, then the key). Checked against
 * the Python implementation with shared golden cases (tests/golden/planner_cases.txt).
 *
 * <p>Deviations from the spec text, recorded in docs/decisions.md: P1 the feasibility test and the
 * piece cap g use {@code total} (PACE passes the point-forecast total); P2 the repair loop stops,
 * marking the plan short, when a split no longer lowers the maximum.
 */
public final class PacePlanner {
  private static final double EPS = 1e-12;

  private PacePlanner() {}

  /**
   * @param loads upper-forecast load of each hot key, in insertion order
   * @param cold cold load per worker
   * @param p number of workers (operator parallelism)
   * @param cap utilisation cap C
   * @param prev previous plan or null
   * @param hashWorker hash worker of every hot key
   * @param total expected total load for the feasibility test and g, or null for sum(loads)+cold
   */
  public static Plan plan(
      LinkedHashMap<String, Double> loads,
      double[] cold,
      int p,
      double cap,
      Plan prev,
      Map<String, Integer> hashWorker,
      PlannerParams params,
      Double total) {
    double tot;
    if (total == null) {
      double sumLoads = 0; // Python: sum(loads.values()) + sum(cold), same rounding order
      for (double v : loads.values()) {
        sumLoads += v;
      }
      double sumCold = 0;
      for (double v : cold) {
        sumCold += v;
      }
      tot = sumLoads + sumCold;
    } else {
      tot = total;
    }
    boolean atRisk = false;
    if (tot > p * cap) {
      cap = tot / p * (1 + params.delta());
      atRisk = true;
    }
    final double c = cap;
    final double g = Math.max(c - tot / p, params.gMin() * c);
    Map<String, Integer> s = new HashMap<>();
    for (Map.Entry<String, Double> e : loads.entrySet()) {
      double v = e.getValue();
      double unit = params.lazy() ? c : g;
      s.put(e.getKey(), v > 0 ? Math.min(p, Math.max(1, (int) Math.ceil(v / unit))) : 1);
    }
    List<String> order = new ArrayList<>(loads.keySet());
    order.sort(
        Comparator.<String>comparingDouble(k -> -loads.get(k))
            .thenComparingInt(String::hashCode)
            .thenComparing(Comparator.naturalOrder()));

    State st = new State(loads, cold, p, c, prev, hashWorker, params, s);

    List<String> byPiece = new ArrayList<>(order);
    byPiece.sort(
        Comparator.<String>comparingDouble(k -> -loads.get(k) / s.get(k))
            .thenComparingInt(String::hashCode)
            .thenComparing(Comparator.naturalOrder()));
    for (String k : byPiece) {
      st.place(k);
    }

    // step 7: repair
    boolean shortOfCap = false;
    boolean finished = false;
    int iters = 8 * p + loads.size();
    for (int it = 0; it < iters; it++) {
      int top = argmax(st.rho);
      if (st.rho[top] <= c + EPS) {
        finished = true;
        break;
      }
      // a move costs no fan-out: move the largest unsplit key on the top worker that fits
      int low = argmin(st.rho);
      String mv = null;
      for (Map.Entry<String, List<Integer>> e : st.holders.entrySet()) {
        String k = e.getKey();
        List<Integer> ws = e.getValue();
        if (ws.size() != 1 || ws.get(0) != top || st.rho[low] + loads.get(k) > c) {
          continue;
        }
        if (mv == null || keyBefore(k, mv, loads)) {
          mv = k;
        }
      }
      if (mv != null) {
        st.unplace(mv);
        st.holders.put(mv, List.of(low));
        st.rho[low] += loads.get(mv);
        continue;
      }
      String best = null;
      for (Map.Entry<String, List<Integer>> e : st.holders.entrySet()) {
        String k = e.getKey();
        if (!e.getValue().contains(top) || s.get(k) >= p) {
          continue;
        }
        if (best == null || pieceBefore(k, best, loads, s)) {
          best = k;
        }
      }
      if (best == null) {
        shortOfCap = true;
        finished = true;
        break;
      }
      double before = st.rho[top];
      List<Integer> old = st.holders.get(best);
      st.unplace(best);
      s.put(best, s.get(best) + 1);
      st.place(best);
      if (max(st.rho) >= before - EPS) {
        st.unplace(best);
        s.put(best, s.get(best) - 1);
        st.restore(best, old);
        shortOfCap = true;
        finished = true;
        break;
      }
    }
    if (!finished) {
      shortOfCap = true;
    }

    // step 8: merge-back under the churn limit
    Map<String, List<Integer>> prevW = prev == null ? Map.of() : prev.workers();
    int budget = (int) Math.floor(params.chi() * loads.size());
    int changed = 0;
    if (prev != null) {
      for (Map.Entry<String, List<Integer>> e : st.holders.entrySet()) {
        if (!Objects.equals(prevW.get(e.getKey()), e.getValue())) {
          changed++;
        }
      }
    }
    for (String k : order) {
      if (changed >= budget) {
        break;
      }
      int sk = s.get(k);
      if (sk > 1 && loads.get(k) / (sk - 1) <= 0.5 * g) {
        List<Integer> old = st.holders.get(k);
        st.unplace(k);
        s.put(k, sk - 1);
        st.place(k);
        if (max(st.rho) > c + EPS) {
          st.unplace(k);
          s.put(k, sk);
          st.restore(k, old);
        } else if (!Objects.equals(prevW.get(k), st.holders.get(k))) {
          changed++;
        }
      }
    }
    return new Plan(st.holders, c, atRisk, shortOfCap, st.rho);
  }

  /** Python: max(cands, key=(load/s, -hash, k)) — true if a ranks above b. */
  private static boolean pieceBefore(
      String a, String b, Map<String, Double> loads, Map<String, Integer> s) {
    int cmp = Double.compare(loads.get(a) / s.get(a), loads.get(b) / s.get(b));
    if (cmp != 0) {
      return cmp > 0;
    }
    cmp = Integer.compare(-a.hashCode(), -b.hashCode());
    if (cmp != 0) {
      return cmp > 0;
    }
    return a.compareTo(b) > 0;
  }

  /** Python: max(movable, key=(load, -hash, k)) — true if a ranks above b. */
  private static boolean keyBefore(String a, String b, Map<String, Double> loads) {
    int cmp = Double.compare(loads.get(a), loads.get(b));
    if (cmp != 0) {
      return cmp > 0;
    }
    cmp = Integer.compare(-a.hashCode(), -b.hashCode());
    if (cmp != 0) {
      return cmp > 0;
    }
    return a.compareTo(b) > 0;
  }

  /** First index of the minimum (Python: min(range(p), key=(rho[i], i))). */
  private static int argmin(double[] x) {
    int best = 0;
    for (int i = 1; i < x.length; i++) {
      if (x[i] < x[best]) {
        best = i;
      }
    }
    return best;
  }

  /** First index of the maximum (Python: max(range(p), key=(rho[i], -i))). */
  private static int argmax(double[] x) {
    int best = 0;
    for (int i = 1; i < x.length; i++) {
      if (x[i] > x[best]) {
        best = i;
      }
    }
    return best;
  }

  private static double max(double[] x) {
    double m = x[0];
    for (double v : x) {
      m = Math.max(m, v);
    }
    return m;
  }

  /** Mutable placement state, mirrors the closures of the Python implementation. */
  private static final class State {
    final Map<String, Double> loads;
    final double[] rho;
    final int p;
    final double cap;
    final Map<String, List<Integer>> prevW;
    final Map<String, Integer> hashWorker;
    final PlannerParams params;
    final Map<String, Integer> s;
    final LinkedHashMap<String, List<Integer>> holders = new LinkedHashMap<>();

    State(
        Map<String, Double> loads,
        double[] cold,
        int p,
        double cap,
        Plan prev,
        Map<String, Integer> hashWorker,
        PlannerParams params,
        Map<String, Integer> s) {
      this.loads = loads;
      this.rho = cold.clone();
      this.p = p;
      this.cap = cap;
      this.prevW = prev == null ? Map.of() : prev.workers();
      this.hashWorker = hashWorker;
      this.params = params;
      this.s = s;
    }

    void place(String k) {
      int sk = s.get(k);
      double piece = loads.get(k) / sk;
      int hw = hashWorker.get(k);
      if (sk == 1 && params.balance()) {
        int w = 0;
        for (int i = 1; i < p; i++) {
          if (rho[i] < rho[w]) {
            w = i;
          }
        }
        holders.put(k, List.of(w));
        rho[w] += piece;
        return;
      }
      if (sk == 1 && rho[hw] + piece <= cap) {
        holders.put(k, List.of(hw));
        rho[hw] += piece;
        return;
      }
      List<Integer> ws = new ArrayList<>(sk);
      List<Integer> pw = prevW.get(k);
      for (int j = 0; j < sk; j++) {
        Integer sticky = pw != null && j < pw.size() ? pw.get(j) : null;
        int w;
        if (sticky != null
            && !ws.contains(sticky)
            && rho[sticky] + piece <= cap * (1 - params.eta())) {
          w = sticky;
        } else {
          w = -1;
          for (int i = 0; i < p; i++) {
            if (!ws.contains(i) && (w < 0 || rho[i] < rho[w])) {
              w = i;
            }
          }
        }
        ws.add(w);
        rho[w] += piece;
      }
      holders.put(k, List.copyOf(ws));
    }

    void unplace(String k) {
      List<Integer> ws = holders.remove(k);
      double piece = loads.get(k) / ws.size();
      for (int w : ws) {
        rho[w] -= piece;
      }
    }

    void restore(String k, List<Integer> old) {
      holders.put(k, old);
      double piece = loads.get(k) / s.get(k);
      for (int w : old) {
        rho[w] += piece;
      }
    }
  }
}
