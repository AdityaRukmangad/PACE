# Decisions log

Each row: ID, question, answer, date, who decided. Defaults in TASKS.md apply until answered.

| ID | Decision | Answer | Date | By |
|---|---|---|---|---|
| D1 | Start date, deadline, weekly hours | _open_ (default: 12 weeks, ~15 h/week) | | |
| D2 | Team size, owners R1–R4 | _open_ (default: 4 people) | | |
| D3 | Hardware / cloud credits | _open_ (default: one machine, P ≤ 16 on Flink) | | |
| D4 | Default key per workload (Gate G0) | _open_ (default: W1 zone, W2 wiki, W3 like-subject) | | |
| D5 | Implement Sa-Stream (L5)? Port Dalton (L6)? | _open_ | | |
| D6 | Flink 1.20 LTS vs 2.x | _open_ (build pinned to 1.20.6 + connector 3.4.0-1.20) | | |
| D7 | Target venue | _open_ (after E1) | | |

## Engineering notes (not decisions, recorded for traceability)
- DataSketches pinned to 6.2.0: 7.x needs `jdk.incubator.foreign`, 8.x needs Java 21; the build targets Java 17.
