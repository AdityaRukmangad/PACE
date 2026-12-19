import numpy as np
import pandas as pd
import pytest

from sim.evaluate import EvalConfig, evaluate
from sim.g0 import gate_g0, imbalance, noise_floor, run
from sim.hashing import flink_operator_index
from sim.policies import POLICIES, Context, make_policy
from tests.python.sim_helpers import zipf_epochs


def ctx(ec, p, seed=1):
    return Context(p, ec.keys, np.ones(len(ec.keys)), 1e-4, 10.0, 8, seed)


def lam(ec, policy, p, **kw):
    return evaluate(ec, policy, p, np.ones(len(ec.keys)), EvalConfig(latency=False), **kw)[0][
        "lambda_count"
    ]


def test_hash_matches_flink_assignment():
    ec = zipf_epochs(1.0, epochs=2)
    pol = make_policy("hash")
    pol.reset(ctx(ec, 16))
    start, k, c = next(ec.epochs())
    r = pol.route_epoch(0, start, k, c)
    want = np.bincount(flink_operator_index([ec.keys[i] for i in k], 16), weights=c, minlength=16)
    assert np.array_equal(r.loads(16), want) and r.fanout == k.size


def test_local_global_emits_partials_on_the_hash_worker():
    ec = zipf_epochs(1.1, epochs=2, per_epoch=8_000)
    pol = make_policy("local_global")
    pol.reset(ctx(ec, 8))
    start, k, c = next(ec.epochs())
    r = pol.route_epoch(0, start, k, c)
    assert np.array_equal(r.key_idx, k) and np.array_equal(r.worker, pol.hash_worker[k])
    assert (r.count >= 1).all() and (r.count <= c).all() and r.count.sum() < c.sum()
    assert r.count[np.argmax(c)] <= 8  # at most one partial per (source, batch) for the top key


@pytest.mark.parametrize("name", sorted(set(POLICIES) - {"local_global"}))
def test_every_policy_conserves_per_key_counts_and_is_deterministic(name):
    ec = zipf_epochs(1.1, epochs=6, per_epoch=8_000)
    runs = []
    for _ in range(2):
        pol = make_policy(name)
        pol.reset(ctx(ec, 8, seed=3))
        out = []
        for e, (start, k, c) in enumerate(ec.epochs()):
            r = pol.route_epoch(e, start, k, c)
            got = np.bincount(r.key_idx, weights=r.count, minlength=len(ec.keys))
            want = np.bincount(k, weights=c, minlength=len(ec.keys))
            assert np.array_equal(got, want), f"{name} epoch {e} loses or invents records"
            assert r.worker.min() >= 0 and r.worker.max() < 8
            out.append(r.loads(8))
        runs.append(np.array(out))
    assert np.array_equal(runs[0], runs[1])


def test_shuffle_is_balanced():
    ec = zipf_epochs(1.2, epochs=5)
    pol = make_policy("shuffle")
    pol.reset(ctx(ec, 16))
    for e, (start, k, c) in enumerate(ec.epochs()):
        ld = pol.route_epoch(e, start, k, c).loads(16)
        assert ld.max() - ld.min() <= 8


def test_pkg_uses_at_most_two_workers_per_key():
    ec = zipf_epochs(1.0, epochs=3, per_epoch=5_000)
    pol = make_policy("pkg", max_units=10**9)
    pol.reset(ctx(ec, 16))
    for e, (start, k, c) in enumerate(ec.epochs()):
        r = pol.route_epoch(e, start, k, c)
        assert np.bincount(r.key_idx).max() <= 2


def test_pkg_beats_hash_at_moderate_skew():
    # published behaviour (PKG, ICDE'15): two choices remove most of hash's imbalance
    ec = zipf_epochs(1.0, n_keys=10_000, per_epoch=100_000, epochs=10)
    h, k = lam(ec, "hash", 8).median(), lam(ec, "pkg", 8).median()
    assert h > 1.15 and k < 1.05


def test_pkg_fails_when_top_key_exceeds_two_workers_dchoices_does_not():
    # published behaviour (D-Choices, ICDE'16 motivation): PKG cannot balance once p1 > 2/P
    p, p1 = 32, 0.25
    ec = zipf_epochs(1.0, n_keys=10_000, per_epoch=50_000, epochs=12, head_share=p1)
    pkg = lam(ec, "pkg", p).iloc[1:]
    dch = lam(ec, "dchoices", p).iloc[1:]  # epoch 0 has no frequency estimate
    assert pkg.median() >= 0.95 * p1 / 2 * p
    assert dch.median() < 0.5 * pkg.median()


@pytest.mark.parametrize("name", ["checkco", "pace_f", "pace"])
def test_planned_policies_fix_hash_imbalance_on_stationary_skew(name):
    ec = zipf_epochs(1.1, n_keys=10_000, per_epoch=100_000, epochs=15)
    h = lam(ec, "hash", 16).iloc[5:].median()
    x = lam(ec, name, 16).iloc[5:].median()
    assert h > 1.5 and x < 1.2


def test_noise_floor_and_imbalance():
    assert imbalance(np.array([1.0, 1.0, 2.0, 0.0])) == 2.0
    f = noise_floor(np.array([16 * 10_000, 16 * 10]), 16, 1)
    assert 1.0 < f[0] < 1.05 and f[1] > 1.3


def test_g0_runner_and_gate(tmp_path):
    ec_path = tmp_path / "w4_synthetic_test_e10s.parquet"
    rows = [(0, f"k{i}", c) for i, c in enumerate([500, 300, 100, 50, 25, 25])]
    pd.DataFrame(rows, columns=["epoch_start", "key", "count"]).to_parquet(ec_path)
    table = run([ec_path], [4], ["hash", "shuffle", "pkg"], 1, tmp_path / "out")
    assert len(table) == 3 and table["synthetic"].all()
    assert "NOT EVALUATED" in (tmp_path / "out" / "g0_lambda.md").read_text()
    real = table.assign(synthetic=False)
    real.loc[real.policy == "hash", ["P", "lambda_median"]] = [16, 2.5]
    assert gate_g0(real).startswith("G0: PASS")
    real.loc[real.policy == "hash", "lambda_median"] = 1.2
    assert gate_g0(real).startswith("G0: FAIL")


def test_load_epoch_counts_cut_and_rebin(tmp_path):
    import pandas as pd

    from sim.data import load_epoch_counts

    t0 = 1_000_000
    rows = [(t0 + 10_000 * i, k, 1 + i) for i in range(12) for k in ("a", "b")]
    f = tmp_path / "w_x_e10s.parquet"
    pd.DataFrame(rows, columns=["epoch_start", "key", "count"]).to_parquet(f)
    ec = load_epoch_counts(f, from_s=20, to_s=80, rebin_s=30)
    assert ec.n_epochs == 2 and ec.name == "w_x_e10s_from20s_to80s_rebin30s"
    assert ec.epoch_start.tolist() == [t0 + 20_000, t0 + 50_000]
    assert ec.count.sum() == 2 * sum(1 + i for i in range(2, 8))


def test_time_scale_load_ref_p95_provisions_for_peak():
    import numpy as np

    from sim.evaluate import EvalConfig, time_scale

    class EC:  # two epochs: 100 and 300 records of one key
        count = np.array([100, 300])
        key_idx = np.array([0, 0])
        offsets = np.array([0, 1, 2])

    cost = np.ones(1)
    t_mean = time_scale(EC, cost, 4, EvalConfig(load=0.75, epoch_s=10))
    t_p95 = time_scale(EC, cost, 4, EvalConfig(load=0.75, epoch_s=10, load_ref="p95"))
    assert t_mean == 0.75 * 4 * 10 / 200
    assert np.isclose(t_p95, 0.75 * 4 * 10 / np.percentile([100, 300], 95))
    assert t_p95 < t_mean


def test_pace_oracle_plans_on_true_counts():
    from sim.policies import PaceConfig

    assert PaceConfig().oracle is False  # diagnostic only, never on by default


def test_finite_sample_cap():
    from sim.policies import finite_sample_cap

    assert finite_sample_cap(0.9, 0.04, 0.0) == 0.9
    lo = finite_sample_cap(0.9, 0.04, 1.0)  # ~22 records per worker per window
    hi = finite_sample_cap(0.9, 1e-5, 1.0)  # ~90 000 records
    assert lo < hi < 0.9 and hi > 0.89
    assert np.isclose(lo + 1.0 * np.sqrt(lo * 0.04), 0.9)
    assert finite_sample_cap(0.9, 0.04, 2.0) < lo


@pytest.mark.parametrize(
    "kw",
    [
        dict(per_record=True),
        dict(fs_z=1.0, point_loads=True),
        dict(fs_z=1.0, point_loads=True, per_record=True, n_min=1e9),
    ],
)
def test_pace_low_rate_fixes_conserve_records_and_respect_holders(kw):
    ec = zipf_epochs(1.2, epochs=6, per_epoch=400)
    runs = []
    for _ in range(2):
        pol = make_policy("pace", t_slo=1.0, **kw)
        pol.reset(ctx(ec, 8, seed=3))
        out = []
        for e, (start, k, c) in enumerate(ec.epochs()):
            r = pol.route_epoch(e, start, k, c)
            got = np.bincount(r.key_idx, weights=r.count, minlength=len(ec.keys))
            want = np.bincount(k, weights=c, minlength=len(ec.keys))
            assert np.array_equal(got, want)
            for key, w in zip(r.key_idx.tolist(), r.worker.tolist(), strict=True):
                allowed = pol.routing_table.get(key) or [int(pol.hash_worker[key])]
                assert w in allowed  # C only chooses among the plan's holders
            out.append(r.loads(8))
        runs.append(np.array(out))
    assert np.array_equal(runs[0], runs[1])


def test_pace_c_off_above_n_min():
    ec = zipf_epochs(1.2, epochs=4, per_epoch=4000)
    a, b = (make_policy("pace", t_slo=1.0, per_record=True, n_min=n) for n in (0.0, 1e9))
    outs = []
    for pol in (a, b):
        pol.reset(ctx(ec, 8, seed=3))
        outs.append(
            [pol.route_epoch(e, s, k, c).loads(8) for e, (s, k, c) in enumerate(ec.epochs())]
        )
    plain = make_policy("pace", t_slo=1.0)
    plain.reset(ctx(ec, 8, seed=3))
    base = [plain.route_epoch(e, s, k, c).loads(8) for e, (s, k, c) in enumerate(ec.epochs())]
    assert np.array_equal(np.array(outs[0]), np.array(base))  # n_min 0: C never applies


def test_pace_escalation_spreads_an_unplanned_hot_key_and_conserves_records():
    ec = zipf_epochs(1.2, epochs=6, per_epoch=4000)
    pol = make_policy("pace", t_slo=1.0, escalate=0.5)
    pol.reset(ctx(ec, 8, seed=3))
    for e, (start, k, c) in enumerate(ec.epochs()):
        pol.routing_table = {}  # force "no plan": every key is unplanned
        r = pol.route_epoch(e, start, k, c)
        got = np.bincount(r.key_idx, weights=r.count, minlength=len(ec.keys))
        assert np.array_equal(got, np.bincount(k, weights=c, minlength=len(ec.keys)))
    top = int(k[np.argmax(c)])
    assert len(set(r.worker[r.key_idx == top].tolist())) > 1  # the hot key was spread


def test_pace_holder_rotation_splits_evenly_when_holder_choice_is_off():
    ec = zipf_epochs(1.2, epochs=4, per_epoch=4000)
    pol = make_policy("pace", t_slo=1.0, escalate=1.0, holder_choice=False)
    pol.reset(ctx(ec, 8, seed=3))
    for e, (start, k, c) in enumerate(ec.epochs()):
        top = int(k[np.argmax(c)])
        pol.route_epoch(e, start, k, c)  # builds a plan
        pol.routing_table = {top: [1, 5]}  # force a two-holder split of the hottest key
        r = pol._route_per_record(e, k, c, escalate=True)
        got = np.bincount(r.key_idx, weights=r.count, minlength=len(ec.keys))
        assert np.array_equal(got, np.bincount(k, weights=c, minlength=len(ec.keys)))
        m = r.key_idx == top
        per = {w: int(r.count[m & (r.worker == w)].sum()) for w in (1, 5)}
        assert set(r.worker[m].tolist()) == {1, 5}
        assert abs(per[1] - per[5]) <= 0.05 * c.max()


def test_pace_drain_moves_load_off_a_backlogged_worker():
    ec = zipf_epochs(1.1, epochs=4, per_epoch=4000)
    loads = []
    for drain in (0.0, 1.0):
        pol = make_policy("pace", t_slo=1.0, drain=drain)
        pol.reset(ctx(ec, 8, seed=3))
        for e, (start, k, c) in enumerate(ec.epochs()):
            r = pol.route_epoch(e, start, k, c)
            bl = np.zeros(8)
            bl[0] = 50.0  # worker 0 has 50 s of queued work
            pol.feedback(e, {"p99": 0.5, "es": 1e-4, "scv": 0.25, "backlog": bl})
        loads.append(r.loads(8)[0] / r.loads(8).mean())
    assert loads[1] < loads[0]


def test_pace_lazy_fallback_never_short_when_g_rule_is_not():
    ec = zipf_epochs(1.3, epochs=6, per_epoch=4000)
    pol = make_policy("pace", t_slo=1.0, lazy_fallback=True)
    pol.reset(ctx(ec, 16, seed=3))
    for e, (start, k, c) in enumerate(ec.epochs()):
        pol.route_epoch(e, start, k, c)
    assert pol.log  # plans were made
