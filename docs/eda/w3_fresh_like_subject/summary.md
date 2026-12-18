# EDA: w3_fresh_like_subject.parquet

| metric | value |
|---|---|
| events | 5,583,528 |
| keys | 1,174,753 |
| duration | 5.7 h |
| mean rate | 274.5 events/s |
| top-1 / top-10 / top-100 share | 0.14% / 1.01% / 4.71% |
| head slope (Zipf-like s) | 0.55 |
| per-10 s epoch top-1 share, median | 0.32% |
| events per epoch, median | 2872 |
| hourly churn of top-50, median / p90 | 0.6486486486486487 / 0.6927546138072453 |
| out-of-order fraction | 0.0 (exact receive order (file, q)) |

![key_share](key_share.png)
![topk_share](topk_share.png)
![churn](churn.png)
![rate](rate.png)
