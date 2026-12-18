"""W4 synthetic epoch counts straight from the generator's model (no trace file).

Aggregating a W4 trace (ingest/zipf_gen.py) into epochs gives, per epoch, a multinomial draw of
the epoch's events over the Zipf ranks, mapped to key ids by the same drift mapping. This module
draws those per-epoch counts directly, which is what the simulator consumes, so sweeps need no
40M-event trace per point. Everything here is synthetic and named so (rule 5).

Extra drift mode ``daily`` (stand-in for W1's periodicity until W1 is available): the hot-set
mapping changes every ``drift_period_s`` but repeats every 24 h, so the seasonal forecaster can
learn it. Costs per key come from ``zipf_gen.per_key_cost`` (lognormal, mean 1, CV cost_cv).
"""

from __future__ import annotations

import dataclasses

import numpy as np

from ingest.zipf_gen import ZipfConfig, _Mapping, _rngs, per_key_cost, zipf_probs
from sim.data import EpochCounts

DAY_S = 86_400


def synth_epochs(cfg: ZipfConfig, epoch_s: int = 10, daily: bool = False) -> EpochCounts:
    rngs = _rngs(cfg)
    probs = zipf_probs(cfg.s, cfg.n_keys)
    mapping = _Mapping(dataclasses.replace(cfg, drift_mode="shuffle") if daily else cfg,
                       rngs["perms"])  # fmt: skip
    n_ep = int(cfg.duration_s // epoch_s)
    per_day = int(DAY_S // cfg.drift_period_s) if daily and cfg.drift_period_s else 1
    starts, offs, kidx, cnt = [], [0], [], []
    for e in range(n_ep):
        t_s = e * epoch_s
        n = (int(round(cfg.rate * epoch_s)) if cfg.arrivals == "constant"
             else int(rngs["arrivals"].poisson(cfg.rate * epoch_s)))  # fmt: skip
        c = rngs["ranks"].multinomial(n, probs)
        nz = np.flatnonzero(c)
        period = int(t_s // cfg.drift_period_s) if cfg.drift_period_s else 0
        if daily:
            period %= per_day
        keys = mapping.keys_for(period, nz)
        order = np.argsort(-c[nz], kind="stable")
        starts.append(cfg.start_ms + t_s * 1000)
        kidx.append(keys[order])
        cnt.append(c[nz][order])
        offs.append(offs[-1] + nz.size)
    name = cfg.default_name().removesuffix(".parquet")
    if daily:
        name = name.replace(cfg.drift_mode, "daily")
    return EpochCounts(
        name=f"{name}_e{epoch_s}s",
        synthetic=True,
        keys=[str(i) for i in range(cfg.n_keys)],
        epoch_start=np.asarray(starts, dtype=np.int64),
        offsets=np.asarray(offs, dtype=np.int64),
        key_idx=np.concatenate(kidx).astype(np.int64),
        count=np.concatenate(cnt).astype(np.int64),
    )


def synth_cost(cfg: ZipfConfig) -> np.ndarray:
    """True per-key cost aligned with ``synth_epochs(...).keys`` (key i has id i)."""
    return per_key_cost(cfg)
