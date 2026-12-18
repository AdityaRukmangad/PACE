# Baseline implementation notes

Per baseline: paper section followed, published behaviour reproduced (test name), deviations and why.

| ID | Paper § followed | Reproduction test | Deviations |
|---|---|---|---|
| B1 | — (Flink keyBy) | `test_sim_hashing.py` (golden vs real `KeyGroupRangeAssignment`) | Sim: exact key-group port. |
| B1-2S | — | Flink `TwoStageCorrectnessTest` (hash routing = keyBy) | Routes identically to B1; differs only in the extra merge stage, which the simulator does not cost. |
| B2 | Flink local-global (two-phase) aggregation | `test_local_global_emits_partials_on_the_hash_worker` | Sim: mini-batches of 1000 records per source; the keyed stage receives one record per (source, batch, key), expected count s·b·(1−(1−p_k)^batch). Pure-aggregation model: the per-record work done by the combiners at the sources is **not** modelled, so B2 latency/SLO numbers are an upper bound and hold only for fully combinable functions. |
| B3 | — | `test_shuffle_is_balanced`; E0-lite exact vs Flink | Sim: per-source round-robin over all records of the epoch (exact per-worker counts, matches Flink). |
| B4 | practitioner salting | conservation test | Keys whose share in the first 30 epochs exceeds ε=10 % of a worker's mean load get ⌈share/(mean load)⌉ salts `k#j`, fixed for the run (no re-profiling). |
| L1 PKG | ICDE'15 + authors' Storm code (gdfm/partial-key-grouping, `PartialKeyGrouping.chooseTasks`) | `test_pkg_beats_hash_at_moderate_skew`, `test_pkg_fails_when_top_key_exceeds_two_workers…`; murmur3_128 golden vs Guava | Key hashed as UTF-8 (authors: platform default charset). Sim replays tuples in units of ≤ ⌈n_epoch/20000⌉ tuples, seeded interleaving, dealt round-robin to S sources. |
| L2 D-Choices | **PROVISIONAL** — paper not yet checked (T2.3) | `test_pkg_fails_…_dchoices_does_not` (qualitative only) | θ = 0.2/P and the d estimator are placeholders; frequencies are exact merged counts since the start of the trace (reacts slowly to drift). Not to be reported before T2.3. |
| L3 W-Choices | **PROVISIONAL** — paper not yet checked | conservation test | Head keys (same θ as L2) may go to any worker (least local load); tail keys use PKG. |
| L4 CheckCo | **PROVISIONAL** — implemented from PROJECT_SPEC §2.1 summary (paper not read) | `test_planned_policies_fix_hash_imbalance_on_stationary_skew`; E0-lite exact vs Flink plan replay | Top-K=1000 keys of the last epoch (exact counts, i.e. an ideal sketch), σ_k=⌈ĉ_k/L̄⌉ pieces, LPT with distinct workers, cold keys hashed, plan applied in the next epoch (re-plan every epoch, i.e. checkpoint interval = window). Counts only. |
| L5 Sa-Stream | not implemented (1-day re-scope, decision R2) | — | Paper says so. |
| L6 Dalton | not implemented (decision R2) | — | Paper says so. |

## Observations to check against the CheckCo paper
- Our CheckCo packs last epoch's top-K keys by LPT **on top of last epoch's cold (hashed) loads**. On flat distributions at high P (W4 s = 0.8, P = 32) the cold loads are re-drawn every epoch, so this compensates for noise that does not recur: λ_cost ≈ 1.36 and SLO attainment ≈ 0.01 (PACE ≈ 1.10 / 0.94). If the original ignores cold loads or smooths counts, this result does not transfer; the paper flags it as a property of our reimplementation.

## D-Choices* collapse at s ≥ 1.2, P ≥ 16 (observed in E2/E3)
- Observation: SLO attainment ≈ 0 at s = 1.2, P = 16 (λ_count ≈ 1.7), d_median = 3.
- Cause: `_HeadPolicy` estimates head frequencies from cumulative counts since the start. With the hot set reshuffled every 30 min, the current hot key's cumulative share lags its true share (0.196 at s = 1.2), so the estimator returns d = 3 while d ≥ ⌈0.196·16⌉ = 4 is needed, and hash collisions among the d choices lower the effective d further.
- Not fixed: a decayed or windowed frequency estimate would be a change to the baseline made after seeing results. The paper reports D-Choices* as provisional with this caveat; W-Choices* (all workers for head keys) does not depend on d and is the stronger representative of the family.
