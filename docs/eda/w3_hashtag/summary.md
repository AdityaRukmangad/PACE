# EDA: w3_hashtag.parquet

| metric | value |
|---|---|
| events | 99,999 |
| keys | 35,932 |
| duration | 2.0 h |
| mean rate | 13.9 events/s |
| top-1 / top-10 / top-100 share | 0.69% / 4.78% / 17.61% |
| head slope (Zipf-like s) | 0.77 |
| per-10 s epoch top-1 share, median | 1.83% |
| events per epoch, median | 128 |
| hourly churn of top-50, median / p90 | 0.33791208791208793 / 0.4368131868131868 |
| out-of-order fraction | 0.0 (exact receive order (file, q)) |

![key_share](key_share.png)
![topk_share](topk_share.png)
![churn](churn.png)
![rate](rate.png)
