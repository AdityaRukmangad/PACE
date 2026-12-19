"""Writes tests/golden/planner_cases.txt: random PACE-PLAN inputs and the Python planner's output.
The Java PacePlanner must reproduce every case (PacePlannerGoldenTest).

Format, one block per case:
  case <id> <p> <cap> <g_min> <eta> <chi> <delta> <total|none> <lazy 0|1> <balance 0|1>
  cold <v_1> ... <v_p>
  load <key> <ℓ> <hash worker>          (insertion order)
  prev <key> <w,w,...>                   (previous plan, optional)
  want <key> <w,w,...>
  wantmeta <cap> <at_risk 0|1> <short 0|1> <ρ_1> ... <ρ_p>
  end
Floats are written with repr() so they round-trip exactly.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from sim.planner import Plan, PlannerParams, plan

OUT = Path("tests/golden/planner_cases.txt")


def _case(rng: np.random.Generator):
    p = int(rng.choice([2, 4, 8, 16, 32]))
    n = int(rng.integers(1, 80))
    cap = float(rng.uniform(0.5, 1.2))
    fill = float(rng.uniform(0.3, 1.3))
    raw = rng.pareto(float(rng.uniform(0.8, 2.0)), n) + 1e-3
    hot_share = float(rng.uniform(0.2, 0.9))
    loads = raw / raw.sum() * fill * p * cap * hot_share
    keys = [f"k{int(i)}" for i in rng.choice(10_000, n, replace=False)]
    if rng.random() < 0.3:  # equal loads exercise the tie-breaks
        loads[:] = loads.mean()
    cold = rng.uniform(0, 2, p)
    cold = cold / cold.sum() * fill * p * cap * (1 - hot_share)
    if rng.random() < 0.1:  # one overloaded cold worker -> short plans
        cold[0] = cap * 1.5
    hw = {k: int(rng.integers(p)) for k in keys}
    prm = PlannerParams(
        min_piece_fraction=float(rng.choice([0.05, 0.1, 0.2])),
        sticky_headroom=float(rng.choice([0.0, 0.05])),
        churn_budget=float(rng.choice([0.0, 0.2, 1.0])),
        overload_margin=0.05,
        lazy_split=bool(rng.random() < 0.5),
        balance_unsplit_keys=bool(rng.random() < 0.5),
    )
    total = float(sum(loads) * rng.uniform(0.7, 1.0) + cold.sum()) if rng.random() < 0.4 else None
    ld = {k: float(v) for k, v in zip(keys, loads, strict=True)}
    prev = None
    if rng.random() < 0.5:
        prev = plan({k: v * float(rng.uniform(0.5, 1.5)) for k, v in ld.items()},
                    cold.tolist(), p, cap, None, hw, prm)  # fmt: skip
    return p, cap, prm, total, cold.tolist(), ld, hw, prev


def _ws(ws: list[int]) -> str:
    return ",".join(map(str, ws))


def write(n: int = 300, seed: int = 20261218, out: Path = OUT) -> int:
    rng = np.random.default_rng(seed)
    lines = []
    for i in range(n):
        p, cap, prm, total, cold, ld, hw, prev = _case(rng)
        res: Plan = plan(ld, cold, p, cap, prev, hw, prm, total=total)
        t = "none" if total is None else repr(total)
        settings = (
            f"{prm.min_piece_fraction!r} {prm.sticky_headroom!r} {prm.churn_budget!r} "
            f"{prm.overload_margin!r}"
        )
        head = f"case {i} {p} {cap!r} {settings} {t}"
        lines.append(f"{head} {int(prm.lazy_split)} {int(prm.balance_unsplit_keys)}")
        lines.append("cold " + " ".join(repr(float(v)) for v in cold))
        lines += [f"load {k} {v!r} {hw[k]}" for k, v in ld.items()]
        if prev is not None:
            lines += [f"prev {k} {_ws(w)}" for k, w in prev.workers.items()]
        lines += [f"want {k} {_ws(w)}" for k, w in res.workers.items()]
        rho = " ".join(repr(float(v)) for v in res.pred_loads)
        lines.append(f"wantmeta {res.cap!r} {int(res.at_risk)} {int(res.short)} {rho}")
        lines.append("end")
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return n


if __name__ == "__main__":
    print(write(), "cases ->", OUT)
