"""Fresh-data evaluation of the frozen PACE-2: per-cell winners under the pre-registered rule.

Rule and tie policy: analysis/scoring.py. These are historical results, scored with the
tie handling they were produced with ("alphabetical"); the cells that were ties are listed
in fresh_ties.md together with the outcome under the declared rule for new evaluations.
Also reported: Pareto-optimal counts (attainment up, partials down) and mean attainment.
Reads the per-task row files, so it also works on a partial run.
"""

from __future__ import annotations

import glob
import json
import re

import matplotlib.pyplot as plt
import pandas as pd

from analysis import scoring
from analysis.figures import RES, TAB_MD, TAB_TEX
from analysis.scoring import EXCLUDED, TARGET
from analysis.style import COL_W, FULL_W, TEXT2, setup, style

FRESH = {"fresh_w2": "W2 wiki", "fresh_w3": "W3 likes", "fresh_w4_grid": "W4 (synthetic)",
         "fresh_w1": "W1 taxi"}  # fmt: skip
HISTORICAL_TIE = "alphabetical"  # how these results were scored when produced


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


def winners(m: pd.DataFrame, tie: str = HISTORICAL_TIE) -> pd.DataFrame:
    """One row per cell: winner, PACE-2 / winner numbers, Pareto set, tied policies."""
    w = scoring.score_cells(m, ["exp", "cell", "P"], tie)
    att = m.set_index(["exp", "cell", "P", "policy"]).att
    fan = m.set_index(["exp", "cell", "P", "policy"]).fan
    first = w.winners.str[0]
    keys = list(zip(w.exp, w.cell, w.P, strict=True))
    w["pace2_att"] = [att.get((*k, "pace2")) for k in keys]
    w["pace2_fan"] = [fan.get((*k, "pace2")) for k in keys]
    w["win_att"] = [att[(*k, p)] for k, p in zip(keys, first, strict=True)]
    w["win_fan"] = [fan[(*k, p)] for k, p in zip(keys, first, strict=True)]
    full = w.groupby("exp").n_pol.transform("max")
    return w[w.n_pol == full].reset_index(drop=True)  # skip cells a partial run has not finished


def tally(w: pd.DataFrame, m: pd.DataFrame) -> pd.DataFrame:
    """Historical tally columns (no shared wins under the alphabetical rule)."""
    return scoring.tally(w, m).drop(columns="shared_wins")


def write_ties(m: pd.DataFrame, w_hist: pd.DataFrame):
    """Cells that were ties, with the historical winner and the declared-rule outcome."""
    w_new = winners(m, "attainment_then_shared").set_index(["exp", "cell", "P"])
    ties = w_hist[w_hist.tied.str.len() > 0]
    rows = [
        {"exp": r.exp, "cell": r.cell, "P": r.P,
         "tied (same extra partials, all meet 0.9)": ", ".join(style(p)[0] for p in r.tied),
         "historical winner (alphabetical)": style(r.winner)[0],
         "declared rule (attainment, then shared)":
             " + ".join(style(p)[0] for p in w_new.loc[(r.exp, r.cell, r.P)].winners)}
        for r in ties.itertuples()
    ]  # fmt: skip
    t_new = scoring.tally(w_new.reset_index(), m)[["wins", "shared_wins"]]
    t_new.index = [style(p)[0] for p in t_new.index]
    text = (
        f"Fresh-data cells decided by a tie ({len(rows)} of {len(w_hist)}). The historical "
        "tally (fresh_tally.md) broke ties alphabetically; the right column applies the tie "
        "rule declared for new evaluations (analysis/scoring.py). Historical numbers are not "
        "changed.\n\n"
        + (pd.DataFrame(rows).to_markdown(index=False) if rows else "No tied cells.")
        + "\n\nTally under the declared rule (sole wins, shared wins)\n\n"
        + t_new.to_markdown()
        + "\n"
    )
    (TAB_MD / "fresh_ties.md").write_text(text)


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


def regime_map(w: pd.DataFrame):
    """W4 synthetic: winner of each (skew s, P) cell under the published rule; † marks a tie,
    with the declared-rule winner (attainment, then shared wins) named under it."""
    from matplotlib.patches import Patch

    from analysis.figures import _save

    setup()
    w4 = w[w.exp.str.startswith("W4")].copy()
    if w4.empty:
        return
    w4["s"] = w4.cell.str.removeprefix("s=").astype(float)
    new = winners(load(), "attainment_then_shared").set_index(["exp", "cell", "P"]).winners
    ss, ps = sorted(w4.s.unique()), sorted(w4.P.unique())
    fig, ax = plt.subplots(figsize=(COL_W, 1.9))
    seen = []
    for r in w4.itertuples():
        x, y = ps.index(r.P), ss.index(r.s)
        lab, col, _ = style(r.winner)
        ax.add_patch(plt.Rectangle((x - 0.47, y - 0.45), 0.94, 0.9, color=col, alpha=0.85, lw=0))
        tied = len(r.tied) > 1
        txt = lab + (" †" if tied else "")
        decl = new.loc[(r.exp, r.cell, r.P)]
        if tied and decl[0] != r.winner:
            txt += f"\n({style(decl[0])[0]})"
        ax.text(x, y, txt, ha="center", va="center", fontsize=5.5, color="white")
        if r.winner not in seen:
            seen.append(r.winner)
    ax.set_xticks(range(len(ps)), [str(p) for p in ps])
    ax.set_yticks(range(len(ss)), [f"{s:g}" for s in ss])
    ax.set_xlim(-0.5, len(ps) - 0.5)
    ax.set_ylim(-0.5, len(ss) - 0.5)
    ax.set_xlabel("parallelism P")
    ax.set_ylabel("Zipf skew s")
    ax.tick_params(length=0)
    ax.grid(False)
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.legend(handles=[Patch(color=style(p)[1], label=style(p)[0]) for p in seen],
              loc="upper center", bbox_to_anchor=(0.5, -0.32), ncol=len(seen), fontsize=6,
              frameon=False)  # fmt: skip
    _save(fig, "fresh_regime_map_w4synthetic")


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
    write_ties(m, w)
    figure(m)
    regime_map(w)
    print(w.groupby("exp").winner.value_counts().to_string())
    print(t.round(3).to_string())
    return m, w, t


if __name__ == "__main__":
    main()
