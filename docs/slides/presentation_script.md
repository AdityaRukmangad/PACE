# PACE: presentation and demo script (about 15 min + 4 min demo)

## Slides

| # | Slide | Say (about 30 s each unless noted) |
|---|---|---|
| 1 | Title | Same topic as our proposal: routing keyed streams when a few keys carry most of the traffic. Today: what we built (PACE, then PACE-2), how we tested it, and what the results show, losses included. |
| 2 | Introduction | Engines send every record of a key to one worker. On our real Wikimedia recording, the busiest of 16 workers carries 7.6× the average load; even data spread evenly by chance would show about 1.4×. The busiest worker sets the latency. |
| 3 | Background | Four options: hashing (hot keys overload one worker), shuffling (balanced, but every key is on every worker), key splitting (the middle ground), and migrating state (expensive). We work on splitting. |
| 4–7 | Literature I–IV (≈1 min total) | Splitting works, but existing methods balance tuple counts, react only after skew appears, and don't target latency. Closest work: Sa-Stream, Pd-Stream and CheckCo. CheckCo turned out to be our strongest rival. |
| 8 | Synthesis | Our row shows what we delivered: a p99 target and a head-to-head comparison with Flink's own skew fixes. Forecasting was tried and gave no gain. |
| 9 | Gap and claims | Four claims: fewest splits under a latency target, loads weighted by cost, re-planning without moving state, and an open study. The forecasting claim is withdrawn because it never beat EWMA. |
| 10 | Scenarios | Taxi, Wikimedia and Bluesky are our real test workloads; Zipf is synthetic. |
| 11 | Problem | Each window: minimise the number of pieces keys are split into, subject to every worker staying under a cap C. C comes from the p99 target. |
| 12 | Objectives | Three objectives met, two changed or partly met: latency is simulated, and we split less than D-Choices/PKG but more than CheckCo. |
| 13 | Architecture | The same traces feed both a simulator, which scores latency, and a Flink job, which proves the results are exact and that routing matches the simulator. |
| 14 | Policies | 11 partitioners: industry defaults, literature baselines (starred = our reimplementation), and our three. |
| 15 | **PACE** (1 min) | Six steps per window: track hot keys → forecast → weigh by cost → turn the target into a cap → plan the fewest pieces → switch at the window boundary. A controller adjusts the cap from the p99 we observe. Partial results by (route, key, window) are merged later, so results are exact with no state migration. |
| 16 | Planner (1 min) | A queueing formula turns the target T into a utilisation cap; piece size comes from the spare capacity; pieces go on the least-loaded worker; a repair loop fixes any worker still over the cap. The Java and Python versions agree bit-for-bit. |
| 17 | **PACE-2** | Five fixes for where PACE lost: holder choice, drain-aware plan, escalation, least-loaded placement, pooled margin. Tuned only on held-out data, frozen, then run once on fresh data. |
| 18 | Evaluation | Metric: SLO attainment and the number of extra partial results. The scoring rule was fixed before the runs: among policies that reach 0.9 attainment, fewest extra partials wins. |
| 19 | **Headline** (1 min) | PACE-2 wins 16 of 35 fresh cells, the most of any policy but not a majority. It meets the target in 34 of 35 cells. |
| 20 | Wins / losses | PACE-2 wins at high parallelism and on Wikimedia. It loses at small scale and on the low-skew Bluesky data to CheckCo, which needs almost no splits there, and on taxi data to PACE-lazy. |
| 21 | Cost table | Round-robin always meets the target but needs about 80× more partials. CheckCo is cheapest but misses the target in 20 cells. PACE-2 sits in between. |
| 22 | Uneven cost | When keys cost different amounts, count-based methods collapse to near 0 attainment; PACE keeps 0.85. On real taxi data it needs about 15% of PKG's and D-Choices' partials. |
| 23 | Ablation | Placement and escalation matter most, holder choice helps on both datasets, and the drain-aware plan does nothing measurable. |
| 24 | Gates | Flink results are exact and routing differs from the simulator by 0.8%. Two gates pass, G2 fails, G3 partly passes, G1 was not measured. Failures are reported. |
| 25 | Outcomes | Deliverables: the algorithm, Flink testbed, simulator, real traces, paper draft and dashboard. The finding: at scale, PACE-2 is the cheapest policy that meets the target. |
| 26 | Limits / future | Latency is simulated and the baselines are our reimplementations. Next: run closed-loop PACE-2 in Flink, and add Sa-Stream and Pd-Stream. → switch to the demo. |

## Demo (`cd web && npm run dev`, open localhost:3000; ←/→ switch tabs)

1. **Overview (30 s):** the KPI row shows 16/35 wins and 34/35 cells meeting the target. In the attainment-vs-cost chart, up and to the left is better, and PACE-2 sits there.
2. **Live replay (1.5 min):** pick "Zipf s = 1.4, P = 16". Press Space to play.
   - Hash: one bar towers above the rest and p99 crosses the target.
   - PACE-2: bars stay level under the cap with few extra partials.
   - Switch to "Zipf s = 1.0, P = 8": CheckCo* wins every W4 P ≤ 8 cell on fresh data; show it reaching the target with fewer splits (an honest loss).
3. **Fresh (45 s):** each cell of the winner grid shows who won and PACE-2's numbers. Point at the W4 P≤8 cells, which CheckCo wins.
4. **Ablation (30 s):** removing P or E costs the most attainment.
5. **Gates (30 s):** the gate statuses with their evidence; G2 failed, so the forecast claim was dropped.

## Likely questions (one line each)

- **Why simulated latency?** We had no cluster and one day. The simulator's routing matches Flink within 0.8%, and Flink proves the results are exact.
- **Is PACE-2 tuned on the test data?** No. It was tuned on a held-out seed and the tuning half of the data, frozen, then run once on fresh data.
- **Why not a majority?** CheckCo is cheaper at small scale. Fixing the piece-count rule is future work.
- **Is it novel?** We claim the formulation (fewest splits under an SLO) and the study, not forecasting or cost-awareness alone.
