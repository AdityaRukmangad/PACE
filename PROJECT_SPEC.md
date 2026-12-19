# PROJECT_SPEC — PACE: Predictive, Cost-aware, SLO-driven Key Splitting for Skewed Stream Processing

> **Proposal-era specification.** Parts were not built or were changed: no Docker/Kafka stack (Flink runs embedded), latency from the simulator, hot keys found from exact per-epoch counts in every policy rather than Space-Saving, Sa-Stream and Dalton not implemented. Every deviation is logged in `docs/decisions.md`; the implemented state is summarised in `docs/README.md` and `PROGRESS.md`.

**Course:** Stream Processing and Analytics (AI372IA), RVCE — Experiential Learning
**Topic (fixed):** Dynamic Load-Balanced Partitioning for Distributed Stream Processing under Workload Skew
**Target output:** working Flink testbed + 3 own algorithms (A1–A3) unified as PACE + comparative study + a Q1/Q2 journal paper
**Spec version:** 1.0 (18 Dec 2026). Supersedes the 22 Nov research plan where they differ (differences listed in §15).

---

## 0. One-paragraph summary

Keyed stream operators route every event of a key to one worker, so a few hot keys overload a few workers and the whole job runs at the speed of the slowest one. Key splitting (send a hot key to several workers, merge partial results) fixes balance but costs merge work and memory, and existing schemes choose the number of splits from **tuple counts**, **after** skew appears, to minimise **imbalance**. PACE chooses splits **before** predictable peaks (forecast with an uncertainty margin), on **measured processing cost** rather than counts, and with the **fewest splits that keep p99 latency under a target** (SLO), using a queueing model for the target plus feedback to correct the model. It changes routing only at window boundaries, which keeps keyed-state results exact without state migration. We implement PACE and 10+ baselines (Flink defaults, practitioner salting, PKG, D-Choices, CheckCo, Sa-Stream, optional Dalton) in one Flink testbed and compare them on three real workloads (NYC ride-hailing, Wikipedia edits, Bluesky firehose) plus synthetic Zipf.

---

## 1. Research questions

| RQ | Question |
|---|---|
| RQ1 | How much do academic key-splitting partitioners improve on what Flink ships (hash `keyBy`, local-global aggregation) and on practitioner salting, on real streams, and at what merge/memory cost? |
| RQ2 | When skew shifts over time, does forecasting hot-key load with an uncertainty margin beat reactive detection, and on which kind of workload (periodic vs viral)? |
| RQ3 | When per-key processing cost is uneven, does balancing on measured cost instead of tuple count reduce tail latency? |
| RQ4 | Can a latency-SLO planner meet a p99 target with fewer splits (less merge work and memory) than imbalance-targeting schemes? |
| RQ5 | When does skew matter at all? How do key distribution, parallelism P and cost variance predict hash imbalance and the minimum fan-out needed (the "skew regime map")? |

---

## 2. Novelty positioning (read before writing any claim)

### 2.1 Closest prior work and what it already covers

| Work | Already does | Does NOT do (our opening) |
|---|---|---|
| PKG (ICDE'15), D/W-Choices (ICDE'16) | Splitting with local load estimation; heavy hitters get d choices | Counts only; reactive; no latency target; Storm |
| Holistic partitioning (VLDB'17), FlexD (2024), CAG (2025), Dalton (VLDB'23) | Weigh aggregation (merge) cost vs imbalance → **"cost-aware trigger" is taken** | No SLO target; no forecast with uncertainty; mostly counts |
| CheckCo (arXiv Nov 2026) | Splits ∝ estimated frequency, LPT packing, **Graham-style bounds** on imbalance and fan-out, re-plans at checkpoints, Flink | No forecast (assumes next window ≈ last); counts not cost; no latency target; **only for operators without keyed state**; adaptation tied to checkpoint interval; baselines simulated |
| **Sa-Stream (IEEE TSC, Jul 2026)** | **Frequency prediction + adaptive hot-key threshold that trades imbalance vs split overhead**, 3-tier cold/warm/hot routing; Storm | (Verify by reading full text — see §2.3) Threshold driven by imbalance/split overhead, not a latency SLO; count-based load; Storm only |
| Pd-Stream (IEEE TMC, Jun 2026) | Popularity-aware grouping, strict control of splitting | (Verify) count-based, no SLO |
| FISH (2018), ASWB (2026), Aj-Stream (2023) | Recent-window hot-key detection; backpressure-driven sampling; GRU forecasts (joins only) | No SLO; no cost weighting for aggregation |
| ShuffleBench (ICPE'24) | Benchmarks engines' shuffles | Does not compare partitioning algorithms |

**Consequence:** "forecast hot keys" (old A1) and "adaptive threshold" (old A3) are **no longer novel on their own** after Sa-Stream. The novelty must come from the combination and the formulation below.

### 2.2 Claims we can defend (C1–C5)

- **C1 — SLO-constrained minimum-fan-out formulation.** Choose per-key split counts and placement to minimise total fan-out (merge work + state copies) subject to a p99 latency target. The target is turned into a per-worker utilisation cap through an M/G/1 tail approximation (feedforward), and an integral controller corrects the model online (feedback). As far as we found, existing partitioners target imbalance or throughput, not a latency SLO.
- **C2 — Cost-weighted, uncertainty-aware loads.** Load = forecast rate × measured per-key cost, using an upper quantile of the forecast. We extend Graham/CheckCo-style bounds to this setting (Props 1–3). Be honest that the bound technique is classical.
- **C3 — Keyed-state-safe re-planning without migration.** Two-stage aggregation keyed by (route key, key, split), with routing changes taking effect per event-time window. Results are exact for mergeable aggregates and exactly-once under checkpoints, with no state migration (Prop 4). CheckCo explicitly excludes keyed state.
- **C4 — Two-timescale control design.** A fast in-band path (local sketches + forecast, event-time epochs; no control-loop delay, robust to replay time compression) and a slow wall-clock path (cost table, SLO capacity). This is a design contribution, justified empirically by ablation.
- **C5 — Open, reproducible study.** Twelve or more partitioners, including Flink's own options and the 2026 state of the art, on one Flink testbed with three real workloads, a validated trace-driven simulator, and a skew-regime map (RQ5). This is publishable even if PACE only ties on some workloads.

### 2.3 Novelty hygiene (mandatory)
1. **[YOU]** Before Phase 3 ends, read in full: Sa-Stream (TSC 2026), Pd-Stream (TMC 2026), CheckCo, D-Choices, Holistic, Dalton. Fill `docs/related_work_matrix.md` (columns: load unit, prediction, objective, SLO?, keyed state?, engine, data).
2. Re-run the literature search every 3 weeks with these queries: "SLO-aware stream partitioning", "latency-aware key splitting", "cost-aware key grouping 2026", "predictive stream partitioning".
3. Never write "first", "novel paradigm" or "state of the art" without a number. Use "to our knowledge, no prior partitioner …" only after the matrix confirms it.

---

## 3. Problem model (used in code and paper)

- Operator O with parallelism P (workers i = 1..P), each with capacity 1 (one core, utilisation units).
- Re-planning epoch e of length Δ in **event time** (default: equal to the aggregation window, e.g. 60 s for W1, 10 s for W2/W3).
- Key k: arrival rate r_k (events/s), mean per-event processing cost c_k (s), so load ℓ_k = r_k · c_k (utilisation units).
- A plan assigns s_k ∈ {1..P} splits to key k and places split j on worker π(k, j), distinct workers per key. Each split gets ℓ_k / s_k (events sent round-robin over splits).
- Worker load ρ_i = b_i + Σ_{(k,j): π(k,j)=i} ℓ_k/s_k, where b_i is the load from cold (hashed, unsplit) keys.
- Imbalance λ = max_i ρ_i / mean_i ρ_i.
- Fan-out F = Σ_k s_k (proxy for merge records per window and state copies). Also report Σ_k (s_k − 1).
- SLO: p99 per-record processing latency ≤ T.

**Latency → capacity (feedforward).** Approximate each worker as M/G/1 with mean service E[S] and service SCV C_s². Waiting time has an atom at 0 and an approximately exponential tail: P(W > t) ≈ ρ·e^{−t/θ} with θ = E[S](1 + C_s²) / (2(1 − ρ)). So

  p99(ρ) ≈ E[S] + θ(ρ) · ln(100ρ)   (for ρ > 0.01)

p99 rises monotonically with ρ, so solve p99(ρ*) = T by bisection to get the model cap ρ*. Effective cap C = clip(κ · ρ*, 0.3, 0.97), where κ is corrected online (§5.4). Network and serialisation latency are not modelled; κ absorbs them. State this as a threat to validity.

**Optimisation per epoch:** minimise F subject to max_i ρ_i ≤ C, s_k ≤ P, using ℓ_k⁺ (upper forecast quantile) in place of ℓ_k.

---

## 4. Algorithms (ours)

All of ours share the plan builder `PacePlanner.plan(loads, C, P, prevPlan)`. The three course algorithms are modes of PACE, so we have three separate algorithms (as the advisor asked) plus a unified one:

| ID | Name | Load input | Capacity target | Timing |
|---|---|---|---|---|
| A1 | PACE-F (Forecast-guided) | forecast counts, upper quantile | fixed imbalance ε (C = (1+ε)·mean) | predictive |
| A2 | PACE-C (Cost-weighted) | reactive EWMA counts × measured cost | fixed ε | reactive |
| A3 | PACE-S (SLO-driven) | reactive EWMA counts | SLO-derived C with feedback | reactive |
| PACE | Full | forecast × cost, upper quantile | SLO-derived C | predictive |

### 4.1 Plan builder (PACE-PLAN)

```
input: hot set H with loads ℓ_k⁺ (top-K from merged sketches), cold mass L_cold,
       P, cap C, previous plan prev, churn limit χ (max fraction of hot keys changed per epoch)
1  L ← Σ_{k∈H} ℓ_k⁺ + L_cold ; b_i ← L_cold / P   (or measured per-worker cold load)
2  if L > P·C:  C ← (L/P)(1+δ) ; emit SLO_AT_RISK=1   // infeasible: best-effort balance, signal scale-out
3  g ← max(C − L/P, g_min·C)                       // piece cap; g_min default 0.1
4  for k in H: s_k ← min(P, ⌈ℓ_k⁺ / g⌉)             // keys with s_k = 1 stay hashed unless their hash worker would exceed C
5  pieces ← {(k, j, ℓ_k⁺/s_k)} sorted by size desc  (ties: key hash, then j — deterministic)
6  for each piece: place on least-loaded worker not already holding a piece of k;
     stickiness: if prev worker for (k,j) has load + piece ≤ C·(1−η), keep it   // η default 0.05
7  repair: while max_i ρ_i > C and the argmax worker holds a piece of a key with s_k < P:
       s_k += 1 for the key with the largest piece there; re-place that key's pieces (steps 5–6 for k only)
8  merge-back: for k with s_k > 1 and ℓ_k⁺/(s_k−1) ≤ 0.5·g: s_k −= 1 (respect churn limit χ)
9  return plan {k → [π(k,1..s_k)]}, metrics {F, predicted λ, predicted max ρ, churn}
```
Determinism: the same inputs give the same plan (fixed tie-breaks, no randomness), so routing subtasks that compute plans locally agree when their inputs agree (§5.2).

### 4.2 Theory to include in the paper (prove in `paper/proofs.tex`; check numerically in `sim/`)

- **Prop 1 (cap guarantee).** If every piece ≤ g and L/P ≤ C − g, list scheduling gives max_i ρ_i ≤ C. (Graham: the last piece placed on the max worker went to the least-loaded worker, whose load was ≤ average.) The distinct-worker constraint needs a short extra argument for s_k ≤ P; write it out.
- **Prop 2 (fan-out bound).** PACE's F ≤ |H| + L_H/g. Any plan with max ≤ C needs s_k ≥ ⌈ℓ_k/C⌉, so F_OPT ≥ Σ_k ⌈ℓ_k/C⌉. Give the ratio as a function of slack C − L/P. Cite CheckCo's analogous count-based bounds and state the difference: weighted loads plus an SLO-derived cap.
- **Prop 3 (chance constraint, optional).** With per-key forecast errors that are independent with variance σ_k², Cantelli's inequality bounds P(ρ_i > C). Using ℓ_k⁺ = ℓ̂_k + z·σ_k gives P(overload_i) ≤ δ for a stated z.
- **Prop 4 (correctness without migration).** For any routing function and any aggregate that is a commutative monoid with merge (count, sum, min, max, HLL union), two-stage aggregation keyed by (routeKey, key, split, window) followed by a final merge by (key, window) gives exactly the single-stage result. Under Flink exactly-once checkpoints the output stays exactly-once even if routing differs between the original run and recovery replay, because partial state is rolled back with the input offsets. No state migration is needed when plans change. t-digest is only approximately mergeable: report its quantile error instead of equality.

### 4.3 Forecasting (PACE-F / PACE)
- Event-time bins of width Δ. Per tracked key, a share series p_k(t) = count_k / total, plus a total-rate series R(t).
- Models: (a) EWMA of the last bins (α = 0.3); (b) seasonal naive, using the same minute-of-week from history (fall back to minute-of-day); (c) blend p̂ = w·(a) + (1−w)·(b), with w chosen per key from the rolling MAE of each model over the last 30 bins (simple online model selection).
- Load forecast: ℓ̂_k = p̂_k · R̂ · ĉ_k for horizon h = 1 epoch.
- Uncertainty: per key-class (deciles of share), keep the rolling empirical q-quantile (default q = 0.9) of the relative error. ℓ_k⁺ = ℓ̂_k · (1 + e_q).
- Cold start or no seasonal history: (a) only. Fallback: if the rolling MAE of (c) is worse than (a) for 3 consecutive bins, use (a).
- Warm-up: W1 uses the first 14 days as history (excluded from measurement). W2/W3 use the first 24 h.
- **Do not** use deep models (LSTM/GRU) in the main algorithm. They are optional extras only, because routing operators must stay cheap and deterministic.

### 4.4 Cost estimation (PACE-C / PACE)
- In the partial-aggregation operator, time 1 in 64 records (deterministic: `hash(eventId) % 64 == 0`) with `System.nanoTime()` around the per-record work (enrichment plus accumulator update).
- Per tracked key: EWMA of cost (α = 0.2). Untracked keys use the global mean.
- Publish the cost table to the Kafka control topic `pace-control` every 1 s of wall clock (top-K keys only, plus the global mean).
- Discard the first 60 s (JIT warm-up). Report the measured coefficient of variation (CV) of per-key cost for every workload.

### 4.5 SLO controller (PACE-S / PACE)
- Each partial-aggregation subtask keeps an HdrHistogram of per-record latency (§7.2) and publishes p99 and E[S], C_s² estimates to `pace-stats` every 1 s.
- Controller (one instance, wall clock, every 1 s): ρ* from §3 using the pooled E[S] and C_s². Then κ ← clip(κ · exp(−γ · ln(p99_obs/T)), κ_min, κ_max), with γ = 0.3, κ ∈ [0.5, 1.5], anti-windup (freeze κ when SLO_AT_RISK). Publish C to `pace-control`.
- Merge-back happens naturally: when p99 ≪ T, κ rises, C rises, and the plan builder lowers s_k.
- Hysteresis: apply a new C only if |ΔC|/C > 3%.

---

## 5. System architecture

```
 Prepared traces (Parquet, event-time sorted)
        │  replay-producer (Java): mode=catchup | rate(x speed | events/s)
        ▼
 Kafka topic  events-<wl>   (S partitions, records spread round-robin → sources are NOT skewed)
        ▼
 ┌────────────────────────── Flink job (one jar, policy chosen by config) ───────────────────────────┐
 │ KafkaSource(S) → Parse/Enrich → RouteAssigner (BroadcastProcessFunction, parallelism S)            │
 │      ▲ broadcast: pace-control (cost table, C)          │ sets routeKey + splitId on each record   │
 │      │                                                  ▼                                          │
 │      │                       keyBy(routeKey) → PartialAgg (P)  [tumbling event-time windows]       │
 │      │                                                  ▼                                          │
 │      │                       keyBy(key)      → FinalAgg (P_f)  → ResultSink (Kafka/file)           │
 │      │ side outputs: per-subtask stats (counts, cost samples, latency hist) → pace-stats topic      │
 └──────┼────────────────────────────────────────────────────────────────────────────────────────────┘
        └──── Controller service (Java, separate process): pace-stats → SLO controller + cost table → pace-control
 Prometheus ← Flink metrics reporter + custom gauges     Grafana dashboards     DuckDB correctness checker
```

### 5.1 Routing mechanics in Flink (important; this decides correctness)
- `keyBy` requires a **deterministic** key selector, because receivers re-extract the key. So the routing decision is made **upstream** in `RouteAssigner`, which writes `routeKey` and `splitId` into the record. Then `keyBy(r -> r.routeKey)` stays deterministic.
- **Route-key table:** at job start, compute `int[] routeKeyFor[P]` such that `KeyGroupRangeAssignment.assignKeyToParallelOperator(routeKeyFor[i], maxParallelism, P) == i` (search integers 0,1,2,… until all P targets are covered). Routing to worker i means routeKey = routeKeyFor[i]. Unit-test that every i is reachable and stable across restarts.
- PartialAgg is a `KeyedProcessFunction<Integer, Event, Partial>` keyed by routeKey. State: `MapState<WinKey(key, splitId, windowEnd), Acc>` plus `MapState<Long windowEnd, List<WinKey>>` index. It registers an event-time timer at windowEnd−1 and on fire emits all partials of that window and clears them. Use HashMapStateBackend by default; RocksDB as a sensitivity run.
- FinalAgg: `keyBy(key)`, tumbling event-time window, merges partials, emits results with metadata (fan-out of that key, max ingest time).
- **B1 (true industry default)** is a single-stage `keyBy(key)` window aggregate with no RouteAssigner and no second stage. Also run **B1-2S** (two-stage with hash routing) to separate "routing gains" from "two-stage overhead". Reviewers will ask for this.

### 5.2 Two-timescale control
- **Fast path (in-band, event time):** each RouteAssigner subtask sees a uniform 1/S sample (round-robin partitions). It maintains its own Space-Saving (K = 1000) over event-time epochs, scales by S, runs the forecaster, and calls `PacePlanner.plan` locally at each epoch boundary (when the watermark crosses it). There is no control-loop delay, so it is robust to replay time compression. Subtasks may differ slightly (sampling noise). This costs balance only, never correctness (Prop 4). Measure the plan disagreement between subtasks (Jaccard of hot sets, L1 of s_k) as a metric.
- **Slow path (wall clock):** the cost table and the SLO cap C arrive via the broadcast `pace-control` stream and are used at the next epoch boundary.
- Baselines that need global information (CheckCo: merged counts at checkpoint) use the same mechanism with epoch = checkpoint interval, so the comparison stays fair.

### 5.3 Workload operators (real per-record work, so skew actually throttles)
| WL | Key (default) | Per-record work in Parse/Enrich + PartialAgg | Window | Aggregates |
|---|---|---|---|---|
| W1 NYC HVFHV | PULocationID (265 zones) — see Gate G0 for alternatives | parse, fare features, per-zone fare z-score anomaly check | 60 s | count, Σfare, Σdriver_pay, HLL(DOLocationID), t-digest(trip_miles) |
| W2 Wikimedia recentchange | `wiki` (e.g. enwiki, wikidata) or `wiki:title` | parse JSON, tokenize comment, length delta | 10 s | count, Σ|Δlen|, HLL(user), bot share |
| W3 Bluesky Jetstream | like-subject URI (likes) or hashtag (posts) | parse, for posts: language-id + lexicon sentiment (cost ∝ text length) | 10 s | count, HLL(author DID-hash), mean sentiment |
| W4 Synthetic Zipf | key id (10⁵ keys) | configurable work units per key (for E5) | 10 s | count, sum |

Synthetic extra work (E5 only) is a busy-loop of calibrated "work units", clearly labelled synthetic in the paper.

---

## 6. Baselines (all share the job shape except B1)

| ID | Policy | Notes |
|---|---|---|
| B1 | Flink hash `keyBy`, single stage | industry default |
| B1-2S | hash routing, two-stage | control for two-stage overhead |
| B2 | Local-global aggregation | DataStream combiner in RouteAssigner (mini-batch 1000 records or 50 ms, whichever first), then hash. Validate once against Flink SQL `table.optimizer.agg-phase-strategy=TWO_PHASE` with mini-batch |
| B3 | Shuffle (round-robin) + merge | max balance, max fan-out |
| B4 | Static salting | top-k keys from a profiling day get fixed s = ⌈share·P/(1+ε)⌉ splits; practitioner approach |
| L1 | PKG | 2 hash choices, local load estimate |
| L2 | D-Choices | Space-Saving heavy hitters get d choices; d from the paper's estimator |
| L3 | W-Choices | heavy hitters may go to any worker |
| L4 | CheckCo | counts merged per epoch (= checkpoint interval), σ(k) = ⌈ĉ(k)/L⌉, LPT; implement from the paper |
| L5 | Sa-Stream | reimplement from the paper if details suffice; **[DECISION]** after reading; else drop and say so |
| L6 | Dalton (optional) | port from GitHub, time-box 1 week, else drop and say so |
| A1–A3, PACE | ours | §4 |

Each baseline needs a unit test that reproduces one published behaviour (e.g. PKG λ vs Zipf curve shape in the simulator, D-Choices d values). Note any deviation from the original paper in `docs/baseline_notes.md`.

---

## 7. Measurement

### 7.1 Two run modes
- **Throughput mode (catch-up):** pre-load the whole trace into Kafka, then start the job from the earliest offset. Max sustainable throughput = records processed ÷ time over the steady segment. Also run a rate-ramp check: increase the rate until consumer lag grows for 30 s.
- **Latency/SLO mode (rate-limited):** the producer replays at a fixed rate (e.g. 60/75/90% of B1-2S's max throughput) or a fixed speed-up, preserving the event-time pattern (rush hours, spikes). All latency and SLO results come from this mode.

### 7.2 Metrics (every 1 s, per subtask, exported to Prometheus and also dumped to Parquet per run)
| Metric | Definition / source |
|---|---|
| Throughput | records/s at FinalAgg input, steady state |
| Per-record latency p50/p95/p99/p999 | PartialAgg completion wall time − Kafka LogAppendTime of the record (topic configured with `message.timestamp.type=LogAppendTime`); HdrHistogram, 1/16 sampled |
| Window result latency | FinalAgg emit wall time − max LogAppendTime in that window |
| λ (count and busy time) | `numRecordsIn` and `busyTimeMsPerSecond` per PartialAgg subtask |
| Backpressure | `backPressuredTimeMsPerSecond` at RouteAssigner |
| Fan-out F, mean/max s_k, churn | from plans (logged per epoch) |
| Merge overhead | FinalAgg busy time / total busy time; partial records per window |
| State size | checkpoint size per operator; heap per TM |
| Adaptation time | time from a hot-set shift until λ < 1.2 (W4 injected shifts give ground truth) |
| SLO attainment | % of 1-s intervals with p99 ≤ T; violation minutes |
| Plan disagreement | between RouteAssigner subtasks (§5.2) |
| Routing overhead | RouteAssigner busy time vs B1-2S |
| Correctness | exact diff vs DuckDB for count/sum/HLL-estimate; t-digest quantile error ≤ 1% |

### 7.3 Fair-comparison rules
Same trace, Flink config, checkpoint interval (default 30 s, exactly-once), window size, P, source parallelism S, and JVM flags for every policy. Warm-up 2 min discarded; measure ≥ 10 min, or the full trace segment. Pin TaskManagers to cores (`--cpuset-cpus`). Log hardware, versions and the git SHA in every result folder.

### 7.4 Statistics
5 repeats per main configuration (3 for sweeps). Report the median and a bootstrap 95% CI. For PACE vs each baseline, use Wilcoxon signed-rank paired by (workload, P, rate, seed) with Holm–Bonferroni correction. Report effect sizes (median ratio and Cliff's δ), not just p-values.

---

## 8. Workloads and data

| WL | Source | Volume target | Prep |
|---|---|---|---|
| W1 | NYC TLC HVFHV Parquet, Jan–Feb 2026 (40.8M trips, already downloaded) + more months as available → ≥ 100M | Phase 0 | `ingest/nyc_prepare.py`: select columns, drop invalid zones/times, sort by pickup time, write event-time-sorted Parquet; record dropped share |
| W2 | Wikimedia EventStreams `recentchange` | record 5–7 days | `ingest/wiki_recorder.py`: SSE client, descriptive User-Agent, gzip JSONL rotation, reconnect with `Last-Event-ID`; record once, replay many times |
| W3 | Bluesky Jetstream (WebSocket) | record 24–48 h (posts + likes) | `ingest/bsky_recorder.py`: keep only needed fields; **hash DIDs with a salted SHA-256 at record time**; store aggregates only in results |
| W4 | Zipf generator | any | `ingest/zipf_gen.py`: exponent s, key count, drift schedule (rotate the hot-set ranking every X s) |

Known facts from the Nov EDA (W1, zone key): busiest zone (LaGuardia) = 1.73% of trips; hash λ = 1.38 at P = 8 and 3.08 at P = 64; PKG is already near-balanced at P = 8; real-time mean rate is 8 trips/s; the hot set shifts hourly; 23 Feb 2026 is an unexplained outlier (~161k trips). **Implication:** W1 at P = 8 is a mild-skew workload. It is the periodic/forecast showcase and a P-scaling case, not the extreme-skew case. W2 and W3 provide the heavy skew.

**Gate G0 (Phase 0):** compute per-key share histograms for the candidate keys (W1: zone, OD pair, zone×hour; W2: wiki, wiki:title; W3: hashtag, like-subject) and the simulated hash λ at P ∈ {8, 16, 32, 64}. Pick the default key per workload so that at least one real workload has λ_hash ≥ 2 at P = 16. **[DECISION]**

---

## 9. Trace-driven simulator (`sim/`, Python)

- Input: per-epoch key counts (from the traces) and per-key cost samples (from Flink calibration runs).
- Simulates every policy's routing (calling the same planner logic, ported to Python with shared golden tests against the Java planner), per-worker loads, λ, F, churn, and predicted p99 via the M/G/1 model.
- Use it for: Gate G0, the skew regime map (RQ5) for P up to 512, parameter sensitivity (K, q, g_min, η, χ, Δ), and fast sweeps.
- **Fidelity experiment E0:** simulated vs measured λ and F at P ∈ {4, 8, 16} for every policy. Report the error. Only use simulator results in the paper where fidelity has been shown.

---

## 10. Experiments

| Exp | RQ | Vary | Fixed | WL | Mode | Repeats |
|---|---|---|---|---|---|---|
| E0 Simulator fidelity | — | policy × P∈{4,8,16} | — | W1–W4 | throughput | 3 |
| E1 Main comparison | RQ1 | all policies | P = 16 (and 8) | W1, W2, W3 | throughput + latency (75% load) | 5 |
| E2 Skew sweep | RQ1 | Zipf s ∈ {0.5, 0.8, 1.0, 1.2, 1.5, 2.0} | P = 16 | W4 | throughput | 3 |
| E3 Scalability | RQ1, RQ5 | P ∈ {4, 8, 16, 32, 64} on Flink; up to 512 in sim | natural skew | W1, W3 | throughput | 3 |
| E4 Shifting skew | RQ2 | reactive vs forecast vs PACE; injected shifts | P = 16 | W1 (periodic), W3 (viral), W4 drift | latency | 5 |
| E5 Uneven cost | RQ3 | natural cost; synthetic cost CV ∈ {0, 0.5, 1, 2} | P = 16 | W3, W4 | latency | 5 |
| E6 Latency SLO | RQ4 | T ∈ {2, 5, 10} × uncontended p99; load 60/75/90% | P = 16 | W1, W2, W3 | latency | 5 |
| E7 Ablation | all | PACE minus forecast / cost / SLO / quantile / stickiness / churn limit | P = 16 | W1, W3 | latency | 5 |
| E8 Overhead | all | uniform data (s = 0) | P = 16 | W4 | both | 5 |
| E9 Recovery (optional) | C3 | kill one TaskManager mid-run | P = 16 | W1 | latency | 3 |
| E10 Sensitivity | — | K, q, g_min, η, χ, Δ, γ | P = 16 | sim + 1 Flink spot check | — | 3 |

**Figures planned:** (1) throughput by policy × workload (grouped bars); (2) p99 CDFs; (3) λ over a 24-h W1 replay with rush hours shaded; (4) scaling curves; (5) p99 vs fan-out Pareto scatter (the key figure for RQ4); (6) SLO attainment vs load; (7) skew regime heatmap (head share × P → λ_hash and minimum F); (8) ablation bars; (9) adaptation time after shifts.

**Headline claim to aim for (only if the data supports it):** "At equal SLO attainment, PACE uses X–Y% fewer splits than D-Choices/CheckCo/Sa-Stream, and beats Flink's built-in options on p99 under shifting skew, on three real workloads."

---

## 11. Go / no-go gates (honest research)

| Gate | When | Test | If it fails |
|---|---|---|---|
| G0 | end of Phase 0 | some real workload has λ_hash ≥ 2 at P = 16 | change keys, or raise P; rely on W2/W3 for skew |
| G1 | Phase 1 | measured cost CV of per-key work ≥ 0.3 on some real workload | A2/RQ3 rests on E5 synthetic + state-size effect; say so; shrink the claim |
| G2 | Phase 3 (sim) | forecast MAE (blend) ≤ 0.8 × EWMA MAE on W1 | A1 becomes "helps only on periodic workloads" — report honestly |
| G3 | Phase 3 (sim) | PACE meets SLO with ≤ 0.8 × fan-out of D-Choices/CheckCo in sim | redesign the cap model or reframe around C3/C5 |
| G4 | after E1 | any baseline beats PACE everywhere | paper becomes the study (C5) + regime map; PACE reported as one design point |

---

## 12. Repository layout

```
pace-stream/
  CLAUDE.md  PROJECT_SPEC.md  TASKS.md  README.md
  docs/            related_work_matrix.md, baseline_notes.md, decisions.md, threats_to_validity.md
  infra/           docker-compose.yml (Kafka KRaft, Flink JM + n TM, Prometheus, Grafana), flink-conf/, grafana/dashboards/*.json, cloud/ (optional terraform or scripts)
  ingest/          (Python) nyc_prepare.py, wiki_recorder.py, bsky_recorder.py, zipf_gen.py, eda/
  java/            Maven multi-module (Java 17)
    common/        Event model, Avro schema, serde, MurmurHash3, Space-Saving, HdrHistogram helpers
    aggregates/    Count, Sum, HLL (DataSketches), t-digest wrappers implementing Mergeable<Acc>
    policies/      RoutingPolicy interface + all baselines + PACE modes; PacePlanner; Forecaster; RouteKeyTable
    job/           StreamJob (main), RouteAssigner, PartialAgg, FinalAgg, B1 single-stage job, metrics
    controller/    Controller service (SLO + cost table), Kafka in/out
    producer/      ReplayProducer (catch-up, rate, speed-up modes; reads Parquet)
  sim/             (Python) simulator, policies (ported), golden tests vs Java planner
  experiments/     configs/*.yaml, runner/ (Python: start stack, load data, submit job via Flink REST, collect metrics, teardown), results/ (gitignored)
  analysis/        scripts → figures (matplotlib), stats.py (bootstrap, Wilcoxon, Holm, Cliff's δ)
  correctness/     DuckDB reference queries per workload, diff tool
  paper/           IEEE two-column LaTeX, proofs.tex, figures/
  tests/           (see §13)
```

### 12.1 Key interfaces (Java)
```java
public interface RoutingPolicy extends java.io.Serializable {
  void open(RoutingContext ctx);                 // P, S, subtaskIndex, config, metric group
  RouteDecision route(Event e);                  // target worker in [0,P) + splitId; deterministic given internal state
  default void onEpochBoundary(long epochStart) {} // fast-path re-plan (event time)
  default void onControl(ControlMessage m) {}    // slow path: cost table, cap C
  default PolicyStats snapshotStats() { return PolicyStats.EMPTY; }
}
public record RouteDecision(int worker, int splitId) {}
public final class PacePlanner { Plan plan(Map<String, Double> loadsUpper, double coldMass, int P, double cap, Plan prev, PlannerParams p); }
public interface Mergeable<A> { A merge(A a, A b); }
```
`Event` (Avro): `id` (long), `eventTime` (long ms), `key` (string), `f` (double[4]), `text` (nullable string), `wl` (int). Workload-specific fields map into `f` and `text`.

### 12.2 Config (one YAML per run, saved with results)
```yaml
run: {name: e1_w1_pace_p16_r1, seed: 1, repeats: 5}
workload: {id: W1, key: PULocationID, trace: data/traces/w1.parquet, window_s: 60, epoch_s: 60}
mode: {type: latency, load_fraction: 0.75}   # or {type: throughput}
flink: {P: 16, S: 8, P_final: 8, checkpoint_s: 30, state_backend: hashmap}
policy: {id: PACE, K: 1000, q: 0.9, g_min: 0.1, eta: 0.05, chi: 0.2, T_ms: 50, gamma: 0.3}
```

---

## 13. Testing and definition of done

- **Unit:** Space-Saving accuracy vs exact counts; RouteKeyTable coverage; every policy's routing is deterministic for a fixed state; PacePlanner satisfies Prop 1 on random instances (property-based tests, jqwik), plus golden tests shared with the Python port; forecaster on synthetic seasonal series; M/G/1 cap solver monotonicity.
- **Integration (MiniCluster):** for each policy on a 1M-event W4 trace and a 1-day W1 slice, the final results match DuckDB exactly (count/sum/HLL) and within tolerance for t-digest.
- **System:** the docker-compose stack starts with one command; a 5-minute smoke run per policy produces metrics in Prometheus and a results folder.
- **Reproducibility:** `make e1` (etc.) runs an experiment end to end from config; results include config, git SHA, versions and hardware.
- A phase is done only when its checkpoint in TASKS.md is demonstrated and its tests pass.

---

## 14. Paper plan

Working title: *"PACE: Predictive, Cost-Aware, SLO-Driven Key Splitting for Skewed Stream Processing — with an Experimental Study on Apache Flink"* (IEEE two-column, 12–16 pages for a journal).

1. Introduction: gaps, C1–C5, headline numbers
2. Background and related work: the matrix from `docs/related_work_matrix.md`
3. Problem model and SLO→capacity derivation
4. PACE: plan builder, forecaster, cost estimation, controller, two-timescale design; Props 1–4
5. Implementation on Flink: routing mechanics, correctness without migration
6. Workloads and testbed; simulator and its fidelity
7. Evaluation E1–E10
8. Skew regime map and practitioner guidance (which partitioner when)
9. Threats to validity (time compression, M/G/1 approximation, single-cluster scale, sampling noise, reimplemented baselines)
10. Conclusion; artifact (GitHub + Zenodo DOI)

Candidate venues (**verify quartile and scope on SCImago/JCR before choosing — quartiles change yearly**): IEEE Transactions on Services Computing (published Sa-Stream), Future Generation Computer Systems, Journal of Parallel and Distributed Computing, The Journal of Supercomputing, Cluster Computing, Software: Practice and Experience. Conference fallback: ACM DEBS, ICPE.

---

## 15. Changes from the 22 Nov research plan

1. A1 and A3 are now modes of one formulation (PACE). Sa-Stream (TSC 2026) took plain "prediction + adaptive threshold".
2. A3 changes from AIMD on a threshold to a queueing-model feedforward with integral feedback on the SLO.
3. New: the two-timescale design, keyed-state correctness without migration (Prop 4), the simulator with a fidelity experiment, the skew regime map (RQ5), and go/no-go gates.
4. New baselines: B1-2S, B4 static salting, W-Choices, CheckCo, Sa-Stream.
5. Two run modes (throughput vs rate-limited latency), because replay compresses time.
6. W1 is now positioned as the mild-skew/periodic workload (from the EDA); W2 and W3 carry the heavy skew.
