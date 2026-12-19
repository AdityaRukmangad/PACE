# Submission status

Current state after T09–T12 and T15 (T13 and T14 skipped by the owner). The P0 checkpoint is tag
`p0-submission`. The backlog is `PACE_Prioritized_Coding_Agent_Backlog.md`; the per-task log, with
evidence for each task, is `PROGRESS.md`.

## Deliverables

| Item | Where | State |
|---|---|---|
| Code: simulator, policies, planner | `sim/` | Done; property and golden tests (`docs/correctness.md`) |
| Flink prototype (exact two-stage aggregation, plan replay) | `java/` | Done: exact two-stage aggregation, routing fidelity, Java PACE-2 router; local latency/throughput measured (T09) |
| Results | `RESULTS.md` (generated), `experiments/registry/` (every run with provenance) | Historical tier and new tier (T11) complete; T10 and T12 done |
| Paper | `paper/main.pdf` (`make paper`), 8 pages, IEEEtran draft | Rewritten around T09–T12; earlier experiments summarised (full tables in `RESULTS.md`) |
| Slides and talk script | `docs/slides/PACE_final_review.pptx`, `presentation_script.md` | 18 slides, synced with T09–T12 |
| Dashboard | `web/` (`npm ci && npm run dev`) | Dark theme, plain-language notes and glossary, newest results first; reads only committed aggregates |
| Documentation | `README.md`, `docs/README.md` (index), `docs/glossary.md` | Current |

## What the evidence supports

- **Simulated, historical fresh data:** on 35 workload-and-parallelism cells the frozen PACE-2
  wins 16 under the pre-registered rule; a plurality, not a majority (CheckCo\* wins 13). Five
  cells were ties, broken by name as published; this is disclosed.
- **Simulated, new benchmark (T11, declared before running):** PACE-2 leads on the newly
  recorded W2/W3 streams, ties CheckCo\* on synthetic data and trails PACE-lazy on taxi data. It
  is never a majority winner, and meets 0.9 attainment in 29 of 35 cells, more than any other
  key-splitting policy. After a hot-set change it is back under the target within 2 windows
  (PACE and CheckCo\*: 5–19).
- **Measured in Flink (T09, one 4-core machine, MiniCluster):** PACE-2 has the highest
  throughput and the lowest p99 under load on W4 and W2. Two-stage aggregation is exact; routing
  matches the simulator (mean per-worker difference under 1 %).
- **Exact optimum (T12, 1,620 small synthetic instances):** PACE's planner uses about four times
  the minimum extra pieces; all of it comes from the piece-size rule, not placement.
- **Not supported:** Flink latency on a cluster, measured per-key cost, forecasting benefit (gate
  G2 failed), or adopting the adaptive variant (T10 failed its rule).

## Known limitations (stated in paper, README, deck and dashboard)

- **Latency:** simulated, except the local Flink measurements (one machine, not a cluster). The
  queue model has no network, GC or backpressure.
- **Baselines:** CheckCo\*, D-Choices\* and W-Choices\* are provisional reimplementations from
  published summaries. Sa-Stream, Pd-Stream and Dalton are absent.
- **PACE-2 provenance:** a revision made after diagnosed losses, tuned on held-out data and
  frozen before the fresh-data runs.
- **Data:** W4 is synthetic. Historical fresh W3 and W4 use one and two seeds (T11: 3 and 5). The real recordings are
  short (2 h to 24 h; W1 two months).
- **Cost:** extra partials is a proxy for merge and state cost. Hot keys come from exact
  counts (no sketch).
- **Related work:** bibliographic details were checked 2026-12-19
  (`docs/related_work_matrix.md`). Descriptions of the 2026 systems follow their abstracts.

## Open work

| Item | Purpose |
|---|---|
| T13 (skipped) | Baseline fidelity review, Sa-Stream / Pd-Stream reimplementation |
| T14 (skipped) | Further drift and ablation studies |
| Piece-size rule | Close the gap to the exact optimum (T12) and the small-P losses to CheckCo\* |
| Cluster run | Closed-loop PACE-2 latency on a multi-node Flink cluster |

## Reproduce

```bash
make build && make check     # tests, demo, Flink routing check (~2 min)
make figs && make paper      # figures, tables, RESULTS.md, paper (needs stored results)
```

A clean clone runs `make check`, the web build and `make paper` without stored results; `make
figs` needs `experiments/results/`, which is not committed (see `docs/data_protocol.md`).
