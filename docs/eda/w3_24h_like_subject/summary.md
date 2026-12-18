# EDA: w3_24h_like_subject.parquet

| metric | value |
|---|---|
| events | 21,705,646 |
| keys | 3,254,905 |
| duration | 24.0 h |
| mean rate | 251.2 events/s |
| top-1 / top-10 / top-100 share | 0.15% / 0.78% / 4.32% |
| head slope (Zipf-like s) | 0.54 |
| per-10 s epoch top-1 share, median | 0.39% |
| events per epoch, median | 2537 |
| hourly churn of top-50, median / p90 | 0.5504201680672269 / 0.7759710930442638 |
| out-of-order fraction | 0.0 (exact receive order (file, q)) |

![key_share](key_share.png)
![topk_share](topk_share.png)
![churn](churn.png)
![rate](rate.png)
