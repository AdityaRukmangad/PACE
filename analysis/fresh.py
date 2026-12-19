"""Fresh-data evaluation of the frozen PACE-2: per-cell winners under the pre-registered rule.

Rule (docs/decisions.md, fixed before any fresh run): per (workload, P) cell, averaged over
seeds, the winner is the policy with the fewest extra partials among those with attainment
>= 0.9; local-global (B2, an upper bound) is excluded; if no policy reaches 0.9 the cell goes
to the highest attainment. Also reported: Pareto-optimal counts (attainment up, partials down)
and mean attainment. Reads the per-task row files, so it also works on a partial run.
"""

from __future__ import annotations

import glob
import json
import re

import pandas as pd

from analysis.figures import RES, TAB_MD, TAB_TEX
import matplotlib.pyplot as plt

from analysis.style import FULL_W, TEXT2, setup, style

FRESH = {"fresh_w2": "W2 wiki", "fresh_w3": "W3 likes", "fresh_w4_grid": "W4 (synthetic)",
         "fresh_w1": "W1 taxi"}  # fmt: skip
TARGET = 0.9
EXCLUDED = {"local_global"}


def _label(exp: str, wl: str, cost: str | None) -> str:
    wl = re.sub(r"_seed\d+", "", wl)
    m = re.search(r"zipf_s([0-9.]+)", wl)
    if m:
        return f"s={m.group(1)}"
    wl = re.sub(r"_e10s.*|_e60s.*", "", wl)
    for a, b in [("w2_fresh_wiki_title", "title"), ("w2_fresh_wiki", "wiki"),
                 ("w3_fresh_like_subject", "like"), ("w1_", "")]:  # fmt: skip
        wl = wl.replace(a, b)
    return wl + (f"/{cost}" if cost else "")


def load() -> pd.DataFrame | None:
    rows = []
    for exp, name in FRESH.items():
        for f in glob.glob(str(RES / exp / "rows" / "*.json")):
            for r in json.load(open(f)):
                cost = r.get("cost_col") if r.get("cost_model") not in (None, "uniform") else None
                rows.append({"exp": name, "cell": _label(exp, r["workload"], cost),
                             "P": r["P"], "policy": r["policy"], "seed": r["seed"],
                             "att": r["slo_attainment"],
                             "fan": r["fanout_extra_mean"]})  # fmt: skip
    if not rows:
        return None
    d = pd.DataFrame(rows)
    d = d[~d.policy.isin(EXCLUDED)]
    return d.groupby(["exp", "cell", "P", "policy"], as_index=False)[["att", "fan"]].mean()


def winners(m: pd.DataFrame) -> pd.DataFrame:
    """One row per cell: winner, PACE-2 / best-baseline numbers, Pareto set."""
    out = []
    for (exp, cell, p), g in m.groupby(["exp", "cell", "P"]):
        g = g.set_index("policy")
        ok = g[g.att >= TARGET]
        win = ok.fan.idxmin() if len(ok) else g.att.idxmax()
        pareto = [
            i
            for i in g.index
            if not any(
                (g.att[j] >= g.att[i])
                and (g.fan[j] <= g.fan[i])
                and ((g.att[j] > g.att[i]) or (g.fan[j] < g.fan[i]))
                for j in g.index
            )
        ]
        out.append({"exp": exp, "cell": cell, "P": p, "winner": win, "met": len(ok) > 0,
                    "n_pol": len(g), "pareto": pareto,
                    "pace2_att": g.att.get("pace2"), "pace2_fan": g.fan.get("pace2"),
                    "win_att": g.att[win], "win_fan": g.fan[win]})  # fmt: skip
    w = pd.DataFrame(out)
    full = w.groupby("exp").n_pol.transform("max")
    return w[w.n_pol == full].reset_index(drop=True)  # skip cells a partial run has not finished


def tally(w: pd.DataFrame, m: pd.DataFrame) -> pd.DataFrame:
    pols = sorted(m.policy.unique())
    t = pd.DataFrame(
        {
            "wins": w.winner.value_counts().reindex(pols, fill_value=0),
            "pareto": pd.Series({p: sum(p in s for s in w.pareto) for p in pols}),
            "met": m[m.att >= TARGET].groupby("policy").size().reindex(pols, fill_value=0),
            "att_mean": m.groupby("policy").att.mean(),
            "att_min": m.groupby("policy").att.min(),
            "fan_mean": m.groupby("policy").fan.mean(),
        }
    )
    return t.sort_values(["wins", "pareto"], ascending=False)


def write_tables(w: pd.DataFrame, t: pd.DataFrame, n_cells: int):
    TAB_MD.mkdir(parents=True, exist_ok=True)
    TAB_TEX.mkdir(parents=True, exist_ok=True)
    tt = t.reset_index(names="policy")
    tt["policy"] = tt.policy.map(lambda p: style(p)[0])
    cap = (
        f"Fresh-data scoring over {n_cells} cells: wins under the pre-registered rule, "
        f"Pareto-optimal count, cells meeting attainment {TARGET}, attainment mean/min, "
        "mean extra partials"
    )
    (TAB_MD / "fresh_tally.md").write_text(cap + "\n\n" + tt.to_markdown(index=False) + "\n")
    tex = tt.to_latex(index=False, escape=True,
                      float_format=lambda v: f"{v:.0f}" if v >= 100 else f"{v:.3g}",
                      header=["Policy", "Wins", "Pareto", "Met", "Att. mean", "Att. min",
                              "Extra partials"])  # fmt: skip
    (TAB_TEX / "fresh_tally.tex").write_text(f"% {cap}\n" + tex)
    ww = w.assign(
        winner=w.winner.map(lambda p: style(p)[0]),
        pareto=w.pareto.map(lambda s: ", ".join(style(p)[0] for p in s)),
    )
    cols = ["exp", "cell", "P", "winner", "win_att", "win_fan", "pace2_att", "pace2_fan"]
    (TAB_MD / "fresh_cells.md").write_text(
        "Per-cell winners (fresh data)\n\n" + ww[cols + ["pareto"]].to_markdown(index=False)
    )
    tex = ww[cols].to_latex(index=False, escape=True, float_format=lambda v: f"{v:.2f}",
                            header=["Data", "Cell", "P", "Winner", "Att.", "Partials",
                                    "PACE-2 att.", "PACE-2 partials"])  # fmt: skip
    (TAB_TEX / "fresh_cells.tex").write_text("% Per-cell winners (fresh data)\n" + tex)


def figure(m: pd.DataFrame):
    """One panel per dataset: each policy at (mean extra partials, mean attainment) over the
    dataset's cells, with a line down to its worst cell."""
    from analysis.figures import _save

    setup()
    exps = [e for e in FRESH.values() if e in set(m.exp)]
    fig, axs = plt.subplots(1, len(exps), figsize=(FULL_W, 2.0), sharey=True)
    for ax, exp in zip(axs, exps, strict=True):
        g = m[m.exp == exp].groupby("policy").agg(att=("att", "mean"), lo=("att", "min"),
                                                   fan=("fan", "mean"))  # fmt: skip
        for pol, r in g.iterrows():
            lab, col, mk = style(pol)
            big = pol == "pace2"
            ax.vlines(r.fan, r.lo, r.att, color=col, lw=0.7, alpha=0.7)
            ax.scatter(r.fan, r.att, color=col, marker=mk, s=40 if big else 16,
                       edgecolors="white", linewidths=0.6, zorder=4 if big else 3,
                       label=lab)  # fmt: skip
        ax.axhline(0.9, color=TEXT2, lw=0.6, ls=":")
        ax.set_xscale("symlog", linthresh=1)
        ax.set_xlim(-0.3, 5000)
        ax.set_ylim(-0.03, 1.03)
        n = m[m.exp == exp].groupby(["cell", "P"]).ngroups
        ax.set_title(f"{exp.replace(' (synthetic)', ' synthetic')}, {n} cells")
    axs[0].set_ylabel("SLO attainment")
    fig.supxlabel("extra partials per window (symlog); line: down to the worst cell", y=-0.02,
                  fontsize=7)  # fmt: skip
    h, lab = axs[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="upper center", ncol=10, bbox_to_anchor=(0.5, -0.06), fontsize=6,
               handletextpad=0.2, columnspacing=0.8)  # fmt: skip
    _save(fig, "fresh_pareto_w4synthetic_w1_w2_w3")


def main():
    m = load()
    if m is None:
        print("no fresh rows yet")
        return None
    w = winners(m)
    keep = w.set_index(["exp", "cell", "P"]).index
    m = m[m.set_index(["exp", "cell", "P"]).index.isin(keep)]
    t = tally(w, m)
    write_tables(w, t, len(w))
    figure(m)
    print(w.groupby("exp").winner.value_counts().to_string())
    print(t.round(3).to_string())
    return m, w, t


if __name__ == "__main__":
    main()
