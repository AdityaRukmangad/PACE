package edu.rvce.pace.policies;

/**
 * PACE-PLAN parameters (spec §4.1). Component names follow the paper's symbols; the Python port
 * ({@code sim/planner.py}) uses the descriptive names in brackets. Loads are utilisations (busy
 * seconds per second of one worker).
 *
 * @param gMin smallest piece load limit as a fraction of the cap [min_piece_fraction]
 * @param eta a piece stays on its previous worker only below (1 − eta) × cap [sticky_headroom]
 * @param chi merge-back may change at most chi × (hot keys) placements [churn_budget]
 * @param delta when total load exceeds P × cap, the cap becomes (total / P)(1 + delta) and the plan
 *     is at risk [overload_margin]
 * @param lazy split count ceil(l / C) plus repair instead of ceil(l / g) (docs/decisions.md P6)
 *     [lazy_split]
 * @param balance unsplit hot keys go to the least-loaded worker instead of their hash worker
 *     (PACE-2 component P) [balance_unsplit_keys]
 */
public record PlannerParams(
    double gMin, double eta, double chi, double delta, boolean lazy, boolean balance) {
  public static final PlannerParams DEFAULT = new PlannerParams(0.1, 0.05, 0.2, 0.05, false, false);
}
