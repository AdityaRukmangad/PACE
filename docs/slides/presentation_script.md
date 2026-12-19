# PACE: presentation and demo script (about 12 min + 4 min demo)

## Slides

| # | Slide | Say (about 40 s each unless noted) |
|---|---|---|
| 1 | Title | Same topic as our proposal: routing keyed streams when a few keys carry most of the traffic. Today: what we built (PACE, then PACE-2), how we tested it, and what the results show, losses included. |
| 2 | Introduction | Engines send every record of a key to one worker. On our real Wikimedia recording, the busiest of 16 workers carries 7.6× the average load; data spread evenly by chance would show about 1.4×. The busiest worker sets the latency. |
| 3 | Background | Four options: hashing (hot keys overload one worker), shuffling (balanced, but every key is on every worker), key splitting (the middle ground), and migrating state (expensive). We work on splitting. |
| 4 | Related work | Splitting works, and merge cost has been modelled before. What is missing is a latency target and a comparison with Flink's own fixes. Closest work: Sa-Stream, Pd-Stream, CheckCo; CheckCo* became our strongest rival. |
| 5 | Gap and claims | Fewest splits under a latency target, loads weighted by cost, re-planning without moving state, and an open study. The forecasting claim is withdrawn: it never beat EWMA. |
| 6 | Problem | Each window: minimise the number of pieces keys are split into, subject to every worker staying under a cap C derived from the p99 target. |
| 7 | Architecture | The same traces feed a simulator, which scores every policy, and a Flink job, which proves results are exact, checks routing and measures real latency. |
| 8 | **PACE** (1 min) | Six steps per window: track → forecast → weigh by cost → turn the target into a cap → plan the fewest pieces → switch at the window boundary. Partials merge exactly downstream, so no state moves. |
| 9 | Planner (1 min) | A queueing formula turns T into a cap; pieces go on the least-loaded worker; a repair loop fixes any worker still over. Java and Python agree bit-for-bit. |
| 10 | **PACE-2** | Five fixes for where PACE lost: holder choice, drain-aware plan, escalation, LPT placement, pooled margin. Tuned only on held-out data, frozen, then run once on fresh data. |
| 11 | Evaluation | SLO attainment and extra partial results. Rule fixed before the runs: among policies reaching 0.9, fewest extra partials wins. |
| 12 | **Result 1** (1 min) | Fresh data: PACE-2 wins 16 of 35 cells, the most but not a majority (CheckCo* 13). It meets the target in 34 of 35. It wins at scale and on Wikimedia; CheckCo* wins small P and low-skew Bluesky; PACE-lazy wins taxi. |
| 13 | **Result 2** | A second, larger benchmark declared up front: 5 seeds, new recordings. PACE-2 leads on the new streams, ties CheckCo* on synthetic, trails PACE-lazy on taxi. Never a majority, but it meets the target in more cells than any splitter. |
| 14 | Result 3: drift | When the hot keys change, PACE-2 is back under the target in 2 windows; PACE and CheckCo* need 5–19. Escalation is why. |
| 15 | Result 4: Flink | In a real Flink job PACE-2 has the highest throughput and the lowest p99 under load on both traces, with about hash's number of partials. One machine, not a cluster. |
| 16 | Correctness + optimum | Results are exact; routing matches the simulator. Against the exact optimum, PACE uses about 3.3 more extra pieces (roughly 4× the minimum), and all of that comes from its piece-count rule: a concrete fix for the small-P losses. |
| 17 | Outcomes / limits | Deliverables, the stated limitations, and next steps. Finding: most target-meeting splitter, most wins, never a majority. → switch to the demo. |
| 18 | References | Skip; full list in the paper. |

## Demo (`cd web && npm run dev`, open localhost:3000; ←/→ switch tabs)

1. **Overview (45 s):** read the "In plain words" box. The latest benchmark row: PACE-2 wins 13 of 35 cells (+2 shared), meets the target in 29. Hover any dotted term (e.g. "extra partials") to show the built-in explanations.
2. **Latest results (45 s):** pick "W2/W3 recorded" in the group menu: PACE-2 leads. Scroll to the drift table (2 windows vs 5–19) and the Flink table (highest throughput, lowest p99).
3. **Live replay (1.5 min):** pick "Zipf s = 1.4, P = 16" and press Space.
   - Hash: one bar towers above the rest and p99 crosses the target.
   - PACE-2: bars stay level under the cap with few extra partials.
   - Switch to "Zipf s = 1.0, P = 8": CheckCo* reaches the target with fewer splits there (an honest loss).
4. **Earlier results (30 s, historical):** the winner grid; point at the W4 P ≤ 8 cells, which CheckCo* wins.
5. **Ablation and checks (30 s, historical):** removing P or E costs the most attainment; gate G2 failed, so the forecast claim was dropped.

## Likely questions (one line each)

- **Is the latency real?** The main study uses a simulator whose routing matches Flink within 1 %. We also measured hash, round-robin and PACE-2 in a real Flink job on one machine (slide 15); a cluster run is future work.
- **How far from optimal?** About 3.3 extra pieces more than the optimum (roughly 4× the minimum) on 1,620 small instances, all from the piece-count rule (slide 16).
- **Is PACE-2 tuned on the test data?** No. It was tuned on a held-out seed and the tuning half of the data, frozen, then run once on fresh data.
- **Why not a majority?** CheckCo is cheaper at small scale. Fixing the piece-count rule is future work.
- **Is it novel?** We claim the formulation (fewest splits under an SLO) and the study, not forecasting or cost-awareness alone.
