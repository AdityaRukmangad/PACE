"""T11 new-tier comparison: scoring, paired statistics against PACE-2, drift recovery (SIMULATED).

Protocol fixed in docs/decisions.md (2026-12-19, T11) before the runs. Groups are reported
separately and never pooled: synthetic W4 (new seeds 9-13), W1 (new days), W2/W3 (recorded
2026-12-19 in this project, never used before). A cell is (variant, P, SLO factor); policies
enter with seed means. pace_adaptive is exploratory: it is in the paired table, not the tally.

    uv run python -m analysis.t11
Writes analysis/tables/t11_<group>.md, web/public/data/t11_{tally,paired,drift}.csv and the figure
paper/figures/t11_drift_recovery_w4synthetic.{pdf,png}.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

from analysis.scoring import score_cells, tally

RES = Path("experiments/results")
TAB = Path("analysis/tables")
DATA = Path("web/public/data")
GROUPS = {
    "synthetic": ("W4 synthetic, new seeds", ["t11_w4_skew", "t11_w4_cost", "t11_w4_slo"]),
    "w1": ("W1 NYC, new days 45/51/57", ["t11_w1"]),
    "w23": ("W2/W3, recorded 2026-12-19", ["t11_w23"]),
}
EXPLORATORY = {"pace_adaptive"}
CELL = ["exp", "variant", "P", "slo"]
BOOT, BOOT_SEED = 10_000, 11


def variant(wl: str) -> str:
    m = re.search(r"zipf_s([\d.]+)_.*_cv([\d.]+)_seed", wl)
    if m:
        return f"s={m.group(1)}" + ("" if float(m.group(2)) == 0 else f", cost CV {m.group(2)}")
    return re.sub(r"_e(10|60)s.*$", "", wl) + (
        "" if "from" not in wl else " " + re.sub(r".*_from(\d+)s.*", r"@\1", wl)
    )


def load(names: list[str]) -> pd.DataFrame | None:
    parts = []
    for n in names:
        f = RES / n / "summary.parquet"
        if f.exists():
            parts.append(pd.read_parquet(f).assign(exp=n))
    if not parts:
        return None
    d = pd.concat(parts, ignore_index=True)
    d["variant"] = d.workload.map(variant)
    if "cost_col" in d:  # the cost variant shares its workload name with the plain run
        cost = d.cost_col.fillna("").astype(str)
        d.loc[cost != "", "variant"] += ", cost " + cost[cost != ""]
    d["slo"] = d.ev_slo_factor
    return d


def cells(d: pd.DataFrame) -> pd.DataFrame:
    return d.groupby([*CELL, "policy"], as_index=False).agg(
        att=("slo_attainment", "mean"), fan=("fanout_extra_mean", "mean"), seeds=("seed", "size")
    )


def _boot_ci(x: np.ndarray) -> tuple[float, float]:
    if len(x) < 2:
        return (float("nan"), float("nan"))
    rng = np.random.default_rng(BOOT_SEED)
    means = rng.choice(x, size=(BOOT, len(x)), replace=True).mean(axis=1)
    return float(np.quantile(means, 0.025)), float(np.quantile(means, 0.975))


def _wilcoxon(x: np.ndarray) -> float:
    x = x[np.abs(x) > 1e-12]
    return float(wilcoxon(x).pvalue) if len(x) >= 6 else float("nan")


def paired(m: pd.DataFrame, ref: str = "pace2") -> pd.DataFrame:
    """Per policy: differences (policy - PACE-2) over cells, mean with bootstrap CI."""
    w = m.pivot_table(index=CELL, columns="policy", values=["att", "fan"])
    rows = []
    for p in sorted(set(m.policy) - {ref, "local_global"}):
        for metric in ("att", "fan"):
            x = (w[metric][p] - w[metric][ref]).dropna().to_numpy()
            lo, hi = _boot_ci(x)
            rows.append({"policy": p, "metric": metric, "cells": len(x),
                         "mean_diff": x.mean(), "ci_lo": lo, "ci_hi": hi,
                         "median_diff": float(np.median(x)),
                         "nonzero": int((np.abs(x) > 1e-12).sum()),
                         "wilcoxon_p": _wilcoxon(x)})  # fmt: skip
    return pd.DataFrame(rows)


def _md(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    out = ["| " + " | ".join(map(str, cols)) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(out)


def drift_recovery() -> None:
    """Per-window p99 / T after each hot-set change (W4 s = 1.2, skew grid), median over seeds
    and the two scored changes, for P = 8 and 32."""
    import matplotlib.pyplot as plt

    from analysis.figures import _save
    from analysis.style import COL_W, LINESTYLE, setup, style

    d = load(["t11_w4_skew"])
    if d is None:
        return
    setup()
    pols = ["hash", "shuffle", "checkco", "pace", "pace2"]
    rec = []
    fig, axes = plt.subplots(1, 2, figsize=(COL_W, 2.1), sharey=True)
    for ax, p in zip(axes, (8, 32), strict=True):
        sel = d[(d.variant == "s=1.2") & (d.P == p) & d.policy.isin(pols)]
        for pol in pols:
            curves = []
            for _, r in sel[sel.policy == pol].iterrows():
                f = next((RES / "t11_w4_skew" / "epochs").glob(f"{r.run}*.parquet"), None)
                if f is None:
                    continue
                e = pd.read_parquet(f)
                t = (e.start - e.start.iloc[0]) / 1000
                for drift in (1800, 3600):
                    seg = e[(t >= drift - 120) & (t < drift + 600)]
                    curves.append((seg.p99 / r.t_slo).to_numpy())
            if not curves:
                continue
            n = min(len(c) for c in curves)
            y = np.median(np.array([c[:n] for c in curves]), axis=0)
            x = np.arange(n) * 10 - 120
            above = y[x >= 0] > 1.0
            rec.append({"P": p, "policy": pol, "curves": len(curves),
                        "windows_above_T_after_change": int(above.sum()),
                        "peak_p99_over_T": round(float(y[x >= 0].max()), 2)})  # fmt: skip
            lab, col, mk = style(pol)
            ax.plot(x, y, color=col, lw=1.0, ls=LINESTYLE.get(pol, "-"), label=lab,
                    marker=mk, markevery=12, ms=3)  # fmt: skip
        ax.axhline(1.0, color="#666666", lw=0.6, ls=":")
        ax.axvline(0, color="#666666", lw=0.6)
        ax.set_yscale("log")
        ax.set_title(f"P = {p}")
        ax.set_xlabel("s since hot-set change")
    axes[0].set_ylabel("window p99 / T")
    h, lab = axes[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="lower center", frameon=False, ncol=5, fontsize=6)
    fig.tight_layout(rect=(0, 0.1, 1, 1))
    _save(fig, "t11_drift_recovery_w4synthetic")
    pd.DataFrame(rec).to_csv(DATA / "t11_drift.csv", index=False)
    (TAB / "t11_drift.md").write_text(
        "# T11 post-drift recovery, W4 synthetic s = 1.2 (SIMULATED)\n\n"
        "Median over seeds 9-13 and the two scored hot-set changes (1800 s, 3600 s) of the "
        "10 s window p99 / T, first 600 s after the change.\n\n" + _md(pd.DataFrame(rec)) + "\n",
        encoding="utf-8",
    )


def main() -> None:
    TAB.mkdir(parents=True, exist_ok=True)
    all_tally, all_paired = [], []
    for g, (title, names) in GROUPS.items():
        d = load(names)
        if d is None:
            continue
        m = cells(d)
        scored = m[~m.policy.isin(EXPLORATORY)]
        w = score_cells(scored, CELL)
        t = tally(w, scored).reset_index(names="policy")
        pr = paired(m)
        all_tally.append(t.assign(group=g))
        all_paired.append(pr.assign(group=g))
        seeds = f"{int(m.seeds.min())}–{int(m.seeds.max())}"
        txt = [f"# T11 new tier: {title} (SIMULATED)", "",
               f"{len(w)} cells, seeds per cell {seeds}. Scoring rule with the declared tie rule; "
               "pace_adaptive exploratory (paired table only).", "", "## Tally", "",
               _md(t.round(4)), "", "## Paired against PACE-2 (policy − PACE-2, over cells)", "",
               _md(pr.round(4)), "", "## Cell winners", "",
               _md(w[[*CELL, "winner", "met"]]), ""]  # fmt: skip
        (TAB / f"t11_{g}.md").write_text("\n".join(txt), encoding="utf-8")
        print(g, len(w), "cells\n", t.round(3).to_string())
    if all_tally:
        pd.concat(all_tally).round(6).to_csv(DATA / "t11_tally.csv", index=False)
        pd.concat(all_paired).round(6).to_csv(DATA / "t11_paired.csv", index=False)
    drift_recovery()


if __name__ == "__main__":
    main()
