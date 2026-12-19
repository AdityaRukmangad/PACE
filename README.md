# PACE: SLO-driven key splitting for skewed stream aggregation

A prototype and simulation study (course AI372IA, RVCE). PACE decides, once per window, which hot
keys of a keyed stream to split across workers and into how many pieces. It aims for the fewest
splits that keep every worker under a latency-derived utilisation cap.

- **Status:** `SUBMISSION_STATUS.md` (what is done, what is not). Work log: `PROGRESS.md`.
- **Numbers:** `RESULTS.md`, generated from the stored results; every number in this README is
  taken from it.
- **Terms:** `docs/glossary.md`. Documentation index: `docs/README.md`.

## The problem

Stream processors such as Apache Flink partition a keyed stream by hashing the key, so all
records of a key reach one worker. Keyed state stays local and results are exact. Real keys are
skewed, so a few hot keys can overload one or two workers. The slowest worker then sets the
tail latency of the whole job.

The two usual remedies both fall short:

- **Hash partitioning** (Flink `keyBy`) cannot spread a key that is heavier than one worker. On
  the Wikimedia trace at P = 16, the busiest worker carries several times the mean load
  (gate G0, `docs/eda/g0_lambda.md`).
- **Shuffle (round-robin)** balances perfectly, but every key ends up on every worker. Each
  window then produces up to P partial results per key, all of which must be merged, and the
  state is copied P times.

Key splitting sits between the two: split only the hot keys, into only as many pieces as needed.
Existing splitters (PKG, D-/W-Choices, CheckCo) minimise imbalance from tuple counts. PACE
instead starts from a latency target.

## PACE-2 in plain English

Each window, PACE-2 does four things:

1. **Forecast.** It forecasts each hot key's load for the next window, as counts times per-key
   cost, plus a safety margin.
2. **Set a cap.** It turns the p99 latency target into a maximum utilisation per worker. The
   cap comes from a queueing approximation and is corrected online from observed p99.
3. **Plan.** It splits only the keys that do not fit under the cap, places the pieces on the
   least-loaded workers, and keeps every other key on one worker.
4. **React within the window.** A key the forecast missed is spread to a less-loaded worker as
   soon as it shows up hot. Records of a split key go to whichever of its holders is least
   loaded.

Routing changes only at window boundaries. A second aggregation stage merges the partial
results, so results stay exact without migrating state (`docs/correctness.md`).

**Three names, three versions:**

| Name | What it is |
|---|---|
| **PACE** | The original design, as specified before the study. |
| **PACE-lazy** | PACE that starts from the minimum number of pieces and adds pieces only where the cap is exceeded. |
| **PACE-2** | The frozen revision: drain-aware planning, in-window escalation, per-record holder choice, least-loaded placement and pooled margins. It was tuned on separate data and evaluated on fresh data. |

## Architecture

```mermaid
flowchart LR
  T[Trace: real or synthetic W4] --> E[Per-window key counts]
  E --> S[Simulator: policy + Lindley FIFO queue per worker]
  S --> R[Per-window p99, imbalance, extra partials]
  S -- routing tables --> F[Flink MiniCluster: RouteAssigner, partial agg, merge]
  F --> C[Exactness and routing-fidelity checks]
  R --> A[analysis: scoring, figures, tables, RESULTS.md]
  A --> W[web/ dashboard]
  A --> P[paper/]
```

- **Simulator** (`sim/`). The simulator runs every policy on the same per-window key counts. It
  computes latency with an exact FIFO queue per worker and scores all policies identically.
  **Latency is simulated everywhere except the local Flink measurements below.**
- **Flink job** (`java/`, Flink 1.20, embedded MiniCluster). Flink replays the simulator's
  routing and aggregates in two stages. It checks that results are exact and that the
  per-worker record counts match the simulator. A Java PACE-2 router (holder choice and
  escalation per record) was also measured for throughput and latency against hash and
  round-robin on one 4-core machine (T09, `docs/flink_measurement.md`).
- **Not built:** Kafka, Docker, a cloud cluster, a Space-Saving sketch (hot keys are exact
  per-window top-2K counts), and in-band cost measurement (the simulator uses the true cost
  with 10 % noise). Details: `docs/decisions.md`.

## Data and metrics

| Workload | Source | Key | Window |
|---|---|---|---|
| W1 | NYC TLC ride-hailing trips, 2 months | drop-off zone | 60 s |
| W2 | Wikimedia recent changes (recorded) | wiki, page title | 10 s |
| W3 | Bluesky Jetstream likes (recorded; IDs salted-hashed) | liked post | 10 s |
| W4 | Zipf generator, **synthetic** | key id | 10 s |

Rules for tuning segments, warm-up and scored slices are in `docs/data_protocol.md`. Per-input
hashes and spans are in `experiments/manifests/`.

- **SLO attainment:** the fraction of scored windows whose simulated p99 is at most T. T is
  5 × the uncontended p99, and workers are sized for load 0.75.
- **Extra partials:** partial results per window beyond one per key. This is a proxy for merge
  and state cost; CPU, memory and network are not measured.
- **Winner of a cell** (pre-registered): among policies with attainment ≥ 0.9, the one with the
  fewest extra partials; if none reaches 0.9, the one with the highest attainment.
  Local-global (B2) is excluded because it is an upper bound. Code: `analysis/scoring.py`.

## Run it

You need JDK 17+, Maven 3.8+, [uv](https://docs.astral.sh/uv/) and `make`. Node.js 20+ is only
for the dashboard. No Docker, Kafka, cloud account or credentials are needed.

- **Linux / macOS:** use a terminal.
- **Windows:** use WSL (Ubuntu) and install the tools there. Alternatively, use Git Bash with
  JDK, Maven and uv on `PATH`, and `make` from Git for Windows' SDK or
  `winget install GnuWin32.Make`.

```bash
make build   # Java package + Python env from uv.lock (exact versions)
make demo    # ~10 s: synthetic trace, Hash / PKG / CheckCo* / PACE, recomputed from scratch
make check   # ~2 min: all tests + demo + Flink MiniCluster routing check at P = 4
make env-check  # which required/optional tools are installed, with versions
make release    # dist/pace-<sha>.zip: committed tree only (no data, results or secrets)
```

`make demo` prints load imbalance, extra partials and SLO attainment per policy. Its outputs go
to `experiments/results/demo/` and never touch stored results.

To start the dashboard, run `cd web && npm ci && npm run dev`. It is dark-themed and puts the
newest results first: a plain-language overview with a glossary, the latest results (T09–T12,
with CSV downloads), a replay of precomputed simulator output, and the earlier (historical)
results, ablation and checks. Dotted terms explain themselves on hover.

<details><summary>Full pipeline (reproducing figures and the paper)</summary>

```bash
make w4                         # synthetic Zipf trace into data/traces/ (deterministic)
make exp EXP=e2e3_regime        # one experiment; configs in experiments/configs/sim/
make exp-all                    # E2/E3, E4, E5, E6, E7, E10 (hours on 4 cores)
make fidelity                   # E0-lite: simulator vs Flink per-subtask counts
make figs                       # paper/figures, analysis/tables, paper/tables, paper/numbers.tex
make registry                   # experiments/registry/: every run with provenance
make paper                      # paper/main.pdf
```

Real traces (recordings stay in `data/`, which is gitignored; see `docs/recording.md`):
```bash
uv run python -m ingest.nyc_prepare data/raw/nyc/fhvhv_tripdata_*.parquet --key zone   # W1
uv run python -m ingest.recorded_prepare W2 data/raw/wiki --key wiki                   # W2
uv run python -m ingest.eda.report data/traces/w1_nyc_zone.parquet                     # data/epochs/*
uv run python -m sim.g0 data/epochs/*.parquet                                          # gate G0
make manifests                                                                          # data manifests
``` A historical tuning config runs with
`make exp EXP=history/tune_v5_w4`.
</details>

## Findings

### Latest (T09–T12)

- **New benchmark (T11, simulated, declared before running; 35 cells):** PACE-2 leads on the
  newly recorded Wikimedia/Bluesky streams (4 of 12 cells), ties CheckCo\* on synthetic data
  (5 + 2 shared each) and trails PACE-lazy on taxi data (4 vs 5). It never wins a majority, but
  meets 0.9 attainment in 29 of 35 cells, more than any other key-splitting policy.
- **Drift (T11, synthetic):** after a hot-set change PACE-2 is over the target for 2 windows;
  PACE and CheckCo\* for 5–19.
- **Measured in Flink (T09, one machine):** PACE-2 has the highest throughput (105k vs 77k
  rec/s for hash on W4; 141k vs 93k on W2) and the lowest p99 under load.
- **Exact optimum (T12):** on 1,620 small instances PACE uses about four times the minimum extra
  pieces, all from its piece-size rule; placement is optimal for that rule.
- **T10:** an adaptive variant failed its pre-declared rule and was not adopted.

### Historical fresh-data evaluation (simulated)

- On 35 workload-and-parallelism cells never used for design or tuning, the frozen **PACE-2
  wins 16**. That is the most of any policy, but not a majority. CheckCo\* wins 13, PACE-lazy
  4 and D-Choices\* 2.
- Five cells were exact ties. They were broken alphabetically, as published. The declared tie
  rule (higher attainment, then shared wins) would give PACE-2 17; this is disclosed, not
  claimed.
- **PACE-2 wins** on W4 at P ≥ 16 (11 of 12 cells) and on 5 of 9 Wikimedia cells.
- **PACE-2 loses** on W4 at P ≤ 8 and on the low-skew Bluesky control, mostly to CheckCo\*.
  PACE-lazy takes the taxi cells.
- The ablation attributes PACE-2's gains to in-window escalation, holder choice and
  least-loaded placement. Drain-aware planning had no measurable effect.

Per-cell numbers, the regime map and the tie list are in `RESULTS.md` and on the dashboard.

## Limitations

- **Latency is mostly simulated.** The queue model has no network, serialisation, GC or
  backpressure. Flink latency was measured on one 4-core machine only, not on a cluster.
- **Revisions after losses.** PACE-2 is the second revision made after diagnosed losses. It
  was tuned only on held-out data and then frozen; `docs/decisions.md` has the full record.
- **Baselines.** CheckCo\*, D-Choices\* and W-Choices\* are reimplemented from published
  summaries and are provisional. Sa-Stream, Pd-Stream and Dalton are not reimplemented.
- **Data.** W4 is synthetic. Historical fresh W3 and W4 use one and two seeds (T11: 3 and 5). The W2 and W3 recordings
  are short.
- **Merge cost.** Extra partials stand in for merge and state cost; no cost is measured.

The full list is in `docs/threats_to_validity.md`.

## Layout

```
ingest/        trace recorders (Wikimedia, Bluesky), NYC TLC preparation, Zipf generator (W4), EDA
sim/           simulator: data, policies, forecaster, planner, queue evaluator, gates G0/G2
java/          Flink 1.20 job (RouteAssigner, two-stage aggregation), Java planner, tests
experiments/   configs/sim/ (active; history/ = tuning rounds), sim/ runner, fidelity/ (E0-lite),
               manifests/ (data manifests), registry/ (every run with provenance)
analysis/      scoring, figures, tables, statistics, dashboard export, RESULTS.md generator
web/           Next.js dashboard (reads web/public/data/, committed aggregates)
paper/         LaTeX draft (numbers.tex is generated by make figs)
docs/          decisions, data protocol, correctness, glossary, related work, threats, slides
tests/         Python tests and golden files shared with Java
```

`PROJECT_SPEC.md` and `TASKS.md` are the original proposal-era spec and build plan. Deviations
from them are logged in `docs/decisions.md`. Data (`data/`) and results (`experiments/results/`)
are never committed. The exceptions are aggregates: `web/public/data/`, `experiments/manifests/`
and `experiments/registry/`.
