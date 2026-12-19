# EDA: w2_t11_wiki_title.parquet

| metric | value |
|---|---|
| events | 383,186 |
| keys | 212,362 |
| duration | 3.5 h |
| mean rate | 30.4 events/s |
| top-1 / top-10 / top-100 share | 4.00% / 7.92% / 15.80% |
| head slope (Zipf-like s) | 0.90 |
| per-10 s epoch top-1 share, median | 4.33% |
| events per epoch, median | 292 |
| hourly churn of top-50, median / p90 | 0.6754385964912282 / 0.7078272604588394 |
| out-of-order fraction | 0.009676762720976236 (exact receive order (file, q)) |

![key_share](key_share.png)
![topk_share](topk_share.png)
![churn](churn.png)
![rate](rate.png)
