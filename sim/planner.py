"""PACE-PLAN (spec §4.1), pure and deterministic. The Java ``PacePlanner`` is checked against this
implementation with shared golden cases (tests/golden/planner_cases.json).

Inputs: upper-forecast loads ℓ⁺ of the hot set H, cold load per worker b (vector), P, cap C,
the previous plan, the hash worker of every hot key, and parameters (g_min, η, χ, δ).
Output: for every hot key the ordered list of workers of its splits (s_k = len), plus metrics.
Keys with s_k = 1 stay on their hash worker unless that worker would exceed C; repair moves
unsplit keys off an overloaded worker before it splits anything (a move costs no fan-out).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from sim.hashing import java_string_hash as _java_hash


@dataclass(frozen=True)
class PlannerParams:
    g_min: float = 0.1
    eta: float = 0.05
    chi: float = 0.2
    delta: float = 0.05
    lazy: bool = False  # s_k = ceil(ℓ/C) (Prop 2 lower bound) + repair, instead of ceil(ℓ/g)
    balance: bool = False  # unsplit tracked keys go to the least-loaded worker (LPT), not their
    #   hash worker: a move costs no partials, since plans change only at window boundaries


@dataclass
class Plan:
    workers: dict[str, list[int]] = field(default_factory=dict)
    cap: float = 0.0
    at_risk: bool = False
    pred_loads: list[float] = field(default_factory=list)
    short: bool = False  # repair could not bring every worker under the cap

    @property
    def fanout_extra(self) -> int:
        return sum(len(w) - 1 for w in self.workers.values())

    def pred_lambda(self) -> float:
        m = sum(self.pred_loads) / len(self.pred_loads) if self.pred_loads else 0.0
        return max(self.pred_loads) / m if m > 0 else float("nan")

    def churn(self, prev: Plan | None) -> float:
        if not self.workers:
            return 0.0
        prev_w = prev.workers if prev else {}
        changed = sum(1 for k, w in self.workers.items() if prev_w.get(k, [None]) != w)
        return changed / len(self.workers)


def plan(
    loads: dict[str, float],
    cold: list[float],
    p: int,
    cap: float,
    prev: Plan | None,
    hash_worker: dict[str, int],
    params: PlannerParams = PlannerParams(),
    total: float | None = None,
    repair: bool = True,
) -> Plan:
    """``total``: expected total load used for the feasibility test and g (default: Σℓ + Σb).
    PACE passes the point-forecast total: a sum of per-key upper quantiles over-states the total
    (it is not the quantile of the sum), which would flag every plan infeasible."""
    if total is None:
        total = sum(loads.values()) + sum(cold)
    at_risk = False
    if total > p * cap:  # infeasible: best-effort balance, signal scale-out
        cap = total / p * (1 + params.delta)
        at_risk = True
    g = max(cap - total / p, params.g_min * cap)
    unit = cap if params.lazy else g
    s = {k: min(p, max(1, math.ceil(v / unit))) if v > 0 else 1 for k, v in loads.items()}
    order = sorted(loads, key=lambda k: (-loads[k], _java_hash(k), k))
    rho = list(cold)
    holders: dict[str, list[int]] = {}
    prev_w = prev.workers if prev else {}

    def place_key(k: str) -> None:
        sk = s[k]
        piece = loads[k] / sk
        if sk == 1 and params.balance:
            w = min(range(p), key=lambda i: (rho[i], i))
            holders[k] = [w]
            rho[w] += piece
            return
        if sk == 1 and rho[hash_worker[k]] + piece <= cap:
            holders[k] = [hash_worker[k]]
            rho[hash_worker[k]] += piece
            return
        ws: list[int] = []
        for j in range(sk):
            pw = prev_w.get(k)
            sticky = pw[j] if pw and j < len(pw) else None
            if (
                sticky is not None
                and sticky not in ws
                and rho[sticky] + piece <= cap * (1 - params.eta)
            ):
                w = sticky
            else:
                w = min((i for i in range(p) if i not in ws), key=lambda i: (rho[i], i))
            ws.append(w)
            rho[w] += piece
        holders[k] = ws

    def unplace_key(k: str) -> None:
        piece = loads[k] / len(holders[k])
        for w in holders.pop(k):
            rho[w] -= piece

    # steps 5-6: pieces in descending size (keys with equal piece size: key hash, then j)
    for k in sorted(order, key=lambda k: (-loads[k] / s[k], _java_hash(k), k)):
        place_key(k)

    # step 7: repair. Stops when the cap holds, nothing on the top worker can be split further,
    # or a split no longer lowers the maximum (the cold load alone exceeds the cap): the
    # last split is then undone and the plan is marked short (pred_lambda shows by how much).
    short = False
    for _ in range((8 * p + len(loads)) if repair else 0):
        top = max(range(p), key=lambda i: (rho[i], -i))
        if rho[top] <= cap + 1e-12:
            break
        # a move costs no fan-out: first move the largest unsplit key on the top worker that
        # fits under the cap on the least-loaded worker
        low = min(range(p), key=lambda i: (rho[i], i))
        movable = [k for k, ws in holders.items() if ws == [top] and rho[low] + loads[k] <= cap]
        if movable:
            k = max(movable, key=lambda k: (loads[k], -_java_hash(k), k))
            unplace_key(k)
            holders[k] = [low]
            rho[low] += loads[k]
            continue
        cands = [k for k, ws in holders.items() if top in ws and s[k] < p]
        if not cands:
            short = True
            break
        k = max(cands, key=lambda k: (loads[k] / s[k], -_java_hash(k), k))
        before, old = rho[top], holders[k]
        unplace_key(k)
        s[k] += 1
        place_key(k)
        if max(rho) >= before - 1e-12:
            unplace_key(k)
            s[k] -= 1
            holders[k] = old
            for w in old:
                rho[w] += loads[k] / s[k]
            short = True
            break
    else:
        short = repair

    # step 8: merge-back under the churn limit
    budget = math.floor(params.chi * len(loads))
    changed = sum(1 for k in holders if prev_w.get(k, [None]) != holders[k]) if prev else 0
    for k in order:
        if changed >= budget:
            break
        if s[k] > 1 and loads[k] / (s[k] - 1) <= 0.5 * g:
            old = holders[k]
            unplace_key(k)
            s[k] -= 1
            place_key(k)
            if max(rho) > cap + 1e-12:  # merge-back must not break the cap: undo
                unplace_key(k)
                s[k] += 1
                holders[k] = old
                for w in old:
                    rho[w] += loads[k] / s[k]
            elif prev_w.get(k) != holders[k]:
                changed += 1

    return Plan(workers=holders, cap=cap, at_risk=at_risk, pred_loads=rho, short=short)
