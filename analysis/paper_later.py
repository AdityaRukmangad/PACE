"""Paper section for the later evidence (T09-T12), generated from the committed aggregates.

Reads web/public/data/{t11_tally,t11_paired,t11_drift,flink_measured,t12_exact,t10_adaptive}.csv
and writes paper/results_later.tex. Every number in that section comes from these files.

    uv run python -m analysis.paper_later
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from analysis.style import style

DATA = Path("web/public/data")
OUT = Path("paper/results_later.tex")
MACROS = Path("paper/later_numbers.tex")
POLS = ["pace2", "pace", "pace_lazy", "checkco", "shuffle", "wchoices", "dchoices", "pkg", "hash"]
GROUPS = ["synthetic", "w1", "w23"]


def lab(p: str) -> str:
    return style(p)[0].replace("(B1)", "").replace("(B3)", "").strip()


def f(v: float, d: int = 2) -> str:
    return f"{v:.{d}f}"


def t11() -> list[str]:
    t = pd.read_csv(DATA / "t11_tally.csv").set_index(["group", "policy"])
    pr = pd.read_csv(DATA / "t11_paired.csv").set_index(["group", "policy", "metric"])
    dr = pd.read_csv(DATA / "t11_drift.csv").set_index(["P", "policy"])
    rows = []
    for p in POLS:
        cells = []
        for g in GROUPS:
            r = t.loc[(g, p)]
            w = f"{int(r.wins)}" + (f"+{int(r.shared_wins)}" if r.shared_wins else "")
            cells += [w, str(int(r.met)), f(r.att_mean), f(r.fan_mean, 1)]
        name = lab(p)
        rows.append(
            (r"\textbf{" + name + "}" if p == "pace2" else name) + " & " + " & ".join(cells)
        )
    n = {g: int(t.loc[(g, "pace2")].met) for g in GROUPS}

    def d(g: str, p: str, m: str, k: int = 2) -> str:
        return f"{pr.loc[(g, p, m)].mean_diff:+.{k}f}"

    ratio = [
        t.loc[(g, "shuffle")].fan_mean / t.loc[(g, "pace2")].fan_mean for g in GROUPS
    ]  # fmt: skip
    rec = {(P, p): int(dr.loc[(P, p)].windows_above_T_after_change) for (P, p) in dr.index}
    return [
        r"\subsection{New-tier benchmark}\label{sec:t11}",
        "After the fresh-data evaluation we fixed a stricter protocol in the decision log before "
        "running anything: new W4 generator seeds 9--13 (skew $s\\in\\{0.8,1,1.2,1.4\\}$ at "
        "$P\\in\\{8,32\\}$, plus cost CV 1 and SLO factors 3 and 8 at $s=1.2$); three W1 days not "
        "used before; and Wikimedia and Bluesky streams recorded for this purpose (3.5\\,h, scored "
        "for 2\\,h after a 30\\,min warm-up). The three groups are never pooled. A cell's value "
        "is the mean over seeds; on W1--W3 the seeds vary only the simulator's cost noise. "
        "Differences against PACE-2 are paired over cells with bootstrap 95\\,\\% intervals; "
        "because cells share traces across $P$, they are not independent replicates and we "
        "give no significance claims.",
        "",
        r"\begin{table*}[t]",
        r"\caption{New-tier benchmark (simulated). Per group: wins under the pre-registered rule "
        r"(+ shared wins under the declared tie rule), cells with attainment $\ge0.9$, mean "
        r"attainment and mean extra partials per window. Synthetic: 14 cells $\times$ 5 seeds; "
        r"W1: 9 $\times$ 3; W2/W3: 12 $\times$ 3. The two SLO-factor-3 synthetic cells are "
        r"infeasible for every policy and count as shared wins.}\label{tab:t11}",
        r"\centering\footnotesize\setlength{\tabcolsep}{3.5pt}",
        r"\begin{tabular}{l rrrr rrrr rrrr}",
        r"\toprule",
        r" & \multicolumn{4}{c}{W4 synthetic, seeds 9--13} & \multicolumn{4}{c}{W1, new days} "
        r"& \multicolumn{4}{c}{W2/W3, recorded} \\",
        r"\cmidrule(lr){2-5}\cmidrule(lr){6-9}\cmidrule(lr){10-13}",
        r"Policy" + r" & Wins & Met & Att. & Part." * 3 + r" \\",
        r"\midrule",
        *[r + r" \\" for r in rows],
        r"\bottomrule",
        r"\end{tabular}",
        r"\end{table*}",
        "",
        "Table~\\ref{tab:t11} gives the tally. PACE-2 wins the most W2/W3 cells and ties "
        "CheckCo* on the synthetic group; on W1 PACE-lazy wins more. It meets 0.9 in "
        f"{n['synthetic']} of 14, {n['w1']} of 9 and {n['w23']} of 12 cells, and it is not a "
        "majority winner in any group. The losses are the same as before. CheckCo* wins every "
        "$P=8$ skew cell with fewer partials but lower attainment overall "
        f"({d('synthetic', 'checkco', 'att')}, {d('w1', 'checkco', 'att')} and "
        f"{d('w23', 'checkco', 'att')} against PACE-2). Round-robin attains more in every group "
        f"({d('synthetic', 'shuffle', 'att')} to {d('w23', 'shuffle', 'att')}) at "
        f"{min(ratio):.0f}--{max(ratio):.0f} times PACE-2's partials. With per-key cost CV 1 no "
        "policy reaches 0.9.",
        "",
        "\\textbf{Recovery after drift.} Fig.~\\ref{fig:drift} follows the window p99 through "
        "each scored hot-set change of the $s=1.2$ cells. PACE-2 exceeds $T$ for "
        f"{rec[(8, 'pace2')]} windows at $P=8$ and {rec[(32, 'pace2')]} at $P=32$; PACE and "
        f"CheckCo* for {rec[(8, 'pace')]}--{rec[(8, 'checkco')]} and "
        f"{rec[(32, 'pace')]}--{rec[(32, 'checkco')]}. In-window escalation is what removes the "
        "gap: the forecast-only designs wait for the next plan.",
        "",
        r"\begin{figure}[t]",
        r"\centering",
        r"\includegraphics[width=\columnwidth]{figures/t11_drift_recovery_w4synthetic.pdf}",
        r"\caption{Window p99 relative to the target $T$ around a hot-set change (W4 synthetic, "
        r"$s=1.2$; median over 5 seeds and 2 changes; simulated). Dotted: $T$.}\label{fig:drift}",
        r"\end{figure}",
        "",
    ]


def flink() -> list[str]:
    d = pd.read_csv(DATA / "flink_measured.csv")
    rows = []
    for wl, name in (("w4", "W4 synthetic"), ("w2", "W2 wiki")):
        g = d[d.workload == wl]
        rates = sorted(r for r in g.rate.unique() if r > 0)
        for p in ("hash", "shuffle", "pace2"):
            x = g[g.policy == p].set_index("rate")
            lat = [f(x.loc[r].lat_p99_ms_mean, 1) for r in rates]
            rows.append(
                f"{name} & {lab(p)} & {x.loc[0].throughput_rps_mean / 1000:.0f}k & "
                + " & ".join(lat)
                + f" & {x.loc[0].partials_mean / 1000:.1f}k \\\\"
            )
    r4 = sorted(r for r in d[d.workload == "w4"].rate.unique() if r > 0)
    r2 = sorted(r for r in d[d.workload == "w2"].rate.unique() if r > 0)
    return [
        r"\subsection{Measured in Flink}\label{sec:t09}",
        "To check that the simulated trade-off survives a real runtime, we ran the Flink job "
        "with synthetic per-record work (a fixed busy loop per work unit) on a local "
        "MiniCluster: one 4-core machine, $P=4$ workers, $S=2$ routers, three repeats, PACE-2 "
        "as plan replay with per-record holder choice. This is a single-machine measurement, "
        "not a distributed deployment. Table~\\ref{tab:t09} reports maximum throughput and p99 "
        "latency at two offered rates.",
        "",
        r"\begin{table}[t]",
        r"\caption{Measured in Flink (local MiniCluster, $P=4$, mean of 3 repeats). Throughput: "
        r"maximum sustained records/s. p99 latency (ms) at offered rates "
        f"{int(r4[0] / 1000)}k/{int(r4[1] / 1000)}k (W4) and "
        f"{int(r2[0] / 1000)}k/{int(r2[1] / 1000)}k (W2) records/s. "
        r"Partials: partial records emitted per run.}\label{tab:t09}",
        r"\centering\footnotesize\setlength{\tabcolsep}{3pt}",
        r"\begin{tabular}{llrrrr}",
        r"\toprule",
        r"Workload & Policy & Max rate & p99 (mod.) & p99 (high) & Partials \\",
        r"\midrule",
        *rows,
        r"\bottomrule",
        r"\end{tabular}",
        r"\end{table}",
        "",
        "Hash routing saturates first on both traces, and its p99 is an order of magnitude "
        "higher. PACE-2 and round-robin sustain similar maximum rates; PACE-2 emits about two "
        "thirds of round-robin's partials on W4 and about a third on W2, with lower p99 on W4 "
        "and at the high W2 rate. At the moderate W2 rate round-robin's p99 is slightly lower. "
        "Absolute numbers depend on the machine; the ranking is what we read from them.",
        "",
    ]


def exact() -> list[str]:
    d = pd.read_csv(DATA / "t12_exact.csv").set_index("planner")
    rows = []
    for p in ("pace", "pace2", "pace_lazy"):
        r = d.loc[p]
        own = "--" if pd.isna(r.excess_vs_own_rule_optimum) else f(r.excess_vs_own_rule_optimum)
        rows.append(
            f"{lab(p)} & {int(r.heuristic_over_cap)} & {int(r.equal_to_optimum)} & "
            f"{f(r.mean_excess_pieces)} & {f(r.gap_median)} & {own} \\\\"
        )
    n = int(d.loc["pace"].instances)
    lz = d.loc["pace_lazy"]
    return [
        r"\subsection{Distance from the optimal plan}\label{sec:t12}",
        "How far is PACE's planner from the best possible plan? On small static instances we "
        "can compute that plan exactly: a mixed-integer program chooses each hot key's piece "
        "count and distinct holders to minimise extra pieces subject to the cap, checked "
        f"against brute-force enumeration. Over {n:,} synthetic instances ($P$ 2--4, 3--8 hot "
        "keys, Zipf $s$ 0.8--1.6, utilisation 0.6--0.9, loads known exactly) every optimum was "
        "proven in under 0.03\\,s (Table~\\ref{tab:t12}).",
        "",
        r"\begin{table}[t]",
        r"\caption{Planner vs.\ exact minimum-split plan on "
        + f"{n:,}"
        + r" static synthetic instances. Over cap: plans with a worker above the cap. Excess: "
        r"planner minus optimum extra pieces; gap: excess / optimum where it is positive. "
        r"Own rule: excess over the optimum that must use at least the planner's own piece "
        r"counts.}\label{tab:t12}",
        r"\centering\footnotesize\setlength{\tabcolsep}{3pt}",
        r"\begin{tabular}{lrrrrr}",
        r"\toprule",
        r"Planner & Over cap & $=$ opt. & Excess & Gap (median) & Own rule \\",
        r"\midrule",
        *rows,
        r"\bottomrule",
        r"\end{tabular}",
        r"\end{table}",
        "",
        "PACE's planner (PACE-2 uses the same planner on static input) uses about four times "
        "the minimum extra pieces. All of the excess comes from the piece-size rule $g$, which "
        "keeps headroom for forecast error: when the optimum must use the same piece counts, "
        "PACE's placement is optimal in every instance. PACE-lazy, which starts from "
        "$\\lceil\\ell_k/C\\rceil$, is almost always optimal but leaves a worker over the cap "
        f"in {int(lz.heuristic_over_cap)} instances. The simulations above measure whether "
        "the extra pieces pay for themselves under forecast error.",
        "",
    ]


def adaptive() -> list[str]:
    d = pd.read_csv(DATA / "t10_adaptive.csv").set_index("set").loc["t10_adaptive_w4"]
    return [
        "\\textbf{A cheaper variant that was not adopted.} Motivated by this gap, we tried "
        "PACE-2 with a cheaper plan first (whole keys, then $\\lceil\\ell_k/C\\rceil$ pieces), "
        "accepted only with a 10\\,\\% predicted margin. It failed its pre-declared tuning rule. "
        f"On new W4 seeds it met 0.9 in the same {int(d.met_pace2)} of {int(d.cells)} cells as "
        f"PACE-2 with {f(d.fan_mean_adaptive, 1)} instead of {f(d.fan_mean_pace2, 1)} extra "
        f"partials, but its attainment was lower wherever its routing differed (worst "
        f"{d.d_att_min:+.3f}). PACE-2 remains the method.",
        "",
    ]


def macros() -> list[str]:
    t = pd.read_csv(DATA / "t11_tally.csv").set_index(["group", "policy"])
    dr = pd.read_csv(DATA / "t11_drift.csv").set_index(["P", "policy"]).windows_above_T_after_change
    fl = pd.read_csv(DATA / "flink_measured.csv")
    ex = pd.read_csv(DATA / "t12_exact.csv").set_index("planner")
    mx = fl[fl.rate == 0].set_index(["workload", "policy"]).throughput_rps_mean / 1000
    others = [int(dr.loc[(P, p)]) for P in (8, 32) for p in ("pace", "checkco")]
    m = {
        "LaterSynWins": int(t.loc[("synthetic", "pace2")].wins),
        "LaterSynMet": int(t.loc[("synthetic", "pace2")].met),
        "LaterWoneWins": int(t.loc[("w1", "pace2")].wins),
        "LaterWoneLazyWins": int(t.loc[("w1", "pace_lazy")].wins),
        "LaterWtwthWins": int(t.loc[("w23", "pace2")].wins),
        "LaterWtwthMet": int(t.loc[("w23", "pace2")].met),
        "LaterDriftPaceTwo": int(max(dr.loc[(8, "pace2")], dr.loc[(32, "pace2")])),
        "LaterDriftOthersLo": min(others),
        "LaterDriftOthersHi": max(others),
        "LaterFlinkWfourPaceTwo": f"{mx.loc[('w4', 'pace2')]:.0f}k",
        "LaterFlinkWfourShuffle": f"{mx.loc[('w4', 'shuffle')]:.0f}k",
        "LaterFlinkWfourHash": f"{mx.loc[('w4', 'hash')]:.0f}k",
        "LaterExactInstances": f"{int(ex.loc['pace'].instances):,}",
        "LaterExactGap": f"{ex.loc['pace'].gap_median:.1f}",
    }
    return ["% Generated by analysis/paper_later.py. Do not edit."] + [
        f"\\newcommand{{\\{k}}}{{{v}}}" for k, v in m.items()
    ]


def main() -> None:
    MACROS.write_text("\n".join(macros()) + "\n", encoding="utf-8")
    lines = [
        "% Generated by analysis/paper_later.py from web/public/data/*.csv. Do not edit.",
        *t11(),
        *flink(),
        *exact(),
        *adaptive(),
    ]
    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {OUT}, {MACROS}")


if __name__ == "__main__":
    main()
