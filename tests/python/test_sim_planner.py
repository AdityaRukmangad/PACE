import math

import numpy as np
import pytest

from sim.planner import PlannerParams, plan


def case(seed, n=60, p=8, cap=1.0, fill=0.7):
    rng = np.random.default_rng(seed)
    raw = rng.pareto(1.2, n) + 0.01
    hot_total = fill * p * cap * 0.6
    loads = {f"k{i}": float(v) for i, v in enumerate(raw / raw.sum() * hot_total)}
    cold = list(rng.uniform(0, 0.4 * fill * cap, p) * 0 + 0.4 * fill * cap)
    hw = {k: int(rng.integers(p)) for k in loads}
    return loads, cold, p, cap, hw


@pytest.mark.parametrize("seed", range(40))
def test_prop1_feasible_plans_respect_the_cap(seed):
    loads, cold, p, cap, hw = case(seed)
    pl = plan(loads, cold, p, cap, None, hw)
    assert not pl.at_risk and not pl.short
    assert max(pl.pred_loads) <= cap + 1e-9
    assert math.isclose(sum(pl.pred_loads), sum(loads.values()) + sum(cold))
    for k, ws in pl.workers.items():
        assert len(set(ws)) == len(ws) <= p
        if len(ws) == 1 and ws[0] != hw[k]:  # a moved key: its hash worker had no room
            pass


def test_unsplit_keys_stay_on_their_hash_worker_when_it_fits():
    loads = {"a": 0.1, "b": 0.1}
    pl = plan(loads, [0.0] * 4, 4, 1.0, None, {"a": 2, "b": 3})
    assert pl.workers == {"a": [2], "b": [3]} and pl.fanout_extra == 0


def test_hot_key_is_split_into_enough_pieces():
    pl = plan({"h": 3.0}, [0.2] * 8, 8, 1.0, None, {"h": 0})
    assert len(pl.workers["h"]) >= 4 and max(pl.pred_loads) <= 1.0 + 1e-9


def test_infeasible_plan_is_flagged_and_balances():
    pl = plan({"h": 10.0}, [0.5] * 4, 4, 1.0, None, {"h": 0})
    assert pl.at_risk and pl.cap > 1.0 and pl.pred_lambda() < 1.1


def test_deterministic_and_independent_of_dict_order():
    loads, cold, p, cap, hw = case(7)
    a = plan(loads, cold, p, cap, None, hw)
    rev = dict(reversed(list(loads.items())))
    b = plan(rev, cold, p, cap, None, hw)
    assert a.workers == b.workers and a.pred_loads == b.pred_loads


def test_replanning_the_same_input_keeps_the_plan():
    loads, cold, p, cap, hw = case(3)
    a = plan(loads, cold, p, cap, None, hw)
    b = plan(loads, cold, p, cap, a, hw)
    assert b.churn(a) == 0.0


def test_point_total_controls_feasibility():
    # upper-quantile loads overstate the total; with the point total the plan stays feasible
    loads = {f"k{i}": 0.3 for i in range(10)}
    pl = plan(loads, [0.1] * 4, 4, 1.0, None, {k: i % 4 for i, k in enumerate(loads)}, total=3.0)
    assert not pl.at_risk


def test_cold_overload_marks_plan_short_and_terminates():
    pl = plan({"a": 0.2}, [1.5, 0.1, 0.1, 0.1], 4, 1.0, None, {"a": 0})
    assert pl.short and pl.workers["a"] != [0]


def test_churn_limit_only_restricts_merge_back():
    # spec §4.1: s_k is recomputed from ℓ⁺/g every epoch; χ limits step-8 merge-back only,
    # so χ = 0 can keep extra pieces (higher fan-out) but never breaks the cap
    for seed in range(10):
        loads, cold, p, cap, hw = case(seed)
        a = plan(loads, cold, p, cap, None, hw)
        shrunk = {k: v * 0.5 for k, v in loads.items()}
        free = plan(shrunk, cold, p, cap, a, hw, PlannerParams(churn_budget=1.0))
        frozen = plan(shrunk, cold, p, cap, a, hw, PlannerParams(churn_budget=0.0))
        assert frozen.fanout_extra >= free.fanout_extra
        assert max(frozen.pred_loads) <= cap + 1e-9


def test_lazy_split_uses_fewest_pieces_and_repair_keeps_the_cap():
    for seed in range(20):
        loads, cold, p, cap, hw = case(seed)
        g_rule = plan(loads, cold, p, cap, None, hw)
        lazy = plan(loads, cold, p, cap, None, hw, PlannerParams(lazy_split=True))
        assert lazy.fanout_extra <= g_rule.fanout_extra
        if not lazy.short:
            assert max(lazy.pred_loads) <= cap + 1e-9


def test_repair_moves_unsplit_keys_before_splitting():
    # worker 0 holds two unsplit keys and is over the cap; moving one fixes it with no split
    pl = plan({"a": 0.5, "b": 0.45}, [0.1, 0.0], 2, 1.0, None, {"a": 0, "b": 0},
              PlannerParams(lazy_split=True))  # fmt: skip
    assert pl.fanout_extra == 0 and max(pl.pred_loads) <= 1.0
