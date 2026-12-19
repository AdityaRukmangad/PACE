"""Export the results behind the project dashboard (data/dashboard/, gitignored).

Every number the dashboard shows comes from these files; the page does no scoring of its own.
All rows are SIMULATED except fidelity.csv (Flink MiniCluster routing counts, no timing) and
flink_measured.csv (MEASURED_FLINK: MiniCluster throughput, latency, cost; T09).

Files:
- fresh_cells.csv   fresh-data evaluation, one row per (dataset, cell, P, policy), seed means
- fresh_winners.csv one row per cell, scored by analysis/scoring.py: historical winner
                    (alphabetical ties, as published) and the declared-rule winner, tied set
- fresh_tally.csv   per policy and dataset ("All" = every cell): wins under both tie rules,
                    Pareto count, cells >= 0.9, attainment mean/min, extra partials, n cells
- fidelity.csv      E0-lite: simulator vs Flink per-subtask record counts (MEASURED_FLINK,
                    routing only)
- flink_measured.csv T09: Hash/Shuffle/PACE-2 measured on the MiniCluster (local, one JVM;
                    synthetic per-record work), mean and SD over repeats
- web/lib/policy_style.ts  policy labels and colours, generated from analysis/style.py so the
                    dashboard and the paper figures agree
- ablation.csv      PACE-2 ablation summary (analysis/ablation2.py)
- experiments.csv   earlier experiments E1-E7 (W4 synthetic and real traces), seed means
- hash_skew.csv     G0: hash imbalance per trace and P (docs/eda/g0_lambda.csv)
- forecast.csv      G2: forecaster vs EWMA (docs/eda/g2_forecast.json)
- replay.json       per-epoch, per-worker utilisation and backlog for three replay scenarios,
                    re-simulated with exactly the fresh-evaluation configuration

Run: uv run python -m analysis.dashboard_export [--no-replay]
"""

from __future__ import annotations

import argparse
import json
import multiprocessing as mp
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from analysis import ablation2, fresh, scoring
from analysis.figures import _load, load_day, load_real
from analysis.style import DARK_COLOR, DASHBOARD_ONLY, POLICY_STYLE, style
from experiments.sim.run import _load_workload, _policies
from sim.evaluate import EvalConfig, evaluate

OUT = Path("data/dashboard")
WEB = Path("web/public/data")  # copy served by the Next.js dashboard (aggregates only)
REPLAY_INPUT = "experiments/configs/sim/fresh_w4_grid.yaml, fresh_w2.yaml"
REPLAY_POLICIES = ["hash", "pkg", "dchoices", "wchoices", "checkco", "shuffle", "pace", "pace2"]
REPLAY = [  # (id, title, config, workload override, P, seed, window epochs)
    ("w4_s14_p16", "W4 synthetic, Zipf s = 1.4, P = 16 (hot set reshuffled every 30 min)",
     "fresh_w4_grid", {"s": 1.4}, 16, 4, None),
    ("w4_s10_p8", "W4 synthetic, Zipf s = 1.0, P = 8 (hot set reshuffled every 30 min)",
     "fresh_w4_grid", {"s": 1.0}, 8, 4, None),
    ("w2_wiki_p16", "W2 Wikimedia edits keyed by wiki, P = 16 (fresh day, peak 2 h)",
     "fresh_w2", None, 16, 1, 720),
]  # fmt: skip
LABEL = {p: style(p)[0] for p in
         ["hash", "salting", "local_global", "shuffle", "pkg", "dchoices", "wchoices", "checkco",
          "pace", "pace_lazy", "pace2", "pace_c", "pace_ab", "pace_abc"]}  # fmt: skip
ABL_LABEL = {"pace_f": "PACE A1 (forecast, counts, fixed ε)", "pace_c": "PACE A2 / PACE-C",
             "pace_s": "PACE A3 (reactive, counts, SLO cap)", "pace_noq": "PACE without margin",
             "pace_nofb": "PACE without SLO feedback", "pace_nosticky": "PACE without stickiness",
             "pace_nochurn": "PACE without churn limit", "pace_exactcost": "PACE, exact cost",
             "pace_noisycost": "PACE, 30 % cost noise"}  # fmt: skip


def label(p: str) -> str:
    return LABEL.get(p) or ABL_LABEL.get(p) or p


# ------------------------------------------------------------------ results tables
def fresh_cells() -> pd.DataFrame:
    m = fresh.load()
    seeds = []
    for exp, name in fresh.FRESH.items():
        for f in (fresh.RES / exp / "rows").glob("*.json"):
            for r in json.loads(f.read_text()):
                seeds.append((name, r["P"], r["policy"], r["seed"]))
    n = pd.DataFrame(seeds, columns=["exp", "P", "policy", "seed"]).groupby("exp").seed.nunique()
    m = m.assign(seeds=m.exp.map(n), policy_label=m.policy.map(label))
    m = m.rename(columns={"exp": "dataset", "att": "attainment", "fan": "extra_partials"})
    m["dataset"] = m.dataset.str.replace(" (synthetic)", " synthetic", regex=False)
    # full precision: the page re-applies the winner rule, and rounding creates false ties
    m["attainment"] = m.attainment.round(6)
    m["extra_partials"] = m.extra_partials.round(6)
    return m[["dataset", "cell", "P", "policy", "policy_label", "attainment", "extra_partials",
              "seeds"]]  # fmt: skip


def _join(ps) -> str:
    return "|".join(ps)


def fresh_scoring() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per-cell winners and per-policy tallies from analysis/scoring.py (one implementation)."""
    m = fresh.load()
    hist = fresh.winners(m)  # tie rule the published tally used
    new = fresh.winners(m, "attainment_then_shared").set_index(["exp", "cell", "P"])
    keys = list(zip(hist.exp, hist.cell, hist.P, strict=True))
    w = pd.DataFrame({
        "dataset": hist.exp.str.replace(" (synthetic)", " synthetic", regex=False),
        "cell": hist.cell, "P": hist.P,
        "winner": hist.winner, "winner_label": hist.winner.map(label), "met": hist.met,
        "tied": hist.tied.map(_join),
        "winner_declared": [_join(new.loc[k].winners) for k in keys],
        "pace2_att": hist.pace2_att.round(6), "pace2_fan": hist.pace2_fan.round(6),
        "policies": hist.n_pol,
    })  # fmt: skip
    keep = hist.set_index(["exp", "cell", "P"]).index
    m = m[m.set_index(["exp", "cell", "P"]).index.isin(keep)]
    parts = []
    for ds, mm in [("All", m), *m.groupby("exp")]:
        h = hist[hist.exp == ds] if ds != "All" else hist
        n = new.reset_index()
        n = n[n.exp == ds] if ds != "All" else n
        t = fresh.tally(h, mm)
        tn = scoring.tally(n, mm)
        t = t.assign(wins_declared=tn.wins, shared_declared=tn.shared_wins, cells=len(h))
        t = t.reset_index(names="policy").assign(
            dataset=ds.replace(" (synthetic)", " synthetic"),
            policy_label=lambda d: d.policy.map(label),
        )
        parts.append(t)
    t = pd.concat(parts, ignore_index=True).round({"att_mean": 6, "att_min": 6, "fan_mean": 6})
    cols = ["dataset", "policy", "policy_label", "wins", "wins_declared", "shared_declared",
            "pareto", "met", "cells", "att_mean", "att_min", "fan_mean"]  # fmt: skip
    return w, t[cols]


def fidelity() -> pd.DataFrame | None:
    f = Path("experiments/results/e0_fidelity/summary.csv")
    if not f.exists():
        return None
    d = pd.read_csv(f).drop(columns=["flink_wall_s"])  # wall time is hardware, not a result
    d["policy_label"] = d.policy.map(label)
    return d.round(6)


def flink_measured() -> pd.DataFrame | None:
    f = Path("experiments/results/t09_flink/summary.csv")
    if not f.exists():
        return None
    d = pd.read_csv(f)
    d.insert(2, "policy_label", d.policy.map(label))
    return d.round(4)


def policy_style_ts() -> str:
    """TypeScript twin of analysis/style.py (generated; do not edit by hand)."""
    items = {k: (v[0], DARK_COLOR[k]) for k, v in POLICY_STYLE.items()} | DASHBOARD_ONLY
    rows = ",\n".join(f'  {k}: {{ label: {json.dumps(v[0])}, color: "{v[1]}" }}'
                      for k, v in items.items())  # fmt: skip
    return (
        "// Generated by analysis/dashboard_export.py from analysis/style.py. Do not edit.\n"
        "export const POLICY_STYLE: Record<string, { label: string; color: string }> = {\n"
        + rows
        + ",\n};\n"
    )


def ablation() -> pd.DataFrame:
    s = ablation2.summarise(ablation2.load())
    s = s.assign(variant=s.policy.map(ablation2.LABEL),
                 dataset=s.data.str.replace(" (synthetic)", " synthetic", regex=False))  # fmt: skip
    cols = ["dataset", "policy", "variant", "att_mean", "att_min", "met", "cells", "fan_mean",
            "d_att", "p_att", "d_fan", "p_fan"]  # fmt: skip
    s = s[cols].copy()  # rounded to the precision the dashboard prints
    s = s.round({"att_mean": 3, "att_min": 2, "fan_mean": 1, "d_att": 3})
    for c in ("p_att", "p_fan", "d_fan"):
        s[c] = s[c].map(lambda v: v if pd.isna(v) else float(f"{v:.2g}"))
    return s


def _agg(df: pd.DataFrame, exp: str, setting) -> pd.DataFrame:
    df = df.assign(setting=setting if isinstance(setting, str) else df.apply(setting, axis=1))
    g = df.groupby(["setting", "P", "policy"], as_index=False).agg(
        attainment=("slo_attainment", "mean"), extra_partials=("fanout_extra_mean", "mean"),
        p99_over_slo=("p99_over_slo", "mean"), seeds=("seed", "nunique"))  # fmt: skip
    return g.assign(experiment=exp)


def experiments() -> pd.DataFrame:
    parts = []
    mins = lambda r: f"{r.z_drift_period_s / 60:.0f} min"  # noqa: E731
    specs = [
        ("e2e3_regime", "E2/E3 regime grid (W4 synthetic)", lambda r: f"s = {r.z_s:g}"),
        ("e4_drift", "E4 shifting skew (W4 synthetic)",
         lambda r: "no drift" if not r.z_drift_period_s else f"{r.z_drift_mode} every {mins(r)}"),
        ("e4_periodic", "E4 daily-periodic skew (W4 synthetic)", "periodic, 3 days"),
        ("e5_cost", "E5 uneven per-key cost (W4 synthetic)", lambda r: f"cost CV {r.z_cost_cv:g}"),
        ("e6_slo", "E6 load and SLO target (W4 synthetic)",
         lambda r: f"load {r.ev_load:g}, T = {r.ev_slo_factor:g}× p99₀"),
        ("e7_ablation", "E7 ablation of original PACE (W4 synthetic)",
         lambda r: f"{r.z_drift_mode} every {mins(r)}"),
    ]  # fmt: skip
    for name, exp, setting in specs:
        df = _load(name)
        if df is not None:
            parts.append(_agg(df, exp, setting))
    real_tags = {"RealWone": "W1 NYC taxi, 2 months (peak-sized)",
                 "RealWoneMean": "W1 NYC taxi, 2 months (mean-sized)",
                 "RealWiki": "W2 wiki, 2 h", "RealWikiCost": "W2 wiki with cost proxy, 2 h",
                 "RealWikiSixty": "W2 wiki, 2 h, 60 s epochs", "RealTitle": "W2 page title, 2 h",
                 "RealLikes": "W3 Bluesky likes, 2 h"}  # fmt: skip
    r = load_real()
    if r is not None:
        parts.append(
            _agg(r, "E1 real traces (original PACE)", lambda x: real_tags.get(x.tag, x.tag))
        )
    day_tags = {"DayWiki": "W2 wiki, 24 h (hours 12-24)", "DayWikiCost": "W2 wiki with cost, 24 h",
                "DayTitle": "W2 page title, 24 h", "DayLikes": "W3 likes, 24 h"}  # fmt: skip
    d = load_day()
    if d is not None:
        parts.append(
            _agg(d, "E1 24 h replays (first revision)", lambda x: day_tags.get(x.tag, x.tag))
        )
    out = pd.concat(parts, ignore_index=True)
    out["synthetic"] = out.experiment.str.contains("synthetic")
    out["policy_label"] = out.policy.map(label)
    out = out.round({"attainment": 4, "extra_partials": 3, "p99_over_slo": 3})
    return out[["experiment", "setting", "P", "policy", "policy_label", "attainment",
                "extra_partials", "p99_over_slo", "seeds", "synthetic"]]  # fmt: skip


def hash_skew() -> pd.DataFrame:
    g = pd.read_csv("docs/eda/g0_lambda.csv")
    g = g[g.policy == "hash"][["trace", "synthetic", "P", "lambda_median", "lambda_floor_median"]]
    return g.round(2)


def forecast() -> pd.DataFrame:
    r = json.loads(Path("docs/eda/g2_forecast.json").read_text())
    rows = [{"resolution": "60 s" if i == 0 else "15 min", "mae_forecaster": x["mae_blend"],
             "mae_ewma": x["mae_ewma"], "ratio": x["ratio"], "threshold": x["threshold"],
             "gate": x["gate"]} for i, x in enumerate(r)]  # fmt: skip
    return pd.DataFrame(rows).round({"mae_forecaster": 3, "mae_ewma": 3, "ratio": 2})


# ------------------------------------------------------------------ replay
def _replay_one(args):
    sid, cfg_name, override, p, seed, pol_id = args
    cfg = yaml.safe_load(Path(f"experiments/configs/sim/{cfg_name}.yaml").read_text())
    wl = dict(cfg["workloads"][0])
    if override:
        wl["zipf"] = {**wl["zipf"], **override}
    spec = next(s for s in _policies(cfg) if s["id"] == pol_id)
    ec, cost, _ = _load_workload(wl, seed)
    ev = dict(cfg["eval"])
    ev["eval_from"] = int(ev.pop("eval_from_s") // wl.get("epoch_s", 10))
    ecfg = EvalConfig(**{**ev, "seed": seed, "epoch_s": wl.get("epoch_s", 10)})
    util, backlog = [], []

    def hook(e, start, pol, res):
        if e == 0:
            orig = pol.feedback

            def fb(ep, stats):
                backlog.append(np.round(stats["backlog"], 2).tolist())
                orig(ep, stats)

            pol.feedback = fb
        u = res.loads(p, cost) * pol.ctx.tau / ecfg.epoch_s
        util.append(np.round(u, 3).tolist())

    df, s = evaluate(ec, spec["policy"], p, cost, ecfg, on_epoch=hook, **spec["kw"])
    df = df.assign(util=util, backlog=backlog[: len(df)])
    return sid, pol_id, df, s, ecfg.eval_from


def replay() -> dict:
    tasks = [(sid, c, o, p, seed, pol) for sid, _, c, o, p, seed, _ in REPLAY
             for pol in REPLAY_POLICIES]  # fmt: skip
    with mp.Pool(4) as pool:
        res = pool.map(_replay_one, tasks)
    rows, meta = [], []
    for sid, title, cfg, _, p, seed, window in REPLAY:
        runs = {pol: (df, s, ef) for k, pol, df, s, ef in res if k == sid}
        df0, s0, ef = runs["hash"]
        if window:  # the 2 h after warm-up with the most events: chosen by load, not result
            ev = df0.events.to_numpy()
            roll = np.convolve(ev, np.ones(window), "valid")
            roll[:ef] = -1
            lo = int(np.argmax(roll))
        else:
            lo, window = ef, len(df0) - ef
        hi = lo + window
        meta.append({"id": sid, "title": title, "P": p, "seed": seed, "config": cfg,
                     "epoch_s": 10, "t_slo": float(s0["t_slo"]), "from_epoch": lo,
                     "to_epoch": hi, "synthetic": cfg.startswith("fresh_w4"),
                     "policies": REPLAY_POLICIES})  # fmt: skip
        for pol, (df, _s, _) in runs.items():
            for r in df.iloc[lo:hi].itertuples():
                extra = int(r.fanout - r.keys)
                rows.append({"scenario": sid, "policy": pol, "epoch": int(r.epoch - lo),
                             "events": int(r.events), "p99": round(float(r.p99), 3),
                             "slo_ok": bool(r.slo_ok), "extra_partials": extra,
                             "lambda": round(float(r.lambda_cost), 3),
                             "cap": None if pd.isna(getattr(r, "plan_cap", np.nan))
                             else round(float(r.plan_cap), 3),
                             "util": " ".join(f"{x:g}" for x in r.util),
                             "backlog": " ".join(f"{x:g}" for x in r.backlog)})  # fmt: skip
    return rows, meta


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-replay", action="store_true")
    a = ap.parse_args(argv)
    OUT.mkdir(parents=True, exist_ok=True)
    fresh_cells().to_csv(OUT / "fresh_cells.csv", index=False)
    w, t = fresh_scoring()
    w.to_csv(OUT / "fresh_winners.csv", index=False)
    t.to_csv(OUT / "fresh_tally.csv", index=False)
    fid = fidelity()
    if fid is not None:
        fid.to_csv(OUT / "fidelity.csv", index=False)
    fm = flink_measured()
    if fm is not None:
        fm.to_csv(OUT / "flink_measured.csv", index=False)
    Path("web/lib/policy_style.ts").write_text(policy_style_ts(), encoding="utf-8")
    ablation().to_csv(OUT / "ablation.csv", index=False)
    experiments().to_csv(OUT / "experiments.csv", index=False)
    hash_skew().to_csv(OUT / "hash_skew.csv", index=False)
    forecast().to_csv(OUT / "forecast.csv", index=False)
    if not a.no_replay:
        rows, meta = replay()
        code = Path(__file__).read_text(encoding="utf-8")
        doc = {"rows": rows, "meta": [
            {"label": "dashboard_export.py", "value": code, "type": "code", "lang": "python"},
            {"label": "Input", "value": REPLAY_INPUT},
        ]}  # fmt: skip
        (OUT / "replay.json").write_text(json.dumps(doc, separators=(",", ":")))
        sc = pd.DataFrame(meta).drop(columns=["policies"])
        sc.to_csv(OUT / "replay_scenarios.csv", index=False)
    WEB.mkdir(parents=True, exist_ok=True)
    for f in sorted(OUT.glob("*.*")):
        shutil.copy(f, WEB / f.name)
        print(f.name, f.stat().st_size)


if __name__ == "__main__":
    main()
