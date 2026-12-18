# EDA: w1_nyc_zone.parquet

| metric | value |
|---|---|
| events | 39,110,999 |
| keys | 261 |
| duration | 1416.0 h |
| mean rate | 7.7 events/s |
| top-1 / top-10 / top-100 share | 1.57% / 11.91% / 69.83% |
| head slope (Zipf-like s) | 1.09 |
| per-60 s epoch top-1 share, median | 2.64% |
| events per epoch, median | 493 |
| hourly churn of top-50, median / p90 | 0.24561403508771928 / 0.360655737704918 |
| out-of-order fraction | 0.9993897880235685 (source file row order (TLC files are not arrival-ordered; indicative only)) |

![key_share](key_share.png)
![topk_share](topk_share.png)
![churn](churn.png)
![rate](rate.png)
