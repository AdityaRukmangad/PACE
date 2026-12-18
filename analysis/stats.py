"""Statistics for the study: CIs over seeds, paired tests PACE vs baselines (Wilcoxon signed-rank,
Holm correction across baselines, Cliff's δ as effect size)."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats

PAIR_COLS = ["workload", "P", "seed", "ev_load", "ev_slo_factor"]


def ci95(x) -> tuple[float, float, float]:
    """Mean and t-based 95 % CI half-width over independent seeds."""
    x = np.asarray(x, dtype=float)
    x = x[~np.isnan(x)]
    if x.size == 0:
        return np.nan, np.nan, 0
    if x.size == 1:
        return float(x[0]), np.nan, 1
    h = stats.t.ppf(0.975, x.size - 1) * x.std(ddof=1) / np.sqrt(x.size)
    return float(x.mean()), float(h), int(x.size)


def cliffs_delta(a, b) -> float:
    a, b = np.asarray(a, float), np.asarray(b, float)
    if a.size == 0 or b.size == 0:
        return np.nan
    gt = (a[:, None] > b[None, :]).sum()
    lt = (a[:, None] < b[None, :]).sum()
    return float((gt - lt) / (a.size * b.size))


def holm(p: pd.Series) -> pd.Series:
    order = p.sort_values().index
    m = len(p)
    adj, running = {}, 0.0
    for i, idx in enumerate(order):
        running = max(running, min(1.0, (m - i) * p[idx]))
        adj[idx] = running
    return pd.Series(adj)[p.index]


def paired_vs(df: pd.DataFrame, metric: str, ours: str = "pace", higher_better=True):
    """PACE vs every other policy over matched runs (same workload, P, seed, load, SLO)."""
    cols = [c for c in PAIR_COLS if c in df]
    wide = df.pivot_table(index=cols, columns="policy", values=metric, aggfunc="first")
    rows = []
    for b in wide.columns:
        if b == ours or ours not in wide:
            continue
        d = wide[[ours, b]].dropna()
        if len(d) < 2:
            continue
        diff = d[ours] - d[b]
        if (diff == 0).all():
            p = 1.0
        else:
            p = stats.wilcoxon(d[ours], d[b], zero_method="zsplit").pvalue
        sign = 1 if higher_better else -1
        rows.append({"baseline": b, "n": len(d), "mean_diff": float(diff.mean()),
                     "wins": int((sign * diff > 0).sum()), "losses": int((sign * diff < 0).sum()),
                     "p": float(p), "cliffs_delta": cliffs_delta(d[ours], d[b])})  # fmt: skip
    out = pd.DataFrame(rows)
    if len(out):
        out["p_holm"] = holm(out.set_index("baseline")["p"]).to_numpy()
    return out
