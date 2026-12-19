# Related-work matrix ([YOU], spec §2.3)

Fill from full texts only. A claim of the form "no prior partitioner …" in the paper must be supported by this table.

| Work | Venue/year | Load unit (count/cost) | Prediction | Objective | SLO target? | Keyed state? | Re-plan trigger | Engine | Data | Read in full by / date |
|---|---|---|---|---|---|---|---|---|---|---|
| PKG | ICDE'15 | | | | | | | | | |
| D-Choices / W-Choices | ICDE'16 | | | | | | | | | |
| Holistic partitioning | VLDB'17 | | | | | | | | | |
| FISH | 2018 | | | | | | | | | |
| Aj-Stream | 2023 | | | | | | | | | |
| Dalton | VLDB'23 | | | | | | | | | |
| FlexD | 2024 | | | | | | | | | |
| CAG | 2025 | | | | | | | | | |
| Pd-Stream | IEEE TMC 2026 | | | | | | | | | |
| Sa-Stream | IEEE TSC 2026 | | | | | | | | | |
| ASWB | 2026 | | | | | | | | | |
| CheckCo | arXiv 2611.22476 | | | | | | | | | |
| ShuffleBench | ICPE'24 | | | | | | | | | |

## Search log (re-run every 3 weeks)
| Date | Query | New hits | Action |
|---|---|---|---|

## Bibliography check (2026-12-19, T08)
Checked against publisher, DBLP-indexed or arXiv pages. Content statements in the paper about
Sa-Stream, Pd-Stream and CheckCo come from their abstracts and summaries; the full texts have
not been compared line by line with our reimplementations (CheckCo\* stays provisional).

| Key | Result | Source |
|---|---|---|
| checkco2026 | **Corrected.** Title is "CheckCo: Checkpoint-Coordinated Load Balancing for Skewed Event Streams at Scale" (was "Checkpoint-Coupled Key Splitting ..."); authors Nasir, Sadraei; submitted to ICDE 2027 industry track | arxiv.org/abs/2611.22476 |
| sastream2026 | **Filled in.** "Skewness-Aware Stream Partitioning: A Key Splitting Suppression Method for Distributed Stream Processing", Sun, Lv, Gao, Li, Buyya; IEEE TSC 19(4):3059–3071, DOI 10.1109/TSC.2026.3707515. Given names of the first four authors not confirmed | ieeexplore.ieee.org/document/11579472; buyya.com/papers/StreamPartition-TSC.pdf |
| pdstream2026 | **Filled in.** "A Popularity-Aware Discriminative Grouping Strategy in Distributed Stream Computing Systems", Sun et al.; IEEE TMC 25(6), June 2026, from p. 8996. Full author list and end page not confirmed | buyya.com/papers/PD-Stream-TMC2026.pdf |
| zapridou2022dalton | **Completed.** PVLDB 16(3):491–504, DOI 10.14778/3570690.3570699 (volume year 2022; presented at VLDB 2023) | vldb.org/pvldb/vol16/p491-zapridou.pdf |
| others (PKG, D-Choices, Holistic, Gedik, DKG, Flink ×2, Graham, Space-Saving, HLL, t-digest, Lindley, Holm, Cliff, books) | Consistent with the standard published records; no change | — |
