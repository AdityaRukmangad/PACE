# EDA: w2_24h_wiki_title.parquet

| metric | value |
|---|---|
| events | 3,041,812 |
| keys | 1,690,408 |
| duration | 24.0 h |
| mean rate | 35.2 events/s |
| top-1 / top-10 / top-100 share | 3.36% / 7.51% / 16.42% |
| head slope (Zipf-like s) | 1.01 |
| per-10 s epoch top-1 share, median | 3.86% |
| events per epoch, median | 340 |
| hourly churn of top-50, median / p90 | 0.5714285714285714 / 0.643095149944465 |
| out-of-order fraction | 0.9991600401339727 (exact receive order (file, q)) |

![key_share](key_share.png)
![topk_share](topk_share.png)
![churn](churn.png)
![rate](rate.png)
