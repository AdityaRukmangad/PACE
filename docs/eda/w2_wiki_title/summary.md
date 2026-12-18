# EDA: w2_wiki_title.parquet

| metric | value |
|---|---|
| events | 216,003 |
| keys | 134,664 |
| duration | 2.0 h |
| mean rate | 30.0 events/s |
| top-1 / top-10 / top-100 share | 4.08% / 8.88% / 18.07% |
| head slope (Zipf-like s) | 0.94 |
| per-10 s epoch top-1 share, median | 4.58% |
| events per epoch, median | 292 |
| hourly churn of top-50, median / p90 | 0.5184372256365233 / 0.5272168568920106 |
| out-of-order fraction | 0.008036925413072967 (exact receive order (file, q)) |

![key_share](key_share.png)
![topk_share](topk_share.png)
![churn](churn.png)
![rate](rate.png)
