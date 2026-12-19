"""T10: pace_adaptive (exploratory). Cheaper plan first, accepted only with a margin under the
cap and when neither short nor at risk; otherwise PACE-2's normal plan."""

import numpy as np
import pandas as pd
import pytest

from sim.data import from_frame
from sim.planner import Plan, PlannerParams, plan
from sim.policies import PRESETS, Context, make_policy
from tests.python.sim_helpers import zipf_epochs

P = 8
ADAPT = {**PRESETS["pace2"], "adaptive": True, "adaptive_margin": 0.05}


def ctx(ec, p, seed=1, tau=1e-4):
    return Context(p, ec.keys, np.ones(len(ec.keys)), tau, 10.0, 8, seed)


def run(ec, p=P, seed=3, tau=1e-4, **kw):
    pol = make_policy("pace", t_slo=1.0, **kw)
    pol.reset(ctx(ec, p, seed, tau))
    out = []
    for e, (start, k, c) in enumerate(ec.epochs()):
        r = pol.route_epoch(e, start, k, c)
        got = np.bincount(r.key_idx, weights=r.count, minlength=len(ec.keys))
        assert np.array_equal(got, np.bincount(k, weights=c, minlength=len(ec.keys)))
        assert r.worker.min() >= 0 and r.worker.max() < p
        out.append((r.loads(p), r.fanout - len(k)))
    return pol, out


# ---------------------------------------------------------------- planner: piece limit
def test_whole_keys_plan_never_splits_and_is_short_when_a_key_exceeds_the_cap():
    loads = {"a": 0.5, "b": 0.3, "c": 0.2}
    hw = {"a": 0, "b": 0, "c": 0}
    pl = plan(loads, [0.1] * 4, 4, 0.6, None, hw, PlannerParams(max_pieces=1), total=1.4)
    assert all(len(w) == 1 for w in pl.workers.values()) and not pl.short
    assert max(pl.pred_loads) <= 0.6 + 1e-12  # repair moved whole keys off worker 0
    big = plan({"a": 0.9}, [0.0] * 4, 4, 0.5, None, {"a": 0}, PlannerParams(max_pieces=1))
    assert big.workers["a"] == [0] and big.short


@pytest.mark.parametrize("lazy", [False, True])
def test_default_piece_limit_is_p_and_split_bounds_hold(lazy):
    rng = np.random.default_rng(1)
    loads = {f"k{i}": float(v) for i, v in enumerate(rng.pareto(1.2, 60) * 0.05)}
    hw = {k: i % P for i, k in enumerate(loads)}
    total = sum(loads.values()) + 0.4 * P
    a = plan(loads, [0.4] * P, P, 0.9, None, hw, PlannerParams(lazy_split=lazy), total=total)
    b = plan(loads, [0.4] * P, P, 0.9, None, hw, PlannerParams(lazy_split=lazy, max_pieces=P))
    assert a.workers == b.workers
    for ws in a.workers.values():
        assert 1 <= len(ws) <= P and len(set(ws)) == len(ws)  # distinct holders


def test_no_available_holder_cold_load_over_cap_everywhere():
    # every worker's cold load alone exceeds the cap: no cheap plan can clear it
    pl = plan({"a": 0.2}, [0.95] * 4, 4, 0.9, None, {"a": 1}, PlannerParams(max_pieces=1))
    assert pl.at_risk or pl.short


# ---------------------------------------------------------------- stage selection
class _Fake:
    """Calls PacePolicy._adaptive_plan with canned plans per stage."""

    def __init__(self, plans):
        self.plans = plans
        pol = make_policy("pace", t_slo=1.0, **ADAPT)
        pol.reset(ctx(zipf_epochs(1.0, epochs=1, per_epoch=100), 4))
        self.pol = pol

    def choose(self):
        order = iter(["whole", "lazy", "normal"])
        return self.pol._adaptive_plan(lambda params: self.plans[next(order)])


def _p(max_load, cap=1.0, short=False, at_risk=False):
    return Plan(workers={}, cap=cap, pred_loads=[max_load, 0.1], short=short, at_risk=at_risk)


@pytest.mark.parametrize(
    "whole,lazy,want",
    [
        (_p(0.90), _p(0.80), "whole"),  # cheapest feasible plan wins
        (_p(0.96), _p(0.80), "lazy"),  # inside the cap but not inside the 5 % margin
        (_p(0.50, short=True), _p(0.80), "lazy"),
        (_p(0.50, at_risk=True), _p(0.50, at_risk=True), "normal"),  # overload: PACE-2 rule
        (_p(0.99), _p(0.97), "normal"),
    ],
)
def test_stage_selection(whole, lazy, want):
    f = _Fake({"whole": whole, "lazy": lazy, "normal": _p(0.7)})
    chosen, stage = f.choose()
    assert stage == want and chosen is f.plans[want]


# ---------------------------------------------------------------- whole policy
def test_mild_skew_uses_no_more_partials_than_pace2():
    ec = zipf_epochs(0.6, epochs=8, per_epoch=20_000)
    tau = 0.75 * P * 10.0 / 20_000  # mean utilisation 0.75
    pol, a = run(ec, tau=tau, **ADAPT)
    _, b = run(ec, tau=tau, **PRESETS["pace2"])
    assert sum(f for _, f in a) <= sum(f for _, f in b)
    assert {x["stage"] for x in pol.log} <= {"whole", "lazy", "normal"}
    assert any(x["stage"] == "whole" for x in pol.log)


def test_extreme_hot_key_is_never_planned_whole():
    ec = zipf_epochs(1.0, epochs=6, per_epoch=20_000, head_share=0.5)
    tau = 0.75 * P * 10.0 / 20_000  # mean utilisation 0.75: the hot key alone is ~3 x the cap
    pol, out = run(ec, tau=tau, **ADAPT)
    later = pol.log[1:]  # the first window has no forecast yet
    assert later and all(x["stage"] != "whole" for x in later)
    assert all(f > 0 for _, f in out[2:])  # the hot key is split (or escalated)


def test_hot_set_change_conserves_and_is_deterministic():
    a = zipf_epochs(1.2, epochs=5, per_epoch=8000, seed=1)
    rows = []
    for e, (start, k, c) in enumerate(a.epochs()):
        names = [a.keys[i] for i in k.tolist()]
        if e >= 3:  # hot set changes: ranks reversed among the first 50 keys
            names = [f"k{49 - int(n[1:])}" if int(n[1:]) < 50 else n for n in names]
        rows += [(int(start), n, int(x)) for n, x in zip(names, c.tolist(), strict=True)]
    ec = from_frame(pd.DataFrame(rows, columns=["epoch_start", "key", "count"]))
    _, r1 = run(ec, **ADAPT)
    _, r2 = run(ec, **ADAPT)
    for (l1, f1), (l2, f2) in zip(r1, r2, strict=True):
        assert np.array_equal(l1, l2) and f1 == f2


def test_escalation_partials_are_counted_in_fanout():
    ec = zipf_epochs(1.2, epochs=4, per_epoch=8000)
    pol = make_policy("pace", t_slo=1.0, **{**ADAPT, "escalate": 0.5})
    pol.reset(ctx(ec, P, 3))
    for e, (start, k, c) in enumerate(ec.epochs()):
        r = pol.route_epoch(e, start, k, c)
        planned_extra = sum(len(ws) - 1 for ws in pol.routing_table.values())
        assert r.fanout - len(k) >= planned_extra  # measured from routing, not from the plan
