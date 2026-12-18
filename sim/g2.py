"""Gate G2 (spec §11): forecast MAE of the seasonal blend vs. the EWMA alone on the W1 tuning
segment (days 15-21). PASS if MAE(blend) <= 0.8 * MAE(EWMA).

Both forecasters see the same causal history (from ``--from-day``) and are scored on the same
epochs and keys; the error of an epoch is sum_k |forecast_k - count_k| over all keys either model
tracks, divided by the epoch total (so busy and quiet hours weigh alike).

    uv run python -m sim.g2 data/epochs/w1_nyc_zone_e60s.parquet
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np

from sim.data import load_epoch_counts
from sim.forecast import Forecaster

DAY = 86_400


def run(path: Path, from_day: int, score_day: int, to_day: int, rebin_s: int | None) -> dict:
    ec = load_epoch_counts(path, (from_day - 1) * DAY, (to_day) * DAY, rebin_s)
    t_score = int(ec.epoch_start[0]) + (score_day - from_day) * DAY * 1000
    models = {"blend": Forecaster(seasonal=True, quantile=False),
              "ewma": Forecaster(seasonal=False, quantile=False)}  # fmt: skip
    err: dict[str, list[float]] = {m: [] for m in models}
    for start, kidx, cnt in ec.epochs():
        actual = {ec.keys[i]: int(c) for i, c in zip(kidx, cnt, strict=True)}
        tot = sum(actual.values())
        preds = {m: f.forecast(start)[0] for m, f in models.items()}
        if start >= t_score and tot > 0 and all(preds.values()):
            keys = set().union(*preds.values())
            for m, p in preds.items():
                e = sum(abs(p.get(k, 0.0) - actual.get(k, 0)) for k in keys)
                err[m].append(e / tot)
        for f in models.values():
            f.observe(start, actual)
    mae = {m: float(np.mean(v)) for m, v in err.items()}
    ratio = mae["blend"] / mae["ewma"]
    return {"trace": ec.name, "epochs_scored": len(err["blend"]), "mae_blend": mae["blend"],
            "mae_ewma": mae["ewma"], "ratio": ratio, "threshold": 0.8,
            "gate": "PASS" if ratio <= 0.8 else "FAIL"}  # fmt: skip


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("epochs", type=Path)
    ap.add_argument("--from-day", type=int, default=8, help="first day of history (1-based)")
    ap.add_argument("--score-day", type=int, default=15, help="first scored day (tuning segment)")
    ap.add_argument("--to-day", type=int, default=21, help="last scored day")
    ap.add_argument("--rebin-s", type=int, nargs="*", default=[0])
    ap.add_argument("--out", type=Path, default=Path("docs/eda/g2_forecast.json"))
    a = ap.parse_args(argv)
    res = [run(a.epochs, a.from_day, a.score_day, a.to_day, r or None) for r in a.rebin_s]
    for r in res:
        print(json.dumps(r))
    a.out.write_text(json.dumps(res, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
