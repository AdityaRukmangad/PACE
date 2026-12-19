"""Generate RESULTS.md from the committed result aggregates (web/public/data/).

The aggregates are written by analysis/dashboard_export.py from the stored results, so this
works in a clean clone. Every number in RESULTS.md, the README findings and the dashboard
comes from the same files; nothing here computes a new result.

Run: uv run python -m analysis.results_md   (also part of `make figs`)
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from analysis.style import style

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


def adaptive(lines: list[str]) -> None:
    f = DATA / "t10_adaptive.csv"
    if not f.exists():
        return
    d = pd.read_csv(f).set_index("set")
    lines += [
        "## 2b. Exploratory variant pace_adaptive (T10, SIMULATED; not adopted)",
        "",
        "PACE-2 plus a cheaper plan first (whole keys, then ⌈load/cap⌉ pieces), accepted only "
        "with predicted max utilisation ≤ 0.9 × cap. It **failed its pre-declared tuning rule** "
        "(PACE-2 met 0.9 in 10 of 10 tuning cells, the best margin in 9; "
        "`analysis/tables/t10_tuning.md`), so PACE-2 remains the method. The margin was frozen "
        "at 0.10 and the variant characterised against PACE-2, paired: on new W4 seeds 6–8 "
        "(never used before) and, exploratory only, on reused real traces. Rule and protocol: "
        "docs/decisions.md (T10).",
        "",
    ]
    names = {"t10_adaptive_w4": "W4 new seeds 6–8 (synthetic)",
             "t10_adaptive_real": "Real W2/W3, reused (exploratory)"}  # fmt: skip
    tab = pd.DataFrame({
        "Set": [names.get(i, i) for i in d.index], "Cells": d.cells,
        "Seeds/cell": d.seeds_per_cell,
        "Cells ≥ 0.9 (adaptive / PACE-2)": d.met_adaptive.astype(str) + " / "
        + d.met_pace2.astype(str),
        "Mean attainment": d.att_mean_adaptive.map(lambda v: _f(v, 3)) + " / "
        + d.att_mean_pace2.map(lambda v: _f(v, 3)),
        "Mean extra partials": d.fan_mean_adaptive.map(lambda v: _f(v, 1)) + " / "
        + d.fan_mean_pace2.map(lambda v: _f(v, 1)),
        "Δ partials, median [min, max]": [f"{a:+.1f} [{b:+.1f}, {c:+.1f}]" for a, b, c in zip(
            d.d_fan_median, d.d_fan_min, d.d_fan_max, strict=True)],
        "Wilcoxon p (att / partials)": d.wilcoxon_p_att.map(lambda v: _f(v, 3)) + " / "
        + d.wilcoxon_p_fan.map(lambda v: _f(v, 3)),
        "Head-to-head (adaptive / PACE-2 / shared)": d.head_adaptive.astype(str) + " / "
        + d.head_pace2.astype(str) + " / " + d.head_shared.astype(str),
    })  # fmt: skip
    lines += [_table(tab, "lrrrrrrrr"), ""]
    w = d.loc["t10_adaptive_w4"] if "t10_adaptive_w4" in d.index else None
    if w is not None:
        lines += [
            f"Reading: on the new W4 seeds pace_adaptive's routing differed from PACE-2's in "
            f"{int(w.nonzero_fan)} of {int(w.cells)} cells. There its attainment was always "
            f"lower (worst cell {w.d_att_min:+.3f}) and its partials mostly lower (down to "
            f"{w.d_fan_min:+.1f} per window; one cell {w.d_fan_max:+.2f}); over all cells "
            f"{w.fan_mean_adaptive:.1f} vs {w.fan_mean_pace2:.1f}. Both met 0.9 in the "
            f"same {int(w.met_pace2)} cells, so the scoring rule (fewest partials among "
            "qualifiers) gives the variant most head-to-head cells. The pre-declared tuning "
            "rule, which put attainment first, rejected it, and that rule stands. "
            "Wilcoxon tests use only cells with a non-zero difference "
            f"({int(w.nonzero_att)} for attainment); the head-to-head compares these two "
            "policies only and is not comparable with the 35-cell tally above. The real-trace "
            "row reuses evaluation data and has one seed: exploratory.",
            "",
        ]


T11_GROUPS = {"synthetic": "W4 synthetic, new seeds 9–13 (14 cells × 5 seeds)",
              "w1": "W1 NYC, new days 45/51/57 (9 cells × 3 seeds)",
              "w23": "W2/W3 recorded 2026-12-19 (12 cells × 3 seeds)"}  # fmt: skip
def label(p: str) -> str:
    return style(p)[0]


T11_POL = ["pace2", "pace", "pace_lazy", "checkco", "shuffle", "wchoices", "dchoices", "pkg",
           "hash", "salting", "pace_adaptive"]  # fmt: skip


def new_tier(lines: list[str]) -> None:
    ft, fp, fd = (DATA / f"t11_{n}.csv" for n in ("tally", "paired", "drift"))
    if not (ft.exists() and fp.exists()):
        return
    t, pr = pd.read_csv(ft), pd.read_csv(fp)
    lines += [
        "## 2c. New-tier benchmark (T11, SIMULATED)",
        "",
        "Tier **new (T11)**, not called fresh: runs, slices, seeds and statistics were fixed in "
        "docs/decisions.md (T11) before any run. Three groups, never pooled: W4 synthetic on "
        "new generator seeds 9–13 (skew s 0.8–1.4 × P 8/32, cost CV 1, SLO factor 3/8); W1 on "
        "three days not used before; W2 (wiki, wiki_title, wiki with comment-length cost) and "
        "W3 (likes) recorded in this project on 2026-12-19, 30 min warm-up + 2 h scored. "
        "A cell's value is the seed mean; for W1–W3 the seeds vary only the simulator's "
        "cost noise, not the data. Scoring rule and tie rule unchanged; pace_adaptive is "
        "exploratory and not in the tallies. Tables: `analysis/tables/t11_*.md`.",
        "",
    ]
    for g, title in T11_GROUPS.items():
        d = t[t.group == g].set_index("policy")
        if d.empty:
            continue
        pols = [p for p in T11_POL if p in d.index]
        tab = pd.DataFrame({
            "Policy": [label(p) for p in pols],
            "Wins (shared)": [f"{int(d.wins[p])} ({int(d.shared_wins[p])})" for p in pols],
            "Cells ≥ 0.9": [int(d.met[p]) for p in pols],
            "Mean attainment": [_f(d.att_mean[p], 3) for p in pols],
            "Mean extra partials": [_f(d.fan_mean[p], 1) for p in pols],
            "Pareto cells": [int(d.pareto[p]) for p in pols],
        })  # fmt: skip
        lines += [f"**{title}**", "", _table(tab, "lrrrrr"), ""]
    rows = []
    for p in T11_POL[1:]:
        r = {"Policy": label(p)}
        for g in T11_GROUPS:
            for m, name, dg in (("att", "Δ att", 3), ("fan", "Δ partials", 1)):
                x = pr[(pr.group == g) & (pr.policy == p) & (pr.metric == m)]
                r[f"{g} {name}"] = (
                    "–"
                    if x.empty
                    else f"{x.mean_diff.iloc[0]:+.{dg}f} "
                    f"[{x.ci_lo.iloc[0]:+.{dg}f}, {x.ci_hi.iloc[0]:+.{dg}f}]"
                )
        rows.append(r)
    lines += [
        "Paired against PACE-2 (policy − PACE-2, mean over cells, bootstrap 95 % CI over cells). "
        "Cells share traces across P, so they are not independent replicates; the Wilcoxon "
        "p-values in the tables are descriptive only.",
        "",
        _table(pd.DataFrame(rows), "l" + "r" * 6),
        "",
    ]
    if fd.exists():
        dr = pd.read_csv(fd)
        dr = dr.assign(Policy=dr.policy.map(label)).rename(columns={
            "windows_above_T_after_change": "10 s windows above T (first 600 s)",
            "peak_p99_over_T": "Peak window p99 / T"})  # fmt: skip
        lines += [
            "Recovery after a hot-set change (W4 s = 1.2; median over 5 seeds × 2 changes; "
            "figure `paper/figures/t11_drift_recovery_w4synthetic.pdf`):",
            "",
            _table(dr[["P", "Policy", "10 s windows above T (first 600 s)",
                       "Peak window p99 / T"]], "rlrr"),  # fmt: skip
            "",
        ]
    lines += [
        "Reading:",
        "",
        "- Wins: PACE-2 has the most on W2/W3 (4 of 12) and ties CheckCo* on synthetic "
        "(5 + 2 shared each); on W1 PACE-lazy wins more (5 vs 4). PACE-2 is not a majority "
        "winner in any group. It meets 0.9 in 10 of 14, 9 of 9 and 10 of 12 cells; Shuffle "
        "and W-Choices* match or exceed that on W1 and W2/W3 at many more partials.",
        "- **Where PACE-2 loses:** CheckCo* wins every P = 8 skew cell and the SLO-8 P = 8 cell "
        "(fewer partials, still ≥ 0.9) and 3 W2/W3 cells, though its attainment is lower "
        "overall (synthetic −0.26, W1 −0.14, W2/W3 −0.16). PACE-lazy wins 5 W1 cells and 2 "
        "W2-cost cells by almost never splitting. Shuffle has higher attainment in every group "
        "(+0.02 to +0.04) at 8–94× PACE-2's partials. Under cost CV 1 no policy reaches 0.9.",
        "- The two SLO-factor-3 cells are infeasible: no scored policy meets the SLO in any "
        "window there, so the tie rule gives every policy a shared win. They carry no "
        "information about ranking.",
        "- After a hot-set change PACE-2 is back under T within 2 windows (20 s) at P = 8 and "
        "32; PACE and CheckCo* take 5–6 windows at P = 8 and 18–19 at P = 32. Shuffle never "
        "exceeds T; Hash never recovers.",
        "- pace_adaptive (exploratory): attainment equal or lower than PACE-2, partials "
        "slightly lower on W4 and W1, unchanged on W2/W3, as in T10.",
        "",
    ]


def exact_ref(lines: list[str]) -> None:
    f = DATA / "t12_exact.csv"
    if not f.exists():
        return
    d = pd.read_csv(f)
    tab = pd.DataFrame({
        "Planner": d.planner.map(label), "Instances": d.instances,
        "Plans over cap": d.heuristic_over_cap, "Equal to optimum": d.equal_to_optimum,
        "Mean excess pieces": d.mean_excess_pieces.map(lambda v: _f(v, 2)),
        "Gap median / p90": d.gap_median.map(lambda v: _f(v, 2)) + " / "
        + d.gap_p90.map(lambda v: _f(v, 2)),
        "Excess vs optimum under own piece rule": d.excess_vs_own_rule_optimum.map(
            lambda v: "–" if pd.isna(v) else _f(v, 2)),
    })  # fmt: skip
    lines += [
        "## 2d. Exact small-scale reference (T12, SYNTHETIC instances)",
        "",
        "Static planning instances with exact loads (P 2–4, 3–8 hot keys, Zipf s 0.8–1.6, "
        "utilisation 0.6–0.9; 1,620 instances, every optimum proven by MILP in under 0.03 s). "
        "Objective: fewest extra pieces with every worker under the cap. Gap = (planner − "
        "optimum) / optimum where the optimum is above 0. A planning-quality check only: no "
        "forecast error, stickiness or churn. Table: `analysis/tables/t12_exact.md`.",
        "",
        _table(tab, "lrrrrrr"),
        "",
        "Reading: PACE and PACE-2 (same planner on static input; PACE-2's other parts act at run "
        "time) use about four times the minimum number of extra pieces (median gap 3.0). All of "
        "that comes from the piece-size rule, which cuts hot keys into pieces no larger than the "
        "headroom cap − total/P to absorb forecast error: given that rule, their placement is "
        "optimal in every instance. PACE-lazy (⌈load/cap⌉ pieces) is almost always optimal "
        "when it stays within the cap, but leaves a worker over the cap in 186 of 1,620 "
        "instances. Whether the extra pieces pay off under forecast error is what the "
        "simulations in §1–2c measure.",
        "",
    ]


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


def _pm(m, sd, d=0, scale=1.0) -> str:
    if pd.isna(m):
        return ""
    return f"{m * scale:,.{d}f}" + ("" if pd.isna(sd) else f" ± {sd * scale:,.{d}f}")


def measured_timing(lines: list[str]) -> None:
    f = DATA / "flink_measured.csv"
    if not f.exists():
        return
    d = pd.read_csv(f)
    order = {"hash": 0, "shuffle": 1, "pace2": 2}
    d = d.assign(o=d.policy.map(order)).sort_values(["workload", "rate", "o"], kind="stable")
    lines += [
        "## 3b. Measured in Flink: throughput, latency, cost (MEASURED_FLINK, T09)",
        "",
        "Flink 1.20 embedded MiniCluster: **local execution in one JVM on a 4-core machine, not "
        "a distributed deployment**. P = 4 partial workers, S = 2 routing subtasks, same heap, "
        "trace and windows for every policy. Per-record work is **synthetic** (f0 work units × "
        "a fixed xorshift loop; W2 uses 1 unit per record). PACE-2 is **plan replay + in-band "
        "routing**: holders, escalation thresholds and cost weights come from the simulator's "
        "PACE-2 run on the same trace; it is not a live adaptive system. Mean ± SD over "
        "repeats. Method and caveats: `docs/flink_measurement.md`.",
        "",
        "Max throughput (unpaced replay; records/s after warm-up) and partial-state cost:",
        "",
    ]
    u = d[d.rate == 0]
    tab = pd.DataFrame({
        "Workload": u.workload, "Policy": u.policy_label, "Runs ok": u.ok.astype(str) + "/"
        + u.runs.astype(str), "Throughput (rec/s)": [_pm(a, b) for a, b in
        zip(u.throughput_rps_mean, u.throughput_rps_sd, strict=True)],
        "Partials": [_pm(a, b) for a, b in zip(u.partials_mean, u.partials_sd, strict=True)],
        "λ count": u.lambda_count_median_mean.map(lambda v: _f(v, 2)),
        "CPU cores": u.cpu_cores_mean_mean.map(lambda v: _f(v, 2)),
        "Exact results": u.digest_ok.map({True: "identical", False: "DIFFER"}),
    })  # fmt: skip
    lines += [_table(tab, "llrrrrrl"), ""]
    lines += ["Per-event latency at a fixed offered rate (paced replay; scheduled ingestion → "
              "end of the partial-stage update; no window waiting), ms:", ""]  # fmt: skip
    pc = d[d.rate > 0]
    tab = pd.DataFrame({
        "Workload": pc.workload, "Rate (rec/s)": pc.rate.map(lambda v: f"{v:,.0f}"),
        "Policy": pc.policy_label, "Runs ok": pc.ok.astype(str) + "/" + pc.runs.astype(str),
        "p50": [_pm(a, b, 2) for a, b in zip(pc.lat_p50_ms_mean, pc.lat_p50_ms_sd, strict=True)],
        "p95": [_pm(a, b, 2) for a, b in zip(pc.lat_p95_ms_mean, pc.lat_p95_ms_sd, strict=True)],
        "p99": [_pm(a, b, 2) for a, b in zip(pc.lat_p99_ms_mean, pc.lat_p99_ms_sd, strict=True)],
        "Max source lag": [_pm(a, b, 0) for a, b in zip(pc.src_max_lag_ms_mean,
                                                          pc.src_max_lag_ms_sd, strict=True)],
    })  # fmt: skip
    lines += [_table(tab, "lrllrrrr"), ""]
    lines += ["The higher rate of each workload is above Hash's measured capacity and at 85–92 % "
              "of the best policy's; queues grow during those runs, so their latencies describe "
              "overload, not a steady state.", ""]  # fmt: skip
    c = d[d.rate == 0].groupby("workload").mean(numeric_only=True)
    lines += ["Measured per-record cost (1 in 64 records by id, after the first 20 % of records; "
              "service = synthetic work + state update), mean over the unpaced runs of all "
              "policies. Fallback: share of sampled records whose key has < 20 samples and "
              "would use the global per-unit mean:", ""]  # fmt: skip
    tab = pd.DataFrame({
        "Workload": c.index, "Samples/run": c.samples_per_run.astype(int),
        "µs per unit, p50": c.svc_per_unit_p50_us_mean.map(lambda v: _f(v, 2)),
        "p99": c.svc_per_unit_p99_us_mean.map(lambda v: _f(v, 1)),
        "CV": c.svc_per_unit_cv_mean.map(lambda v: _f(v, 2)),
        "Per-key CV (median)": c.per_key_cv_median_mean.map(lambda v: _f(v, 2)),
        "Spearman(work, time)": c.spearman_work_svc_mean.map(lambda v: _f(v, 3)),
        "Keys with own estimate": [f"{a:.0f} of {b:.0f}" for a, b in zip(
            c.keys_with_own_estimate_mean, c.keys_sampled_mean, strict=True)],
        "Fallback": c.rare_key_fallback_share_mean.map(lambda v: f"{v * 100:.1f} %"),
    })  # fmt: skip
    lines += [
        _table(tab, "lrrrrrrrr"),
        "",
        "W2 has 1 work unit per record, so there is no "
        "rank correlation to report. The p99 per unit is several times the median "
        "because timed intervals include preemption on the 4 shared cores.",
        "",
    ]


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
        "- **Flink latency and throughput** are measured only in §3b: local MiniCluster, synthetic "
        "per-record work, Hash/Shuffle/PACE-2 only; PACE-2 routes per record in Java (C, E) on "
        "a replayed plan (D, M, P). Every other latency "
        "number is simulated. Not measured: distributed deployment, network bytes, window "
        "completion latency, CheckCo\\*/PKG/PACE-lazy in Flink, online re-planning in Flink.",
        "- **Merge and network cost:** not measured; extra partials is the proxy. Process CPU "
        "and RSS are measured only for the §3b runs.",
        "- **Sa-Stream, Pd-Stream, Dalton:** not reimplemented. CheckCo\\*, D-Choices\\* and "
        "W-Choices\\* are provisional reimplementations from published summaries.",
        "- **Further drift and ablation studies (T14) and baseline-fidelity work (T13):** "
        "skipped by the project owner. The drift-recovery figure from T11 is "
        "`paper/figures/t11_drift_recovery_w4synthetic.pdf`; measured Flink results are a "
        "table (§3b), not a figure.",
        "",
        "Earlier experiments (E1–E7, E10: original PACE on real traces and on the W4 grid) are "
        "historical. Their full tables are committed in `analysis/tables/e*.md`, summarised in "
        "one paragraph of the paper and shown in the dashboard's historical sections; they are "
        "not repeated here.",
        "",
    ]


def render() -> str:
    lines = [
        "# Results",
        "",
        "<!-- Generated by analysis/results_md.py from web/public/data/. Do not edit. -->",
        "",
        "Evidence labels: **SIMULATED** (trace-driven queue simulator, Lindley FIFO per "
        "worker); **MEASURED_FLINK** (Flink MiniCluster, local: routing counts in §3, throughput, "
        "latency and cost in §3b). W4 is "
        "**synthetic**; W1–W3 are real traces. Starred baselines are provisional "
        "reimplementations.",
        "",
    ]
    fresh(lines)
    ablation(lines)
    adaptive(lines)
    new_tier(lines)
    exact_ref(lines)
    measured(lines)
    measured_timing(lines)
    gates(lines)
    missing(lines)
    return "\n".join(lines)


def main() -> None:
    OUT.write_text(render(), encoding="utf-8")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    main()
