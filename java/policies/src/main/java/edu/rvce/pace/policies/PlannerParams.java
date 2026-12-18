package edu.rvce.pace.policies;

/** PACE-PLAN parameters (spec §4.1): piece floor, stickiness margin, churn limit, slack. */
public record PlannerParams(double gMin, double eta, double chi, double delta) {
  public static final PlannerParams DEFAULT = new PlannerParams(0.1, 0.05, 0.2, 0.05);
}
