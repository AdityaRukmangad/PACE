# CLAUDE.md — PACE stream-partitioning project

Read PROJECT_SPEC.md (what and why) and TASKS.md (order of work) before doing anything. The spec is the source of truth. If code and spec disagree, stop and ask.

## Working rules with Goat (project owner)
- **Approach first, then code.** Before each task, state the approach in ≤ 8 bullets (files touched, interfaces, risks) and wait for approval. Exception: tasks marked `[CC-auto]` in TASKS.md may go ahead directly.
- **Minor changes:** describe the change (file, function, what changes). Don't paste whole files.
- **Debugging:** reproduce first, state the root cause, then make a targeted fix. Never patch symptoms. Prove the fix against the original failure.
- **Answers:** concise bullets, key details only. Don't repeat code that wasn't asked for.
- **Push back** when the spec or a request looks wrong (e.g. an unfair comparison, an overclaimed novelty, a measurement flaw). Explain why and propose the better option. Don't just comply.
- **Split of work:** you take the mechanical and repetitive work. Flag anything that needs judgement with `[DECISION]` and stop for Goat. Tags used in TASKS.md:
  - `[CC]` Claude Code does it (approach first)
  - `[CC-auto]` Claude Code does it without asking (boilerplate, tests, scripts)
  - `[YOU]` Goat or the team does it (reading papers, cloud accounts, data downloads too big for the sandbox, viva prep)
  - `[DECISION]` needs Goat's choice before continuing

## Tech stack (pin versions in the build files; check that the Kafka connector supports the Flink version first)
- Java 17, Maven multi-module, Apache Flink 1.20.x LTS DataStream API (move to Flink 2.x only if `flink-connector-kafka` is stable for it — `[DECISION]`)
- Kafka (KRaft, 3.8+), Docker Compose for local; optional cloud VMs for E1/E3
- Libraries: HdrHistogram, Apache DataSketches (HLL, plus frequent-items as a cross-check), t-digest, jqwik (property tests), parquet-avro, Avro
- Python 3.11 with `uv`: pandas, pyarrow, duckdb, numpy, scipy, matplotlib, websockets, sseclient-py, pyyaml
- Prometheus + Grafana

## Commands (create these in Phase 1 and keep them working)
- `make up` / `make down` — start/stop the local stack
- `make build` — `mvn -q -T1C package` plus Python env sync
- `make test` — Java unit and MiniCluster tests plus Python tests
- `make smoke POLICY=<id> WL=<id>` — 5-minute run, results in `experiments/results/smoke/`
- `make exp EXP=e1` — full experiment from `experiments/configs/e1/*.yaml`
- `make figs` — regenerate all figures from results

## Non-negotiable engineering rules
1. **Fair comparison:** only the routing policy changes between compared runs (same trace, P, S, windows, checkpointing, JVM flags). Any exception must be documented in the results README.
2. **Correctness:** every policy must pass the DuckDB diff (exact for count/sum/HLL, tolerance for t-digest) before its numbers are used.
3. **Determinism:** routing is decided in RouteAssigner and written into the record. `keyBy` selectors only read record fields. No randomness without a seed from the config.
4. **Every run saves:** config YAML, git SHA, Flink/Kafka/JDK versions, hardware (`lscpu`, RAM), raw metrics Parquet, plan logs.
5. **No hidden synthetic data:** anything synthetic (W4, extra work units) is labelled `synthetic` in configs, filenames and figures.
6. **Privacy:** Bluesky DIDs are salted-hashed at record time. Never store raw DIDs or post text in results. Results hold aggregates only.
7. **Data sources:** Wikimedia — record once with a descriptive User-Agent and replay locally; don't hammer the live stream. Jetstream — public endpoint, record and replay.
8. **Large data** stays in `data/` (gitignored). Never commit traces or results.
9. **Baselines faithful to the papers:** cite the section of the paper each implementation follows in a code comment. Record deviations in `docs/baseline_notes.md`.

## Research-integrity rules
- Do not write "first", "novel" or "state of the art" in code comments, docs or the paper unless `docs/related_work_matrix.md` supports it.
- Sa-Stream (IEEE TSC 2026), Pd-Stream (IEEE TMC 2026) and CheckCo (arXiv 2611.22476) are the closest work. Our claims are the SLO-constrained minimum-fan-out formulation, cost-weighted uncertainty-aware loads, keyed-state re-planning without migration, the two-timescale design, and the study. See spec §2.
- Report where PACE loses. Gates G0–G4 in spec §11 are binding: when one fails, stop and raise `[DECISION]`.
- Never tune PACE on the evaluation segment. Use a separate tuning segment (W1: days 15–21; W2/W3: the first 12 h after warm-up) and freeze parameters before E1.

## Style
- Java: Google Java Style. Small classes. Policy logic is pure and unit-testable (no Flink types in PacePlanner, Forecaster or SpaceSaving).
- Python: ruff + black. Functions take paths and configs; no notebooks in the pipeline (notebooks only for exploration under `ingest/eda/`).
- Commit per task with message `T<id>: <summary>`. Don't push unless asked.
