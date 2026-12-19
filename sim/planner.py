"""PACE-PLAN (spec §4.1): one routing plan per window, pure and deterministic.

The Java ``PacePlanner`` is checked against this implementation with shared golden cases
(tests/golden/planner_cases.txt), so any change here must keep both in step.

Units: every load is a utilisation, i.e. busy seconds per second of one worker (1.0 = a worker
fully busy for the whole window). ``num_workers`` is the operator parallelism P.

Inputs: the forecast load of each hot key (the upper quantile ℓ⁺ in PACE), the load of the cold
keys already on each worker (vector b), P, the utilisation cap C, the previous plan, the hash
worker of every hot key, and the parameters below.
Output: for every hot key the ordered list of workers holding its pieces (split count
s_k = len), plus the predicted worker loads.

Rules (paper notation in brackets): a key is cut into ⌈ℓ/g⌉ pieces, where the piece load limit
[g] is the spare capacity per worker C − L/P, but at least ``min_piece_fraction`` [g_min] × C.
Pieces are placed largest first on the least-loaded worker that does not hold the key yet.
Keys with one piece stay on their hash worker unless that worker would exceed C. Repair moves
unsplit keys off an overloaded worker before it splits anything (a move costs no extra partial).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from sim.hashing import java_string_hash as _java_hash


@dataclass(frozen=True)
class PlannerParams:
    """Planner settings. Paper symbols in brackets."""

    min_piece_fraction: float = 0.1  # [g_min] smallest piece load limit, as a fraction of the cap
    sticky_headroom: float = 0.05  # [η] a piece stays on its previous worker only if that worker
    #   stays below (1 − η) × cap
    churn_budget: float = 0.2  # [χ] merge-back may change at most χ × (hot keys) key placements
    overload_margin: float = 0.05  # [δ] when the total load exceeds P × cap, the cap is raised to
    #   (total / P) × (1 + δ) and the plan is flagged at risk
    lazy_split: bool = False  # s_k = ⌈ℓ/C⌉ (Prop 2 lower bound) + repair, instead of ⌈ℓ/g⌉
    balance_unsplit_keys: bool = False  # [P in PACE-2] unsplit hot keys go to the least-loaded
    #   worker (LPT), not their hash worker: a move costs no partials, since plans change only at
    #   window boundaries
    max_pieces: int = 0  # [T10, pace_adaptive] at most this many pieces per key; 0 = P. With 1,
    #   the plan only places and moves whole keys (no extra partials)


@dataclass
class Plan:
    """A window's plan. ``workers[key]`` lists the workers holding the key's pieces in order."""

    workers: dict[str, list[int]] = field(default_factory=dict)
    cap: float = 0.0  # utilisation cap actually used (raised when the plan is at risk)
    at_risk: bool = False  # total forecast load exceeded P × cap
    pred_loads: list[float] = field(default_factory=list)  # predicted utilisation per worker
    short: bool = False  # repair could not bring every worker under the cap

    @property
    def fanout_extra(self) -> int:
        """Extra partial results per window: pieces beyond one per hot key."""
        return sum(len(w) - 1 for w in self.workers.values())

    def pred_lambda(self) -> float:
        """Predicted load imbalance: max ÷ mean predicted worker load."""
        m = sum(self.pred_loads) / len(self.pred_loads) if self.pred_loads else 0.0
        return max(self.pred_loads) / m if m > 0 else float("nan")

    def churn(self, prev: Plan | None) -> float:
        """Fraction of hot keys whose worker list differs from the previous plan."""
        if not self.workers:
            return 0.0
        previous_workers = prev.workers if prev else {}
        changed = sum(1 for k, w in self.workers.items() if previous_workers.get(k, [None]) != w)
        return changed / len(self.workers)


def plan(
    key_loads: dict[str, float],
    cold_loads: list[float],
    num_workers: int,
    utilization_cap: float,
    previous_plan: Plan | None,
    hash_worker: dict[str, int],
    params: PlannerParams = PlannerParams(),
    total: float | None = None,
    repair: bool = True,
) -> Plan:
    """Plan one window.

    ``key_loads``: forecast utilisation of each hot key. ``cold_loads``: utilisation already on
    each worker from cold keys. ``total``: expected total load used for the feasibility test and
    the piece load limit (default: sum of both). PACE passes the point-forecast total: a sum of
    per-key upper quantiles over-states the total (it is not the quantile of the sum), which
    would flag every plan infeasible (docs/decisions.md P1).
    """
    p, cap = num_workers, utilization_cap
    if total is None:
        total = sum(key_loads.values()) + sum(cold_loads)
    at_risk = False
    if total > p * cap:  # infeasible: best-effort balance, signal scale-out
        cap = total / p * (1 + params.overload_margin)
        at_risk = True
    piece_load_limit = max(cap - total / p, params.min_piece_fraction * cap)
    split_unit = cap if params.lazy_split else piece_load_limit
    limit = min(p, params.max_pieces) if params.max_pieces > 0 else p
    split_count = {
        k: min(limit, max(1, math.ceil(v / split_unit))) if v > 0 else 1
        for k, v in key_loads.items()
    }
    # deterministic tie break everywhere: load, then the Java string hash, then the key
    order = sorted(key_loads, key=lambda k: (-key_loads[k], _java_hash(k), k))
    worker_load = list(cold_loads)
    holders: dict[str, list[int]] = {}
    previous_holders = previous_plan.workers if previous_plan else {}

    def least_loaded(exclude: list[int] = ()) -> int:
        return min((i for i in range(p) if i not in exclude), key=lambda i: (worker_load[i], i))

    def place_key(k: str) -> None:
        n_pieces = split_count[k]
        piece_load = key_loads[k] / n_pieces
        if n_pieces == 1 and params.balance_unsplit_keys:
            w = least_loaded()
            holders[k] = [w]
            worker_load[w] += piece_load
            return
        if n_pieces == 1 and worker_load[hash_worker[k]] + piece_load <= cap:
            holders[k] = [hash_worker[k]]
            worker_load[hash_worker[k]] += piece_load
            return
        chosen: list[int] = []
        for j in range(n_pieces):
            before = previous_holders.get(k)
            sticky = before[j] if before and j < len(before) else None
            if (
                sticky is not None
                and sticky not in chosen
                and worker_load[sticky] + piece_load <= cap * (1 - params.sticky_headroom)
            ):
                w = sticky
            else:
                w = least_loaded(exclude=chosen)
            chosen.append(w)
            worker_load[w] += piece_load
        holders[k] = chosen

    def unplace_key(k: str) -> None:
        piece_load = key_loads[k] / len(holders[k])
        for w in holders.pop(k):
            worker_load[w] -= piece_load

    # steps 5-6: pieces in descending size (keys with equal piece size: key hash, then the key)
    for k in sorted(order, key=lambda k: (-key_loads[k] / split_count[k], _java_hash(k), k)):
        place_key(k)

    # step 7: repair. Stops when the cap holds, nothing on the top worker can be split further,
    # or a split no longer lowers the maximum (the cold load alone exceeds the cap): the
    # last split is then undone and the plan is marked short (pred_lambda shows by how much).
    short = False
    for _ in range((8 * p + len(key_loads)) if repair else 0):
        top = max(range(p), key=lambda i: (worker_load[i], -i))
        if worker_load[top] <= cap + 1e-12:
            break
        # a move costs no extra partial: first move the largest unsplit key on the top worker
        # that fits under the cap on the least-loaded worker
        low = least_loaded()
        movable = [
            k for k, ws in holders.items() if ws == [top] and worker_load[low] + key_loads[k] <= cap
        ]
        if movable:
            k = max(movable, key=lambda k: (key_loads[k], -_java_hash(k), k))
            unplace_key(k)
            holders[k] = [low]
            worker_load[low] += key_loads[k]
            continue
        candidates = [k for k, ws in holders.items() if top in ws and split_count[k] < limit]
        if not candidates:
            short = True
            break
        k = max(candidates, key=lambda k: (key_loads[k] / split_count[k], -_java_hash(k), k))
        top_before, old = worker_load[top], holders[k]
        unplace_key(k)
        split_count[k] += 1
        place_key(k)
        if max(worker_load) >= top_before - 1e-12:
            unplace_key(k)
            split_count[k] -= 1
            holders[k] = old
            for w in old:
                worker_load[w] += key_loads[k] / split_count[k]
            short = True
            break
    else:
        short = repair

    # step 8: merge back pieces that became small, within the churn budget
    budget = math.floor(params.churn_budget * len(key_loads))
    changed = (
        sum(1 for k in holders if previous_holders.get(k, [None]) != holders[k])
        if previous_plan
        else 0
    )
    for k in order:
        if changed >= budget:
            break
        if split_count[k] > 1 and key_loads[k] / (split_count[k] - 1) <= 0.5 * piece_load_limit:
            old = holders[k]
            unplace_key(k)
            split_count[k] -= 1
            place_key(k)
            if max(worker_load) > cap + 1e-12:  # merge-back must not break the cap: undo
                unplace_key(k)
                split_count[k] += 1
                holders[k] = old
                for w in old:
                    worker_load[w] += key_loads[k] / split_count[k]
            elif previous_holders.get(k) != holders[k]:
                changed += 1

    return Plan(workers=holders, cap=cap, at_risk=at_risk, pred_loads=worker_load, short=short)
