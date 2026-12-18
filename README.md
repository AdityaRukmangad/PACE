# pace-stream

Testbed and study for PACE (predictive, cost-aware, SLO-driven key splitting) on Apache Flink.
See `PROJECT_SPEC.md` (what/why), `TASKS.md` (build order), `CLAUDE.md` (working rules).

## Requirements
JDK 17+ (build targets 17), Maven 3.8+, [uv](https://docs.astral.sh/uv/) (Python 3.11), Docker (Phase 1+).

## Quick start
```bash
make build   # Java package + Python env
make test    # all tests
make w4      # synthetic Zipf trace into data/traces/
```

## Phase 0 pipeline (Gate G0)
```bash
uv run python -m ingest.nyc_prepare data/raw/nyc/fhvhv_tripdata_*.parquet --key zone   # W1 (also od, zone_hour)
uv run python -m ingest.recorded_prepare W2 data/raw/wiki --key wiki                   # see docs/recording.md
uv run python -m ingest.eda.report data/traces/w1_nyc_zone.parquet                     # figures + data/epochs/*
uv run python -m sim.g0 data/epochs/*.parquet                                          # docs/eda/g0_lambda.md
```

## Study pipeline (1-day re-scope, docs/decisions.md R1–R4)
No Docker or Kafka needed: Flink runs embedded (MiniCluster), latency comes from the simulator.
Works on Windows with JDK 17+, Maven and uv (use Git Bash or WSL for `make`; or run the commands).
```bash
make smoke                      # simulator end to end (synthetic, seconds)
make exp EXP=e2e3_regime        # one experiment; configs in experiments/configs/sim/
make exp-all                    # E2/E3, E4, E5, E6, E7, E10 (hours on 4 cores)
make fidelity                   # E0-lite: simulator vs Flink per-subtask counts
make figs                       # paper/figures, analysis/tables, paper/tables, paper/numbers.tex
make paper                      # paper/main.pdf
```
Real traces: put epoch counts in `data/epochs/` (from `ingest.eda.report`) and add a
`{kind: file, path: ...}` workload to a config.

## Layout
`ingest/` trace preparation and recorders · `java/` Flink job, policies, controller, producer ·
`sim/` trace-driven simulator · `experiments/` configs and runner · `analysis/` figures and stats ·
`correctness/` DuckDB reference checks · `paper/` LaTeX · `docs/` decisions, related work, notes.

Data (`data/`) and results (`experiments/results/`) are never committed.
