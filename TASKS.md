# TASKS.md — build order for PACE

> **Historical.** The original 12-week build plan. The project was re-scoped (docs/decisions.md R1–R4) and current work follows the prioritized backlog; status is in `PROGRESS.md`. Kept unchanged below for provenance.

Weeks are relative to the start date (`[DECISION]` D1). Each phase ends with a checkpoint that can be demonstrated. Tags: `[CC]` Claude Code (approach first), `[CC-auto]` no approval needed, `[YOU]` Goat/team, `[DECISION]` stop and ask.

## Decisions needed before or early in the build
| ID | Decision | Needed by | Default if no answer |
|---|---|---|---|
| D1 | Start date, submission deadline, weekly hours (the RingCentral internship starts in January) | now | 12 weeks, ~15 h/week team-wide |
| D2 | Team size and names → owners R1–R4 | now | 4 people, roles as in §Roles |
| D3 | Hardware: one desktop (cores/RAM?) and/or cloud credits (AWS/GCP/Azure student) | Phase 1 | single machine, P ≤ 16 on Flink, larger P in sim only |
| D4 | Default key per workload (Gate G0) | end of Phase 0 | W1 zone, W2 wiki, W3 like-subject |
| D5 | Implement Sa-Stream (L5)? Port Dalton (L6)? | Phase 3 | L5 yes if paper gives enough detail; L6 time-boxed to 1 week |
| D6 | Flink 1.20 LTS vs 2.x | Phase 1 | 1.20 LTS |
| D7 | Target venue | Phase 5 | decide after E1 results |

## Phase 0 — Data, EDA, simulator skeleton (week 1)
- T0.1 `[CC-auto]` Repo skeleton per spec §12, Makefile, .gitignore, uv/Maven setup, CI script that runs `make test`.
- T0.2 `[YOU]` Download extra HVFHV months (as many as published) into `data/raw/nyc/`. `[CC]` `ingest/nyc_prepare.py` → event-time-sorted trace; log dropped-row share.
- T0.3 `[CC]` `wiki_recorder.py` and `bsky_recorder.py` (rotation, reconnect, DID hashing). `[YOU]` Start recording **now** on an always-on machine: 5–7 days of W2, 24–48 h of W3.
- T0.4 `[CC-auto]` `zipf_gen.py` with drift schedule.
- T0.5 `[CC]` EDA script per workload: key share histogram, top-k share over time, hot-set churn per hour, rate profile, out-of-order fraction. Output to `docs/eda/`.
- T0.6 `[CC]` `sim/` skeleton: hash, B3, PKG, D-Choices on per-epoch counts; λ vs P ∈ {8, 16, 32, 64}.
- **Gate G0** → D4. **Checkpoint:** EDA figures plus a simulated λ table per candidate key.

## Phase 1 — Platform and baseline job (weeks 2–3)
- T1.1 `[CC]` `infra/docker-compose.yml`: Kafka KRaft, Flink JM + 2–4 TMs with cpusets, Prometheus, Grafana; topic creation with LogAppendTime.
- T1.2 `[CC]` Avro `Event` schema, serde, `ReplayProducer` (catch-up, rate, speed-up modes; reads Parquet; round-robin partitions).
- T1.3 `[CC]` Aggregates module (`Mergeable` Count/Sum/HLL/t-digest) with unit tests.
- T1.4 `[CC]` B1 single-stage job, then the two-stage job with RouteAssigner, RouteKeyTable, PartialAgg (MapState + timers), FinalAgg; policy B1-2S.
- T1.5 `[CC]` Metrics: HdrHistogram latency, custom gauges, Prometheus reporter, per-run Parquet dump; Grafana dashboard (per-subtask load bars, λ, p99, backpressure).
- T1.6 `[CC]` `correctness/` DuckDB reference queries and diff tool; MiniCluster integration test.
- T1.7 `[CC]` Workload operators for W1–W4 (spec §5.3) and the cost sampler. Measure per-key cost CV → **Gate G1**.
- T1.8 `[CC]` `experiments/runner` (config → stack → load → submit → collect → teardown) and `make smoke`.
- **Checkpoint:** live Grafana shows B1 λ climbing on W3 (or W1 at high P); B1 and B1-2S pass correctness.

## Phase 2 — Literature baselines (weeks 4–5)
- T2.1 `[CC]` Space-Saving (own) with an accuracy test vs DataSketches frequent-items.
- T2.2 `[CC]` B2 local-global, B3 shuffle, B4 static salting.
- T2.3 `[CC]` L1 PKG, L2 D-Choices, L3 W-Choices; each with a "reproduce published behaviour" test in sim.
- T2.4 `[CC]` L4 CheckCo (epoch = checkpoint interval, merged counts, LPT).
- T2.5 `[YOU]` Read Sa-Stream, Pd-Stream and CheckCo in full and fill `docs/related_work_matrix.md` → D5. `[CC]` L5 Sa-Stream if approved; L6 Dalton port (time-boxed).
- T2.6 `[CC-auto]` Port all policies to `sim/` with golden tests against Java outputs.
- **Checkpoint:** E2 skew sweep (W4) runs for all baselines on Flink and sim; E0 fidelity draft.

## Phase 3 — PACE (weeks 6–8)
- T3.1 `[CC]` `PacePlanner` (spec §4.1) as pure Java, with property tests for Prop 1 and the fan-out bound of Prop 2.
- T3.2 `[CC]` `Forecaster` (EWMA, seasonal naive, blend, quantile margin, fallback) with tests on synthetic seasonal series. Evaluate MAE on the W1 tuning segment → **Gate G2**.
- T3.3 `[CC]` M/G/1 cap solver plus the `controller/` service (SLO integral loop, cost table) and the `pace-control` / `pace-stats` topics.
- T3.4 `[CC]` Wire up modes A1 PACE-F, A2 PACE-C, A3 PACE-S and full PACE, plus ablation switches (forecast, cost, SLO, quantile, stickiness, churn limit).
- T3.5 `[CC]` Sim run: PACE vs D-Choices/CheckCo fan-out at equal SLO → **Gate G3**.
- T3.6 `[CC]` Tune parameters on tuning segments only, then **freeze** them in `experiments/configs/frozen_params.yaml`.
- T3.7 `[YOU]` Write the proofs of Props 1–4 in `paper/proofs.tex` (Claude Code can draft; you verify every step).
- **Checkpoint:** each A-mode beats B1 on its target workload in a smoke run; all pass correctness.

## Phase 4 — Experiment campaign (weeks 9–10)
- T4.1 `[CC]` Configs for E0–E10; runner batch mode (overnight, resumable, failed-run retry once, then flag).
- T4.2 `[YOU]` Move to cloud VMs for E1 and E3 if D3 allows (`[CC]` provides scripts).
- T4.3 `[CC-auto]` Run E0, E2, E10 (sim heavy) first, then E1, E3–E8, then E9 if time allows.
- T4.4 `[CC]` After E1 → **Gate G4** review with Goat.
- **Checkpoint:** all raw results present, correctness passed for every run used.

## Phase 5 — Analysis, paper, demo (weeks 11–12)
- T5.1 `[CC-auto]` `analysis/`: all figures from spec §10, plus stats (bootstrap CIs, Wilcoxon + Holm, Cliff's δ) → `analysis/tables/*.tex`.
- T5.2 `[CC]` Skew regime map (RQ5) from the sim.
- T5.3 `[CC]` Paper draft sections 3–7 from results. `[YOU]` Introduction, related work, discussion, and a final check of every claim against data.
- T5.4 `[CC]` Demo script: live W3 replay, Grafana showing B1 vs PACE side by side.
- T5.5 `[CC-auto]` Artifact: README reproduce guide, Zenodo-ready archive (code + configs + small sample traces).
- T5.6 `[YOU]` Re-run the novelty search (spec §2.3) right before submission.
- **Checkpoint:** submission-ready draft, reproducible repo, demo rehearsed.

## Roles (adjust after D2)
| Role | Owns | Phases |
|---|---|---|
| R1 Platform | infra, producer, runner, cloud | 1, 4 |
| R2 Baselines | B*, L*, correctness, related-work matrix | 2 |
| R3 Algorithms | PACE planner, forecaster, controller, proofs | 3 |
| R4 Evaluation | metrics, sim, analysis, figures, demo | 0, 4, 5 |
