# EDA: w4_synthetic_zipf_s1_n100000_r2000_d21600_constant_drift3600shuffle_cv0_seed1.parquet (SYNTHETIC)

| metric | value |
|---|---|
| events | 43,200,000 |
| keys | 100,000 |
| duration | 6.0 h |
| mean rate | 2000.0 events/s |
| top-1 / top-10 / top-100 share | 1.38% / 11.03% / 28.35% |
| head slope (Zipf-like s) | 0.95 |
| per-10 s epoch top-1 share, median | 8.27% |
| events per epoch, median | 20000 |
| hourly churn of top-50, median / p90 | 1.0 / 1.0 |
| out-of-order fraction | n/a (n/a) |

![key_share](key_share.png)
![topk_share](topk_share.png)
![churn](churn.png)
![rate](rate.png)
