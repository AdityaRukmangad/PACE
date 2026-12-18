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
    LINESTYLE,
    SLOTS,
    TEXT2,
    setup,
    style,
)

RES = Path("experiments/results")
FIG = Path("paper/figures")
TAB_MD = Path("analysis/tables")
TAB_TEX = Path("paper/tables")
MAIN = ["pace", "pace_lazy", "checkco", "pkg", "dchoices", "shuffle", "hash", "local_global", "wchoices",
        "salting"]  # fmt: skip


# Re-runs of PACE after the frozen controller/planner fixes (decisions P4-P7) replace the PACE
# rows of an earlier sweep; the baselines' rows are unchanged (only the policy differs).
SUPPLEMENTS = {"e2e3_regime": ["e2e3_regime_pace"]}


def _read(name: str) -> pd.DataFrame | None:
    f = RES / name / "summary.parquet"
    if not f.exists():
        return None
    df = pd.read_parquet(f)
    # the run id is <trace>__P<p>__<policy id>__s<seed>__<eval tag>; runs made before the
    # runner fix carry the implementation name ("pace") in `policy` for every PACE variant
    return df.assign(policy=df.run.str.split("__").str[2])


def _load(name: str) -> pd.DataFrame | None:
    df = _read(name)
    for sup in SUPPLEMENTS.get(name, []):
        s = _read(sup)
        if df is None or s is None:
            continue
        df = pd.concat([df[~df.policy.isin(s.policy.unique())], s], ignore_index=True)
    return df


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


def _splitting(df, pols):
    """Policies that split at all (hash and salting add ~0 partials; they would sit at -inf)."""
    f = df.groupby("policy").fanout_extra_mean.mean()
    return [p for p in pols if f.get(p, 0) >= 0.01]


def _lines(ax, df, x, metric, policies, logy=False, ylim=None):
    a = _agg(df, ["policy", x], metric)
    for pol in policies:
        d = a[a.policy == pol].sort_values(x)
        if d.empty:
            continue
        lab, col, mk = style(pol)
        ax.errorbar(d[x], d["mean"], yerr=d["ci"].fillna(0), label=lab, color=col, marker=mk,
                    capsize=1.5, lw=1.2 if pol != "pace" else 1.8, ms=3.5,
                    ls=LINESTYLE.get(pol, "-"),
                    zorder=3 if pol == "pace" else 2)  # fmt: skip
    if logy:
        ax.set_yscale("log")
    if ylim:
        ax.set_ylim(*ylim)


def _table(df: pd.DataFrame, stem: str, caption: str):
    TAB_MD.mkdir(parents=True, exist_ok=True)
    TAB_TEX.mkdir(parents=True, exist_ok=True)
    (TAB_MD / f"{stem}.md").write_text(
        f"{caption}\n\n" + df.to_markdown(index=False) + "\n", encoding="utf-8"
    )
    tex = df.to_latex(index=False, escape=True, float_format=lambda v: f"{v:.3g}")
    (TAB_TEX / f"{stem}.tex").write_text(f"% {caption}\n" + tex, encoding="utf-8")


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
    fig, axs = plt.subplots(1, 3, figsize=(FULL_W, 2.2), gridspec_kw={"wspace": 0.38})
    d16 = df[df.P == 16]
    _lines(axs[0], d16, "z_s", "slo_attainment", pols, ylim=(-0.03, 1.03))
    axs[0].set(xlabel="Zipf exponent s", ylabel="SLO attainment (epochs)",
               title="(a) P = 16")  # fmt: skip
    _lines(axs[1], d16, "z_s", "lambda_cost_median", pols, logy=True, ylim=(0.8, None))
    axs[1].set(xlabel="Zipf exponent s", ylabel="median per-epoch λ (log)", title="(b) P = 16")
    axs[1].set_yticks([1, 1.5, 2, 3, 4, 6], labels=["1", "1.5", "2", "3", "4", "6"])
    axs[1].minorticks_off()
    _lines(axs[2], d16, "z_s", "fanout_extra_mean", _splitting(d16, pols), logy=True,
           ylim=(0.5, None))  # fmt: skip
    axs[2].set(xlabel="Zipf exponent s", ylabel="extra partials / window (log)",
               title="(c) P = 16")  # fmt: skip
    h, lab = axs[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="lower center", ncol=5, bbox_to_anchor=(0.5, -0.2))
    fig.suptitle("E2: skew sweep, W4 synthetic (hot set reshuffled every 30 min)", x=0.01,
                 ha="left", y=1.04, fontsize=7.5)  # fmt: skip
    _save(fig, "e2_skew_w4synthetic")

    s12 = df[df.z_s == 1.2]
    fig, axs = plt.subplots(1, 2, figsize=(COL_W, 2.0), gridspec_kw={"wspace": 0.45})
    _lines(axs[0], s12, "P", "slo_attainment", pols, ylim=(-0.03, 1.03))
    axs[0].set(xscale="log", xlabel="parallelism P", ylabel="SLO attainment", title="(a) s = 1.2")
    _lines(axs[1], s12, "P", "fanout_extra_mean", _splitting(s12, pols), logy=True,
           ylim=(0.5, None))  # fmt: skip
    axs[1].set(xscale="log", xlabel="parallelism P", ylabel="extra partials / window (log)",
               title="(b) s = 1.2")  # fmt: skip
    for ax in axs:
        ax.set_xticks(sorted(df.P.unique()), labels=[str(p) for p in sorted(df.P.unique())])
        ax.minorticks_off()
    h, lab = axs[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="upper center", ncol=3, bbox_to_anchor=(0.5, -0.1), fontsize=5.8)
    fig.suptitle("E3: scaling, W4 synthetic", x=0.01, ha="left", y=1.04, fontsize=7.5)
    _save(fig, "e3_scaling_w4synthetic")

    regime_map(df)
    summary_table(df, ["z_s", "P"], "e2e3_summary", "E2/E3 (W4 synthetic): mean ± 95 % CI "
                  "over 3 seeds.")  # fmt: skip
    tests_table(df, "e2e3_tests", "E2/E3: PACE vs each baseline, SLO attainment, paired over "
                "(s, P, seed); Wilcoxon signed-rank, Holm-adjusted; Cliff's δ.")  # fmt: skip


# Policies excluded from "best baseline": B2 is an upper bound (source-side combiner cost is not
# modelled, see docs/baseline_notes.md); PACE-lazy is our own variant.
NOT_BASELINE = {"pace", "pace_lazy", "local_global"}
# Panel (a) compares with key-splitting partitioners; round-robin (B3) attains >= 0.96 everywhere
# at 10^3-10^4 extra partials per window and appears in panel (b) instead.
NOT_SPLITTER = NOT_BASELINE | {"shuffle"}
SLO_TARGET = 0.9  # attainment a practitioner would accept for the "cheapest policy" panel


def _short(pol: str) -> str:
    """Cell label: policy name without baseline tags; * marks provisional reimplementations."""
    return style(pol)[0].split(" (")[0]


def cheapest_meeting(a_slo: pd.DataFrame, a_fan: pd.DataFrame, target=SLO_TARGET):
    """Per row: the policy with the fewest extra partials among those with attainment >= target."""
    ok = a_slo >= target
    fan = a_fan.where(ok)
    return fan.idxmin(axis=1).where(ok.any(axis=1), "none")


def regime_map(df):
    """RQ5. (a) PACE SLO attainment minus the best baseline; (b) cheapest policy meeting the
    attainment target (fewest extra partials), PACE variants included."""
    a = df.groupby(["z_s", "P", "policy"]).slo_attainment.mean().unstack("policy")
    f = df.groupby(["z_s", "P", "policy"]).fanout_extra_mean.mean().unstack("policy")
    others = a.drop(columns=[c for c in a.columns if c in NOT_SPLITTER])
    gap = (a["pace"] - others.max(axis=1)).unstack("P")
    best = others.idxmax(axis=1).unstack("P")
    cand = [c for c in a.columns if c != "local_global"]
    win = cheapest_meeting(a[cand], f[cand]).unstack("P")
    fig, axs = plt.subplots(1, 2, figsize=(FULL_W, 2.4), gridspec_kw={"wspace": 0.35})
    ax = axs[0]
    lim = max(0.05, float(np.nanmax(np.abs(gap.to_numpy()))))
    im = ax.imshow(gap.to_numpy(), cmap=plt.get_cmap("RdBu"), vmin=-lim, vmax=lim,
                   aspect="auto", origin="lower")  # fmt: skip
    for i in range(gap.shape[0]):
        for j in range(gap.shape[1]):
            v = gap.iloc[i, j]
            ax.text(j, i, f"{v:+.2f}\n{_short(best.iloc[i, j])}", ha="center",
                    va="center", fontsize=5.2, color="white" if abs(v) > 0.6 * lim else "#191919")  # fmt: skip
    cb = fig.colorbar(im, ax=ax, fraction=0.05, pad=0.02)
    cb.set_label("PACE − best", fontsize=6.5)
    ax.set_title("(a) attainment: PACE − best key-splitting baseline", loc="left")
    ax = axs[1]
    ax.imshow(np.zeros(win.shape), cmap="Greys", vmin=0, vmax=1, aspect="auto", origin="lower")
    for i in range(win.shape[0]):
        for j in range(win.shape[1]):
            w = win.iloc[i, j]
            lab, col, _ = style(w) if w != "none" else ("none", GREY, None)
            ax.add_patch(plt.Rectangle((j - 0.46, i - 0.42), 0.92, 0.84, color=col, alpha=0.22,
                                       lw=0))  # fmt: skip
            ax.text(j, i, _short(w) if w != "none" else "none", ha="center", va="center",
                    fontsize=5.4, color="#191919")  # fmt: skip
    ax.set_title(f"(b) fewest extra partials with attainment ≥ {SLO_TARGET}", loc="left")
    for ax in axs:
        ax.grid(False)
        ax.set_xticks(range(gap.shape[1]), labels=[str(c) for c in gap.columns])
        ax.set_yticks(range(gap.shape[0]), labels=[f"{r:g}" for r in gap.index])
        ax.set(xlabel="parallelism P")
    axs[0].set_ylabel("Zipf exponent s")
    fig.suptitle("RQ5 regime map, W4 synthetic (B2 excluded: upper bound; B3 only in (b))", x=0.01, ha="left",
                 y=1.03, fontsize=7.5)  # fmt: skip
    _save(fig, "e2e3_regime_map_w4synthetic")
    out = pd.DataFrame({"gap": gap.stack(), "best_baseline": best.stack(),
                        "cheapest_meeting": win.stack()}).reset_index()  # fmt: skip
    _table(out, "e2e3_regime", f"RQ5 regime map (W4 synthetic): PACE attainment gap to the best "
           f"baseline (B2 excluded) and the cheapest policy with attainment ≥ {SLO_TARGET}.")  # fmt: skip
    return out


# ------------------------------------------------------------------------------- E4 drift
def _regime_label(r):
    if not r.get("z_drift_period_s"):
        return "no drift"
    mode = "daily" if r.get("daily") else r.get("z_drift_mode", "")
    return f"{mode} {int(r['z_drift_period_s'] // 60)} min"


HATCHES = ["////", "....", "xxxx", "\\\\"]


def _bars(ax, df, group, metric, policies, labels=None, groups=None):
    """Grouped bars: mean over seeds, each seed a dot."""
    groups = groups or list(dict.fromkeys(df[group]))
    width = 0.8 / len(policies)
    for i, pol in enumerate(policies):
        g = df[df.policy == pol]
        mean = g.groupby(group)[metric].mean().reindex(groups)
        # PACE variants outside the main set: grey with a hatch each (palette stays <= 8 hues)
        if pol in MAIN:
            lab, col, _ = style(pol)
            hatch = None
        else:
            lab, col, hatch = labels.get(pol, pol), "#d0d0d0", HATCHES[i % len(HATCHES)]
        x = np.arange(len(groups)) + (i - (len(policies) - 1) / 2) * width
        ax.bar(x, mean, width * 0.9, color=col, label=lab, hatch=hatch,
               edgecolor="white" if hatch is None else TEXT2, linewidth=0.3)  # fmt: skip
        for xi, gr in zip(x, groups, strict=True):
            v = g.loc[g[group] == gr, metric].to_numpy()
            ax.scatter(np.full(v.size, xi), v, s=3, color=TEXT2, lw=0, zorder=3)
    ax.set_xticks(range(len(groups)), labels=groups)


def fig_e4():
    df = _load("e4_drift")
    per = _load("e4_periodic")
    frames = [x for x in (df, per) if x is not None]
    if not frames:
        return
    d = pd.concat(frames, ignore_index=True)
    d["regime"] = d.apply(_regime_label, axis=1)
    pols = [p for p in MAIN if p in set(d.policy) and p != "hash"]
    pols += [p for p in dict.fromkeys(d.policy) if p not in MAIN]
    order = ["no drift", "rotate 30 min", "shuffle 30 min", "rotate 5 min", "shuffle 5 min",
             "daily 180 min"]  # fmt: skip
    groups = [g for g in order if g in set(d.regime)]
    fig, ax = plt.subplots(figsize=(FULL_W, 2.0))
    _bars(ax, d, "regime", "slo_attainment", pols, ABLATION_LABEL, groups)
    ax.set(ylabel="SLO attainment", ylim=(0, 1.05))
    ax.legend(ncol=5, loc="lower center", bbox_to_anchor=(0.5, -0.45))
    ax.set_title("E4: shifting skew, W4 synthetic (s = 1.1, P = 16; hash: 0 everywhere, not "
                 "shown); bars: mean, dots: seeds", loc="left")  # fmt: skip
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
    pols = [p for p in MAIN if p in pols] + [p for p in pols if p not in MAIN]
    abl_mk = dict(zip([p for p in pols if p not in MAIN], ["o", "s", "^", "D"], strict=False))
    fig, axs = plt.subplots(1, 2, figsize=(COL_W, 2.0), gridspec_kw={"wspace": 0.45})
    for ax, metric, lab in ((axs[0], "slo_attainment", "SLO attainment"),
                            (axs[1], "lambda_cost_median", "median λ_cost (log)")):  # fmt: skip
        for pol in pols:
            g = df[df.policy == pol]
            m = g.groupby("z_cost_cv")[metric].mean()
            if pol in MAIN:
                name, col, mk = style(pol)
                ls = LINESTYLE.get(pol, "-")
            else:
                name, col, mk, ls = ABLATION_LABEL.get(pol, pol), GREY, abl_mk[pol], ":"
            ax.plot(m.index, m.to_numpy(), color=col, marker=mk, ls=ls, ms=3.5, label=name,
                    lw=1.8 if pol == "pace" else 1.1, zorder=3 if pol == "pace" else 2)  # fmt: skip
            ax.scatter(g.z_cost_cv, g[metric], s=3, color=col, alpha=0.5, lw=0, zorder=1)
        ax.set(xlabel="per-key cost CV", ylabel=lab)
    axs[0].set_ylim(-0.03, 1.03)
    axs[1].set_yscale("log")
    axs[1].set_yticks([1, 1.5, 2, 3, 4], labels=["1", "1.5", "2", "3", "4"])
    axs[1].minorticks_off()
    h, lab = axs[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="upper center", ncol=3, bbox_to_anchor=(0.5, -0.1), fontsize=5.8)
    fig.suptitle("E5: per-key cost, W4 synthetic (s = 1.1, P = 16)", x=0.01, ha="left", y=1.04,
                 fontsize=7.5)  # fmt: skip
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
    hi = ["pace", "pace_lazy", "checkco"]  # three coloured series, the rest grey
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
    """Mean over seeds as bars, each seed as a dot (with 2-3 seeds a t-interval is uninformative)."""
    order = list(dict.fromkeys(df.policy))
    fig, axs = plt.subplots(1, 2, figsize=(FULL_W * 0.75, 0.25 * len(order) + 0.6), sharey=True)
    y = np.arange(len(order))[::-1]
    for ax, col, xl in ((axs[0], "slo_attainment", "SLO attainment"),
                        (axs[1], "fanout_extra_mean", "extra partials / window")):  # fmt: skip
        mean = df.groupby("policy")[col].mean()
        ax.barh(y, mean.loc[order], height=0.7,
                color=[style(o)[1] if o in ("pace", "pace_lazy") else GREY for o in order])  # fmt: skip
        for yi, o in zip(y, order, strict=True):
            v = df.loc[df.policy == o, col].to_numpy()
            ax.scatter(v, np.full(v.size, yi), s=6, color=TEXT2, zorder=3, lw=0)
            ax.text(max(mean.loc[o], v.max()), yi, f"  {mean.loc[o]:.3g}", va="center",
                    fontsize=5.5, color=TEXT2)  # fmt: skip
        ax.set_xlabel(xl)
    axs[0].set_xlim(0, 1.12)
    axs[1].set_xlim(0, None)
    axs[0].set_yticks(y, labels=[label_of(o) for o in order])
    fig.suptitle(title + "; bars: mean, dots: seeds", x=0.01, ha="left", y=1.02, fontsize=7.5)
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
           lambda o: {"pace": "PACE defaults (q 0.9, K 1000, g_min 0.1)",
                      "pace_lazy": "PACE-lazy"}.get(o, o))  # fmt: skip
    summary_table(df, [], "e10_summary", "E10 sensitivity (W4 synthetic): mean ± 95 % CI.")


# --------------------------------------------------------------------------- E1 real traces
REAL_LABEL = {  # (experiment, trace, cost model) -> (label, macro tag)
    ("e1_real_w1_peak", "w1_nyc_zone_e60s_from1555200s_to2419200s", "uniform"): (
        "W1 zone (60 s)",
        "RealWone",
    ),
    ("e1_real_w23", "w2_wiki_e10s", "uniform"): ("W2 wiki (10 s)", "RealWiki"),
    ("e1_real_w23", "w2_wiki_e10s_rebin60s", "uniform"): ("W2 wiki (60 s)", "RealWikiSixty"),
    ("e1_real_w23", "w2_wiki_e10s", "keystats"): ("W2 wiki, cost proxy", "RealWikiCost"),
    ("e1_real_w23", "w2_wiki_title_e10s", "uniform"): ("W2 wiki:title", "RealTitle"),
    ("e1_real_w23", "w3_like_subject_e10s", "uniform"): ("W3 likes (control)", "RealLikes"),
    # disclosed variant: capacity sized for the mean epoch (overloaded at W1's daily peak)
    ("e1_real_w1", "w1_nyc_zone_e60s_from1555200s_to2419200s", "uniform"): (
        "W1 zone, mean-sized",
        "RealWoneMean",
    ),
}
REAL_MAIN = [v[0] for v in REAL_LABEL.values() if "mean-sized" not in v[0]]


def load_real() -> pd.DataFrame | None:
    frames = []
    for exp in ("e1_real_w1_peak", "e1_real_w23", "e1_real_w1"):
        x = _load(exp)
        if x is not None:
            frames.append(x.assign(exp=exp))
    if not frames:
        return None
    d = pd.concat(frames, ignore_index=True)
    key = list(zip(d.exp, d.trace, d.cost_model.fillna("uniform"), strict=True))
    d["label"] = [REAL_LABEL.get(k, (f"{k[1]} {k[2]}", "RealX"))[0] for k in key]
    d["tag"] = [REAL_LABEL.get(k, ("", "RealX"))[1] for k in key]
    d["workload"] = d["label"]  # pairing key for the tests
    return d


def fig_e1():
    d = load_real()
    if d is None:
        return
    full = d
    d = d[d.label.isin(REAL_MAIN)]
    order = [lab for lab in REAL_MAIN if lab in set(d.label)]
    pols = [p for p in MAIN if p in set(d.policy)]
    hi = {"pace", "pace_lazy", "checkco", "pkg", "dchoices", "wchoices"}
    p16 = d[d.P == 16]
    n = len(order)
    cols = 3
    rows = int(np.ceil(n / cols))
    fig, axs = plt.subplots(rows, cols, figsize=(FULL_W, 2.0 * rows), sharey=True,
                            gridspec_kw={"hspace": 0.55, "wspace": 0.12})  # fmt: skip
    for ax, lab in zip(np.atleast_1d(axs).ravel(), order, strict=False):
        g = p16[p16.label == lab].groupby("policy")[["fanout_extra_mean", "slo_attainment"]].mean()
        for pol in pols:
            if pol not in g.index:
                continue
            name, col, mk = style(pol)
            x, y = g.loc[pol, "fanout_extra_mean"] + 1, g.loc[pol, "slo_attainment"]
            ec = None if mk in ("x", "+", "1", "2", "3", "4") else "white"
            ax.scatter(x, y, color=col if pol in hi else GREY, marker=mk, s=22, lw=0.4,
                       edgecolor=ec, zorder=3 if pol in hi else 2, label=name)  # fmt: skip
        ax.set(xscale="log", title=lab, ylim=(-0.04, 1.04))
        ax.set_xlabel("extra partials / window + 1 (log)")
    for ax in np.atleast_1d(axs).ravel()[n:]:
        ax.axis("off")
    for ax in np.atleast_1d(axs)[..., 0].ravel() if rows > 1 else [np.atleast_1d(axs)[0]]:
        ax.set_ylabel("SLO attainment")
    h, lab = np.atleast_1d(axs).ravel()[0].get_legend_handles_labels()
    fig.legend(h, lab, loc="upper center", ncol=5, bbox_to_anchor=(0.5, 0.0))
    fig.suptitle("E1: real traces at P = 16 (mean over 3 seeds of the queue model); grey: other "
                 "policies", x=0.01, ha="left", y=1.02, fontsize=7.5)  # fmt: skip
    _save(fig, "e1_real")
    summary_table(full, ["label", "P"], "e1_summary", "E1 on real traces: mean ± 95 % CI over 3 "
                  "seeds of the queue model.")  # fmt: skip
    tests_table(d, "e1_tests", "E1: PACE vs each baseline, SLO attainment, paired over "
                "(workload, P, seed).")  # fmt: skip
    # compact paper table: attainment and extra partials at P = 16
    t = p16.groupby(["policy", "label"])[["slo_attainment", "fanout_extra_mean"]].mean()
    rows_tex = []
    for pol in pols:
        cells = []
        for lab in order:
            if (pol, lab) in t.index:
                a, f = t.loc[(pol, lab)]
                cells.append(f"{a:.2f} / {f:.0f}" if f >= 10 else f"{a:.2f} / {f:.1f}")
            else:
                cells.append("--")
        rows_tex.append(f"{style(pol)[0]} & " + " & ".join(cells) + r" \\")
    head = " & ".join(lab.replace("_", r"\_") for lab in order)
    tex = ("\\begin{tabular}{l" + "c" * len(order) + "}\n\\toprule\nPolicy & " + head
           + r" \\" + "\n\\midrule\n" + "\n".join(rows_tex) + "\n\\bottomrule\n\\end{tabular}\n")  # fmt: skip
    TAB_TEX.mkdir(parents=True, exist_ok=True)
    (TAB_TEX / "e1_paper.tex").write_text(tex, encoding="utf-8")


# ------------------------------------------------- E1 low-rate revision (24 h replays, hours 12-24)
DAY_LABEL = {  # (experiment, trace, cost model) -> (label, macro tag)
    ("e1_real_24h_w2", "w2_24h_wiki_e10s_from41400s_to86400s", "uniform"): ("W2 wiki", "DayWiki"),
    ("e1_real_24h_w2", "w2_24h_wiki_title_e10s_from41400s_to86400s", "uniform"): (
        "W2 wiki:title",
        "DayTitle",
    ),
    ("e1_real_24h_w2", "w2_24h_wiki_e10s_from41400s_to86400s", "keystats"): (
        "W2 wiki, cost proxy",
        "DayWikiCost",
    ),
    ("e1_real_24h_w3", "w3_24h_like_subject_e10s_from41400s_to86400s", "uniform"): (
        "W3 likes (control)",
        "DayLikes",
    ),
}
DAY_POLICIES = ["pace", "pace_ab", "pace_abc", "pace_c", "pace_lazy", "checkco", "pkg",
                "dchoices", "wchoices", "shuffle", "local_global", "hash"]  # fmt: skip


def load_day() -> pd.DataFrame | None:
    frames = []
    for exp in ("e1_real_24h_w2", "e1_real_24h_w3"):
        x = _load(exp)
        if x is not None:
            frames.append(x.assign(exp=exp))
    if not frames:
        return None
    d = pd.concat(frames, ignore_index=True)
    key = list(zip(d.exp, d.trace, d.cost_model.fillna("uniform"), strict=True))
    d["label"] = [DAY_LABEL.get(k, (f"{k[1]} {k[2]}", "DayX"))[0] for k in key]
    d["tag"] = [DAY_LABEL.get(k, ("", "DayX"))[1] for k in key]
    d["workload"] = d["label"]
    return d


def fig_e1_day():
    d = load_day()
    if d is None:
        return
    order = [v[0] for v in DAY_LABEL.values() if v[0] in set(d.label)]
    summary_table(d, ["label", "P"], "e1_24h_summary", "E1 low-rate revision, hours 12-24 of "
                  "the 24 h replays: mean ± 95 % CI over seeds (W3: 1 seed).")  # fmt: skip
    w2 = d[d.exp == "e1_real_24h_w2"]
    for v in ("pace_c", "pace_abc"):
        tests_table(w2[w2.policy.isin([v, *[p for p in DAY_POLICIES if not p.startswith("pace")]])]
                    .replace({"policy": {v: "pace"}}), f"e1_24h_tests_{v}",
                    f"E1 24 h, W2: {v} vs each baseline, paired over (workload, P, seed).")  # fmt: skip
    t = d.groupby(["policy", "label", "P"])[["slo_attainment", "fanout_extra_mean"]].mean()
    lines = []
    for pol in [p for p in DAY_POLICIES if p in set(d.policy)]:
        cells = []
        for lab in order:
            for p in (8, 16, 32):
                if (pol, lab, p) in t.index:
                    a, f = t.loc[(pol, lab, p)]
                    cells.append(f"{a:.2f}/{f:.0f}" if f >= 10 else f"{a:.2f}/{f:.1f}")
                else:
                    cells.append("--")
        lines.append(f"{style(pol)[0]} & " + " & ".join(cells) + r" \\")
    head1 = " & ".join(f"\\multicolumn{{3}}{{c}}{{{lab}}}" for lab in order)
    head2 = " & ".join(["$8$ & $16$ & $32$"] * len(order))
    tex = ("\\begin{tabular}{@{}l" + "ccc" * len(order) + "@{}}\n\\toprule\n & " + head1
           + r" \\" + "\n$P$ & " + head2 + r" \\" + "\n\\midrule\n" + "\n".join(lines)
           + "\n\\bottomrule\n\\end{tabular}\n")  # fmt: skip
    (TAB_TEX / "e1_24h_paper.tex").write_text(tex, encoding="utf-8")


def main():
    setup()
    done = []
    for f in (fig_e0, fig_e1, fig_e1_day, fig_e2e3, fig_e4, fig_e5, fig_e6, fig_e7, fig_e10):
        try:
            f()
            done.append(f.__name__)
        except Exception as e:  # noqa: BLE001 — report and keep going with other figures
            print(f"{f.__name__} failed: {e!r}")
            raise
    print(json.dumps(done))


if __name__ == "__main__":
    main()
