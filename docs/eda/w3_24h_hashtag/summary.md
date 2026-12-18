# EDA: w3_24h_hashtag.parquet

| metric | value |
|---|---|
| events | 1,232,602 |
| keys | 244,310 |
| duration | 24.0 h |
| mean rate | 14.3 events/s |
| top-1 / top-10 / top-100 share | 0.52% / 4.28% / 15.05% |
| head slope (Zipf-like s) | 0.72 |
| per-10 s epoch top-1 share, median | 1.94% |
| events per epoch, median | 132 |
| hourly churn of top-50, median / p90 | 0.4371184371184371 / 0.5443307757885762 |
| out-of-order fraction | 0.0 (exact receive order (file, q)) |

![key_share](key_share.png)
![topk_share](topk_share.png)
![churn](churn.png)
![rate](rate.png)
