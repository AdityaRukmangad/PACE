# Correctness: what is tested, and what is not claimed

Run everything with `make check` (~2 min, no Docker, Kafka or credentials). Logs of the T06
run: `data/baseline_logs/check_t06.log` (local).

## Routing policies (simulator, `tests/python/`)

| Property | Where | Scope |
|---|---|---|
| Every record is routed exactly once (per-key counts conserved) | `test_properties.py`, `test_sim_policies.py` | 13 variants: Hash, Shuffle, Static salting, PKG, D-Choices*, W-Choices*, CheckCo*, PACE A1–A3, PACE, PACE-lazy, PACE-2 (local-global has its own test) |
| Worker indices in `[0, P)`; no empty partials | same | same |
| Same input and seed → identical routing | same | same |
| Empty windows (filled) and load above capacity run without error; empty windows are not scored | `test_properties.py`, `test_data_protocol.py` | all variants, load 0.75 and 1.3 |
| Hash routing equals Flink's key-group assignment | `test_sim_policies.py`, `GoldenHashesTest` | exact |
| Extreme skew (top key 50 %) is spread; uniform keys are not split | `test_properties.py` | PACE, PACE-2 at P = 16 |
| Imbalance recovers after the hot set changes (drift) | `test_properties.py` | PACE vs Hash, W4 shuffle drift |

## Planner (`sim/planner.py`, `PacePlanner.java`)

- **Invariants over random inputs and settings:** 150 seeded cases in Python and 300 jqwik
  tries in Java. They cover lazy/greedy, balance on/off, churn budgets, a previous plan and
  infeasible load. The invariants checked:
  - every hot key gets holders;
  - 1 ≤ pieces ≤ P;
  - the holders are distinct and are valid workers;
  - predicted load is conserved;
  - the cap only rises;
  - a plan not flagged at-risk/short respects the cap;
  - the same input always gives the same plan.
- **Python = Java exactly:** 300 golden cases (`tests/golden/planner_cases.txt`,
  `PacePlannerGoldenTest`).

## Two-stage aggregation (Flink, `TwoStageCorrectnessTest`, `AccTest`)

| Aggregate | Two-stage vs single-stage | Note |
|---|---|---|
| count | exact | |
| sum | exact for integer values while partial sums stay below 2^53 (any split, any merge order) | values are doubles; non-integer sums are exact only up to floating-point rounding |
| distinct (HLL, lgK 12) | the merged sketch equals the single-stage sketch | this is equality of *estimates*, not an exact distinct count (HLL error ≈ 1.6 %) |
| quantiles (t-digest) | within 5 % of the value range | t-digest merging is approximate |
| min / max | not implemented | |

These hold under hash, shuffle, PKG and random plan routing in the MiniCluster.

## Simulator vs Flink routing (`make fidelity`, E0-lite)

- **What is compared:** for the same trace, the per-window, per-subtask record counts in the
  simulator and in the Flink MiniCluster.
- **Exact match:** Hash, Shuffle and CheckCo* replay match exactly.
- **Near match:** PACE replay differs by at most 0.7 % per worker, because it splits a key's
  records differently.
- **Statistical match:** PKG matches statistically, because source interleaving differs.
- **Reproducibility:** the P = 4 rows reproduce the stored results exactly, apart from wall time.
- **Not measured:** latency and throughput.

## Not claimed

- **Exactly-once recovery after failures:** there is no failure/recovery test.
- **State-migration avoidance:** it applies to mergeable windowed state (count, sum, HLL,
  t-digest) that is re-split at window boundaries, not to arbitrary keyed state.
- **Measured CPU, memory or network cost:** extra partials are a proxy.

## Finding from T06

- **Original PACE adds a few partials on uniform keys:** about 4 extra per window on 2,000
  uniform keys at P = 16.
  - The SLO controller sets the cap close to the actual load. The hash placement then does
    not fit, and the repair step splits a few keys.
  - PACE-2 places unsplit keys on the least-loaded worker first and needs no split.
  - The test asserts this behaviour (`test_extreme_skew_is_split_and_no_skew_is_not`).
