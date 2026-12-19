"""T10: pace_adaptive tuning selection and paired test against PACE-2 (simulated).

Rules are fixed in docs/decisions.md (2026-12-19, T10) before any run:
  tuning   history/tune_t10_{w4,w2,w3} (10 cells): a margin is a candidate if its count of
           cells with attainment >= 0.9 is at least PACE-2's and its mean attainment is at
           least PACE-2's - 0.01; the fewest mean extra partials wins, within 1 % the larger
           margin; no candidate -> not adopted, m = 0.10 frozen anyway.
  test     t10_adaptive_w4 (new W4 seeds 6-8): paired per (cell, seed); Wilcoxon signed-rank
           over the 20 cell means (seeds averaged; windows are not replicates).
  real     t10_adaptive_real: exploratory reruns on reused evaluation traces.

    uv run python -m analysis.pace_adaptive
Writes analysis/tables/t10_tuning.md, t10_test.md, t10_real.md (those whose inputs exist) and
the aggregate web/public/data/t10_adaptive.csv (one row per set) used by RESULTS.md.
"""

from __future__ import annotations

import re
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

from analysis.scoring import TARGET, cell_winner

RES = Path("experiments/results")
TAB = Path("analysis/tables")
OUT_NAMES = {"t10_adaptive_w4": "t10_test.md", "t10_adaptive_real": "t10_real.md"}
MARGINS = {"adapt_m0": 0.0, "adapt_m05": 0.05, "adapt_m10": 0.10}


def _md(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    out = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    out += ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(out)


def _load(name: str) -> pd.DataFrame | None:
    f = RES / name / "summary.parquet"
    return pd.read_parquet(f) if f.exists() else None


def _cells(d: pd.DataFrame) -> pd.DataFrame:
    """Seed means per (workload variant, P, policy)."""
    key = ["workload", "P", "policy"]
    # a W4 trace name carries its generator seed: the cell is the trace without it
    d = d.assign(workload=d.workload.str.replace(r"_seed\d+", "", regex=True))
    if "cost_col" in d:  # a cost variant shares its workload name with the plain run
        cost = d.cost_col.fillna("").astype(str)
        d.loc[cost != "", "workload"] += "_cost_" + cost[cost != ""]
    return d.groupby(key, as_index=False).agg(
        att=("slo_attainment", "mean"), fan=("fanout_extra_mean", "mean"), n=("seed", "size")
    )


def select(tuning: pd.DataFrame) -> tuple[pd.DataFrame, str | None]:
    c = _cells(tuning)
    t = c.groupby("policy").agg(
        cells=("att", "size"),
        met=("att", lambda a: int((a >= TARGET).sum())),
        att_mean=("att", "mean"),
        fan_mean=("fan", "mean"),
    )
    base = t.loc["pace2"]
    cand = t.loc[[m for m in MARGINS if m in t.index]]
    cand = cand[(cand.met >= base.met) & (cand.att_mean >= base.att_mean - 0.01)]
    chosen = None
    if len(cand):
        best = cand.fan_mean.min()
        near = cand[cand.fan_mean <= best * 1.01 + 1e-12]
        chosen = max(near.index, key=lambda m: MARGINS[m])
    t["candidate"] = [p in cand.index for p in t.index]
    return t.reset_index(), chosen


def paired(test: pd.DataFrame, a: str = "pace_adaptive", b: str = "pace2"):
    c = _cells(test)
    w = c.pivot_table(index=["workload", "P"], columns="policy", values=["att", "fan"])
    d_att = w["att"][a] - w["att"][b]
    d_fan = w["fan"][a] - w["fan"][b]

    def wx(x):
        x = x[np.abs(x) > 1e-12]
        return float(wilcoxon(x).pvalue) if len(x) >= 6 else float("nan")

    head = {"adaptive": 0, "pace2": 0, "shared": 0}
    for (_wl, _p), g in c[c.policy.isin([a, b])].groupby(["workload", "P"]):
        win = cell_winner(g.set_index("policy")[["att", "fan"]])["winners"]
        head["shared" if len(win) > 1 else ("adaptive" if win == [a] else "pace2")] += 1
    summ = {
        "cells": int(len(w)),
        "seeds_per_cell": int(c.n.min()),
        "met_adaptive": int((w["att"][a] >= TARGET).sum()),
        "met_pace2": int((w["att"][b] >= TARGET).sum()),
        "att_mean_adaptive": float(w["att"][a].mean()),
        "att_mean_pace2": float(w["att"][b].mean()),
        "fan_mean_adaptive": float(w["fan"][a].mean()),
        "fan_mean_pace2": float(w["fan"][b].mean()),
        "d_att_median": float(d_att.median()),
        "d_att_min": float(d_att.min()),
        "d_att_max": float(d_att.max()),
        "d_fan_median": float(d_fan.median()),
        "d_fan_min": float(d_fan.min()),
        "d_fan_max": float(d_fan.max()),
        "nonzero_att": int((np.abs(d_att) > 1e-12).sum()),
        "nonzero_fan": int((np.abs(d_fan) > 1e-12).sum()),
        "wilcoxon_p_att": wx(d_att.to_numpy()),
        "wilcoxon_p_fan": wx(d_fan.to_numpy()),
        **{f"head_{k}": v for k, v in head.items()},
    }
    per = pd.DataFrame({"att_adaptive": w["att"][a], "att_pace2": w["att"][b],
                        "fan_adaptive": w["fan"][a], "fan_pace2": w["fan"][b]})  # fmt: skip
    return summ, per.reset_index()


def _short(wl: str) -> str:
    m = re.search(r"zipf_s([\d.]+)_", wl)
    return f"W4 s={m.group(1)}" if m else wl.replace("_e10s", "")


def main() -> None:
    TAB.mkdir(parents=True, exist_ok=True)
    tun = [d for n in ("tune_t10_w4", "tune_t10_w2", "tune_t10_w3") if (d := _load(n)) is not None]
    if len(tun) == 3:
        t, chosen = select(pd.concat(tun))
        t = t.round(4)
        (TAB / "t10_tuning.md").write_text(
            "# T10 tuning (tuning data only; rule in docs/decisions.md)\n\n" + _md(t)
            + f"\n\nSelected: **{chosen or 'none (not adopted; m = 0.10 frozen)'}**\n",
            encoding="utf-8",
        )  # fmt: skip
        print(t.to_string(), "\nselected:", chosen)
    sets = {
        "t10_adaptive_w4": "T10 test: new W4 seeds 6-8 (SIMULATED, synthetic)",
        "t10_adaptive_real": "T10 exploratory: reused real traces (SIMULATED)",
    }
    rows = []
    for name, title in sets.items():
        d = _load(name)
        if d is None:
            continue
        s, per = paired(d)
        rows.append({"set": name, **s})
        per["workload"] = per.workload.map(_short)
        per = per.round(4)
        txt = (
            f"# {title}\n\n"
            + _md(pd.DataFrame([s]).T.reset_index().set_axis(["metric", "value"], axis=1).round(4))
            + "\n\nPer cell (seed means):\n\n"
            + _md(per)
        )
        (TAB / OUT_NAMES[name]).write_text(txt + "\n", encoding="utf-8")
        print(name, s)
    if rows:
        pd.DataFrame(rows).round(6).to_csv("web/public/data/t10_adaptive.csv", index=False)


if __name__ == "__main__":
    main()
