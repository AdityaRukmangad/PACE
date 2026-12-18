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
