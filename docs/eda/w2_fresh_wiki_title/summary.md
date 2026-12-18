# EDA: w2_fresh_wiki_title.parquet

| metric | value |
|---|---|
| events | 3,485,866 |
| keys | 1,688,690 |
| duration | 24.0 h |
| mean rate | 40.3 events/s |
| top-1 / top-10 / top-100 share | 3.01% / 12.22% / 21.77% |
| head slope (Zipf-like s) | 1.11 |
| per-10 s epoch top-1 share, median | 3.66% |
| events per epoch, median | 393 |
| hourly churn of top-50, median / p90 | 0.48484848484848486 / 0.6411411411411412 |
| out-of-order fraction | 0.9989939372310926 (exact receive order (file, q)) |

![key_share](key_share.png)
![topk_share](topk_share.png)
![churn](churn.png)
![rate](rate.png)
