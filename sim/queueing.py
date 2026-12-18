"""Latency side of the study (spec §3, §4.5).

* Planner model (feedforward): M/G/1 waiting-time tail P(W > t) ≈ ρ·exp(−t/θ),
  θ = E[S](1 + C_s²) / (2(1 − ρ)), so p99(ρ) ≈ E[S] + θ·ln(100ρ). ``cap_for_slo`` inverts it.
* SLO controller (feedback): κ ← clip(κ·exp(−γ·ln(p99_obs / T)), κ_min, κ_max); while the plan is
  infeasible only increases are applied (anti-windup by conditional integration); a new cap is
  applied only if it moves by more than 3 %.
* Evaluation model (independent of the planner): an exact FIFO single-server queue per worker,
  simulated record by record with the Lindley recursion W_n = max(0, W_{n−1} + S_{n−1} − A_n),
  vectorised as W = R − min(0, cummin(R)) with R = cumsum(S_{n−1} − A_n). Backlog carries over
  between epochs. Scoring PACE-S with its own M/G/1 approximation would be circular.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np


# ------------------------------------------------------------------ planner model
def mg1_p99(rho: float, es: float, scv: float) -> float:
    if rho >= 1:
        return math.inf
    if rho <= 0.01:
        return es
    theta = es * (1 + scv) / (2 * (1 - rho))
    return es + theta * math.log(100 * rho)


def cap_for_slo(t_slo: float, es: float, scv: float, tol: float = 1e-6) -> float:
    """Largest utilisation ρ* with mg1_p99(ρ*) <= T (bisection; p99 is increasing in ρ)."""
    if mg1_p99(0.01, es, scv) > t_slo:
        return 0.01
    lo, hi = 0.01, 0.9999
    if mg1_p99(hi, es, scv) <= t_slo:
        return hi
    while hi - lo > tol:
        mid = (lo + hi) / 2
        if mg1_p99(mid, es, scv) <= t_slo:
            lo = mid
        else:
            hi = mid
    return lo


@dataclass
class SloController:
    t_slo: float
    gamma: float = 0.3
    kappa: float = 1.0
    kappa_min: float = 0.5
    kappa_max: float = 1.5
    cap_lo: float = 0.3
    cap_hi: float = 0.97
    hysteresis: float = 0.03
    setpoint: float = 1.0  # control p99 towards setpoint·T (< 1 leaves headroom for attainment)
    feedback: bool = True
    cap: float | None = None
    history: list = field(default_factory=list)

    def update(self, es: float, scv: float, p99_obs: float | None, at_risk: bool) -> float:
        if self.feedback and p99_obs is not None and p99_obs > 0:
            ratio = min(p99_obs / (self.setpoint * self.t_slo), 1e6)
            # anti-windup by conditional integration: while the plan is at risk (cap below the
            # load, actuator saturated) a violation cannot be fixed by a lower cap, so only the
            # update that leaves saturation (p99 below T: raise kappa) is applied
            if at_risk and ratio > 1:
                ratio = 1.0
            self.kappa = min(self.kappa_max, max(self.kappa_min,
                             self.kappa * math.exp(-self.gamma * math.log(ratio))))  # fmt: skip
        new = min(self.cap_hi, max(self.cap_lo, self.kappa * cap_for_slo(self.t_slo, es, scv)))
        if self.cap is None or abs(new - self.cap) / self.cap > self.hysteresis:
            self.cap = new
        self.history.append((self.kappa, self.cap))
        return self.cap


# ------------------------------------------------------------------ evaluation model
def fifo_waits(arrivals: np.ndarray, service: np.ndarray, backlog: float = 0.0) -> np.ndarray:
    """Waiting times of a FIFO single-server queue (arrivals sorted). ``backlog`` is the work
    already queued at time 0."""
    n = arrivals.size
    if n == 0:
        return np.zeros(0)
    x = np.empty(n)
    x[0] = backlog - arrivals[0]
    x[1:] = service[:-1] - np.diff(arrivals)
    r = np.cumsum(x)
    return r - np.minimum(0.0, np.minimum.accumulate(r))


def simulate_worker(
    arrivals: np.ndarray, service: np.ndarray, backlog: float, horizon: float
) -> tuple[np.ndarray, float]:
    """Response times (wait + service) and the backlog left at ``horizon``."""
    w = fifo_waits(arrivals, service, backlog)
    resp = w + service
    if arrivals.size:
        done = arrivals[-1] + resp[-1]
        left = max(0.0, done - horizon)
    else:
        left = max(0.0, backlog - horizon)
    return resp, left
