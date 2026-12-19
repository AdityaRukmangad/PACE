"""T12: the exact reference solvers agree and match hand-worked cases."""

import numpy as np
import pytest

from sim.exact import solve_brute, solve_milp


def test_no_split_needed():
    r = solve_milp([0.5, 0.4], [0.1, 0.1], 1.0)
    assert r.status == "optimal" and r.value == 0


def test_one_key_needs_two_pieces():
    # 1.2 cannot fit on one worker of cap 1; two halves of 0.6 fit on two idle workers
    for solve in (solve_milp, solve_brute):
        r = solve([1.2], [0.0, 0.0, 0.0], 1.0)
        assert r.status == "optimal" and r.value == 1 and r.splits == (2,)


def test_infeasible_when_cold_load_too_high():
    for solve in (solve_milp, solve_brute):
        assert solve([0.5], [0.8, 0.8], 1.0).status == "infeasible"


@pytest.mark.parametrize("seed", range(25))
def test_milp_matches_brute_force(seed):
    rng = np.random.default_rng(seed)
    p, k = int(rng.integers(2, 4)), int(rng.integers(2, 5))
    loads = list(rng.uniform(0.1, 1.5, k))
    cold = list(rng.uniform(0.0, 0.4, p))
    a, b = solve_milp(loads, cold, 1.0), solve_brute(loads, cold, 1.0)
    assert a.status == b.status
    assert a.value == b.value


def test_min_splits_forces_more_pieces():
    free = solve_milp([0.6], [0.0, 0.0, 0.0], 1.0)
    forced = solve_milp([0.6], [0.0, 0.0, 0.0], 1.0, min_splits=[3])
    assert free.value == 0 and forced.value == 2 and forced.splits == (3,)
