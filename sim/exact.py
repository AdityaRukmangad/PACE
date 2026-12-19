"""T12: exact minimum-split plans for tiny static instances (a reference, not a policy).

Problem (one window, loads known exactly): each hot key i with load b_i is split into s_i pieces
on s_i distinct workers, each piece carrying b_i / s_i; worker w also carries cold load c_w.
Every worker must stay at or below the cap. Minimise sum_i (s_i - 1), the extra partials per
window (``Plan.fanout_extra``). This is the planner's static objective without forecast error,
stickiness or churn, so it bounds what any plan can achieve on the same loads.

Two solvers that must agree: ``solve_milp`` (scipy / HiGHS) and ``solve_brute`` (enumeration,
tiny cases only). A MILP that stops at its time limit is reported as "time_limit" with its bound,
never as optimal.
"""

from __future__ import annotations

import itertools
import time
from dataclasses import dataclass

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp

EPS = 1e-9


@dataclass(frozen=True)
class Result:
    status: str  # "optimal" | "infeasible" | "time_limit"
    value: float | None  # extra pieces of the best plan found (None if none found)
    bound: float | None  # proven lower bound
    seconds: float
    splits: tuple[int, ...] | None = None  # s_i of the best plan


def solve_milp(
    loads: list[float],
    cold: list[float],
    cap: float,
    time_limit: float = 10.0,
    min_splits: list[int] | None = None,
) -> Result:
    """``min_splits``: optional lower bound on each key's piece count (e.g. a planner's own
    piece-size rule), to separate a rule's cost from its placement quality."""
    k, p = len(loads), len(cold)
    # variables: y[i, s] (s = 1..p) then u[i, w, s]
    ny = k * p
    nu = k * p * p

    def yi(i: int, s: int) -> int:
        return i * p + (s - 1)

    def ui(i: int, w: int, s: int) -> int:
        return ny + (i * p + w) * p + (s - 1)

    n = ny + nu
    c = np.zeros(n)
    for i in range(k):
        for s in range(1, p + 1):
            c[yi(i, s)] = s - 1
    rows, lo, hi = [], [], []
    for i in range(k):  # one split count per key
        r = np.zeros(n)
        r[[yi(i, s) for s in range(1, p + 1)]] = 1
        rows.append(r), lo.append(1), hi.append(1)
        for s in range(1, p + 1):  # s distinct holders when s is chosen
            r = np.zeros(n)
            for w in range(p):
                r[ui(i, w, s)] = 1
            r[yi(i, s)] = -s
            rows.append(r), lo.append(0), hi.append(0)
    for w in range(p):  # cap per worker
        r = np.zeros(n)
        for i in range(k):
            for s in range(1, p + 1):
                r[ui(i, w, s)] = loads[i] / s
        rows.append(r), lo.append(-np.inf), hi.append(cap - cold[w] + EPS)
    ub = np.ones(n)
    for i, m in enumerate(min_splits or []):
        for s in range(1, min(m, p + 1)):
            ub[yi(i, s)] = 0
    t0 = time.perf_counter()
    res = milp(
        c,
        constraints=LinearConstraint(np.array(rows), lo, hi),
        integrality=np.ones(n),
        bounds=Bounds(0, ub),
        options={"time_limit": time_limit},
    )
    dt = time.perf_counter() - t0
    bound = getattr(res, "mip_dual_bound", None)
    if res.status == 0:
        x = np.round(res.x)
        splits = tuple(next(s for s in range(1, p + 1) if x[yi(i, s)] > 0.5) for i in range(k))
        return Result("optimal", float(round(res.fun)), float(round(res.fun)), dt, splits)
    if res.status == 2:
        return Result("infeasible", None, None, dt)
    val = float(round(res.fun)) if res.x is not None else None
    return Result("time_limit", val, None if bound is None else float(bound), dt)


def solve_brute(loads: list[float], cold: list[float], cap: float) -> Result:
    """Enumerate every non-empty holder set per key; keep the feasible one with fewest pieces."""
    p = len(cold)
    sets = [c for r in range(1, p + 1) for c in itertools.combinations(range(p), r)]
    t0 = time.perf_counter()
    best: tuple[int, tuple[int, ...]] | None = None
    for choice in itertools.product(sets, repeat=len(loads)):
        extra = sum(len(c) - 1 for c in choice)
        if best is not None and extra >= best[0]:
            continue
        w = list(cold)
        for b, hs in zip(loads, choice, strict=True):
            for h in hs:
                w[h] += b / len(hs)
        if max(w) <= cap + EPS:
            best = (extra, tuple(len(c) for c in choice))
    dt = time.perf_counter() - t0
    if best is None:
        return Result("infeasible", None, None, dt)
    return Result("optimal", float(best[0]), float(best[0]), dt, best[1])
