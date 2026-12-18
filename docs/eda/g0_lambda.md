# Gate G0: simulated imbalance

**G0: NOT EVALUATED (no non-synthetic trace in the input)**

λ per epoch = max/mean worker load (counts). Floor = λ under uniformly random routing of the same events. Traces marked synthetic are W4 (generated). D-Choices is provisional (docs/baseline_notes.md).

| trace                                                                              | policy   |   P |   lambda_median |   lambda_p95 |   lambda_wmean |   lambda_trace |   lambda_floor_median |   fanout_mean |   events_per_worker_median |
|:-----------------------------------------------------------------------------------|:---------|----:|----------------:|-------------:|---------------:|---------------:|----------------------:|--------------:|---------------------------:|
| w4_synthetic_zipf_s1_n100000_r2000_d21600_constant_drift3600shuffle_cv0_seed1_e10s | hash     |   8 |            1.59 |         1.71 |           1.59 |           1.16 |                  1.03 |       7497.61 |                    2500.00 |
| w4_synthetic_zipf_s1_n100000_r2000_d21600_constant_drift3600shuffle_cv0_seed1_e10s | shuffle  |   8 |            1.00 |         1.00 |           1.00 |           1.00 |                  1.03 |      10923.26 |                    2500.00 |
| w4_synthetic_zipf_s1_n100000_r2000_d21600_constant_drift3600shuffle_cv0_seed1_e10s | pkg      |   8 |            1.00 |         1.01 |           1.00 |           1.00 |                  1.03 |       8324.39 |                    2500.00 |
| w4_synthetic_zipf_s1_n100000_r2000_d21600_constant_drift3600shuffle_cv0_seed1_e10s | dchoices |   8 |            1.00 |         1.01 |           1.00 |           1.00 |                  1.03 |       8324.39 |                    2500.00 |
| w4_synthetic_zipf_s1_n100000_r2000_d21600_constant_drift3600shuffle_cv0_seed1_e10s | hash     |  16 |            2.25 |         2.51 |           2.26 |           1.32 |                  1.05 |       7497.61 |                    1250.00 |
| w4_synthetic_zipf_s1_n100000_r2000_d21600_constant_drift3600shuffle_cv0_seed1_e10s | shuffle  |  16 |            1.00 |         1.00 |           1.00 |           1.00 |                  1.05 |      12065.90 |                    1250.00 |
| w4_synthetic_zipf_s1_n100000_r2000_d21600_constant_drift3600shuffle_cv0_seed1_e10s | pkg      |  16 |            1.01 |         1.44 |           1.14 |           1.00 |                  1.05 |       8291.41 |                    1250.00 |
| w4_synthetic_zipf_s1_n100000_r2000_d21600_constant_drift3600shuffle_cv0_seed1_e10s | dchoices |  16 |            1.01 |         1.44 |           1.14 |           1.00 |                  1.05 |       8291.41 |                    1250.00 |
| w4_synthetic_zipf_s1_n100000_r2000_d21600_constant_drift3600shuffle_cv0_seed1_e10s | hash     |  32 |            3.45 |         4.36 |           3.56 |           1.70 |                  1.08 |       7497.61 |                     625.00 |
| w4_synthetic_zipf_s1_n100000_r2000_d21600_constant_drift3600shuffle_cv0_seed1_e10s | shuffle  |  32 |            1.01 |         1.01 |           1.01 |           1.00 |                  1.08 |      13204.79 |                     625.00 |
| w4_synthetic_zipf_s1_n100000_r2000_d21600_constant_drift3600shuffle_cv0_seed1_e10s | pkg      |  32 |            1.46 |         2.75 |           1.84 |           1.06 |                  1.08 |       8119.47 |                     625.00 |
| w4_synthetic_zipf_s1_n100000_r2000_d21600_constant_drift3600shuffle_cv0_seed1_e10s | dchoices |  32 |            1.40 |         2.70 |           1.57 |           1.06 |                  1.08 |       8147.31 |                     625.00 |
| w4_synthetic_zipf_s1_n100000_r2000_d21600_constant_drift3600shuffle_cv0_seed1_e10s | hash     |  64 |            6.01 |         7.84 |           6.29 |           2.21 |                  1.13 |       7497.61 |                     312.50 |
| w4_synthetic_zipf_s1_n100000_r2000_d21600_constant_drift3600shuffle_cv0_seed1_e10s | shuffle  |  64 |            1.02 |         1.02 |           1.02 |           1.00 |                  1.13 |      14335.55 |                     312.50 |
| w4_synthetic_zipf_s1_n100000_r2000_d21600_constant_drift3600shuffle_cv0_seed1_e10s | pkg      |  64 |            2.74 |         5.41 |           3.23 |           1.32 |                  1.13 |       7954.66 |                     312.50 |
| w4_synthetic_zipf_s1_n100000_r2000_d21600_constant_drift3600shuffle_cv0_seed1_e10s | dchoices |  64 |            2.64 |         2.91 |           2.26 |           1.32 |                  1.13 |       8066.06 |                     312.50 |
