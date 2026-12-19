"""T06 property checks: planner invariants over random inputs and settings, and end-to-end
behaviour of every policy variant on edge cases (no skew, extreme skew, drift, infeasible
capacity, empty windows). Seeded numpy loops; no extra test dependencies."""

import math

import numpy as np
import pytest

from ingest.zipf_gen import ZipfConfig
from sim.evaluate import EvalConfig, evaluate
from sim.planner import PlannerParams, plan
from sim.policies import MODES, POLICIES, PRESETS, Context, make_policy
from sim.synth import synth_epochs
from tests.python.sim_helpers import zipf_epochs

# Every routing variant the study scores: baselines, PACE modes, PACE-lazy, PACE-2.
VARIANTS = (
    [(n, n, {}) for n in sorted(set(POLICIES) - {"local_global"})]
    + [(m, m, {}) for m in sorted(MODES)]
    + [("pace_lazy", "pace", {"lazy_split": True}), ("pace2", "pace", PRESETS["pace2"])]
)
VARIANT_IDS = [v[0] for v in VARIANTS]


def random_case(rng):
    p = int(rng.choice([2, 4, 8, 16, 32]))
    n = int(rng.integers(1, 80))
    cap = float(rng.uniform(0.5, 1.0))
    fill = float(rng.uniform(0.1, 1.4))  # > 1: infeasible
    raw = rng.pareto(float(rng.uniform(0.6, 2.0)), n) + 1e-3
    hot = fill * p * cap * float(rng.uniform(0.2, 0.9))
    loads = {f"k{i}": float(v) for i, v in enumerate(raw / raw.sum() * hot)}
    cold = list(rng.uniform(0, max(0.0, fill * p * cap - hot) / p * 2, p))
    hw = {k: int(rng.integers(p)) for k in loads}
    params = PlannerParams(
        min_piece_fraction=float(rng.choice([0.05, 0.1, 0.3])),
        sticky_headroom=float(rng.choice([0.0, 0.05])),
        churn_budget=float(rng.choice([0.0, 0.2, 1.0])),
        overload_margin=0.05,
        lazy_split=bool(rng.integers(2)),
        balance_unsplit_keys=bool(rng.integers(2)),
    )
    return loads, cold, p, cap, hw, params


@pytest.mark.parametrize("seed", range(150))
def test_planner_invariants_hold_for_any_input_and_setting(seed):
    rng = np.random.default_rng(seed)
    loads, cold, p, cap, hw, params = random_case(rng)
    prev = plan(loads, cold, p, cap, None, hw, params) if rng.integers(2) else None
    if prev is not None:  # re-plan after a load change, as in the next window
        loads = {k: v * float(rng.uniform(0.5, 1.5)) for k, v in loads.items()}
    a = plan(loads, cold, p, cap, prev, hw, params)
    b = plan(loads, cold, p, cap, prev, hw, params)
    assert a == b, "plan selection must be deterministic"
    assert set(a.workers) == set(loads), "every hot key gets holders"
    for k, ws in a.workers.items():
        assert 1 <= len(ws) <= p, f"{k}: split count out of bounds"
        assert len(set(ws)) == len(ws), f"{k}: holders must be distinct"
        assert all(0 <= w < p for w in ws), f"{k}: invalid worker index"
    assert len(a.pred_loads) == p
    assert math.isclose(sum(a.pred_loads), sum(loads.values()) + sum(cold), rel_tol=1e-9)
    assert a.cap >= cap - 1e-12
    if not a.at_risk and not a.short:
        assert max(a.pred_loads) <= a.cap + 1e-9


def test_no_skew_needs_no_split():
    loads = {f"k{i}": 0.01 for i in range(200)}
    hw = {k: i % 8 for i, k in enumerate(loads)}
    pl = plan(loads, [0.1] * 8, 8, 1.0, None, hw)
    assert pl.fanout_extra == 0 and not pl.at_risk


def test_infeasible_capacity_is_flagged_not_crashed():
    pl = plan({"a": 5.0, "b": 5.0}, [1.0] * 4, 4, 0.8, None, {"a": 0, "b": 0})
    assert pl.at_risk and pl.cap > 0.8
    assert all(len(set(ws)) == len(ws) for ws in pl.workers.values())


def _route_all(name, policy, kw, ec, p, seed=3):
    pol = make_policy(policy, **kw)
    pol.reset(Context(p, ec.keys, np.ones(len(ec.keys)), 1e-4, 10.0, 8, seed))
    return [pol.route_epoch(e, s, k, c) for e, (s, k, c) in enumerate(ec.epochs())]


@pytest.mark.parametrize("name,policy,kw", VARIANTS, ids=VARIANT_IDS)
def test_every_variant_conserves_records_uses_valid_workers_and_repeats(name, policy, kw):
    ec = zipf_epochs(1.3, epochs=8, per_epoch=6_000, seed=5)
    a = _route_all(name, policy, kw, ec, 8)
    b = _route_all(name, policy, kw, ec, 8)
    for e, ((_, k, c), r) in enumerate(zip(ec.epochs(), a, strict=True)):
        got = np.bincount(r.key_idx, weights=r.count, minlength=len(ec.keys))
        assert np.array_equal(got, np.bincount(k, weights=c, minlength=len(ec.keys))), e
        assert r.worker.min() >= 0 and r.worker.max() < 8
        assert (r.count > 0).all(), "no empty partials"
    assert all(np.array_equal(x.loads(8), y.loads(8)) for x, y in zip(a, b, strict=True))


@pytest.mark.parametrize("name,policy,kw", VARIANTS, ids=VARIANT_IDS)
def test_every_variant_runs_through_empty_windows_and_overload(name, policy, kw):
    ec = zipf_epochs(1.1, epochs=12, per_epoch=3_000, seed=2)
    # drop windows 5 and 6 entirely, then fill them back as empty epochs
    from sim.data import fill_empty_epochs

    keep = (ec.epoch_start != 50_000) & (ec.epoch_start != 60_000)
    rows = np.repeat(np.arange(ec.n_epochs), np.diff(ec.offsets))
    mask = keep[rows]
    starts = ec.epoch_start[keep]
    sizes = np.diff(ec.offsets)[keep]
    ec.key_idx, ec.count = ec.key_idx[mask], ec.count[mask]
    ec.epoch_start, ec.offsets = starts, np.append(0, np.cumsum(sizes))
    ec = fill_empty_epochs(ec, 0, 10_000)
    assert ec.n_epochs == 12 and list(ec.totals()[5:7]) == [0, 0]
    for load in (0.75, 1.3):  # 1.3: more load than capacity
        df, s = evaluate(ec, policy, 4, np.ones(len(ec.keys)), EvalConfig(load=load), **kw)
        assert s["epochs"] == 10 and 0.0 <= s["slo_attainment"] <= 1.0
        assert (df.loc[df.events == 0, "fanout"] == 0).all()


def test_extreme_skew_is_split_and_no_skew_is_not():
    p = 16
    hot = zipf_epochs(1.0, epochs=10, per_epoch=40_000, head_share=0.5, seed=1)
    flat = zipf_epochs(0.0, n_keys=2000, epochs=10, per_epoch=40_000, seed=1)
    for name, policy, kw in [("pace", "pace", {}), ("pace2", "pace", PRESETS["pace2"])]:
        cfg = EvalConfig(latency=False, eval_from=3)
        df, s = evaluate(hot, policy, p, np.ones(len(hot.keys)), cfg, **kw)
        assert s["lambda_count_median"] < 1.3, f"{name}: hot key not spread"
        assert s["fanout_extra_mean"] >= p / 2 - 1, f"{name}: top key needs about P/2 pieces"
        _, s0 = evaluate(flat, policy, p, np.ones(len(flat.keys)), cfg, **kw)
        # PACE-2 places unsplit keys least-loaded first and needs no split without skew.
        # Original PACE keeps keys on their hash worker; with the cap close to the load its
        # repair splits a handful of keys (finding recorded in docs/correctness.md).
        limit = 0.0 if name == "pace2" else 0.005 * len(flat.keys)
        assert s0["fanout_extra_mean"] <= limit, f"{name}: splits without skew"


def test_pace_recovers_after_drift():
    z = ZipfConfig(s=1.2, n_keys=5000, rate=3000, duration_s=1200, drift_period_s=300,
                   drift_mode="shuffle", seed=4)  # fmt: skip
    ec = synth_epochs(z, 10)
    cost = np.ones(len(ec.keys))
    cfg = EvalConfig(latency=False)
    pace = evaluate(ec, "pace", 16, cost, cfg)[0]
    hsh = evaluate(ec, "hash", 16, cost, cfg)[0]
    late = pace.epoch % 30 >= 10  # 100 s or more after each hot-set change
    assert pace.lambda_count[late].median() < 0.8 * hsh.lambda_count[late].median()
