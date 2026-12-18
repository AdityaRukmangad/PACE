package edu.rvce.pace.policies;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;

/** Output of {@link PacePlanner#plan}: ordered workers of every hot key's pieces, plus metrics. */
public final class Plan {
  private final Map<String, List<Integer>> workers;
  private final double cap;
  private final boolean atRisk;
  private final boolean shortOfCap;
  private final double[] predLoads;

  public Plan(
      Map<String, List<Integer>> workers,
      double cap,
      boolean atRisk,
      boolean shortOfCap,
      double[] predLoads) {
    this.workers = Collections.unmodifiableMap(new LinkedHashMap<>(workers));
    this.cap = cap;
    this.atRisk = atRisk;
    this.shortOfCap = shortOfCap;
    this.predLoads = predLoads.clone();
  }

  public Map<String, List<Integer>> workers() {
    return workers;
  }

  public double cap() {
    return cap;
  }

  /** The plan was infeasible for the cap (SLO_AT_RISK, scale-out signal). */
  public boolean atRisk() {
    return atRisk;
  }

  /** Repair could not bring every worker under the cap (cold load alone exceeds it). */
  public boolean shortOfCap() {
    return shortOfCap;
  }

  public double[] predLoads() {
    return predLoads.clone();
  }

  /** Extra partial records per window caused by splitting: sum over keys of (s_k - 1). */
  public int fanoutExtra() {
    int f = 0;
    for (List<Integer> w : workers.values()) {
      f += w.size() - 1;
    }
    return f;
  }

  public double predLambda() {
    double sum = 0;
    double max = 0;
    for (double v : predLoads) {
      sum += v;
      max = Math.max(max, v);
    }
    double mean = sum / predLoads.length;
    return mean > 0 ? max / mean : Double.NaN;
  }

  /** Fraction of this plan's hot keys whose worker list differs from {@code prev}. */
  public double churn(Plan prev) {
    if (workers.isEmpty()) {
      return 0.0;
    }
    int changed = 0;
    for (Map.Entry<String, List<Integer>> e : workers.entrySet()) {
      List<Integer> p = prev == null ? null : prev.workers.get(e.getKey());
      if (!Objects.equals(p, e.getValue())) {
        changed++;
      }
    }
    return (double) changed / workers.size();
  }
}
