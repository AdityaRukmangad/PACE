# T12 exact reference: PACE planner vs minimum-split optimum (SYNTHETIC instances)

1620 instances (P 2-4, K 3-8 hot keys, Zipf s 0.8-1.6, utilisation 0.6-0.9, seed 12). Optimum status: {'optimal': 1620}. MILP time: median 0.005 s, max 0.027 s.

Static, exact loads: no forecast error, stickiness or churn. PACE sizes pieces by its headroom rule, so some excess is the price of its safety margin, not a bug.

| planner | instances | optimum_proven | heuristic_over_cap | scored | equal_to_optimum | mean_excess_pieces | max_excess_pieces | gap_median | gap_p90 | below_optimum | excess_vs_own_rule_optimum |
|---|---|---|---|---|---|---|---|---|---|---|---|
| pace | 1620 | 1620 | 0 | 1620 | 83 | 3.329 | 17 | 3.0 | 9.0 | 0 | 0.0 |
| pace2 | 1620 | 1620 | 0 | 1620 | 83 | 3.329 | 17 | 3.0 | 9.0 | 0 | 0.0 |
| pace_lazy | 1620 | 1620 | 186 | 1434 | 1427 | 0.005 | 1 | 0.0 | 0.0 | 0 | nan |

Mean extra pieces by utilisation (proven-optimal instances; heuristic means over its within-cap plans):

| u | optimum_mean | pace_mean | pace2_mean | pace_lazy_mean |
|---|---|---|---|---|
| 0.6 | 0.222 | 1.187 | 1.187 | 0.222 |
| 0.75 | 0.465 | 3.091 | 3.091 | 0.467 |
| 0.9 | 0.994 | 7.391 | 7.391 | 0.559 |
