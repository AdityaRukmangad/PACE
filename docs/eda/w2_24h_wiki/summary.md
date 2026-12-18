# EDA: w2_24h_wiki.parquet

| metric | value |
|---|---|
| events | 3,041,812 |
| keys | 625 |
| duration | 24.0 h |
| mean rate | 35.2 events/s |
| top-1 / top-10 / top-100 share | 43.54% / 82.13% / 98.74% |
| head slope (Zipf-like s) | 2.86 |
| per-10 s epoch top-1 share, median | 42.61% |
| events per epoch, median | 340 |
| hourly churn of top-50, median / p90 | 0.27586206896551724 / 0.33333333333333337 |
| out-of-order fraction | 0.9991600401339727 (exact receive order (file, q)) |

![key_share](key_share.png)
![topk_share](topk_share.png)
![churn](churn.png)
![rate](rate.png)
