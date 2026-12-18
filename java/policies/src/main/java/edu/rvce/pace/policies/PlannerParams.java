package edu.rvce.pace.policies;

/**
 * PACE-PLAN parameters (spec §4.1): piece floor, stickiness margin, churn limit, slack, and the
 * split rule (lazy: s_k = ceil(l/C) and repair, instead of ceil(l/g); docs/decisions.md P6), and
 * balance: unsplit tracked keys go to the least-loaded worker instead of their hash worker.
 */
public record PlannerParams(
    double gMin, double eta, double chi, double delta, boolean lazy, boolean balance) {
  public static final PlannerParams DEFAULT =
      new PlannerParams(0.1, 0.05, 0.2, 0.05, false, false);
}
