"""Hot-key load forecaster (spec §4.3), causal: forecasts epoch e from epochs < e only.

Per tracked key, a share series p_k(t) = count_k / total, plus the total R(t).
  (a) EWMA of shares (α = 0.3);
  (b) seasonal naive: same minute-of-week (fallback minute-of-day) from history;
  (c) blend ŵ·(a) + (1−ŵ)·(b), ŵ from each model's rolling MAE over the last 30 bins
      (inverse-error weights); if the blend's MAE is worse than EWMA's for 3 consecutive bins,
      the key falls back to (a) until the blend recovers.
Upper quantile: per share-decile class, the rolling empirical q-quantile of the relative error
of the load forecast; ℓ⁺ = ℓ̂·(1 + max(0, e_q)).
``seasonal=False`` gives the reactive EWMA used by A2/A3; ``quantile=False`` drops the margin.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import numpy as np

WEEK_MS = 7 * 86_400_000
DAY_MS = 86_400_000


class _Mae:
    """Rolling mean absolute error over the last ``n`` bins, O(1) per update."""

    __slots__ = ("buf", "total")

    def __init__(self, n: int = 30):
        self.buf: deque = deque(maxlen=n)
        self.total = 0.0

    def add(self, x: float) -> None:
        if len(self.buf) == self.buf.maxlen:
            self.total -= self.buf[0]
        self.buf.append(x)
        self.total += x

    def __len__(self) -> int:
        return len(self.buf)

    def mean(self, default: float = 1.0) -> float:
        return self.total / len(self.buf) if self.buf else default


@dataclass
class _KeyState:
    ewma: float
    err_a: _Mae = field(default_factory=_Mae)
    err_b: _Mae = field(default_factory=_Mae)
    err_c: _Mae = field(default_factory=_Mae)
    worse: int = 0
    fallback: bool = False
    last: tuple[float, float, float] | None = None  # (a, b, c) forecasts for the coming epoch


class Forecaster:
    def __init__(
        self,
        alpha: float = 0.3,
        q: float = 0.9,
        track: int = 2000,
        seasonal: bool = True,
        quantile: bool = True,
        err_window: int = 500,
    ):
        self.alpha, self.q, self.track = alpha, q, track
        self.seasonal, self.quantile = seasonal, quantile
        self.keys: dict[str, _KeyState] = {}
        self.total_ewma: float | None = None
        self.history: dict[int, tuple[float, dict[str, int]]] = {}  # start -> (total, top counts)
        self.class_err = [deque(maxlen=err_window) for _ in range(10)]
        self._pending: dict[str, tuple[float, int]] = {}  # key -> (forecast load, class)

    # -------------------------------------------------------------- forecasting
    def _seasonal_share(self, key: str, start: int) -> float | None:
        if not self.seasonal:
            return None
        for period in (WEEK_MS, DAY_MS):
            h = self.history.get(start - period)
            if h is not None and h[0] > 0:
                return h[1].get(key, 0) / h[0]
        return None

    def _seasonal_total(self, start: int) -> float | None:
        if not self.seasonal:
            return None
        for period in (WEEK_MS, DAY_MS):
            h = self.history.get(start - period)
            if h is not None:
                return h[0]
        return None

    def forecast(self, start: int) -> tuple[dict[str, float], dict[str, float], float]:
        """Forecast for the epoch starting at ``start``: (point counts, upper counts, total)."""
        if self.total_ewma is None:
            return {}, {}, 0.0
        st = self._seasonal_total(start)
        r_hat = self.total_ewma if st is None else 0.5 * (self.total_ewma + st)
        point: dict[str, float] = {}
        for k, ks in self.keys.items():
            a = ks.ewma
            b = self._seasonal_share(k, start)
            if b is None or ks.fallback:
                c = a
            else:
                mae_a, mae_b = ks.err_a.mean(), ks.err_b.mean()
                w = mae_b / (mae_a + mae_b) if mae_a + mae_b > 0 else 0.5
                c = w * a + (1 - w) * b
            ks.last = (a, b if b is not None else a, c)
            point[k] = c * r_hat
        upper = dict(point)
        self._pending = {}
        if point:
            e_q = [
                float(np.quantile(ce, self.q)) if self.quantile and len(ce) >= 20 else None
                for ce in self.class_err
            ]
            ranks = np.argsort(np.argsort([-v for v in point.values()]))
            n = len(point)
            for (k, v), r in zip(point.items(), ranks, strict=True):
                cls = min(9, int(10 * r / n))
                self._pending[k] = (v, cls)
                if e_q[cls] is not None:
                    upper[k] = v * (1 + max(0.0, e_q[cls]))
        return point, upper, r_hat

    # -------------------------------------------------------------- learning
    def observe(self, start: int, counts: dict[str, int]) -> None:
        total = float(sum(counts.values()))
        for k, (fc, cls) in self._pending.items():  # relative error of the load forecast
            if fc > 0:
                self.class_err[cls].append((counts.get(k, 0) - fc) / fc)
        for k, ks in self.keys.items():
            if ks.last is None or total <= 0:
                continue
            p = counts.get(k, 0) / total
            a, b, c = ks.last
            ks.err_a.add(abs(p - a))
            ks.err_b.add(abs(p - b))
            ks.err_c.add(abs(p - c))
            if len(ks.err_c) >= 3 and ks.err_c.mean() > ks.err_a.mean():
                ks.worse += 1
            else:
                ks.worse = 0
            ks.fallback = ks.worse >= 3
        top = dict(sorted(counts.items(), key=lambda kv: -kv[1])[: self.track])
        if total > 0:
            for k, ks in self.keys.items():
                ks.ewma = self.alpha * counts.get(k, 0) / total + (1 - self.alpha) * ks.ewma
            for k, c in top.items():  # only keys that could enter the tracked top set
                if k not in self.keys:
                    self.keys[k] = _KeyState(ewma=c / total)
            if len(self.keys) > self.track:
                keep = sorted(self.keys, key=lambda k: -self.keys[k].ewma)[: self.track]
                self.keys = {k: self.keys[k] for k in keep}
        self.total_ewma = (
            total
            if self.total_ewma is None
            else self.alpha * total + (1 - self.alpha) * self.total_ewma
        )
        if self.seasonal:
            self.history[start] = (total, top)
