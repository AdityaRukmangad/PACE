# Baseline implementation notes

Per baseline: paper section followed, published behaviour reproduced (test name), deviations and why.

| ID | Paper § followed | Reproduction test | Deviations |
|---|---|---|---|
| B1 | — (Flink keyBy) | `test_sim_hashing.py` (golden vs real `KeyGroupRangeAssignment`) | Sim: exact key-group port. |
| B1-2S | — | | |
| B2 | Flink local-global | | |
| B3 | — | `test_shuffle_is_balanced_and_conserves` | Sim: per-source round-robin; fan-out is the expectation P(1−(1−1/P)^c), not counted. |
| B4 | practitioner salting | | |
| L1 PKG | ICDE'15 + authors' Storm code (gdfm/partial-key-grouping, `PartialKeyGrouping.chooseTasks`) | `test_pkg_beats_hash_at_moderate_skew`, `test_pkg_fails_when_top_key_exceeds_two_workers…`; murmur3_128 golden vs Guava | Key hashed as UTF-8 (authors: platform default charset). Sim replays tuples in units of ≤ ⌈n_epoch/20000⌉ tuples, seeded interleaving, dealt round-robin to S sources. |
| L2 D-Choices | **PROVISIONAL** — paper not yet checked (T2.3) | `test_pkg_fails_…_dchoices_does_not` (qualitative only) | θ = 0.2/P and the d estimator are placeholders; frequencies are exact merged counts since the start of the trace (reacts slowly to drift). Not to be reported before T2.3. |
| L3 W-Choices | | | |
| L4 CheckCo | | | |
| L5 Sa-Stream | | | |
| L6 Dalton | | | |
