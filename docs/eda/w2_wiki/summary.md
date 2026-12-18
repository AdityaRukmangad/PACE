# EDA: w2_wiki.parquet

| metric | value |
|---|---|
| events | 216,003 |
| keys | 278 |
| duration | 2.0 h |
| mean rate | 30.0 events/s |
| top-1 / top-10 / top-100 share | 43.68% / 79.29% / 99.02% |
| head slope (Zipf-like s) | 2.42 |
| per-10 s epoch top-1 share, median | 43.41% |
| events per epoch, median | 292 |
| hourly churn of top-50, median / p90 | 0.3460907599781301 / 0.3788955713504647 |
| out-of-order fraction | 0.008036925413072967 (exact receive order (file, q)) |

![key_share](key_share.png)
![topk_share](topk_share.png)
![churn](churn.png)
![rate](rate.png)
