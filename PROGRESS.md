# PROGRESS

Backlog: `PACE_Prioritized_Coding_Agent_Backlog.md` (P0 T01–T08, P1 T09–T12, P2 T13–T15).
Branch `research-polish`, started from `claude/phase0` @ `53d6503`. The owner approves each task before it starts.

| Task | Status | What changed | Commit | Evidence | Next / blockers |
|---|---|---|---|---|---|
| T01 Audit baseline | DONE | `docs/baseline_manifest.md`, this file. No code change. | 352e8ba | `docs/baseline_manifest.md`; logs in `data/baseline_logs/` (local) | 8 findings listed in the manifest feed T02–T08 |
| T02 Clean repo structure | DONE | 13 tuning/diagnostic configs → `experiments/configs/sim/history/` (+ README); removed empty `infra/`, `correctness/`, `experiments/runner/` and the dead `make up/down`; Java formatted (spotless, formatting only); README layout; `docs/README.md` index; PROJECT_SPEC/TASKS marked historical in place | 8fc9ee7 | tests py 150 / java 7 pass; smoke output identical to baseline; `make lint` passes | CLAUDE.md not edited (note not approved) |
| T03 Simplify names/config | DONE | Descriptive names and unit docstrings in `sim/planner.py`, the PACE policy, `sim/queueing.py`, `sim/evaluate.py`; `Context.num_workers`, `hash_worker`, `routing_table`; PACE-2 settings defined once (`PRESETS["pace2"]`) and referenced by 7 configs; Java parameter docs; `docs/glossary.md`. Config keys and result columns unchanged. | 29621a5 | Bit-identical epoch outputs and summaries (6 policies × P 8/32) and identical resolved specs for every config vs the pre-refactor reference; 300 golden planner cases regenerate identically; py 151 / java 7 pass; lint passes | — |
| T04 Data protocol | DONE | `docs/data_protocol.md` (UTC event-time windows, 10 s; W1 60 s exception; tuning/warm-up/scored; tiers historical, new 2 h scored + 30 min warm-up, extended 24 h+); `ingest/manifest.py` + `make manifests` → `experiments/manifests/` (one JSON per epoch file + index); opt-in `fill_empty` workload key (empty window drains queues, not routed or scored); `EpochCounts.totals()` gives 0 for empty epochs; correction note on fresh W3 in `docs/decisions.md` | 3328a0b | All 14 inputs UTC-aligned, event counts match meta; only the two 24 h W3 files have gaps (4 windows each); T03 reference outputs still identical; smoke identical; `make w4` byte-identical across two runs, offline; py 157 pass; lint passes | 2 h slice selection deferred to T11 (rule only fixed here) |
| T05 Experiment registry | DONE | `analysis/scoring.py` (pre-registered rule; declared tie rule: higher attainment, then shared win; historical tables keep the alphabetical tie-break they were made with); `analysis/tables/fresh_ties.md` (5 of 35 historical cells were ties, all to CheckCo* by name; declared rule would give PACE-2 17 / CheckCo* 10, disclosed, not a claim); `experiments/registry.py` + `make registry` → `experiments/registry/` (runs.csv.gz + README, deterministic); runner keeps failed runs (status, error, exit 1); `tier:` config key; glossary metric/registry definitions | 37c5256 | Historical fresh tables byte-identical; paper macros unchanged except new `\FreshTiedCells`; T03 reference outputs identical; smoke identical when recomputed from scratch; registry 4,379 runs, all ok, `--check` clean; py 166 pass; lint passes | `make smoke` replays cached rows: compare smoke into a fresh `--out` dir when checking behaviour |
| T06 Verify algorithms | TODO | | | | |
| T07 Results, figures, dashboard | TODO | | | | |
| T08 Paper, PPT, README sync | TODO | | | | |
| T09–T15 | TODO | | | | After the P0 checkpoint |

## T01 summary
- Tests: Python 150 pass; Java 7 pass; smoke pass; fidelity reproduces the committed table exactly; dashboard and paper build.
- Fails: `make lint` (Java spotless formatting, pre-existing; fixed in T02).
- Data: all epoch files for W1–W4 present locally; NYC raw files absent.

## Resume
`git switch research-polish`, read this file and `docs/baseline_manifest.md`, then start the next TODO task after owner approval.
