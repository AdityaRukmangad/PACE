"""Generate RESULTS.md from the committed result aggregates (web/public/data/).

The aggregates are written by analysis/dashboard_export.py from the stored results, so this
works in a clean clone. Every number in RESULTS.md, the README findings and the dashboard
comes from the same files; nothing here computes a new result.

Run: uv run python -m analysis.results_md   (also part of `make figs`)
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

DATA = Path("web/public/data")
OUT = Path("RESULTS.md")


def _table(df: pd.DataFrame, align: str | None = None) -> str:
    cols = list(df.columns)
    align = align or "l" * len(cols)
    sep = ["---:" if a == "r" else "---" for a in align]
    rows = ["| " + " | ".join(map(str, cols)) + " |", "| " + " | ".join(sep) + " |"]
    rows += ["| " + " | ".join("" if pd.isna(v) else str(v) for v in r) + " |" for r in df.values]
    return "\n".join(rows)


def _f(v, d=3) -> str:
    return "" if pd.isna(v) else f"{v:.{d}f}"


def fresh(lines: list[str]) -> None:
    t = pd.read_csv(DATA / "fresh_tally.csv")
    w = pd.read_csv(DATA / "fresh_winners.csv")
    a = t[t.dataset == "All"].sort_values(["wins", "wins_declared"], ascending=False)
    n = int(a.cells.iloc[0])
    lines += [
        "## 1. Historical fresh-data evaluation (SIMULATED)",
        "",
        f"Frozen PACE-2 against every baseline on {n} workload-and-parallelism cells never used "
        "for design or tuning. Seed means; latency from the trace-driven queue simulator. "
        "Winner per cell (pre-registered, `analysis/scoring.py`): among policies with "
        "attainment ≥ 0.9, fewest extra partials; else highest attainment; local-global (B2) "
        "excluded. Produced before the data protocol of 2026-12-19 and kept as produced.",
        "",
        "Wins: ties broken alphabetically, as published. Declared rule (higher attainment, "
        "then shared win): shown as a disclosure, not a claim. Pareto: cells where no policy "
        "is at least as good on both attainment and extra partials and better on one.",
        "",
    ]
    tab = pd.DataFrame({
        "Policy": a.policy_label, "Wins": a.wins, "Wins, declared tie rule": a.wins_declared,
        "Pareto": a.pareto, f"Cells ≥ 0.9 (of {n})": a.met,
        "Mean attainment": a.att_mean.map(_f), "Worst cell": a.att_min.map(_f),
        "Mean extra partials": a.fan_mean.map(lambda v: _f(v, 1)),
    })  # fmt: skip
    lines += [_table(tab, "lrrrrrrr"), ""]

    lines += ["### Wins by dataset", ""]
    d = t[t.dataset != "All"]
    rows = []
    for ds, g in d.groupby("dataset", sort=False):
        g = g[g.wins > 0].sort_values("wins", ascending=False)
        cells = int(d[d.dataset == ds].cells.iloc[0])
        rows.append((ds, cells, ", ".join(f"{r.policy_label} {r.wins}" for r in g.itertuples())))
    lines += [_table(pd.DataFrame(rows, columns=["Dataset", "Cells", "Wins"]), "lrl"), ""]

    lines += [
        "### Regime map, W4 synthetic (winner by Zipf skew s and parallelism P)",
        "",
        "† tied cell (published winner by name order; declared-rule winner in brackets when it "
        "differs). Figure: `paper/figures/fresh_regime_map_w4synthetic.pdf`.",
        "",
    ]
    w4 = w[w.dataset.str.startswith("W4")].copy()
    w4["s"] = w4.cell.str.removeprefix("s=")
    lab = dict(zip(t.policy, t.policy_label, strict=False))

    def cell(r) -> str:
        s = r.winner_label
        if isinstance(r.tied, str) and "|" in r.tied:
            s += " †"
            if r.winner_declared != r.winner:
                s += f" ({lab.get(r.winner_declared, r.winner_declared)})"
        return s

    w4["txt"] = w4.apply(cell, axis=1)
    grid = w4.pivot(index="s", columns="P", values="txt").sort_index(ascending=False)
    grid.columns = [f"P = {c}" for c in grid.columns]
    lines += [_table(grid.reset_index().rename(columns={"s": "s"}), "l" + "l" * grid.shape[1]), ""]

    lines += ["### Every cell", ""]
    ww = w.assign(
        tie=w.tied.map(lambda x: "†" if isinstance(x, str) and "|" in x else ""),
        p2=w.pace2_att.map(_f) + " / " + w.pace2_fan.map(lambda v: _f(v, 1)),
    )
    tab = ww[["dataset", "cell", "P", "winner_label", "tie", "met", "p2"]]
    tab.columns = ["Dataset", "Cell", "P", "Winner", "Tie", "Winner ≥ 0.9",
                   "PACE-2 attainment / extra partials"]  # fmt: skip
    lines += [_table(tab, "llrllll"), ""]


def ablation(lines: list[str]) -> None:
    a = pd.read_csv(DATA / "ablation.csv")
    lines += [
        "## 2. PACE-2 ablation on the fresh data (SIMULATED, historical)",
        "",
        "One component removed at a time. Δ: paired mean change against frozen PACE-2 over "
        "(cell, seed) runs; p: Wilcoxon signed-rank, uncorrected. Analysis only: nothing was "
        "adopted from it.",
        "",
    ]
    tab = pd.DataFrame({
        "Dataset": a.dataset, "Variant": a.variant, "Attainment": a.att_mean.map(_f),
        "Worst": a.att_min.map(lambda v: _f(v, 2)),
        "Cells ≥ 0.9": a.met.astype(str) + " / " + a.cells.astype(str),
        "Extra partials": a.fan_mean.map(lambda v: _f(v, 1)),
        "Δ attainment": a.d_att.map(lambda v: "" if pd.isna(v) else f"{v:+.3f}"),
        "p": a.p_att.map(lambda v: "" if pd.isna(v) else f"{v:.2g}"),
        "Δ partials": a.d_fan.map(lambda v: "" if pd.isna(v) else f"{v:+.1f}"),
    })  # fmt: skip
    lines += [_table(tab, "llrrrrrrr"), ""]


def measured(lines: list[str]) -> None:
    f = pd.read_csv(DATA / "fidelity.csv")
    lines += [
        "## 3. Measured in Flink: routing only (MEASURED_FLINK)",
        "",
        "E0-lite: the same synthetic W4 trace routed by the simulator and by a Flink 1.20 "
        "MiniCluster; per-subtask record counts per window compared. This checks routing, "
        "not timing. Exactness of two-stage aggregation is checked by the MiniCluster tests "
        "(`docs/correctness.md`).",
        "",
    ]
    tab = pd.DataFrame({
        "Policy": f.policy_label, "In Flink": f.flink_policy, "P": f.P, "Windows": f.epochs,
        "Identical windows": (f.exact_epochs * 100).map(lambda v: f"{v:.1f} %"),
        "Largest worker difference": (f.max_rel_worker_diff * 100).map(lambda v: f"{v:.2f} %"),
        "Imbalance, simulator": f.lambda_sim_median.map(_f),
        "Imbalance, Flink": f.lambda_flink_median.map(_f),
    })  # fmt: skip
    lines += [_table(tab, "llrrrrrr"), ""]


def gates(lines: list[str]) -> None:
    h = pd.read_csv(DATA / "hash_skew.csv")
    fc = pd.read_csv(DATA / "forecast.csv")
    lines += ["## 4. Gates on the real traces", "", "G0, hash imbalance λ (median over windows; "
              "floor: random assignment of the same events). Gate passes if a real trace "
              "reaches λ ≥ 2 at P = 16.", ""]  # fmt: skip
    h16 = h[h.P == 16]
    tab = pd.DataFrame({"Trace": h16.trace, "Synthetic": h16.synthetic.map({True: "yes",
                        False: "no"}), "λ at P = 16": h16.lambda_median.map(lambda v: _f(v, 2)),
                        "Floor": h16.lambda_floor_median.map(lambda v: _f(v, 2))})  # fmt: skip
    lines += [_table(tab, "llrr"), ""]
    lines += ["G2, seasonal forecaster vs EWMA on W1 (gate: MAE ratio ≤ 0.8).", ""]
    tab = pd.DataFrame({"Resolution": fc.resolution, "Forecaster MAE": fc.mae_forecaster,
                        "EWMA MAE": fc.mae_ewma, "Ratio": fc.ratio, "Gate": fc.gate})  # fmt: skip
    lines += [_table(tab, "lrrrl"), ""]


def missing(lines: list[str]) -> None:
    lines += [
        "## 5. Not measured or not yet run",
        "",
        "- **Flink latency and throughput:** not measured (backlog T09). Every latency number "
        "above is simulated.",
        "- **New-tier comparisons** (2 h scored slices under `docs/data_protocol.md`, fairness "
        "and statistics of T11): not run yet. No new-tier numbers exist.",
        "- **Merge, CPU, memory and network cost:** not measured; extra partials is the proxy.",
        "- **Sa-Stream, Pd-Stream, Dalton:** not reimplemented. CheckCo\\*, D-Choices\\* and "
        "W-Choices\\* are provisional reimplementations from published summaries.",
        "- **Drift and recovery timeline figure, measured latency/throughput figure:** wait on "
        "T14 and T09.",
        "",
        "Earlier experiments (E1–E7, E10: original PACE on real traces and on the W4 grid) are "
        "historical and reported in the paper (`paper/main.pdf`) and the dashboard's Results "
        "section; they are not repeated here.",
        "",
    ]


def render() -> str:
    lines = [
        "# Results",
        "",
        "<!-- Generated by analysis/results_md.py from web/public/data/. Do not edit. -->",
        "",
        "Evidence labels: **SIMULATED** (trace-driven queue simulator, Lindley FIFO per "
        "worker); **MEASURED_FLINK** (Flink MiniCluster, routing counts only). W4 is "
        "**synthetic**; W1–W3 are real traces. Starred baselines are provisional "
        "reimplementations.",
        "",
    ]
    fresh(lines)
    ablation(lines)
    measured(lines)
    gates(lines)
    missing(lines)
    return "\n".join(lines)


def main() -> None:
    OUT.write_text(render(), encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
