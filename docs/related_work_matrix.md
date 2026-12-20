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

## Added references (2026-12-20)

Eighteen references added to `paper/refs.bib`, each cited where it supports a sentence. Each was checked by web search against the publisher, DBLP, Crossref or the authors' page; no entry was added from memory alone.

| Key | Venue | Checked against |
|---|---|---|
| fragkoulis2024survey | VLDB Journal 33(2), 2024 | Springer DOI 10.1007/s00778-023-00819-8, DBLP |
| cardellini2022runtime | ACM CSUR 54(11s), 2022 | DOI 10.1145/3514496, authors' page |
| roger2019survey | ACM CSUR 52(2), 2019 | DOI 10.1145/3303849, arXiv 1901.09716 |
| dean2013tail | CACM 56, 2013, pp. 74–80 | Google Research record (DOI not confirmed, so omitted) |
| hoffmann2019megaphone | PVLDB 12(9), 2019 | Crossref 10.14778/3329772.3329777 |
| delmonte2020rhino | SIGMOD 2020 | DOI 10.1145/3318464.3389723 |
| gu2022meces | USENIX ATC 2022 | usenix.org |
| kalavri2018ds2 | OSDI 2018 | usenix.org |
| wang2019elasticutor | SIGMOD 2019 | Crossref 10.1145/3299869.3319868 |
| abdelhamid2020prompt | SIGMOD 2020 | DOI 10.1145/3318464.3389713, DBLP |
| fang2017skewness | HPDC 2017 | Crossref 10.1145/3078597.3078613 |
| chen2024flexsp | ICPP 2024 | DOI 10.1145/3673038.3673157 (HIT scholar page) |
| chen2021pstream | IEEE TC, 2021 | DOI 10.1109/TC.2020.3019689 (volume/pages not confirmed, so omitted) |
| ngo2025chk | PVLDB 18, 2025 | vldb.org, DOI 10.14778/3746405.3746434 |
| mei2025flink2 | PVLDB 18(12), 2025 | vldb.org, DOI 10.14778/3750601.3750609 |
| traub2021scotty | ACM TODS 46(1), 2021 | Crossref 10.1145/3433675 |
| siachamis2024checkmate | ICDE 2024 | DOI 10.1109/ICDE60146.2024.00309 |
| karimov2018benchmarking | ICDE 2018 | IEEE Xplore, DOI 10.1109/ICDE.2018.00169 |

`holm1979` is cited again (Holm correction in the ablation). `cliff1993dominance` stays in the bib but is no longer cited, so it does not print.
