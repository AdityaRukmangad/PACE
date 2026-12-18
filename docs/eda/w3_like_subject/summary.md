# EDA: w3_like_subject.parquet

| metric | value |
|---|---|
| events | 1,197,879 |
| keys | 400,916 |
| duration | 2.0 h |
| mean rate | 166.4 events/s |
| top-1 / top-10 / top-100 share | 0.11% / 0.86% / 4.26% |
| head slope (Zipf-like s) | 0.51 |
| per-10 s epoch top-1 share, median | 0.25% |
| events per epoch, median | 1659 |
| hourly churn of top-50, median / p90 | 0.4724813432835821 / 0.5004664179104478 |
| out-of-order fraction | 0.0 (exact receive order (file, q)) |

![key_share](key_share.png)
![topk_share](topk_share.png)
![churn](churn.png)
![rate](rate.png)
