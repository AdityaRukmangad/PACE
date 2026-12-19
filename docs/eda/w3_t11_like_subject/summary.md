# EDA: w3_t11_like_subject.parquet

| metric | value |
|---|---|
| events | 3,398,713 |
| keys | 822,258 |
| duration | 3.5 h |
| mean rate | 269.8 events/s |
| top-1 / top-10 / top-100 share | 0.26% / 1.55% / 5.76% |
| head slope (Zipf-like s) | 0.59 |
| per-10 s epoch top-1 share, median | 0.38% |
| events per epoch, median | 2716 |
| hourly churn of top-50, median / p90 | 0.5809178743961353 / 0.6373873873873874 |
| out-of-order fraction | 0.0 (exact receive order (file, q)) |

![key_share](key_share.png)
![topk_share](topk_share.png)
![churn](churn.png)
![rate](rate.png)
