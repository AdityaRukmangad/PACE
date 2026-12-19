# PROGRESS

Backlog: `PACE_Prioritized_Coding_Agent_Backlog.md` (P0 T01–T08, P1 T09–T12, P2 T13–T15).
Branch `research-polish`, started from `claude/phase0` @ `53d6503`. The owner approves each task before it starts.

| Task | Status | What changed | Commit | Evidence | Next / blockers |
|---|---|---|---|---|---|
| T01 Audit baseline | DONE | `docs/baseline_manifest.md`, this file. No code change. | 352e8ba | `docs/baseline_manifest.md`; logs in `data/baseline_logs/` (local) | 8 findings listed in the manifest feed T02–T08 |
| T02 Clean repo structure | DONE | 13 tuning/diagnostic configs → `experiments/configs/sim/history/` (+ README); removed empty `infra/`, `correctness/`, `experiments/runner/` and the dead `make up/down`; Java formatted (spotless, formatting only); README layout; `docs/README.md` index; PROJECT_SPEC/TASKS marked historical in place | (this commit) | tests py 150 / java 7 pass; smoke output identical to baseline; `make lint` passes | CLAUDE.md not edited (note not approved) |
| T03 Simplify names/config | TODO | | | | |
| T04 Data protocol | TODO | | | | Needs owner decision: scored slice length for new comparisons |
| T05 Experiment registry | TODO | | | | |
| T06 Verify algorithms | TODO | | | | |
| T07 Results, figures, dashboard | TODO | | | | |
| T08 Paper, PPT, README sync | TODO | | | | |
| T09–T15 | TODO | | | | After the P0 checkpoint |

## T01 summary
- Tests: Python 150 pass; Java 7 pass; smoke pass; fidelity reproduces the committed table exactly; dashboard and paper build.
- Fails: `make lint` (Java spotless formatting, pre-existing; fixed in T02).
- Data: all epoch files for W1–W4 present locally; NYC raw files absent.

## Resume
`git switch research-polish`, read this file and `docs/baseline_manifest.md`, then start the next TODO task after owner approval.
