import numpy as np
import pandas as pd
import pytest

from ingest.zipf_gen import zipf_probs
from sim.data import from_frame
from sim.g0 import gate_g0, imbalance, noise_floor, run, simulate
from sim.hashing import flink_operator_index
from sim.policies import DChoicesPolicy, HashPolicy, PKGPolicy, ShufflePolicy


def zipf_epochs(s, n_keys=5000, epochs=20, per_epoch=40_000, seed=0, head_share=None):
    rng = np.random.default_rng(seed)
    p = zipf_probs(s, n_keys)
    if head_share is not None:  # force the top key's share (PKG/D-Choices regime tests)
        p = np.concatenate([[head_share], p[1:] / p[1:].sum() * (1 - head_share)])
    rows = []
    for e in range(epochs):
        c = rng.multinomial(per_epoch, p)
        nz = np.flatnonzero(c)
        rows += [(e * 10_000, f"k{i}", int(c[i])) for i in nz]
    return from_frame(pd.DataFrame(rows, columns=["epoch_start", "key", "count"]), "zipf")


def test_hash_matches_flink_assignment():
    ec = zipf_epochs(1.0, epochs=2)
    pol = HashPolicy()
    pol.reset(16, ec.keys)
    _, k, c = next(ec.epochs())
    r = pol.route_epoch(0, k, c)
    want = np.bincount(flink_operator_index([ec.keys[i] for i in k], 16), weights=c, minlength=16)
    assert np.array_equal(r.loads, want) and r.fanout == k.size


def test_shuffle_is_balanced_and_conserves():
    ec = zipf_epochs(1.2, epochs=5)
    pol = ShufflePolicy(sources=8)
    pol.reset(16, ec.keys)
    for e, (_, k, c) in enumerate(ec.epochs()):
        r = pol.route_epoch(e, k, c)
        assert r.loads.sum() == c.sum() and r.loads.max() - r.loads.min() <= 8
        assert k.size <= r.fanout <= min(16 * k.size, c.sum())


@pytest.mark.parametrize("cls", [PKGPolicy, DChoicesPolicy])
def test_tuple_policies_conserve_and_are_deterministic(cls):
    ec = zipf_epochs(1.0, epochs=4, per_epoch=5_000)
    a = simulate(ec, cls.name, 8, seed=3)[0]
    b = simulate(ec, cls.name, 8, seed=3)[0]
    assert a.equals(b)
    assert np.allclose(a["events"], ec.totals())


def test_pkg_uses_at_most_two_workers_per_key():
    ec = zipf_epochs(1.0, epochs=3, per_epoch=5_000)
    pol = PKGPolicy(max_units=10**9)
    pol.reset(16, ec.keys, 1)
    for e, (_, k, c) in enumerate(ec.epochs()):
        r = pol.route_epoch(e, k, c)
        assert r.fanout <= 2 * k.size


def test_pkg_beats_hash_at_moderate_skew():
    # published behaviour (PKG, ICDE'15): two choices remove most of hash's imbalance
    ec = zipf_epochs(1.0, n_keys=10_000, per_epoch=100_000, epochs=10)
    h = simulate(ec, "hash", 8)[0]["lambda"].median()
    k = simulate(ec, "pkg", 8)[0]["lambda"].median()
    assert h > 1.15 and k < 1.05 and k < h


def test_pkg_fails_when_top_key_exceeds_two_workers_dchoices_does_not():
    # published behaviour (D-Choices, ICDE'16 motivation): PKG cannot balance once p1 > 2/P,
    # its max load is at least p1/2 of the stream; giving head keys d > 2 choices fixes it.
    p, p1 = 32, 0.25
    ec = zipf_epochs(1.0, n_keys=10_000, per_epoch=50_000, epochs=12, head_share=p1)
    pkg = simulate(ec, "pkg", p)[0]["lambda"].iloc[1:]
    dch = simulate(ec, "dchoices", p)[0]["lambda"].iloc[1:]  # epoch 0 has no frequency estimate
    assert pkg.median() >= 0.95 * p1 / 2 * p  # ≈ 4
    assert dch.median() < 0.5 * pkg.median()


def test_noise_floor_and_imbalance():
    assert imbalance(np.array([1.0, 1.0, 2.0, 0.0])) == 2.0
    f = noise_floor(np.array([16 * 10_000, 16 * 10]), 16, 1)
    assert 1.0 < f[0] < 1.05 and f[1] > 1.3  # few events per worker => imbalance by chance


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
