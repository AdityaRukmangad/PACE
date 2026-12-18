import numpy as np

from sim.queueing import SloController, cap_for_slo, fifo_waits, mg1_p99, simulate_worker


def naive_waits(arr, svc, backlog):
    free, out = backlog, []
    for a, s in zip(arr, svc, strict=True):
        start = max(a, free)
        out.append(start - a)
        free = start + s
    return np.array(out)


def test_fifo_waits_matches_naive_loop():
    rng = np.random.default_rng(0)
    for backlog in (0.0, 0.7):
        arr = np.sort(rng.uniform(0, 10, 500))
        svc = rng.exponential(0.018, 500)
        assert np.allclose(fifo_waits(arr, svc, backlog), naive_waits(arr, svc, backlog))


def test_simulate_worker_backlog():
    resp, left = simulate_worker(np.array([0.0, 0.1]), np.array([1.0, 1.0]), 0.0, 1.0)
    assert np.allclose(resp, [1.0, 1.9]) and np.isclose(left, 1.0)


def test_cap_for_slo_inverts_model_and_is_monotone():
    caps = [cap_for_slo(t, 1.0, 0.25) for t in (2, 5, 10, 50)]
    assert all(a < b for a, b in zip(caps, caps[1:], strict=False))
    for t, c in zip((2, 5, 10, 50), caps, strict=True):
        assert mg1_p99(c, 1.0, 0.25) <= t + 1e-6


def test_controller_tightens_on_violation_and_relaxes_when_slack():
    c = SloController(t_slo=10.0)
    base = c.update(1.0, 0.25, None, False)
    tight = c.update(1.0, 0.25, 30.0, False)
    assert tight < base
    c2 = SloController(t_slo=10.0)
    c2.update(1.0, 0.25, None, False)
    assert c2.update(1.0, 0.25, 2.0, False) > base
    frozen = SloController(t_slo=10.0)
    frozen.update(1.0, 0.25, None, False)
    k = frozen.kappa
    frozen.update(1.0, 0.25, 100.0, True)  # anti-windup: no decrease while saturated
    assert frozen.kappa == k
    frozen.update(1.0, 0.25, 2.0, True)  # but leaving saturation is allowed
    assert frozen.kappa > k


def test_setpoint_below_one_keeps_headroom():
    a, b = SloController(t_slo=10.0), SloController(t_slo=10.0, setpoint=0.8)
    a.update(1.0, 0.25, None, False)
    b.update(1.0, 0.25, None, False)
    a.update(1.0, 0.25, 9.0, False)  # under T: a relaxes
    b.update(1.0, 0.25, 9.0, False)  # over 0.8 T: b tightens
    assert a.kappa > 1.0 > b.kappa
