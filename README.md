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

## Layout
`ingest/` trace preparation and recorders · `java/` Flink job, policies, controller, producer ·
`sim/` trace-driven simulator · `experiments/` configs and runner · `analysis/` figures and stats ·
`correctness/` DuckDB reference checks · `paper/` LaTeX · `docs/` decisions, related work, notes.

Data (`data/`) and results (`experiments/results/`) are never committed.
