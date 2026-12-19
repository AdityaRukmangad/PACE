# Historical configs (tuning and diagnostics)

These configs chose parameters or diagnosed losses. They are never part of an evaluation. Each round is described in `docs/decisions.md`; results stay under `experiments/results/<name>/` (local only).

| Config | Purpose (docs/decisions.md) |
|---|---|
| `diag_oracle_w2` | Diagnostic: W2 2 h loss with a non-causal oracle forecast |
| `tune_lowrate_s1` | Low-rate fixes, stage 1 (mean-sized capacity) |
| `tune_lowrate_s1p` | Stage 1 again, p95-sized capacity |
| `tune_lowrate_s2p` | Stage 2: n_min for PACE-ABC and PACE-C |
| `tune_v2_w2`, `tune_v2_w4` | PACE-2 round 1: C + D + E + L, with and without B |
| `tune_v3_w4` | Round 2: + P (LPT placement) |
| `tune_v4_w2`, `tune_v4_w4` | Round 3: + M (pooled margin) |
| `tune_v5_w2`, `tune_v5_w4` | Round 4: setpoint β |
| `tune_v6_w2`, `tune_v6_w4` | Round 5: lazy with fallback (rejected) |
| `tune_t10_w4`, `tune_t10_w2`, `tune_t10_w3` | T10: pace_adaptive margin (no candidate; not adopted) |

Re-run one with `make exp EXP=history/<name>`.
