"""T12: PACE's planner against the exact minimum-split plan on tiny static instances (SYNTHETIC).

Instances are seeded and synthetic: P in {2, 3, 4} workers, K in {3, 5, 8} hot keys with
Zipf(s) shares, s in {0.8, 1.2, 1.6}, total utilisation u in {0.6, 0.75, 0.9} of P x cap
(cap = 1), 70 % of the load on hot keys and the rest spread evenly as cold load, 20 instances
per cell (load jitter from the seed). Loads are known exactly: no forecast, no history.

For each instance (``sim.exact.solve_milp``, 10 s limit): the exact optimum; the optimum when
each key needs at least PACE's own piece count (⌈load / piece limit⌉, limit = cap - total/P);
and the plans of PACE (default parameters), PACE-2's planner setting (unsplit keys balanced) and
PACE-lazy.
Gap = (heuristic - optimum) / optimum where optimum > 0; excess = heuristic - optimum always.
A heuristic plan above the cap is counted as a violation, not scored. This is a planning-quality
sanity check, not a statement about dynamic performance.

    uv run python -m analysis.t12_exact
Writes analysis/tables/t12_exact.md and web/public/data/t12_exact.csv.
"""

from __future__ import annotations

import itertools
from pathlib import Path

import numpy as np
import pandas as pd

from sim.exact import solve_milp
from sim.hashing import flink_operator_index
from sim.planner import PlannerParams, plan

TAB = Path("analysis/tables/t12_exact.md")
CSV = Path("web/public/data/t12_exact.csv")
HEURISTICS = {
    "pace": PlannerParams(),
    "pace2": PlannerParams(balance_unsplit_keys=True),
    "pace_lazy": PlannerParams(lazy_split=True),
}
GRID = dict(P=(2, 3, 4), K=(3, 5, 8), s=(0.8, 1.2, 1.6), u=(0.6, 0.75, 0.9))
N_INST, HOT_SHARE, CAP, SEED = 20, 0.7, 1.0, 12


def instance(p: int, k: int, s: float, u: float, rng: np.random.Generator):
    w = np.arange(1, k + 1, dtype=float) ** -s * rng.uniform(0.8, 1.2, k)
    total = u * p * CAP
    loads = list(w / w.sum() * HOT_SHARE * total)
    cold = [(1 - HOT_SHARE) * total / p] * p
    return loads, cold


def run() -> pd.DataFrame:
    rng = np.random.default_rng(SEED)
    rows = []
    for p, k, s, u in itertools.product(*GRID.values()):
        keys = [f"k{i}" for i in range(k)]
        hw = dict(zip(keys, map(int, flink_operator_index(keys, p)), strict=True))
        for n in range(N_INST):
            loads, cold = instance(p, k, s, u, rng)
            opt = solve_milp(loads, cold, CAP)
            row = {"P": p, "K": k, "s": s, "u": u, "inst": n,
                   "opt_status": opt.status, "opt": opt.value, "opt_bound": opt.bound,
                   "opt_seconds": opt.seconds}  # fmt: skip
            total = sum(loads) + sum(cold)
            limit = max(CAP - total / p, PlannerParams().min_piece_fraction * CAP)
            rule = [min(p, max(1, int(np.ceil(b / limit)))) for b in loads]
            own = solve_milp(loads, cold, CAP, min_splits=rule)
            row["opt_own_rule"] = own.value if own.status == "optimal" else None
            for name, params in HEURISTICS.items():
                pl = plan(dict(zip(keys, loads, strict=True)), cold, p, CAP, None, hw, params)
                row[name] = pl.fanout_extra
                row[f"{name}_ok"] = max(pl.pred_loads) <= CAP + 1e-9
            rows.append(row)
    return pd.DataFrame(rows)


def summarise(d: pd.DataFrame) -> pd.DataFrame:
    out = []
    solved = d[d.opt_status == "optimal"]
    for name in HEURISTICS:
        ok = solved[solved[f"{name}_ok"]]
        ex = ok[name] - ok.opt
        pos = ok[ok.opt > 0]
        gap = (pos[name] - pos.opt) / pos.opt
        out.append({
            "planner": name, "instances": len(d), "optimum_proven": len(solved),
            "heuristic_over_cap": int((~solved[f"{name}_ok"]).sum()),
            "scored": len(ok), "equal_to_optimum": int((ex == 0).sum()),
            "mean_excess_pieces": round(float(ex.mean()), 3),
            "max_excess_pieces": int(ex.max()) if len(ex) else 0,
            "gap_median": round(float(gap.median()), 3) if len(gap) else None,
            "gap_p90": round(float(gap.quantile(0.9)), 3) if len(gap) else None,
            "below_optimum": int((ex < 0).sum()),
            "excess_vs_own_rule_optimum": (
                round(float((ok[name] - ok.opt_own_rule).mean()), 3) if name != "pace_lazy"
                else None),
        })  # fmt: skip
    return pd.DataFrame(out)


def _md(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    lines += ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]
    return "\n".join(lines)


def main() -> None:
    d = run()
    summ = summarise(d)
    by_u = (
        d[d.opt_status == "optimal"]
        .groupby("u")
        .apply(lambda g: pd.Series({
            "optimum_mean": round(g.opt.mean(), 3),
            **{f"{h}_mean": round(g.loc[g[f"{h}_ok"], h].mean(), 3) for h in HEURISTICS}}),
            include_groups=False)
        .reset_index()
    )  # fmt: skip
    status = d.opt_status.value_counts().to_dict()
    secs = d.opt_seconds
    CSV.parent.mkdir(parents=True, exist_ok=True)
    summ.to_csv(CSV, index=False)
    TAB.write_text(
        "\n".join([
            "# T12 exact reference: PACE planner vs minimum-split optimum (SYNTHETIC instances)",
            "",
            f"{len(d)} instances (P 2-4, K 3-8 hot keys, Zipf s 0.8-1.6, utilisation 0.6-0.9, "
            f"seed {SEED}). Optimum status: {status}. MILP time: median {secs.median():.3f} s, "
            f"max {secs.max():.3f} s.",
            "",
            "Static, exact loads: no forecast error, stickiness or churn. PACE sizes pieces by "
            "its headroom rule, so some excess is the price of its safety margin, not a bug.",
            "",
            _md(summ), "", "Mean extra pieces by utilisation (proven-optimal instances; "
            "heuristic means over its within-cap plans):", "", _md(by_u), "",
        ]),  # fmt: skip
        encoding="utf-8",
    )
    print(summ.to_string(index=False))
    print(by_u.to_string(index=False))
    print(status, f"max {secs.max():.3f}s")


if __name__ == "__main__":
    main()
