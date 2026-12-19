# Decisions log

Each row: ID, question, answer, date, who decided. Defaults in TASKS.md apply until answered.

| ID | Decision | Answer | Date | By |
|---|---|---|---|---|
| D1 | Start date, deadline, weekly hours | default accepted: 12 weeks, ~15 h/week | 2026-12-18 | Goat (defaults) |
| D2 | Team size, owners R1–R4 | default accepted: 4 people, roles as in TASKS.md | 2026-12-18 | Goat (defaults) |
| D3 | Hardware / cloud credits | Laptop: Intel i5-12450H (4 P-cores/8 threads + 4 E-cores), 16 GB RAM, Docker. Fair local measurement limited to P ≤ 4 on P-cores; P = 8/16 runs need cloud VMs (T4.2). Cloud credits: open | 2026-12-18 | Goat |
| D4 | Default key per workload (Gate G0) | _open_ (default: W1 zone, W2 wiki, W3 like-subject) | | |
| D5 | Implement Sa-Stream (L5)? Port Dalton (L6)? | _open_ | | |
| D6 | Flink 1.20 LTS vs 2.x | 1.20 LTS (1.20.6 + connector 3.4.0-1.20). 2.3.1 + connector 5.1.0-2.3 exist; revisit only if a reviewer asks | 2026-12-18 | Goat |
| D7 | Target venue | _open_ (after E1) | | |

## Engineering notes (not decisions, recorded for traceability)
- DataSketches pinned to 6.2.0: 7.x needs `jdk.incubator.foreign`, 8.x needs Java 21; the build targets Java 17.

## Phase 0 data decisions (P0-1, P0-3 approved 2026-12-18; P0-4, P0-5 are engineering defaults, open to review)
| ID | Decision | Answer |
|---|---|---|
| P0-1 | Bluesky post text | Stored in local traces under `data/` only (needed for real per-record cost in W3). Never in results, never committed. DIDs salted-hashed at record time, including the DID inside like-subject URIs. |
| P0-2 | Wikimedia User-Agent contact | Open. `wiki_recorder.py` refuses to start without `--contact` / `PACE_UA_CONTACT`. |
| P0-3 | NYC zones 264/265 (Unknown / Outside NYC) | Dropped (PU or DO), logged as a drop reason. 263 real zones remain. |
| P0-4 | Wikimedia user names | Salted-hashed like DIDs (anonymous editors appear as IP addresses). Only the hash enters traces. |
| P0-5 | Money columns (W1) | Stored as integer cents in double (`f0` fare, `f1` driver pay) so sums are exact and the DuckDB diff can require equality. |
| P0-6 | Gate G0 metric | Accepted 2026-12-18: *median per-epoch* λ_hash at P = 16 (epoch = window length) ≥ 2, reported next to a noise floor (λ of uniformly random routing of the same events). Alternatives: whole-trace λ (hides drifting hot sets: W4 example 2.25 per epoch vs 1.32 whole-trace) or volume-weighted mean (reported alongside). |

## Re-scoped 1-day plan (Goat, 2026-12-18: "complete in 1 day, make decisions accordingly")
- R1. No Docker/Kafka. Flink runs embedded (MiniCluster) on file traces; all latency/SLO results come from the trace-driven simulator (`sim/`), scored by an exact FIFO queue per worker (not the planner's M/G/1 model). E0-lite checks simulator vs Flink per-subtask record counts at P = 4, 8, 16.
- R2. Baselines in scope: B1 hash, B1-2S, B2 local-global (pure-aggregation model), B3 shuffle, B4 static salting, PKG, D-/W-Choices (provisional), CheckCo (from the spec's summary, unverified against the paper). Sa-Stream and Dalton dropped; the paper says so.
- R3. Tuning segment for W2/W3 recordings of ~2 h: the first 30 min (spec's 12 h not available).
- R4. SLO intervals are epochs (10 s), not 1 s.

## Deviations from spec §4.1 found during implementation
- P1. Feasibility test and g use the **point-forecast** total, not Σℓ⁺. Reason: a sum of per-key upper quantiles is not the quantile of the sum; with K = 1000 hot keys most of them have a few events per epoch and huge relative errors, so Σℓ⁺ overstated the mean load by ~28 % (0.96 vs 0.75) and flagged every plan SLO_AT_RISK, which also froze the SLO controller (anti-windup). ℓ⁺ is still used for s_k and placement.
- P2. Repair (step 7) stops when a split no longer lowers the maximum (cold load alone over the cap) and marks the plan `short`; the spec's loop condition does not terminate quickly in that case.
- P3. Observation, no change: χ limits only merge-back (step 8). Because s_k is recomputed from ℓ⁺/g each epoch, χ does not bound total plan churn; churn is reported as a metric. `[DECISION]` later: whether to make s_k sticky (s_k ≥ s_k,prev unless merged back).
- P4. SLO controller anti-windup (spec §4.5 "freeze κ when SLO_AT_RISK") locked PACE in best-effort mode: when κρ* is below the forecast mean load the plan is at risk, κ is frozen, so it can never rise and the plan stays at risk (86 % of scored epochs in the first E2/E3 runs). Changed to conditional integration (Åström & Murray): while at risk, only increases of κ (p99 below T) are applied. PACE-family results from before commit "P4" were discarded and re-run.
- P5. Prop 1 does not hold for PACE's placement rules as stated: with hash-worker preference for unsplit keys and the distinct-worker constraint, 27 of 9 086 random instances that satisfy its premises (pieces ≤ g, L/P ≤ C − g, b_i ≤ C − g) exceed the cap before repair (max 1.16 C), 14 after repair (max 1.14 C). The paper states Prop 1 for plain list scheduling and reports these numbers; the repair step stops at the first split that does not lower the maximum. `[DECISION]` later: make repair try further candidates.
- P6. Split rule. Spec step 3 (s_k = ⌈ℓ⁺/g⌉, g ≥ g_min·C) is a sufficient condition for Prop 1, not a minimiser of fan-out: with little slack g ≈ 0.1 C and the top key is cut into ~14 pieces where 2 suffice. Added `lazy` (s_k = ⌈ℓ⁺/C⌉, the Prop 2 lower bound, then repair) and a repair step that moves unsplit keys before splitting (moves cost no fan-out). Main PACE keeps the spec rule; PACE-lazy is reported alongside in every main experiment.
- P7. Controller setpoint. An integral controller on ln(p99/T) drives p99 to T, i.e. it targets the SLO boundary, so SLO attainment is low. Added a setpoint β (control towards β·T). Frozen at β = 0.8 on the 1.5 h diagnostic trace (W4 s = 1, drift 1 h, seed 1; not an evaluation trace): β = 1 → attainment 0.81 (extra F 16); β = 0.8 → 0.95 (47); lazy β = 0.8 → 0.91 (1); CheckCo 0.93 (1).
- G3 (gate) on the diagnostic trace: PACE meets the SLO with ~1–4 % of D-Choices'/PKG's extra fan-out (PASS against them) but not with ≤ 0.8 × CheckCo's (FAIL: CheckCo moves hot keys and splits only the top one). Reported in the paper; the claim is narrowed accordingly.
- P8. PACE-lazy failure found on evaluation data (E2/E3: s = 0.8, P ≥ 32 and most s ≥ 1 cells). Cause, reproduced offline: when Σℓ⁺ over the tracked keys exceeds P·C, unsplit keys cannot all be placed under the cap, repair stops at the first non-improving split, and the plan is SHORT with λ ≈ 1.26. Not fixed (a fallback to the g rule when the lazy plan is short is the obvious fix, but it would be a change made after seeing evaluation results); reported in the paper.
- Runner bug (fixed, analysis-side recovery): `experiments/sim/run.py` let the evaluator's `policy` (implementation name) overwrite the configured variant id in summary.parquet. Per-run files were always named by id; `analysis.figures._read` now takes the id from the run name. Regression test: tests/python/test_experiments_run.py.

## Real-data phase (first bundle: W1 = 2 months of HVFHV, W2/W3 = 2 h recordings)
- G0 PASS: W2 key `wiki`, hash λ median 7.56 at P = 16 (noise floor 1.41); commonswiki carries 44 % of events. W1 `zone` 1.66 (floor 1.34), W2 `wiki_title` 1.72, W3 `hashtag` 1.69 (floor 1.63), W3 `like_subject` 1.18 (floor 1.17).
- D4 (default keys): W1 zone, W2 wiki, W3 like_subject kept as the **low-skew control** (no skew above the noise floor; shows where splitting does not pay). W3 hashtag used for G0 only (≈14 events/s, mostly noise). Recommended to Goat; not yet confirmed.
- G1 (cost CV ≥ 0.3, measured): NOT MEASURED — no Flink cost sampler run on real data. Proxies (load-weighted CV of per-key mean): W2 wiki comment length 0.37, |Δlen| 0.88; W3 hashtag text length 0.34; W1 fare 0.31. E1 reports W2 with a comment-length cost proxy, labelled as a proxy.
- G2 FAIL: W1 zone, history from day 8, scored on the tuning segment (days 15-21): MAE(blend)/MAE(EWMA) = 1.00 at 60 s epochs, 0.86 at 15 min bins (threshold 0.8). Per spec §11 the forecast claim is withdrawn; consistent with synthetic E4 (the margin, not the forecaster, helps).
- E1 real segments: W1 days 19-21 warm-up, days 22-28 scored (the tuning segment 15-21 is never scored); W2/W3 first 30 min warm-up. W2 also at 60 s epochs (10 s windows hold ≈300 events).
- E1 W2/W3 outcome (G4 on real data): PACE loses on W2 wiki. Attainment 0.65/0.64/0.54 (P 8/16/32) vs W-Choices* 0.88/0.90/0.95 and round-robin 0.88/0.92/0.97; at P = 16 W-Choices* uses the same extra partials (67 vs 66). On W2 wiki:title D-Choices*/PKG attain 0.86 with 9 extra partials, PACE 0.27 with 2. On W3 likes (control) PACE does not split and stays at hash level (0.85) while PKG/D-Choices* reach 0.96 by per-record two-choice balancing.
- Root cause (diagnosed, W2 wiki P = 16, seed 1): (i) ≈19 events per worker per 10 s epoch, so per-key forecasts are Poisson-noisy and the upper-quantile margins make 96 % of plans SHORT (planned cap unreachable); (ii) with an ORACLE forecast (diagnostic `oracle: true`, not causal) attainment rises only to 0.79: the min-fan-out objective fills workers to the cap (planned λ 1.37 = realised 1.36, controller cap 0.95), leaving no headroom for sub-epoch arrival clustering, which per-record balancers absorb. This is a property of the formulation at low per-worker rates, not a bug. 60 s epochs do not help (0.50).
- [DECISION, taken under the 1-day authorisation, open to Goat] Not fixed. A fix (finite-sample cap, Poisson-scaled margins) would have to be tuned on W2 data, and the 2 h recording has no separate tuning segment. Reported as a loss; a fix needs the 24 h recording (tune on the first 12 h).
- [DECISION] W1 capacity sizing. With workers sized for the mean epoch (load 0.75 of the mean) every policy fails at W1's daily peak (p95 epoch = 1.78 × mean; round-robin at λ 1.02 attains 0.43). This measures capacity, not partitioning. Added `load_ref: p95` (capacity sized so the 95th-percentile epoch runs at 0.75) and re-ran W1 (`e1_real_w1_peak`) as the W1 result; the mean-sized run is kept and reported as a disclosed variant. The change applies to all policies equally and was made after seeing the mean-sized result (a researcher degree of freedom, disclosed in the paper).

## Low-rate revision (Goat approved fixes A, B, C on 2026-12-18; protocol fixed BEFORE any run on the 24 h data)
- Data: W2/W3 replays of the last 24 h (EventStreams `since`, Jetstream `cursor`), prepared as `w2_24h_*`, `w3_24h_*`. The 2 h results stay in the paper as the original result.
- Fixes (all in `sim/policies.py`, planner unchanged): A `fs_z` finite-sample cap ρ + z√(ρu) ≤ cap; B `point_loads` (place on point forecasts, margin per worker via A); C `per_record` + `n_min` (below n_min forecast records per worker per window, a split key's records go to the holder with the lowest source-local load; simulator only, no Flink router yet).
- Tuning segment: hours 0-12 of the 24 h traces (first 30 min warm-up), workloads W2 wiki, W2 wiki:title, W3 likes; P 8/16/32; seed 1.
  - Stage 1: z ∈ {0.5, 1, 1.5, 2, 3} for PACE-AB. Stage 2: n_min ∈ {25, 50, 100, 200, ∞} for PACE-ABC at the stage-1 z.
  - Selection rule: highest mean SLO attainment over the 9 (workload, P) cells; within 0.01 of the best, fewest mean extra partials.
- Evaluation segment: hours 12-24 (30 min warm-up taken from the end of hour 12, so history overlaps the tuning segment but nothing scored does), 3 seeds, all policies, plus PACE, PACE-A, PACE-AB, PACE-ABC at the frozen values.
- Regression checks with frozen values: W1 peak-sized (days 22-28) and the W4 synthetic grid at P = 16.
- Amendment after stage 1 (tuning segment only; evaluation segment untouched): the 24 h traces are diurnal (W3 likes hourly max/min 2.19, p95 window 1.34 × mean; W2 wiki 1.55 and 1.41), so mean-sized capacity overloads every policy at the daily peak, as on W1. All 24 h runs (tuning and evaluation) use `load_ref: p95`, the W1 rule. Stage 1 was re-run; the mean-sized stage 1 (`tune_lowrate_s1`) is kept: there A+B did not beat PACE at any z (best z = 3: 0.479 vs 0.480).
- Stage 1 (peak-sized, `tune_lowrate_s1p`): mean attainment over 9 cells: PACE 0.892 (14.6 extra partials); PACE-AB z 0.5/1/1.5/2/3: 0.824/0.838/0.855/0.873/0.892 (12.2-21.9). Rule selects z = 3 (at the grid edge). A+B do not beat PACE: equal attainment at 1.5x the partials.
- Amendment before stage 2: because A+B add only partials, stage 2 also tunes n_min for PACE-C (C on plain PACE), same grid and rule; the evaluation reports PACE, PACE-AB (z 3), PACE-ABC and PACE-C.
- Stage 2 (`tune_lowrate_s2p`, rule applied): n_min = 100 for both PACE-ABC (0.911, 15.9 extra partials) and PACE-C (0.911, 12.4); PACE 0.892 (14.6). FROZEN: PACE-AB z = 3; PACE-ABC z = 3, n_min = 100; PACE-C n_min = 100.
- Evaluation budget: W3 likes runs take ~8 min each, so the evaluation uses 3 seeds on W2 workloads and 1 seed on W3 likes (seeds only change the queue model's randomness). Disclosed in the paper.

## Second revision: PACE v2 (Goat, 2026-12-18: "make our algorithm a majority winner; decide on your own")
- Diagnosis (W4 grid, s = 1.4, P = 64): attainment 0 % for ~30 windows after each hot-set change, 99 % once settled. A new hot key sits on its hashed worker for 1-2 windows (utilisation 8.5), and the backlog then drains slowly because the plan keeps loading that worker to the cap. At small P, CheckCo* is cheapest because PACE's g rule splits more than needed.
- Design: D drain-aware planning (backlog / epoch pre-assigned to its worker); E in-window escalation (a single-holder key whose source-local count x S exceeds θ x forecast records per worker is spread to the source's least-loaded worker for the rest of the window); L lazy piece count with fallback to the g rule when the lazy plan is short; plus C (holder choice) and optionally B.
- Tuning, fixed before running (`tune_v2`): W4 tuning seed 101 (never evaluated), s ∈ {0.8, 1.2, 1.4} × P ∈ {8, 32}, drift 30 min shuffle; W2 24 h hours 0-12 at P ∈ {8, 32}, peak-sized. Grid θ ∈ {0.25, 0.5, 1, 2} × B ∈ {off, on}; C (n_min 100), D (1.0), L on. Rule: most cells with attainment ≥ 0.9; then mean attainment; then fewest extra partials.
- Evaluation on FRESH data only, after freezing: W4 regime grid with new seeds 4-5 (all policies re-run); W1 days 36-42 (never used; peak-sized); a fresh 24 h W2/W3 replay of an older day (never used). Scoring, fixed now: per (workload, P) cell, the winner is the policy with the fewest extra partials among those with attainment ≥ 0.9 (the paper's objective); local-global (B2, upper bound) excluded as before; if no policy meets 0.9, the cell goes to the highest attainment. Also reported: Pareto-optimal count and mean attainment.
- Tuning record (all on the tuning seed 101 and the W2 tuning half; mean over cells):
  - round 1 `tune_v2_*`: C+D+E+L attains 0.96-0.98 on W4 (PACE 0.91, CheckCo* 0.73) and 0.97 on W2 (PACE 0.89), but with PACE's partials: the lazy plan is always short (upper-quantile loads), so L falls back. Adding B (point loads) cuts partials but attainment collapses (0.63-0.71).
  - round 2 `tune_v3_w4`: + P (LPT placement of unsplit tracked keys): attainment 0.98, partials unchanged (lazy still short).
  - round 3 `tune_v4_*`: + M (pooled margin: per-key margins scaled by sqrt(Σm²)/Σm): partials -18 %, attainment 0.96-0.97. E threshold 1.0 needs far fewer partials than 0.25 on W2 (9 vs 29 at P 8) at equal attainment.
  - round 4 `tune_v5_*`: setpoint β ∈ {0.8, 0.9, 1.0} × {lazy, g rule}, with C, D, E (1.0), P, M. β was frozen at 0.8 before D/E/C existed; it is re-tuned here on tuning data only.
  - round 5 `tune_v6_*`: lazy with fallback at β 0.9 / 1.0: attainment 0.89 / 0.82 on W4: rejected.
- Amendment to the selection rule (on tuning data, before any evaluation run): the pre-set rule (most cells ≥ 0.9, then mean attainment) ignores the paper's objective and picks the variant with twice the partials. Amended to the evaluation objective: fewest mean extra partials among configurations whose worst tuning cell attains ≥ 0.92 (0.02 margin for seed variation).
- FROZEN, PACE-2: per_record (C, n_min 100), drain 1.0 (D), escalate 1.0 (E), balance (LPT placement), pooled_margin (M), slo_setpoint 0.9, g rule. Tuning: W4 0.955 att / 33.0 partials (PACE 0.906 / 82.3; CheckCo* 0.731 / 5.0); W2 0.970 / 32.6 (PACE 0.889 / 43.8).

## Fresh-data evaluation of the frozen PACE-2 (2026-12-18)
- Scored with the rule fixed before the runs (analysis/fresh.py; tables analysis/tables/fresh_tally.md, fresh_cells.md).
- W2 fresh day: PACE-2 wins 5 of 9 cells and meets 0.9 in all 9. D-Choices* wins 2 and CheckCo* and PACE-lazy 1 each.
- W3 fresh control: CheckCo* wins all 3 cells (no split needed). PACE-2 misses 0.9 at P = 32 (0.89).
- W4 fresh seeds 4-5: PACE-2 wins 11 of the 12 cells with P ≥ 16. CheckCo* wins all 8 cells with P ≤ 8, plus s = 0.8 at P = 16.
- Outcome: PACE-2 has the most wins (a plurality), not a majority. This is reported as such; the rule is not changed after the fact.

## PACE-2 ablation (analysis only, 2026-12-19)
- Correction found while setting up the ablation: with E on, the router takes the per-record path for every epoch, so C (least-loaded holder) applies at every rate. `per_record` and `n_min` have no effect in the frozen PACE-2. The paper text is corrected; the frozen behaviour is unchanged.
- Added `holder_choice` (default True = frozen behaviour). False rotates a split key's records over its holders, which removes C while E stays on.
- Ablation configs `abl2_w4/w3/w2` on the fresh data: PACE-2 with one of C, D, E, P, M removed, plus β 0.8. PACE is included for reference. Fixed before running; no variant is adopted.
- Result (fresh data; analysis/tables/abl2.md):
  - P matters most on W4 (−0.048 attainment; 9/20 cells meet 0.9); it has no effect on W2.
  - E matters on both W4 and W2 (−0.03 / −0.05). C matters on both (−0.03 / −0.02).
  - D has no measurable effect (W4 p = 1; W2 −0.005, not significant after Holm).
  - Removing M or using β 0.8 raises attainment slightly but costs 25-95 % more partials.
  - The rerun PACE-2 reproduces the fresh-data rows exactly.
  - The frozen design is not changed.

## 2026-12-19 — Dashboard data committed (exception to CLAUDE.md rule 8)
- Goat approved committing `web/public/data/` so the Next.js dashboard runs from a fresh clone.
- Aggregates only: per-cell policy means and epoch summaries for three replays (~3.5 MB). No traces, raw results or identifiers.
- Regenerate with `uv run python -m analysis.dashboard_export`. All other results stay out of git.

## 2026-12-19 — Data protocol (T04) and a correction
- Rules in docs/data_protocol.md; per-input facts in experiments/manifests/ (`make manifests`).
- New comparisons use 30 min warm-up + 2 h scored per real trace, with empty windows filled
  (`fill_empty`). 24 h and multi-day runs are an "extended" tier. All earlier results are
  "historical" and stay as they are. W1 keeps 60 s windows (documented exception). Goat chose both.
- **Correction** to the "Second revision" entry above, which says the fresh W2/W3 evaluation
  used "a fresh 24 h W2/W3 replay of an older day". That holds for W2 (2026-12-15/16, older
  than the tuning data). The fresh W3 trace is 5.65 h long and newer: 2026-12-18
  12:29:50Z–18:09:00Z, starting where the 24 h W3 recording ends. It was still never used for
  tuning, so the fresh-data results stand; only the description was wrong.

## 2026-12-19 — Tie rule and experiment registry (T05)
- Tie rule declared before any new-tier run (Goat's choice): among policies tied on the
  deciding metric (within 1e-9), the higher attainment wins; if still tied, the cell is a
  shared win, counted separately. Code: analysis/scoring.py.
- Disclosure: the historical fresh-data scoring broke ties alphabetically, without a
  declared rule. 5 of the 35 cells were ties and all went to CheckCo* by name order. The
  historical tally (PACE-2 16, CheckCo* 13, PACE-lazy 4, D-Choices* 2) is kept as produced.
  Under the declared rule the same data gives PACE-2 17, CheckCo* 10, PACE-lazy 6,
  D-Choices* 2 (analysis/tables/fresh_ties.md). This is a re-scoring after the fact and is
  not used as a headline claim.
- `make registry` collects every simulator run (4,379 historical runs in 34 sets, all ok; `make smoke` output not listed)
  with provenance into experiments/registry/ (aggregates only, committed). Failed or
  interrupted runs are kept as such, never as zeros. The runner no longer stops on one
  failing run; it records it and exits 1.

## 2026-12-19 — Verification and workflow (T06)
- Removed the empty Maven modules `controller` and `producer` (only `.gitkeep`; the producer
  would have pulled in kafka-clients). No Kafka integration is claimed.
- `make demo` (recomputes, ~10 s) and `make check` (tests + demo + Flink check at P = 4)
  are the single setup path; installs use the lockfiles exactly (`uv sync --frozen`, `npm ci`).
- Finding: original PACE adds about 4 extra partials per window on uniform keys when the SLO
  cap sits close to the load (repair splits); PACE-2 does not. Recorded in docs/correctness.md.

## 2026-12-19 — pace_adaptive: tuning rule and test protocol, fixed before any run (T10)
- Hypothesis (backlog T10): PACE-2's split rule wastes partials on low-skew or low-P
  workloads. `pace_adaptive` = PACE-2 plus, per window, a cheaper plan first:
  (1) whole keys only (placed and moved, no extra pieces), (2) lazy pieces ⌈ℓ/C⌉ + repair.
  A candidate is accepted only if its predicted maximum utilisation is ≤ (1 − m)·C and it
  is neither short nor at risk; otherwise PACE-2's normal plan. Escalation, holder choice,
  drain, pooled margin and the SLO feedback are unchanged. It differs from the rejected
  round 5 (lazy with fallback, attainment 0.89) by the margin m and the whole-key stage.
  PACE-2 stays the main method; this is an exploratory variant.
- Tuning data only (`history/tune_t10_w4`, `history/tune_t10_w2`, `history/tune_t10_w3`):
  W4 tuning seed 101 (s 0.8 / 1.2 / 1.4, P 8 / 32) and the first 12 h of the 24 h W2 and W3
  recordings (P 8 / 32): 10 cells. Settings as round 5. Margins m ∈ {0, 0.05, 0.10}.
- Selection rule: a margin is a candidate if (a) its number of cells with attainment ≥ 0.9
  is at least PACE-2's and (b) its mean attainment over the 10 cells is at least PACE-2's
  minus 0.01. Among candidates, the fewest mean extra partials per window (mean over cells)
  wins; within 1 % of each other, the larger margin. If no margin is a candidate,
  pace_adaptive is not adopted, m = 0.10 is frozen anyway, and the test below still runs to
  characterise it.
- Test (genuinely new data): W4 seeds 6, 7, 8 (never used), s ∈ {0.8, 1.0, 1.2, 1.4},
  P ∈ {4, 8, 16, 32, 64}, as `fresh_w4_grid`; policies PACE-2 and pace_adaptive (Hash and
  Shuffle as context). Paired per (cell, seed). Reported: cells meeting 0.9, mean extra
  partials, paired differences, Wilcoxon signed-rank over the 20 cell means (seeds averaged
  within a cell; windows are not replicates), and the head-to-head under the scoring rule.
- Real traces: no untouched real data exists. The fresh W2/W3 traces are rerun with both
  policies as **exploratory** (reused evaluation data), never called fresh.
- Tuning result (`analysis/tables/t10_tuning.md`): cells meeting 0.9 / mean attainment /
  mean extra partials: PACE-2 10 / 0.951 / 26.4; m 0: 6 / 0.905 / 28.3; m 0.05: 9 / 0.927 /
  26.8; m 0.10: 8 / 0.941 / 25.8. No margin is a candidate, so **pace_adaptive is not
  adopted**. As declared, m = 0.10 is frozen (`PRESETS["pace_adaptive"]`) and the new-seed
  test runs only to characterise the variant. The cheaper plans save partials in some cells
  (W4 s 0.8 / 1.4, P 32) but lose attainment where the forecast under-predicts (W4 s 1.4, P 8:
  0.886 vs 0.942).
- Test result (`analysis/tables/t10_test.md`, `t10_real.md`; RESULTS.md §2b). New W4 seeds
  6–8, 20 cells × 3 seeds: both meet 0.9 in 19 cells. pace_adaptive's routing differs in 10
  cells; there attainment is always lower (worst −0.045; Wilcoxon p = 0.002 over the 10) and
  partials mostly lower (to −2.9 per window); mean extra partials 42.9 vs 43.6. Head-to-head
  under the scoring rule: adaptive 9, PACE-2 1, shared 10. Real traces (reused, 1 seed,
  exploratory): 11 vs 11 cells ≥ 0.9, differences in 5 of 12 cells, attainment lower in 4 and
  +0.0006 in 1 (corrected 2026-12-19, see below). The
  hypothesis (fewer partials at little cost) holds weakly: partials fall by ~2 %, at a
  consistent small loss of attainment. The decision stands: not adopted, PACE-2 stays the
  method; the variant is reported as exploratory.

- **Correction (2026-12-19, found during T11):** the T10 analysis keyed cells by workload name,
  and the cost-weighted W2 run has the same name as the plain one, so the exploratory real table
  averaged the two (9 cells instead of 12). Fixed in `analysis/pace_adaptive.py` (`_cells` adds
  the cost column). The tuning and W4 test tables do not change (no cost variant there); the
  decision does not change.

## 2026-12-19 — T11 protocol: data, slices, budget and statistics (fixed before any run)
- **New real data (never seen before this entry):**
  - W2 and W3 recorded from this session's container from 2026-12-19 13:57Z (W2) and
    13:58Z (W3) for 3.5 h (`data/raw/{wiki,bsky}_t11`). Goat approved recording here; the
    Wikimedia User-Agent contact is the project's GitHub URL.
  - W1 days 43–59 of the 2-month NYC file, unused by any config so far.
- **Slices (new tier, `fill_empty: true`):** 30 min warm-up + 2 h scored.
  - W2/W3: from 5 min after the first window of the prepared trace (`from_s: 300`,
    `to_s: 9300`). Keys as in the fresh evaluation: W2 wiki, wiki_title, and wiki with the
    comment-length cost; W3 like_subject.
  - W1: three slices at fixed spacing, days 45, 51 and 57, each from 17:00 local
    (22:00Z; `from_s` = (day − 1)·86400 + 61200), 2.5 h; 60 s windows.
  - Chosen by this rule without looking at the data.
- **Synthetic (W4, new seeds 9–13):** hot set reshuffled every 30 min, 1.5 h, 30 min warm-up.
  - (a) skew: s ∈ {0.8, 1.0, 1.2, 1.4} × P ∈ {8, 32};
  - (b) variable cost: s 1.2, cost CV 1, P ∈ {8, 32};
  - (c) SLO sweep: s 1.2, P ∈ {8, 32}, T = 3× and 8× the uncontended p99 (5× is in (a)).
  - Budget: pilot with seeds 9–10. Extend to 9–13 unless the pilot's paired differences for
    PACE-2 are already decided in every cell (same winner in both seeds); either way the
    seed count is reported.
- **Policies:** Hash, Salting, Local-global (reference, never scored), Shuffle, PKG,
  D-Choices\*, W-Choices\*, CheckCo\*, PACE, PACE-lazy, PACE-2, and pace_adaptive
  (exploratory, not adopted, excluded from the tally). Real-trace runs use evaluator seeds
  1–3; W1 uses P ∈ {8, 16, 32} as before, W2/W3 P ∈ {8, 16, 32}.
- **Statistics:**
  - Per cell, seed means; a cell = (data set or variant, P, SLO).
  - Scoring rule and the declared tie rule (attainment, then shared).
  - Reported for every policy: Pareto counts, cells meeting 0.9, and mean extra partials.
  - Paired differences against PACE-2 per cell, with the median and a 95 % bootstrap CI
    (resampling cells; 10 000 draws, seed 11). Wilcoxon signed-rank over cells with a
    non-zero difference, only when there are at least 6 such cells.
  - Windows are not replicates.
  - Synthetic, W1 and W2/W3 are reported separately, never pooled.
- **Not "fresh":** this tier is called "new (T11)". The historical tally stays as produced.

### 2026-12-19 — T11 pilot outcome (rule applied, no judgement)
- Pilot seeds 9–10, scored per seed: PACE-2 won or lost the same way in both seeds in 12 of 14 synthetic cells; both cost-CV-1 cells (P 8, 32) flipped. Not decided in every cell, so the declared rule extends W4 to seeds 9–13.

### 2026-12-19 — T11 results (RESULTS.md §2c; no rule changed after the runs)
- All 1,596 runs ok. Synthetic (14 cells × 5 seeds): PACE-2 and CheckCo* 5 wins each (+2 shared);
  the two SLO-factor-3 cells are infeasible (no scored policy meets any window) and give every
  policy a shared win under the declared tie rule. W1 (9 × 3): PACE-lazy 5, PACE-2 4. W2/W3
  (12 × 3): PACE-2 4, CheckCo* 3, PACE-lazy 2, PACE 1, shared D-Choices*/PKG/W-Choices* 2.
- Paired vs PACE-2: CheckCo* and PACE-lazy use fewer partials at lower attainment in every
  group; Shuffle has +0.02 to +0.04 attainment at 8–94× the partials. pace_adaptive stays
  exploratory: attainment equal or lower, partials slightly lower.
- Post-drift recovery (W4 s = 1.2): PACE-2 above T for 2 windows; PACE and CheckCo* 5–6 (P 8)
  and 18–19 (P 32).
- No new measured Flink runs in T11: the measured results remain T09's (RESULTS.md §3b).

## 2026-12-19 — T12 exact small-scale reference (owner: "do the remaining tasks, skip T13 and T14, keep them light")
- Design: `sim/exact.py` MILP (scipy/HiGHS, 10 s limit; time-outs would be labelled, none occurred) and brute force for tiny cases (they agree on 25 random instances, tested). Objective: fewest extra pieces, every worker ≤ cap, each holder gets load/s. Cold load spread evenly over workers (simplest neutral choice; hashing sampled cold keys was not needed for a planning sanity check).
- Result (1,620 synthetic static instances, all optima proven): PACE/PACE-2 planners use ~4× the minimum extra pieces (median gap 3.0); with the optimum constrained to PACE's own piece counts the excess is 0 in every instance, so all of it is the piece-size (headroom) rule, not placement. PACE-lazy is optimal in 1,427 of 1,434 within-cap plans but exceeds the cap in 186 of 1,620 (repair limit, cf. P5). No method change.
- T13 (baseline verification) and T14 (drift/ablations) skipped at the owner's request.
- Runner fix found by the T12 tests: a forked pool worker could segfault while garbage-collecting objects inherited from DuckDB/HiGHS in the parent (only when both had been used in the same process, e.g. the test suite). `experiments/sim/run.py` now starts workers with `forkserver`. Smoke sweep: all simulation outputs identical to the fork version (only `wall_s` differs). No result needed rerunning: production runs never load HiGHS.

## 2026-12-19 — T15, light version (owner: keep tasks light)
- Dashboard: a "Later results (T09–T12)" tab reads committed aggregate CSVs only, each with a download link; no live simulator playground (the replay is precomputed and says so). Stale text claiming Flink latency/throughput were unmeasured was corrected.
- Release: `make release` archives tracked files only (`git archive`), refuses a dirty tree, and fails if the archive lists data/, results, node_modules or a salt/.env file. `make env-check` reports tools and versions.

## 2026-12-19 — Sync of paper, slides and dashboard (owner: "Approve plan without playground")
- Paper: shortened to 8 pages around the current evidence (T11 headline, T09 measured, T12 gap, T10 not adopted). The original-PACE experiments (E1–E7, E10), PACE-C and the gate tables are one paragraph (`sec:earlier`) that keeps the losses; full tables remain in `analysis/tables/e*.md`. Nothing was removed from results or the registry.
- Slides: 18, synced to the same numbers. Dashboard: dark only; newest results first; historical sections labelled; plain-language notes and a glossary. No interactive playground (declined by the owner).
- Corrections found during the sync: the T12 "gap 3.0" is a ratio (about 4× the minimum extra pieces), not 3 pieces; the T10 note says it failed its tuning rule (it met the target in the same 19/20 cells as PACE-2). README and SUBMISSION_STATUS no longer say Flink latency is unmeasured or that the new tier was not run.
