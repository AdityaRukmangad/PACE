E0-lite: simulator vs Flink per-subtask record counts (W4 synthetic, 600 s, 60 epochs).

| policy   | flink_policy   |   P |   epochs |   exact_epochs |   max_rel_worker_diff |   mean_rel_worker_diff |   lambda_sim_median |   lambda_flink_median |   lambda_abs_diff_max |   plan_rows |   flink_wall_s |
|:---------|:---------------|----:|---------:|---------------:|----------------------:|-----------------------:|--------------------:|----------------------:|----------------------:|------------:|---------------:|
| hash     | hash           |   4 |       60 |        1       |               0       |                0       |              1.5432 |                1.5432 |                0      |           0 |        22.4791 |
| pace     | plan           |   4 |       60 |        0.03333 |               0.00141 |                0.00034 |              1.0149 |                1.0148 |                0.001  |       31081 |        24.6381 |
| checkco  | plan           |   4 |       60 |        1       |               0       |                0       |              1.0199 |                1.0199 |                0      |       35419 |        22.9691 |
| pkg      | pkg            |   4 |       60 |        0       |               0.00563 |                0.00127 |              1.0012 |                1.001  |                0.0044 |      189473 |        24.9812 |
| shuffle  | shuffle        |   4 |       60 |        1       |               0       |                0       |              1      |                1      |                0      |      200672 |        25.4142 |
