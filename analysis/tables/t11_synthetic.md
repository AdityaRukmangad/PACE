# T11 new tier: W4 synthetic, new seeds (SIMULATED)

14 cells, seeds per cell 5–5. Scoring rule with the declared tie rule; pace_adaptive exploratory (paired table only).

## Tally

| policy | wins | shared_wins | pareto | met | att_mean | att_min | fan_mean |
|---|---|---|---|---|---|---|---|
| pace2 | 5 | 2 | 12 | 10 | 0.7904 | 0.0 | 44.4971 |
| checkco | 5 | 2 | 11 | 5 | 0.5259 | 0.0 | 4.7159 |
| shuffle | 1 | 2 | 9 | 10 | 0.811 | 0.0 | 4162.6012 |
| pace_lazy | 1 | 2 | 5 | 4 | 0.6428 | 0.0 | 6.4414 |
| hash | 0 | 2 | 11 | 0 | 0.0235 | 0.0 | 0.0 |
| salting | 0 | 2 | 5 | 0 | 0.0235 | 0.0 | 0.0101 |
| dchoices | 0 | 2 | 3 | 3 | 0.2795 | 0.0 | 371.3378 |
| pkg | 0 | 2 | 3 | 3 | 0.2515 | 0.0 | 342.0465 |
| wchoices | 0 | 2 | 2 | 3 | 0.6121 | 0.0 | 640.9452 |
| pace | 0 | 2 | 1 | 8 | 0.7506 | 0.0 | 77.3383 |

## Paired against PACE-2 (policy − PACE-2, over cells)

| policy | metric | cells | mean_diff | ci_lo | ci_hi | median_diff | nonzero | wilcoxon_p |
|---|---|---|---|---|---|---|---|---|
| checkco | att | 14 | -0.2645 | -0.4598 | -0.0925 | -0.0631 | 12 | 0.0005 |
| checkco | fan | 14 | -39.7812 | -61.2819 | -21.3903 | -21.5761 | 14 | 0.0001 |
| dchoices | att | 14 | -0.5109 | -0.7206 | -0.2868 | -0.6875 | 12 | 0.0068 |
| dchoices | fan | 14 | 326.8407 | 114.9674 | 569.9449 | 149.7281 | 14 | 0.0031 |
| hash | att | 14 | -0.7669 | -0.9205 | -0.5738 | -0.9447 | 12 | 0.0005 |
| hash | fan | 14 | -44.4971 | -68.1503 | -23.6651 | -23.1633 | 14 | 0.0001 |
| pace | att | 14 | -0.0398 | -0.066 | -0.0166 | -0.0203 | 12 | 0.0034 |
| pace | fan | 14 | 32.8412 | 17.3944 | 50.3998 | 19.9256 | 14 | 0.0001 |
| pace_adaptive | att | 14 | -0.0057 | -0.0123 | 0.0004 | 0.0 | 6 | 0.4375 |
| pace_adaptive | fan | 14 | -1.4248 | -3.1038 | -0.1406 | 0.0 | 6 | 0.0312 |
| pace_lazy | att | 14 | -0.1476 | -0.2661 | -0.0632 | -0.0914 | 12 | 0.0005 |
| pace_lazy | fan | 14 | -38.0557 | -58.7822 | -20.4785 | -20.4964 | 14 | 0.0001 |
| pkg | att | 14 | -0.5389 | -0.7592 | -0.3025 | -0.7258 | 12 | 0.0068 |
| pkg | fan | 14 | 297.5494 | 76.1804 | 550.7331 | 149.7281 | 14 | 0.0419 |
| salting | att | 14 | -0.7669 | -0.9205 | -0.5738 | -0.9447 | 12 | 0.0005 |
| salting | fan | 14 | -44.487 | -68.1393 | -23.6604 | -23.1633 | 14 | 0.0001 |
| shuffle | att | 14 | 0.0206 | 0.0121 | 0.0301 | 0.0208 | 12 | 0.001 |
| shuffle | fan | 14 | 4118.104 | 3373.0491 | 4849.9874 | 4539.5547 | 14 | 0.0001 |
| wchoices | att | 14 | -0.1783 | -0.3103 | -0.0658 | -0.1319 | 12 | 0.0068 |
| wchoices | fan | 14 | 596.4481 | 439.1919 | 774.8001 | 478.0725 | 14 | 0.0001 |

## Cell winners

| exp | variant | P | slo | winner | met |
|---|---|---|---|---|---|
| t11_w4_cost | s=1.2, cost CV 1 | 8 | 5 | pace2 | False |
| t11_w4_cost | s=1.2, cost CV 1 | 32 | 5 | shuffle | False |
| t11_w4_skew | s=0.8 | 8 | 5 | checkco | True |
| t11_w4_skew | s=0.8 | 32 | 5 | pace2 | True |
| t11_w4_skew | s=1 | 8 | 5 | checkco | True |
| t11_w4_skew | s=1 | 32 | 5 | pace2 | True |
| t11_w4_skew | s=1.2 | 8 | 5 | checkco | True |
| t11_w4_skew | s=1.2 | 32 | 5 | pace2 | True |
| t11_w4_skew | s=1.4 | 8 | 5 | checkco | True |
| t11_w4_skew | s=1.4 | 32 | 5 | pace2 | True |
| t11_w4_slo | s=1.2 | 8 | 3 | checkco+dchoices+hash+pace+pace2+pace_lazy+pkg+salting+shuffle+wchoices | False |
| t11_w4_slo | s=1.2 | 8 | 8 | checkco | True |
| t11_w4_slo | s=1.2 | 32 | 3 | checkco+dchoices+hash+pace+pace2+pace_lazy+pkg+salting+shuffle+wchoices | False |
| t11_w4_slo | s=1.2 | 32 | 8 | pace_lazy | True |
