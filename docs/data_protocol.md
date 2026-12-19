# Data protocol

How traces become simulator inputs, how they are cut into tuning, warm-up and scored parts,
and which results belong to which tier. Per-input facts (hashes, spans, counts, gaps, which
configs use what) are in the generated manifests: `experiments/manifests/` (`make manifests`).

All latency in this project is simulated (Lindley queue per worker, sim/evaluate.py). The
inputs below are real or synthetic event traces; no number here is a cluster measurement.

## Windows and time

- **Time basis.** Event time, converted to UTC epoch milliseconds (W1: pickup time in
  America/New_York converted to UTC). Windows are `[t, t + w)` with `t` a multiple of `w` in
  UTC. Every epoch file is checked for this (`checks.utc_aligned` in its manifest).
- **Window length `w`.** 10 s for W2, W3 and W4. **W1 uses 60 s** (taxi pickups are sparse at
  10 s; documented exception, decided 2026-12-19). A 10 s window and a 2 h trace are
  different things: "window" or "epoch" is the scoring unit, "trace duration" or "slice" is
  the span of data.
- **Missing windows.** A window with no events has no rows in the epoch file. Historical runs
  skip such windows (epoch indices count present windows). New-tier runs set
  `fill_empty: true` on the workload: the window is inserted as an empty epoch, queues drain
  for its length, and it is neither routed nor scored. Only `w3_24h_hashtag` and
  `w3_24h_like_subject` have missing windows (4 each, under 0.05 %); every other input has none.
- **Out-of-order arrival.** Recorded per trace in the manifest (`provenance.out_of_order`).
  The simulator orders records by event-time window, so arrival order does not affect it; it
  matters for the Flink prototype (T09).

## Segments

| Part | Rule |
|---|---|
| Tuning | W1: days 15–21 of the 2-month file. W2/W3: the first 12 h of the 24 h recordings (2026-12-17 12:29:50Z to 2026-12-18 00:29:50Z). Never scored. |
| Warm-up | The first 30 min of every scored slice (`eval_from_s: 1800`); W1 extended runs use 3 days. Routed and simulated, not scored. |
| Scored | Everything after the warm-up in the slice. Attainment is the fraction of scored windows with p99 ≤ T. |

PACE is never tuned on a scored segment. The tuning segment of a trace never overlaps any of
its scored segments; the manifests list the exact UTC boundaries of every use.

## Tiers

- **Historical.** Every result produced before T04 (2026-12-19), including the frozen
  PACE-2 fresh-data evaluation (16 of 35 cells) and the ablation. Kept as produced, with the
  configs that made them; not re-scored, not merged with new numbers.
- **New comparisons.** 30 min warm-up + **2 h scored** per real trace, `fill_empty: true`,
  taken from data not used for tuning. Slices are chosen in T11, by a rule fixed before the
  runs; this document fixes the length only.
- **Extended.** 24 h and multi-day runs (W1 days 33–42, the 24 h W2/W3 days). Reported
  separately from the 2 h tier, never pooled with it.

## Inputs (summary; full detail in the manifests)

| Workload | Source | Key | Window | Span used |
|---|---|---|---|---|
| W1 | NYC TLC HVFHV trips, Jan–Feb 2026 | drop-off zone | 60 s | 2 months (59 days) |
| W2 | Wikimedia EventStreams recentchange | wiki / page title | 10 s | 2 h (12-18), 24 h (12-17/18), 24 h replay of 12-15/16 |
| W3 | Bluesky Jetstream likes / hashtags | liked post / hashtag | 10 s | 2 h (12-18), 24 h (12-17/18), 5.65 h (12-18) |
| W4 | `ingest.zipf_gen`, labelled synthetic | key id | 10 s | generated per config |

Facts worth knowing when reading results:

- The 2 h W2/W3 recordings (2026-12-18 06:44–08:44Z) lie inside the evaluation half of the
  24 h recordings. Results on them are not independent of the 24 h results.
- The fresh W3 trace (2026-12-18 12:29:50Z, 5.65 h) starts where the 24 h W3 recording ends.
  It is newer than the tuning data, not a replay of an older day. See the correction in
  docs/decisions.md.
- The fresh W2 trace is a replay of 2026-12-15/16, older than the tuning data, with 99.9 %
  of records arriving out of event-time order (a `since=` replay).

## Privacy

Manifests and results hold aggregates only: no key names, no raw records. Bluesky DIDs,
including the author DID inside a like's subject URI, are salted-hashed at record time and
post text is never stored. The salt stays outside the repository.

## Reproducing the inputs

- W4: `make w4` (deterministic: two runs give byte-identical files; offline, no credentials).
- W1: download the TLC `fhvhv_tripdata_2026-01/02.parquet` files, then `ingest.nyc_prepare`.
- W2/W3: recorded live once (`ingest.wiki_recorder`, `ingest.bsky_recorder`) and replayed;
  they cannot be re-recorded for the same dates. The manifests' sha256 identifies the exact
  epoch files used.
