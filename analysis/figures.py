"""All figures and tables from experiment results (``make figs``). Skips missing experiments.

Figures go to paper/figures/ (PDF + PNG), tables to analysis/tables/ (Markdown) and
paper/tables/ (LaTeX). Every figure built from W4 data says "synthetic" in its file name and
axis text (rule 5).
"""

from __future__ import annotations

import json
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from analysis.stats import ci95, paired_vs
from analysis.style import (
    ABLATION_LABEL,
    COL_W,
    FULL_W,
    GREY,
    SLOTS,
    TEXT2,
    setup,
    style,
)

RES = Path("experiments/results")
FIG = Path("paper/figures")
TAB_MD = Path("analysis/tables")
TAB_TEX = Path("paper/tables")
MAIN = ["pace", "checkco", "pkg", "dchoices", "shuffle", "hash", "local_global", "wchoices",
        "salting"]  # fmt: skip


def _load(name: str) -> pd.DataFrame | None:
    f = RES / name / "summary.parquet"
    return pd.read_parquet(f) if f.exists() else None


def _save(fig, stem: str):
    FIG.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG / f"{stem}.pdf", bbox_inches="tight")
    fig.savefig(FIG / f"{stem}.png", bbox_inches="tight", dpi=200)
    plt.close(fig)


def _agg(df, by, metric):
    rows = []
    for key, g in df.groupby(by):
        m, h, n = ci95(g[metric])
        rows.append((*(key if isinstance(key, tuple) else (key,)), m, h, n))
    return pd.DataFrame(rows, columns=[*by, "mean", "ci", "n"])


def _lines(ax, df, x, metric, policies, logy=False, ylim=None):
    a = _agg(df, ["policy", x], metric)
    for pol in policies:
        d = a[a.policy == pol].sort_values(x)
        if d.empty:
            continue
        lab, col, mk = style(pol)
        ax.errorbar(d[x], d["mean"], yerr=d["ci"].fillna(0), label=lab, color=col, marker=mk,
                    capsize=1.5, lw=1.2 if pol != "pace" else 1.8, ms=3.5,
                    zorder=3 if pol == "pace" else 2)  # fmt: skip
    if logy:
        ax.set_yscale("log")
    if ylim:
        ax.set_ylim(*ylim)


def _table(df: pd.DataFrame, stem: str, caption: str):
    TAB_MD.mkdir(parents=True, exist_ok=True)
    TAB_TEX.mkdir(parents=True, exist_ok=True)
    (TAB_MD / f"{stem}.md").write_text(f"{caption}\n\n" + df.to_markdown(index=False) + "\n")
    tex = df.to_latex(index=False, escape=True, float_format=lambda v: f"{v:.3g}")
    (TAB_TEX / f"{stem}.tex").write_text(f"% {caption}\n" + tex)


def _fmt(m, h):
    return "–" if np.isnan(m) else (f"{m:.3f}" if np.isnan(h) else f"{m:.3f} ± {h:.3f}")


def summary_table(df, keys, stem, caption, policies=None):
    metrics = [("slo_attainment", "SLO att."), ("p99_over_slo", "p99/T"),
               ("lambda_cost_median", "λ_cost med."), ("fanout_extra_mean", "extra F"),
               ("throughput_rel", "rel. thr.")]  # fmt: skip
    rows = []
    for key, g in df.groupby([*keys, "policy"]):
        if policies and key[-1] not in policies:
            continue
        r = dict(zip([*keys, "policy"], key if isinstance(key, tuple) else (key,), strict=True))
        for m, lab in metrics:
            if m in g:
                r[lab] = _fmt(*ci95(g[m])[:2])
        rows.append(r)
    t = pd.DataFrame(rows)
    _table(t, stem, caption)
    return t


def tests_table(df, stem, caption, metric="slo_attainment"):
    t = paired_vs(df, metric)
    if len(t):
        _table(t.round(4), stem, caption)
    return t


# --------------------------------------------------------------------------------- E0 fidelity
def fig_e0():
    f = RES / "e0_fidelity" / "per_epoch.parquet"
    if not f.exists():
        return
    d = pd.read_parquet(f)
    s = pd.read_csv(RES / "e0_fidelity" / "summary.csv")
    fig, ax = plt.subplots(figsize=(COL_W, 2.4))
    for i, p in enumerate(sorted(d.P.unique())):
        g = d[d.P == p]
        ax.scatter(g.lambda_sim, g.lambda_flink, s=9, color=SLOTS[i], label=f"P = {p}",
                   edgecolor="white", linewidth=0.4, zorder=3)  # fmt: skip
    lo, hi = (
        d[["lambda_sim", "lambda_flink"]].min().min(),
        d[["lambda_sim", "lambda_flink"]].max().max(),
    )
    ax.plot([lo, hi], [lo, hi], color=TEXT2, lw=0.8, ls="--", zorder=1)
    ax.set_xlabel("per-epoch λ, simulator")
    ax.set_ylabel("per-epoch λ, Flink (MiniCluster)")
    ax.legend(loc="upper left")
    ax.set_title("E0-lite: routing fidelity, W4 synthetic, 5 policies", loc="left")
    _save(fig, "e0_fidelity_w4synthetic")
    _table(s.round(5), "e0_fidelity", "E0-lite: simulator vs Flink per-subtask record counts "
           "(W4 synthetic, 600 s, 60 epochs).")  # fmt: skip


# ------------------------------------------------------------------- E2/E3 skew × scale regime
def fig_e2e3():
    df = _load("e2e3_regime")
    if df is None:
        return
    pols = [p for p in MAIN if p in df.policy.unique()]
    fig, axs = plt.subplots(1, 3, figsize=(FULL_W, 2.2))
    d16 = df[df.P == 16]
    _lines(axs[0], d16, "z_s", "slo_attainment", pols, ylim=(-0.03, 1.03))
    axs[0].set(xlabel="Zipf exponent s", ylabel="SLO attainment (epochs)",
               title="(a) P = 16")  # fmt: skip
    _lines(axs[1], d16, "z_s", "lambda_cost_median", pols, logy=True)
    axs[1].set(xlabel="Zipf exponent s", ylabel="median per-epoch λ (log)", title="(b) P = 16")
    _lines(axs[2], d16, "z_s", "fanout_extra_mean", [p for p in pols if p != "hash"],
           logy=True)  # fmt: skip
    axs[2].set(xlabel="Zipf exponent s", ylabel="extra partials / window (log)",
               title="(c) P = 16")  # fmt: skip
    h, lab = axs[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="lower center", ncol=5, bbox_to_anchor=(0.5, -0.2))
    fig.suptitle("E2: skew sweep, W4 synthetic (hot set reshuffled every 30 min)", x=0.01,
                 ha="left", y=1.04, fontsize=7.5)  # fmt: skip
    _save(fig, "e2_skew_w4synthetic")

    s12 = df[df.z_s == 1.2]
    fig, axs = plt.subplots(1, 2, figsize=(FULL_W * 0.7, 2.2))
    _lines(axs[0], s12, "P", "slo_attainment", pols, ylim=(-0.03, 1.03))
    axs[0].set(xscale="log", xlabel="parallelism P", ylabel="SLO attainment", title="(a) s = 1.2")
    _lines(axs[1], s12, "P", "fanout_extra_mean", [p for p in pols if p != "hash"], logy=True)
    axs[1].set(xscale="log", xlabel="parallelism P", ylabel="extra partials / window (log)",
               title="(b) s = 1.2")  # fmt: skip
    for ax in axs:
        ax.set_xticks(sorted(df.P.unique()), labels=[str(p) for p in sorted(df.P.unique())])
        ax.minorticks_off()
    h, lab = axs[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="center left", bbox_to_anchor=(1.0, 0.5))
    fig.suptitle("E3: scaling, W4 synthetic", x=0.01, ha="left", y=1.04, fontsize=7.5)
    _save(fig, "e3_scaling_w4synthetic")

    # regime map: PACE SLO attainment minus the best other policy, per (s, P)
    a = df.groupby(["z_s", "P", "policy"]).slo_attainment.mean().unstack("policy")
    others = a.drop(columns=["pace"])
    gap = (a["pace"] - others.max(axis=1)).unstack("P")
    best = others.idxmax(axis=1).unstack("P")
    fig, ax = plt.subplots(figsize=(COL_W, 2.3))
    lim = max(0.05, float(np.nanmax(np.abs(gap.to_numpy()))))
    cmap = plt.get_cmap("RdBu")  # diverging, neutral midpoint at 0
    im = ax.imshow(gap.to_numpy(), cmap=cmap, vmin=-lim, vmax=lim, aspect="auto",
                   origin="lower")  # fmt: skip
    ax.grid(False)
    ax.set_xticks(range(gap.shape[1]), labels=[str(c) for c in gap.columns])
    ax.set_yticks(range(gap.shape[0]), labels=[f"{r:g}" for r in gap.index])
    ax.set(xlabel="parallelism P", ylabel="Zipf exponent s")
    for i in range(gap.shape[0]):
        for j in range(gap.shape[1]):
            v = gap.iloc[i, j]
            ax.text(j, i, f"{v:+.2f}\n{style(best.iloc[i, j])[0].split(' ')[0]}", ha="center",
                    va="center", fontsize=5.2, color="white" if abs(v) > 0.6 * lim else "#191919")  # fmt: skip
    cb = fig.colorbar(im, ax=ax, fraction=0.05, pad=0.02)
    cb.set_label("PACE − best baseline\n(SLO attainment)", fontsize=6.5)
    ax.set_title("RQ5 regime map, W4 synthetic (cell: gap, best baseline)", loc="left")
    _save(fig, "e2e3_regime_map_w4synthetic")
    summary_table(df, ["z_s", "P"], "e2e3_summary", "E2/E3 (W4 synthetic): mean ± 95 % CI "
                  "over 3 seeds.")  # fmt: skip
    tests_table(df, "e2e3_tests", "E2/E3: PACE vs each baseline, SLO attainment, paired over "
                "(s, P, seed); Wilcoxon signed-rank, Holm-adjusted; Cliff's δ.")  # fmt: skip


# ------------------------------------------------------------------------------- E4 drift
def _regime_label(r):
    if not r.get("z_drift_period_s"):
        return "no drift"
    mode = "daily" if r.get("daily") else r.get("z_drift_mode", "")
    return f"{mode} {int(r['z_drift_period_s'] // 60)} min"


def _bars(ax, df, group, metric, policies, labels=None):
    a = _agg(df, ["policy", group], metric)
    groups = list(dict.fromkeys(df[group]))
    width = 0.8 / len(policies)
    for i, pol in enumerate(policies):
        d = a[a.policy == pol].set_index(group).reindex(groups)
        lab, col, _ = style(pol) if pol in MAIN else (labels.get(pol, pol), SLOTS[i % 8], None)
        ax.bar(np.arange(len(groups)) + (i - (len(policies) - 1) / 2) * width, d["mean"],
               width * 0.9, yerr=d["ci"].fillna(0), color=col, label=lab,
               error_kw={"lw": 0.6, "capsize": 1})  # fmt: skip
    ax.set_xticks(range(len(groups)), labels=groups)


def fig_e4():
    df = _load("e4_drift")
    per = _load("e4_periodic")
    frames = [x for x in (df, per) if x is not None]
    if not frames:
        return
    d = pd.concat(frames, ignore_index=True)
    d["regime"] = d.apply(_regime_label, axis=1)
    pols = list(dict.fromkeys(d.policy))
    lbl = {"pace_s": "A3 PACE-S (reactive)", "pace_f": "A1 PACE-F", "pace_noq": "PACE, no margin"}
    fig, ax = plt.subplots(figsize=(FULL_W, 2.0))
    _bars(ax, d, "regime", "slo_attainment", pols, lbl)
    ax.set(ylabel="SLO attainment", ylim=(0, 1.05))
    ax.legend(ncol=8, loc="lower center", bbox_to_anchor=(0.5, -0.38))
    ax.set_title("E4: shifting skew, W4 synthetic (s = 1.1, P = 16)", loc="left")
    _save(fig, "e4_drift_w4synthetic")
    summary_table(d, ["regime"], "e4_summary", "E4 (W4 synthetic): mean ± 95 % CI over 3 seeds.")
    tests_table(d.assign(workload=d.workload + d.regime), "e4_tests",
                "E4: PACE vs each policy, SLO attainment, paired over (regime, seed).")  # fmt: skip


# ------------------------------------------------------------------------------- E5 cost
def fig_e5():
    df = _load("e5_cost")
    if df is None:
        return
    pols = list(dict.fromkeys(df.policy))
    fig, axs = plt.subplots(1, 2, figsize=(FULL_W * 0.7, 2.2))
    cols = {p: style(p)[1] if p in MAIN else SLOTS[(i + 4) % 8] for i, p in enumerate(pols)}
    for ax, metric, lab in ((axs[0], "slo_attainment", "SLO attainment"),
                            (axs[1], "lambda_cost_median", "median per-epoch λ_cost")):  # fmt: skip
        a = _agg(df, ["policy", "z_cost_cv"], metric)
        for pol in pols:
            g = a[a.policy == pol].sort_values("z_cost_cv")
            name = style(pol)[0] if pol in MAIN else ABLATION_LABEL.get(pol, pol)
            ax.errorbar(g.z_cost_cv, g["mean"], yerr=g["ci"].fillna(0), label=name,
                        color=cols[pol], marker=style(pol)[2] if pol in MAIN else "o",
                        ls="-" if pol in MAIN else "--", capsize=1.5, ms=3.5)  # fmt: skip
        ax.set(xlabel="per-key cost CV", ylabel=lab)
    axs[1].set_yscale("log")
    h, lab = axs[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="center left", bbox_to_anchor=(1.0, 0.5))
    fig.suptitle("E5: heterogeneous per-key cost, W4 synthetic (s = 1.1, P = 16)", x=0.01,
                 ha="left", y=1.04, fontsize=7.5)  # fmt: skip
    _save(fig, "e5_cost_w4synthetic")
    summary_table(df, ["z_cost_cv"], "e5_summary", "E5 (W4 synthetic): mean ± 95 % CI.")
    tests_table(df.assign(workload=df.workload), "e5_tests",
                "E5: PACE vs each policy, SLO attainment, paired over (cost CV, seed).")  # fmt: skip


# ------------------------------------------------------------------------------- E6 SLO
def fig_e6():
    df = _load("e6_slo")
    if df is None:
        return
    loads = sorted(df.ev_load.unique())
    fig, axs = plt.subplots(1, len(loads), figsize=(FULL_W, 2.2), sharey=True)
    hi = ["pace", "checkco", "pkg"]  # all-pairs cap: three coloured series, the rest grey
    for ax, ld in zip(np.atleast_1d(axs), loads, strict=True):
        g = df[df.ev_load == ld].groupby(["policy", "ev_slo_factor"])[
            ["fanout_extra_mean", "slo_attainment"]].mean().reset_index()  # fmt: skip
        for pol in g.policy.unique():
            d = g[g.policy == pol].sort_values("ev_slo_factor")
            lab, col, mk = style(pol)
            col = col if pol in hi else GREY
            ax.plot(d.fanout_extra_mean + 1, d.slo_attainment, color=col, marker=mk, ms=4,
                    lw=0.8, label=lab, mec="white", mew=0.4, zorder=3 if pol in hi else 2)  # fmt: skip
            last = d.iloc[-1]
            ax.annotate(lab.split(" ")[0], (last.fanout_extra_mean + 1, last.slo_attainment),
                        fontsize=5.5, color=TEXT2, xytext=(3, 0), textcoords="offset points")  # fmt: skip
        ax.set(xscale="log", xlabel="extra partials / window + 1 (log)",
               title=f"load {ld:g}")  # fmt: skip
    np.atleast_1d(axs)[0].set_ylabel("SLO attainment")
    fig.suptitle("E6: SLO attainment vs fan-out, SLO factor 3–20 (points), W4 synthetic, "
                 "cost CV 0.5", x=0.01, ha="left", y=1.04, fontsize=7.5)  # fmt: skip
    _save(fig, "e6_slo_pareto_w4synthetic")
    summary_table(df, ["ev_load", "ev_slo_factor"], "e6_summary",
                  "E6 (W4 synthetic): mean ± 95 % CI.")  # fmt: skip
    tests_table(df, "e6_tests", "E6: PACE vs each policy, SLO attainment, paired over "
                "(load, SLO factor, seed).")  # fmt: skip


# ------------------------------------------------------------------------- E7 / E10 bars
def _hbars(df, stem, title, label_of):
    a = _agg(df, ["policy"], "slo_attainment").set_index("policy")
    f = _agg(df, ["policy"], "fanout_extra_mean").set_index("policy")
    order = list(dict.fromkeys(df.policy))
    fig, axs = plt.subplots(1, 2, figsize=(FULL_W * 0.75, 0.25 * len(order) + 0.6), sharey=True)
    y = np.arange(len(order))[::-1]
    for ax, t, xl in ((axs[0], a, "SLO attainment"), (axs[1], f, "extra partials / window")):
        ax.barh(y, t.loc[order, "mean"], xerr=t.loc[order, "ci"].fillna(0), height=0.7,
                color=[SLOTS[0] if o == "pace" else GREY for o in order],
                error_kw={"lw": 0.6, "capsize": 1})  # fmt: skip
        ax.set_xlabel(xl)
        for yi, o in zip(y, order, strict=True):
            ax.text(t.loc[o, "mean"], yi, f" {t.loc[o, 'mean']:.3g}", va="center", fontsize=5.5,
                    color=TEXT2)  # fmt: skip
    axs[0].set_yticks(y, labels=[label_of(o) for o in order])
    fig.suptitle(title, x=0.01, ha="left", y=1.02, fontsize=7.5)
    _save(fig, stem)


def fig_e7():
    df = _load("e7_ablation")
    if df is None:
        return
    df = df.assign(regime=df.apply(_regime_label, axis=1))
    for reg, g in df.groupby("regime"):
        _hbars(g, f"e7_ablation_{reg.replace(' ', '')}_w4synthetic",
               f"E7: ablation, W4 synthetic ({reg}, cost CV 1, P = 16)",
               lambda o: ABLATION_LABEL.get(o, o))  # fmt: skip
    summary_table(df, ["regime"], "e7_summary", "E7 ablation (W4 synthetic): mean ± 95 % CI.")


def fig_e10():
    df = _load("e10_sensitivity")
    if df is None:
        return
    _hbars(df, "e10_sensitivity_w4synthetic",
           "E10: sensitivity of PACE (W4 synthetic, cost CV 1, P = 16)",
           lambda o: "defaults (q 0.9, K 1000, g_min 0.1)" if o == "pace" else o)  # fmt: skip
    summary_table(df, [], "e10_summary", "E10 sensitivity (W4 synthetic): mean ± 95 % CI.")


def main():
    setup()
    done = []
    for f in (fig_e0, fig_e2e3, fig_e4, fig_e5, fig_e6, fig_e7, fig_e10):
        try:
            f()
            done.append(f.__name__)
        except Exception as e:  # noqa: BLE001 — report and keep going with other figures
            print(f"{f.__name__} failed: {e!r}")
            raise
    print(json.dumps(done))


if __name__ == "__main__":
    main()
