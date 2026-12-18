# EDA: w1_nyc_od.parquet

| metric | value |
|---|---|
| events | 39,110,999 |
| keys | 60,904 |
| duration | 1416.0 h |
| mean rate | 7.7 events/s |
| top-1 / top-10 / top-100 share | 0.43% / 2.19% / 9.43% |
| head slope (Zipf-like s) | 0.45 |
| per-60 s epoch top-1 share, median | 0.78% |
| events per epoch, median | 493 |
| hourly churn of top-50, median / p90 | 0.5294117647058824 / 0.717948717948718 |
| out-of-order fraction | 0.9993897880235685 (source file row order (TLC files are not arrival-ordered; indicative only)) |

![key_share](key_share.png)
![topk_share](topk_share.png)
![churn](churn.png)
![rate](rate.png)
