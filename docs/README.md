# Documentation index

## Current
| File | What it holds |
|---|---|
| `../PROGRESS.md` | Status of the backlog tasks; where to resume |
| `baseline_manifest.md` | Environment, test outcomes, local data inventory and open findings at the start of the cleanup (T01) |
| `data_protocol.md` | Windows, time basis, tuning / warm-up / scored segments, result tiers, input facts |
| `../experiments/manifests/` | Generated per-input manifests (hash, span, counts, gaps, config boundaries); `make manifests` |
| `../experiments/registry/` | Generated registry: every run with provenance and status; `make registry` |
| `correctness.md` | What the tests prove (routing, planner, two-stage aggregation, Flink fidelity) and what is not claimed |
| `glossary.md` | Terms, paper/Python/Java/config names, result columns |
| `decisions.md` | Every decision and deviation from the spec, in order, with tuning records and frozen parameters |
| `baseline_notes.md` | How each baseline was implemented and where it departs from its paper |
| `related_work_matrix.md` | What the closest work covers; the source for any positioning claim |
| `threats_to_validity.md` | Known threats and how they are handled |
| `recording.md` | How the Wikimedia and Bluesky traces were recorded |
| `eda/` | Generated exploratory analysis per trace and the G0/G2 gate outputs |
| `slides/` | Final-review deck, its generator and the talk script |

## Historical (kept for provenance; not the current state)
| File | Note |
|---|---|
| `../PROJECT_SPEC.md` | Proposal-era specification. Deviations are in `decisions.md`. |
| `../TASKS.md` | Original 12-week build plan, superseded by the backlog and `PROGRESS.md`. |
| `../experiments/configs/sim/history/` | Tuning and diagnostic configs (see its README). Their results stay under `experiments/results/<name>/`. |
