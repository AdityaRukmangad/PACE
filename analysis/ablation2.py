"""PACE-2 ablation on the fresh data (analysis only; configs abl2_w4/w3/w2, fixed before running).

Each variant removes one component of the frozen PACE-2 (C holder choice, D drain-aware planning,
E in-window escalation, P LPT placement, M pooled margin) or sets the setpoint back to 0.8.
Per dataset: mean and worst cell attainment, mean extra partials, and a paired Wilcoxon test of
each variant against PACE-2 over (cell, seed) runs.
"""

from __future__ import annotations

import glob
import json

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import wilcoxon

from analysis.figures import RES, TAB_MD, TAB_TEX, _save
from analysis.style import FULL_W, SLOTS, TEXT2, setup

EXPS = {"abl2_w4": "W4 (synthetic)", "abl2_w2": "W2 wiki", "abl2_w3": "W3 likes"}
ORDER = ["pace2", "pace2_noc", "pace2_nod", "pace2_noe", "pace2_nop", "pace2_nom", "pace2_b08",
         "pace"]  # fmt: skip
LABEL = {"pace2": "PACE-2 (frozen)", "pace2_noc": "− C holder choice",
         "pace2_nod": "− D drain-aware plan", "pace2_noe": "− E escalation",
         "pace2_nop": "− P LPT placement", "pace2_nom": "− M pooled margin",
         "pace2_b08": "setpoint β = 0.8", "pace": "PACE (original)"}  # fmt: skip
TAG = {"pace2_noc": "NoC", "pace2_nod": "NoD", "pace2_noe": "NoE", "pace2_nop": "NoP",
       "pace2_nom": "NoM", "pace2_b08": "Beta", "pace": "Orig", "pace2": "Full"}  # fmt: skip
TEX = {k: v.replace("−", "$-$").replace("β", "$\\beta$") for k, v in LABEL.items()}
DTAG = {"W4 (synthetic)": "Wfour", "W2 wiki": "Wtwo", "W3 likes": "Wthree"}


def load() -> pd.DataFrame | None:
    rows = []
    for exp, name in EXPS.items():
        for f in glob.glob(str(RES / exp / "rows" / "*.json")):
            for r in json.load(open(f)):
                rows.append({"data": name, "wl": r["workload"].split("_seed")[0], "P": r["P"],
                             "seed": r["seed"], "policy": r["policy"],
                             "att": r["slo_attainment"],
                             "fan": r["fanout_extra_mean"]})  # fmt: skip
    return pd.DataFrame(rows) if rows else None


def summarise(d: pd.DataFrame) -> pd.DataFrame:
    out = []
    for data, g in d.groupby("data"):
        cell = g.groupby(["wl", "P", "policy"], as_index=False)[["att", "fan"]].mean()
        piv = g.pivot_table(index=["wl", "P", "seed"], columns="policy", values=["att", "fan"])
        for pol in [p for p in ORDER if p in set(g.policy)]:
            c = cell[cell.policy == pol]
            row = {"data": data, "policy": pol, "att_mean": c.att.mean(), "att_min": c.att.min(),
                   "fan_mean": c.fan.mean(), "met": int((c.att >= 0.9).sum()),
                   "cells": len(c)}  # fmt: skip
            if pol != "pace2" and ("att", "pace2") in piv:
                for met in ("att", "fan"):
                    dd = (piv[(met, pol)] - piv[(met, "pace2")]).dropna()
                    row[f"d_{met}"] = dd.mean()
                    row[f"p_{met}"] = wilcoxon(dd).pvalue if (dd != 0).any() else 1.0
            out.append(row)
    return pd.DataFrame(out)


def write_table(s: pd.DataFrame):
    t = s.assign(pol=s.policy, policy=s.policy.map(LABEL))
    cols = ["data", "policy", "att_mean", "att_min", "met", "cells", "fan_mean", "d_att",
            "p_att", "d_fan", "p_fan"]  # fmt: skip
    TAB_MD.mkdir(parents=True, exist_ok=True)
    (TAB_MD / "abl2.md").write_text(
        "PACE-2 ablation on fresh data\n\n" + t[cols].to_markdown(index=False, floatfmt=".3g")
    )
    lines = ["\\begin{tabular}{@{}l" + "r" * 4 + "@{}}", "\\toprule",
             "Variant & Att.\\ mean & Att.\\ min & Met & Partials \\\\"]  # fmt: skip
    for data, g in t.groupby("data", sort=False):
        lines += ["\\midrule", f"\\multicolumn{{5}}{{@{{}}l}}{{\\emph{{{data}}}}} \\\\"]
        for r in g.itertuples():
            sig = "" if np.isnan(getattr(r, "p_att", np.nan)) or r.p_att >= 0.05 else "$^\\dagger$"
            lines.append(f"{TEX[r.pol]} & {r.att_mean:.3f}{sig} & {r.att_min:.2f} & "
                         f"{r.met}/{r.cells} & {r.fan_mean:.1f} \\\\")  # fmt: skip
    lines += ["\\bottomrule", "\\end{tabular}"]
    TAB_TEX.mkdir(parents=True, exist_ok=True)
    (TAB_TEX / "abl2_paper.tex").write_text("\n".join(lines) + "\n")


def figure(s: pd.DataFrame):
    setup()
    pols = [p for p in ORDER if p in set(s.policy)]
    fig, axs = plt.subplots(1, 2, figsize=(FULL_W * 0.8, 0.28 * len(pols) + 0.7), sharey=True)
    y = np.arange(len(pols))[::-1]
    marks = ["o", "s", "^"]
    for i, data in enumerate(d for d in EXPS.values() if d in set(s.data)):
        g = s[s.data == data].set_index("policy").reindex(pols)
        off = (i - 1) * 0.22
        axs[0].hlines(y + off, g.att_min, g.att_mean, color=SLOTS[i], lw=0.8)
        axs[0].scatter(g.att_mean, y + off, color=SLOTS[i], marker=marks[i], s=14, label=data,
                       zorder=3)  # fmt: skip
        axs[1].scatter(g.fan_mean, y + off, color=SLOTS[i], marker=marks[i], s=14, zorder=3)
    axs[0].axvline(0.9, color=TEXT2, lw=0.6, ls=":")
    axs[0].set_xlabel("SLO attainment (mean; line to worst cell)")
    axs[1].set_xlabel("extra partials / window (mean)")
    axs[1].set_xscale("symlog", linthresh=1)
    axs[1].set_xlim(0, 200)
    axs[0].set_yticks(y, labels=[LABEL[p] for p in pols])
    fig.legend(*axs[0].get_legend_handles_labels(), loc="lower center", ncol=3,
               bbox_to_anchor=(0.5, 1.0), fontsize=6.5)  # fmt: skip
    _save(fig, "abl2_pace2_fresh_w4synthetic_w2_w3")


def macros(m, s: pd.DataFrame):
    from analysis.numbers import pfmt

    for r in s.itertuples():
        t = f"Abltwo{DTAG[r.data]}{TAG[r.policy]}"
        m.add(f"{t}Att", f"{r.att_mean:.2f}", r.att_mean)
        m.add(f"{t}AttMin", f"{r.att_min:.2f}", r.att_min)
        m.add(f"{t}Fan", f"{r.fan_mean:.3g}", r.fan_mean)
        m.add(f"{t}Met", f"{r.met}/{r.cells}")
        if r.policy != "pace2" and not np.isnan(getattr(r, "d_att", np.nan)):
            m.add(f"{t}Datt", f"{r.d_att:+.3f}", r.d_att)
            m.add(f"{t}Patt", pfmt(r.p_att), r.p_att)
            m.add(f"{t}Dfan", f"{r.d_fan:+.3g}", r.d_fan)


def main():
    d = load()
    if d is None:
        print("no ablation rows yet")
        return None
    s = summarise(d)
    write_table(s)
    figure(s)
    print(s.round(3).to_string())
    return s


if __name__ == "__main__":
    main()
