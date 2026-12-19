PACE-2 ablation on fresh data

| data           | policy               |   att_mean |   att_min |   met |   cells |   fan_mean |     d_att |      p_att |   d_fan |     p_fan |
|:---------------|:---------------------|-----------:|----------:|------:|--------:|-----------:|----------:|-----------:|--------:|----------:|
| W4 (synthetic) | PACE-2 (frozen)      |      0.938 |     0.914 |    10 |      10 |       18.6 | nan       | nan        | nan     | nan       |
| W4 (synthetic) | − C holder choice    |      0.908 |     0.851 |     7 |      10 |       30.4 |  -0.0265  |   0.0118   |   9.95  |   0.0844  |
| W4 (synthetic) | − D drain-aware plan |      0.937 |     0.896 |     9 |      10 |       18.5 |  -0.00389 |   0.379    |  -0.171 |   0.133   |
| W4 (synthetic) | − E escalation       |      0.914 |     0.863 |     7 |      10 |       27.1 |  -0.0226  |   0.00965  |   7.46  |   0.015   |
| W4 (synthetic) | − P LPT placement    |      0.868 |     0.844 |     0 |       9 |       16.8 |  -0.072   |   0.000122 |   6.02  |   0.00222 |
| W4 (synthetic) | − M pooled margin    |      0.943 |     0.922 |     9 |       9 |       15.3 |   0.00694 |   0.187    |   3.59  |   0.00222 |
| W4 (synthetic) | setpoint β = 0.8     |      0.952 |     0.931 |     9 |       9 |       24.2 |   0.0161  |   0.023    |  11.7   |   0.00222 |
| W4 (synthetic) | PACE (original)      |      0.927 |     0.853 |     9 |      10 |       59   |  -0.00833 |   0.266    |  33.2   |   6.1e-05 |