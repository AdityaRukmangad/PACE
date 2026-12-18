# EDA: w2_fresh_wiki.parquet

| metric | value |
|---|---|
| events | 3,485,866 |
| keys | 580 |
| duration | 24.0 h |
| mean rate | 40.3 events/s |
| top-1 / top-10 / top-100 share | 44.71% / 82.96% / 99.08% |
| head slope (Zipf-like s) | 2.83 |
| per-10 s epoch top-1 share, median | 44.62% |
| events per epoch, median | 393 |
| hourly churn of top-50, median / p90 | 0.30508474576271183 / 0.360655737704918 |
| out-of-order fraction | 0.9989939372310926 (exact receive order (file, q)) |

![key_share](key_share.png)
![topk_share](topk_share.png)
![churn](churn.png)
![rate](rate.png)
