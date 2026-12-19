# EDA: w2_t11_wiki.parquet

| metric | value |
|---|---|
| events | 383,186 |
| keys | 384 |
| duration | 3.5 h |
| mean rate | 30.4 events/s |
| top-1 / top-10 / top-100 share | 42.30% / 75.47% / 98.41% |
| head slope (Zipf-like s) | 2.52 |
| per-10 s epoch top-1 share, median | 41.25% |
| events per epoch, median | 292 |
| hourly churn of top-50, median / p90 | 0.3192090395480226 / 0.33333333333333337 |
| out-of-order fraction | 0.009676762720976236 (exact receive order (file, q)) |

![key_share](key_share.png)
![topk_share](topk_share.png)
![churn](churn.png)
![rate](rate.png)
