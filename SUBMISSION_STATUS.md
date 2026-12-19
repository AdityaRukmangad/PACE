# Submission status

P0 checkpoint (tag `p0-submission`). The backlog is `PACE_Prioritized_Coding_Agent_Backlog.md`;
the per-task log, with evidence for each task, is `PROGRESS.md`.

## Deliverables

| Item | Where | State |
|---|---|---|
| Code: simulator, policies, planner | `sim/` | Done; property and golden tests (`docs/correctness.md`) |
| Flink prototype (exact two-stage aggregation, plan replay) | `java/` | Done for correctness and routing fidelity; no latency measurement |
| Results | `RESULTS.md` (generated), `experiments/registry/` (every run with provenance) | Historical tier complete; new tier not run |
| Paper | `paper/main.pdf` (`make paper`), 15 pages, IEEEtran draft | Synced with results and caveats |
| Slides and talk script | `docs/slides/PACE_final_review.pptx`, `presentation_script.md` | Synced (Space-Saving, measured-cost and reference wording corrected) |
| Dashboard | `web/` (`npm ci && npm run dev`) | Builds; reads only committed, generated aggregates |
| Documentation | `README.md`, `docs/README.md` (index), `docs/glossary.md` | Current |

## What the evidence supports

- **Simulated** (all latency numbers): on 35 fresh workload-and-parallelism cells, the frozen
  PACE-2 wins 16 under the pre-registered rule. This is a plurality, not a majority: CheckCo\*
  wins 13. PACE-2 is strongest at P ≥ 16; CheckCo\* wins at small P and on the low-skew
  control. Five cells were ties, broken by name as published; this is disclosed.
- **Measured in Flink:** two-stage aggregation is exact for count, sum and HLL under every
  tested routing. Per-worker routing counts match the simulator (mean difference under 1 %).
- **Not supported:** any claim about Flink latency or throughput, measured per-key cost, or
  forecasting benefit (gate G2 failed).

## Known limitations (stated in paper, README, deck and dashboard)

- **Latency:** simulated. The queue model has no network, GC or backpressure.
- **Baselines:** CheckCo\*, D-Choices\* and W-Choices\* are provisional reimplementations from
  published summaries. Sa-Stream, Pd-Stream and Dalton are absent.
- **PACE-2 provenance:** a revision made after diagnosed losses, tuned on held-out data and
  frozen before the fresh-data runs.
- **Data:** W4 is synthetic. Fresh W3 and W4 use one and two seeds. The real recordings are
  short (2 h to 24 h; W1 two months).
- **Cost:** extra partials is a proxy for merge and state cost. Hot keys come from exact
  counts (no sketch).
- **Related work:** bibliographic details were checked 2026-12-19
  (`docs/related_work_matrix.md`). Descriptions of the 2026 systems follow their abstracts.

## Open work (P1/P2, not part of this checkpoint)

| Task | Purpose |
|---|---|
| T09 | PACE-2 routing in Flink; measured latency and throughput |
| T10 | Adaptive PACE variant |
| T11 | New-tier comparisons (2 h scored slices), fairness and statistics |
| T12 | Exact optimum on small instances |
| T13–T15 | Baseline fidelity and literature, drift and ablation studies, dashboard release |

## Reproduce

```bash
make build && make check     # tests, demo, Flink routing check (~2 min)
make figs && make paper      # figures, tables, RESULTS.md, paper (needs stored results)
```

A clean clone runs `make check`, the web build and `make paper` without stored results; `make
figs` needs `experiments/results/`, which is not committed (see `docs/data_protocol.md`).
