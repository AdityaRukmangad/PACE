# Glossary

Terms, symbols, config keys and result columns. Saved config keys and result columns keep their short names so that every earlier result still loads; this file is the map.

## Terms
| Term | Meaning |
|---|---|
| key | The grouping attribute of a record (taxi zone, wiki, liked post, Zipf key). |
| hot key | A key among the K = 1000 largest forecast loads; PACE plans only these. All other keys are cold and stay on their hash worker. |
| worker | One parallel instance (subtask) of the aggregation operator. P workers in total. |
| source | One parallel instance of the routing operator; S = 8 in the simulator. |
| epoch / window | The aggregation and re-planning interval of event time: 10 s for W2–W4, 60 s for W1. Not the length of a recorded trace. |
| trace duration | How much recorded or generated data a workload covers (2 h, 24 h, 2 months…). |
| piece / split | One of the s_k workers a split key is spread over. Each piece yields one partial result per window. |
| extra partials (fan-out) | Partial results per window beyond one per key: Σ_k (s_k − 1) for planned splits, counted from actual traffic in the evaluator. Proxy for merge and state cost. |
| utilisation | Busy seconds per second of one worker (1.0 = fully busy). Loads in the planner are utilisations. |
| load imbalance λ | Max ÷ mean worker load in a window (count-based or cost-based). |
| p99 | 99th-percentile response time (queueing wait + service) of a window, from the simulator. |
| SLO target T | 5 × the uncontended p99 (service time alone), per trace and P. |
| SLO attainment | Fraction of scored windows whose p99 ≤ T. Target 0.9. |
| cap C | Utilisation cap per worker derived from T (M/G/1 model) and corrected by the controller. |
| at risk | The forecast total load exceeds P × C; the cap is raised and the plan is best effort. |
| short | Repair could not bring every worker under the cap. |
| drift | Change of the hot set over time (W4: reshuffled every 30 min). |
| warm-up | Windows before `eval_from_s`; routed but not scored. |

## Planner symbols (paper → code)
| Paper | Python (`sim/planner.py`) | Java (`PlannerParams`) | Config key (`PaceConfig`) |
|---|---|---|---|
| P | `num_workers` | `p` | `P` (experiment) |
| C | `utilization_cap` | `cap` | — (from the controller) |
| ℓ⁺_k | `key_loads[k]` | `loads` | `q` (quantile, 0.9) |
| b | `cold_loads` | `cold` | — |
| s_k | `split_count[k]` | `s` | — |
| g | `piece_load_limit` | `g` | — |
| g_min | `min_piece_fraction` | `gMin` | `g_min` |
| η | `sticky_headroom` | `eta` | `eta` (on with `stickiness`) |
| χ | `churn_budget` | `chi` | `chi` (on with `churn_limit`) |
| δ | `overload_margin` | `delta` | — (0.05) |
| lazy rule | `lazy_split` | `lazy` | `lazy_split` (PACE-lazy) |
| β | — | — | `slo_setpoint` |

## PACE-2 components
| Letter | Config key | Meaning |
|---|---|---|
| C | `per_record`, `n_min`, `holder_choice` | Holder choice: a split key's record goes to its least-loaded holder |
| D | `drain` | Drain-aware plan: backlog counts as load |
| E | `escalate` | In-window escalation of a key the forecast missed |
| P | `balance` (Python planner: `balance_unsplit_keys`) | Least-loaded (LPT) placement of unsplit hot keys |
| M | `pooled_margin` | Pooled forecast margin √Σm² / Σm |

Frozen values: `sim/policies.py` `PRESETS["pace2"]`; configs refer to it as `{id: pace2, preset: pace2}`.

## Experiment config keys (`eval:`)
| Key | Unit | Meaning |
|---|---|---|
| `load` | fraction | Mean (or p95) utilisation of perfectly balanced workers; 0.75 |
| `load_ref` | `mean` / `p95` | Which epoch the capacity is sized for (p95 for diurnal real traces) |
| `slo_factor` | × | T = slo_factor × uncontended p99 |
| `eval_from_s` | s | Warm-up length before scoring |
| `epoch_s` (workload) | s | Window length |
| `service_cv`, `sources`, `seed` | — | Service-time CV (0.5), sources S (8), seed |

## Result columns
| Column | Unit | Meaning |
|---|---|---|
| `slo_attainment` (analysis: `att`) | fraction | Scored windows with p99 ≤ T |
| `fanout_extra_mean` (analysis: `fan`) | partials / window | Mean extra partials |
| `lambda_count_median`, `lambda_cost_median` | ratio | Median load imbalance by records and by busy time |
| `p99`, `t_slo` | s | Pooled p99 over scored windows; the target T |
| `tau` | s per cost unit | Time scale of the run |
| `plan_*` (per epoch) | — | Planner log: cap, at_risk, fanout_extra, pred_lambda, churn, hot, short |
| `pol_*`, `ev_*`, `cfg_*` | — | Policy and evaluation settings of the run |

Every latency and SLO number in the results comes from the trace-driven simulator, not from a measured cluster.

## Registry columns (`experiments/registry/runs.csv.gz`, `make registry`)
| Column | Unit | Meaning |
|---|---|---|
| `experiment`, `config`, `config_digest` | — | Result set, its config file and a sha256 (16 hex) of the config as run |
| `tier` | — | `historical` (before 2026-12-19), `new` (2 h scored), `extended` (24 h+); set by `tier:` in a config, default historical |
| `status`, `error` | — | `ok`, `failed` (raised; error text kept) or `incomplete` (asked for, no result). Only `ok` rows have metrics; the others are never zeros |
| `metric_origin` | — | `SIMULATED` (trace-driven queue simulator) or `MEASURED_FLINK` (timed in Flink, T09). Never pooled |
| `git_sha`, `git_dirty` | — | Commit of the code that produced the run; uncommitted changes in sim/ or experiments/ at the time |
| `input`, `input_sha256`, `trace` | — | Epoch file, its sha256 from the data manifest, and the cut/re-binned trace name; W4 is generated from the config |
| `workload`, `key_variant`, `cost_model` | — | W1–W4, grouping key, per-key cost model |
| `epoch_s`, `warmup_windows`, `scored_windows` | s, windows | Window length; windows before scoring; windows scored (non-empty) |
| `slice_duration_s`, `scored_duration_s` | s | (warm-up + scored) and scored windows × window length |
| `load`, `capacity_ref` | fraction, — | Load the workers are sized for, and for which window (`mean` or `p95`) |
| `slo_factor`, `slo_target_s` | ×, s | T = factor × uncontended p99 |
| `p99_s`, `p99_over_slo` | s, ratio | Pooled p99 over scored windows, and over T |
| `throughput_rel_modelled` | ratio | Median of 1 / λ_cost: throughput relative to perfect balance, **modelled, not measured** |
| `output` | path | Per-window results of the run |

## Metric definitions (fixed for all evaluations)
- **SLO attainment:** the fraction of scored windows whose p99 of per-record response time (queueing wait + service on the record's worker, in seconds, from the simulator) is ≤ T. Empty windows are not scored.
- **Extra partials:** partial results per window beyond one per key, i.e. Σ_k (number of workers that received key k − 1), counted from the routed traffic. A proxy for merge, state and network cost; **no CPU, memory or network bytes are measured**.
- **Load imbalance λ:** max ÷ mean worker load in a window, by records (`lambda_count`) or by busy time (`lambda_cost`).
- **Winner of a cell:** analysis/scoring.py: attainment ≥ 0.90 qualifies; fewest extra partials among qualifiers, else highest attainment; local_global (B2) excluded as an upper bound; ties go to higher attainment, then are shared (historical tables: alphabetical, disclosed in analysis/tables/fresh_ties.md).
