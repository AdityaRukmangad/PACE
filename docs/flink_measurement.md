# Flink measurement (T09): Hash, Shuffle and PACE-2 on the MiniCluster

Evidence label: **MEASURED_FLINK**. Everything here is measured, not simulated. It is
measured on **one machine in one JVM** (Flink's embedded MiniCluster). That is local
execution, not a distributed deployment, so there is no network between operators.

## What was built

| Component | Where | Status |
|---|---|---|
| PACE-2 per-record router (holder choice, in-window escalation, cost weights, per-window resets) | `java/job/.../Routers.java` (`pace2`) | implemented; decision-for-decision equal to the Python router on 120 golden cases (`Pace2RouterTest`) |
| Plan replay: holders, escalation thresholds, cost weights per epoch | `PaceJob` args / `Bench` args, written by `experiments/flink_measure/run.py` | implemented; produced **offline** by the simulator's PACE-2 policy on the same trace |
| Paced source, fixed rate, scheduled-time stamps | `PacedSource.java` | implemented |
| Synthetic per-record work, 1-in-64 timing | `Stages.PartialAgg`, `Stages.Measure` | implemented; work is **synthetic** |
| CPU time, RSS, GC, exact-result digest | `Bench.java` | implemented |
| Causal next-epoch re-planning inside Flink (plan or cap from measured state) | – | **not implemented** |
| Drift-awareness from observed backlog | – | **not implemented** (the replayed plan used the simulator's modelled backlog) |
| Network bytes | – | **not measured** (no network in a single JVM) |
| Window-completion latency | – | **not measured** (it includes deliberate window waiting; not a substitute for per-event latency) |

PACE-2 here is **plan replay + in-band routing**. The per-record choices are made live in
Flink: least-loaded holder, escalation once a key's count passes the threshold, with
cost-weighted source-local loads reset at each window. The plan those choices start from was
computed offline. This is not a live adaptive system.
Each routing subtask keeps **source-local** loads and counts. No global state is shared
between sources, as in the simulator.

## Pipeline and boundaries

```
PacedSource[1] → watermarks[1] → rebalance → RouteAssigner[S=2] → keyBy(token)
    → PartialAgg[P=4] (synthetic work + state update; timed 1 in 64) → keyBy(key) → FinalAgg[P=4]
```

- **Per-record cost (service time).** A record is timed when `id % 64 == 0` and
  `id ≥ 0.2·N`. The first 20 % of records cover JVM and JIT warm-up. Timing uses
  `System.nanoTime()` around the record's synthetic work plus its keyed-state update in
  PartialAgg.
  - Work = `f0` units × 12 000 xorshift64 steps (≈ 19 µs per unit here).
  - W4's `f0` is its synthetic per-key cost (lognormal, mean 1, CV 1). W2 uses 1 unit per record.
  - A plain LCG loop was tried first. The JIT collapsed it to ≈ 0.03 ns per step, so the
    pilot with it was discarded.
- **Per-event latency (paced runs only).** Runs from the record's scheduled ingestion time
  (`start + i / rate`) to the end of its partial-stage update.
  - The stamp is the scheduled time, not the actual send time. When the job falls behind,
    the delay counts (no coordinated omission).
  - It contains no window waiting. Window completion is not measured.
- **Max throughput (unpaced runs).** Post-warm-up records divided by the span between the
  first and last sampled completion.
- **Partials:** number of (key, window) partial aggregates the partial stage emitted.
- **λ count:** max/mean records per partial worker, median over windows.
- **CPU cores:** process CPU time (utime + stime from `/proc/self/stat`) per wall second,
  sampled every 250 ms. It covers the whole JVM: MiniCluster, source and collector.
- **RSS:** maximum resident set size (`VmRSS`); the heap is pinned at 3 GB.
- **Correctness of every run.** Records are conserved: results, partial counts and input
  all add up to N. An order-independent digest of every exact result (key, window, count, sum,
  HLL) must be identical across the policies of a workload.

## Fixed settings (the same for every policy)

- **Hardware and runtime:** 4 vCPU, 15 GB RAM (`lscpu` in `meta.json`); JDK 17;
  `-Xms3g -Xmx3g`; Flink 1.20.6 MiniCluster.
- **Parallelism:** P = 4, S = 2.
- **Flink settings:** network-buffer timeout 1 ms (Flink's default of 100 ms dominated
  latency in a first attempt; that partial run was discarded); no checkpointing.
- **Repeats:** 3, with the run order shuffled within each repeat (seeded) so that machine
  drift does not favour one policy.
- **Offered rates:** fixed per workload and identical for every policy. They were chosen from
  a one-repeat calibration pilot, before the measured runs. In each workload the higher rate
  is above Hash's measured capacity and below Shuffle's and PACE-2's.
- **Workloads:**
  - **W4, synthetic:** Zipf s = 1.2, 20 000 keys, 2 000 events/s of event time for 600 s
    (1.2 M records), hot set reshuffled at 300 s, per-key cost CV 1. Windows and epochs 10 s.
  - **W2, real:** the first 1.2 M Wikimedia recentchange events (keyed by wiki) of the 24 h
    recording. They are taken in event-time order with ids renumbered, which makes
    out-of-order handling trivial. Windows and epochs 600 s.

## Threats to validity

- **Shared CPU.** 4 cores run the source (which spins between records at high rates), the
  routers, 4 partial and 4 final workers, and the result collector. Timed service intervals
  include preemption: the per-unit p99 is several times the median.
- **Local only.** No serialisation over a network and no cross-machine skew. The ranking of
  policies should carry over; absolute numbers will not.
- **Synthetic work.** The per-record cost is a CPU loop, not a real aggregation workload.
- **Offline plan.** PACE-2's plan comes from the simulator. Its sensitivity to stale or
  misestimated plans is not measured here.

## Results (2026-12-19, 54 runs, 0 failed)

Full tables are in `RESULTS.md` §3b. All values are mean ± SD over 3 repeats.

- **Correctness:** every run conserved all 1.2 M records. The exact-result digest was
  identical for all 27 runs of each workload.
- **Max throughput (records/s):**
  - W4: PACE-2 105 380 ± 3 795, Shuffle 100 678 ± 2 266, Hash 76 745 ± 1 214.
  - W2: PACE-2 140 690 ± 2 983, Shuffle 139 148 ± 6 393, Hash 92 650 ± 1 160.
  - PACE-2 and Shuffle are within about one SD of each other on both workloads.
  - Over Hash: PACE-2 +37 % (W4) and +52 % (W2); Shuffle +31 % and +50 %.
- **Partials (partial-state cost):**
  - W4: PACE-2 172 981, Hash 172 418 (+0.3 %), Shuffle 260 703 (+51 % over Hash).
  - W2: PACE-2 8 448, Hash 7 941 (+6.4 %), Shuffle 23 551 (×2.97).
  - So PACE-2 matched Shuffle's throughput at close to Hash's partial count.
- **Per-event latency at the lower rate (p99, ms):**
  - W4 at 50k/s: PACE-2 29.0 ± 9.0, Shuffle 50.5 ± 28.4, Hash 332 ± 17.
  - W2 at 60k/s: Shuffle 8.4 ± 1.7, PACE-2 9.5 ± 3.0, Hash 13.1 ± 0.6. Here PACE-2 does
    not beat Shuffle; the difference is within the run-to-run spread.
  - p50 is 1.5–1.8 ms for every policy, dominated by the 1 ms buffer flush.
- **Higher rates (overload):**
  - W4 90k/s, p99: PACE-2 0.82 s, Shuffle 1.45 s, Hash 3.80 s.
  - W2 130k/s, p99: PACE-2 0.61 s, Shuffle 0.71 s, Hash 4.48 s.
  - Queues grow during these runs, so they show how fast backlog builds, not steady-state
    latency.
- **Measured per-record cost:**
  - Each run timed 15 000 samples. The median was 19.0–19.6 µs per work unit; the p99 was
    84–122 µs (preemption).
  - On W4, the rank correlation between synthetic work units and measured time was 0.946.
    So the per-key cost the simulator assumes is what the workers actually spend, apart
    from contention noise.
  - Per-key CV of measured time, median over keys with ≥ 20 samples: 0.52 (W4) and 0.55 (W2).
  - **Rare-key fallback:**
    - W4: only 77 of 2 819 sampled keys reach 20 samples. 34.8 % of sampled records belong
      to keys that would fall back to the global per-unit mean.
    - W2: 46 of 188 keys; 4.0 % of sampled records.
- **CPU:** Hash used 2.8–2.9 cores on average against 3.6 for the balanced policies, since
  the non-hot workers sit idle. RSS was 2.3–3.4 GB, with the heap pinned at 3 GB.
- **PACE-2 planning (offline, simulator):** 3.3 s for 60 epochs on W4 (≈ 56 ms per
  epoch) and 1.1 s for 53 epochs on W2 (≈ 20 ms per epoch); details in `meta.json` →
  `pace2_offline_plan`. These times include the simulator's evaluation, so they are an
  upper bound, not a per-epoch planner latency.

Raw per-run metrics: `experiments/results/t09_flink/runs.csv` (gitignored). Committed
aggregates: `web/public/data/flink_measured.csv`; the generated table is in `RESULTS.md` §3b (source: `web/public/data/flink_measured.csv`,
from `experiments/results/t09_flink/summary.csv`).

Reproduce:

```bash
uv run python -m experiments.flink_measure.run --workloads w4 w2 \
    --rates-w4 50000 90000 --rates-w2 60000 130000 --repeats 3
```
