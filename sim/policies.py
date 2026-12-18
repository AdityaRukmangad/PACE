"""Routing policies on per-epoch key counts (TASKS T0.6 skeleton; ported fully in T2.6).

Each policy sees one epoch at a time (key indices and counts) and returns per-worker loads
(tuple counts) and the fan-out F = sum over keys of the number of distinct workers the key used
in that epoch. Loads are counts here; cost-weighted loads come with the cost table (Phase 1).

Approximation shared by the tuple-level policies (PKG, D-Choices): an epoch's tuples are replayed
in "units" of up to ``unit`` tuples of one key, in a seeded random interleaving, dealt round-robin
to S sources (sources see uniform 1/S samples, spec §5.2). ``unit = 1`` is exact tuple-level
replay; larger units trade fidelity for speed and are reported with the results. Experiment E0
measures the simulator against Flink.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from sim.hashing import flink_operator_index, murmur_choices

PKG_SEEDS = (13, 17)  # authors' implementation (github.com/gdfm/partial-key-grouping)


@dataclass
class EpochResult:
    loads: np.ndarray  # (P,) tuples per worker
    fanout: float  # sum over keys of distinct workers used


class Policy:
    name = "base"

    def reset(self, p: int, keys: list[str], seed: int = 1) -> None:
        self.p, self.keys, self.seed = p, keys, seed

    def route_epoch(self, e: int, key_idx: np.ndarray, count: np.ndarray) -> EpochResult:
        raise NotImplementedError

    def describe(self) -> dict:
        return {"policy": self.name}


class HashPolicy(Policy):
    """B1: Flink ``keyBy`` on the String key (exact key-group assignment)."""

    name = "hash"

    def reset(self, p, keys, seed=1):
        super().reset(p, keys, seed)
        self.worker = flink_operator_index(keys, p)

    def route_epoch(self, e, key_idx, count):
        loads = np.bincount(self.worker[key_idx], weights=count, minlength=self.p)
        return EpochResult(loads, float(key_idx.size))


class ShufflePolicy(Policy):
    """B3: each of S sources sends round-robin; the pointer persists across epochs.
    Fan-out is the expectation P·(1 − (1 − 1/P)^c) per key (tuples of a key land on effectively
    random workers when interleaved with other keys)."""

    name = "shuffle"

    def __init__(self, sources: int = 8):
        self.s = sources

    def reset(self, p, keys, seed=1):
        super().reset(p, keys, seed)
        self.ptr = np.zeros(self.s, dtype=np.int64)

    def route_epoch(self, e, key_idx, count):
        n = int(count.sum())
        per_src = np.full(self.s, n // self.s) + (np.arange(self.s) < n % self.s)
        loads = np.zeros(self.p)
        for s, m in enumerate(per_src):
            full, rest = divmod(int(m), self.p)
            loads += full
            idx = (self.ptr[s] + np.arange(rest)) % self.p
            np.add.at(loads, idx, 1)
            self.ptr[s] = (self.ptr[s] + m) % self.p
        fan = float(np.sum(self.p * (1 - (1 - 1 / self.p) ** count)))
        return EpochResult(loads, fan)

    def describe(self):
        return {"policy": self.name, "sources": self.s}


class _UnitReplay(Policy):
    """Shared unit-level replay for tuple-level policies with per-source local load estimates."""

    def __init__(self, sources: int = 8, max_units: int = 20_000):
        self.s = sources
        self.max_units = max_units
        self.units_used: list[int] = []

    def reset(self, p, keys, seed=1):
        super().reset(p, keys, seed)
        self.local = [[0.0] * p for _ in range(self.s)]

    def _units(self, e, key_idx, count):
        n = int(count.sum())
        unit = max(1, math.ceil(n / self.max_units))
        self.units_used.append(unit)
        n_units = -(-count // unit)  # ceil
        uk = np.repeat(key_idx, n_units)
        size = np.full(uk.size, float(unit))
        last = np.cumsum(n_units) - 1  # the last unit of each key carries the remainder
        size[last] = count - (n_units - 1) * unit
        order = np.random.default_rng([self.seed, e]).permutation(uk.size)
        return uk[order].tolist(), size[order].tolist()

    def describe(self):
        return {"policy": self.name, "sources": self.s, "max_units": self.max_units,
                "unit_max": max(self.units_used, default=1)}  # fmt: skip


class PKGPolicy(_UnitReplay):
    """L1 Partial Key Grouping (Nasir et al., ICDE 2015), following the authors' Storm code:
    two murmur3_128 choices (seeds 13, 17); pick the one with the lower *local* count; ties go to
    the first choice."""

    name = "pkg"

    def reset(self, p, keys, seed=1):
        super().reset(p, keys, seed)
        ch = murmur_choices(keys, p, PKG_SEEDS)
        self.c1, self.c2 = ch[:, 0].tolist(), ch[:, 1].tolist()

    def route_epoch(self, e, key_idx, count):
        uk, size = self._units(e, key_idx, count)
        loads = [0.0] * self.p
        used: set[int] = set()
        c1, c2, local, s_n, p = self.c1, self.c2, self.local, self.s, self.p
        for i, (k, sz) in enumerate(zip(uk, size, strict=True)):
            loc = local[i % s_n]
            a, b = c1[k], c2[k]
            w = b if loc[a] > loc[b] else a
            loc[w] += sz
            loads[w] += sz
            used.add(k * p + w)
        return EpochResult(np.asarray(loads), float(len(used)))


class DChoicesPolicy(_UnitReplay):
    """L2 D-Choices (Nasir et al., ICDE 2016) — PROVISIONAL (docs/baseline_notes.md).

    Head keys (local frequency >= theta) get d hash choices, the rest get PKG's two. The head
    threshold default and the d estimator below are placeholders until the paper is checked in
    T2.3; frequencies are exact merged counts of earlier epochs (an error-free, globally merged
    Space-Saving, which flatters D-Choices slightly). Numbers from this
    class must not be reported before that check.
    """

    name = "dchoices"

    def __init__(self, sources=8, max_units=20_000, theta_factor=0.2, eps=1e-4):
        super().__init__(sources, max_units)
        self.theta_factor, self.eps = theta_factor, eps

    def reset(self, p, keys, seed=1):
        super().reset(p, keys, seed)
        ch = murmur_choices(keys, p, PKG_SEEDS)
        self.c1, self.c2 = ch[:, 0].tolist(), ch[:, 1].tolist()
        self.seen = np.zeros(len(keys))
        self.seen_total = 0.0
        self._dch: dict[int, list[int]] = {}
        self.d_history: list[int] = []

    def _choices(self, k: int, d: int) -> list[int]:
        c = self._dch.get(k)
        if c is None or len(c) < d:
            seeds = PKG_SEEDS + tuple(101 + i for i in range(max(0, d - 2)))
            c = murmur_choices([self.keys[k]], self.p, seeds)[0].tolist()
            self._dch[k] = c
        return c[:d]

    def _estimate_d(self, head_freqs: np.ndarray, tail_mass: float) -> int:
        p, eps = self.p, self.eps
        if head_freqs.size == 0:
            return 2
        d = max(2, math.ceil(head_freqs[0] * p / (1 + eps)))
        while d < p:
            b = p - p * ((p - 1) / p) ** (head_freqs.size * d)
            if head_freqs.sum() + (b / p) ** 2 * tail_mass <= (b / p) * (1 + eps):
                break
            d += 1
        return min(d, p)

    def route_epoch(self, e, key_idx, count):
        theta = self.theta_factor / self.p
        if self.seen_total > 0:
            f = self.seen / self.seen_total
            head = np.flatnonzero(f >= theta)
            hf = np.sort(f[head])[::-1]
            d = self._estimate_d(hf, 1 - hf.sum())
        else:
            head, d = np.array([], dtype=np.int64), 2
        self.d_history.append(d)
        is_head = set(head.tolist())
        uk, size = self._units(e, key_idx, count)
        loads = [0.0] * self.p
        used: set[int] = set()
        for i, (k, sz) in enumerate(zip(uk, size, strict=True)):
            loc = self.local[i % self.s]
            cands = self._choices(k, d) if k in is_head else (self.c1[k], self.c2[k])
            w = min(cands, key=lambda c: loc[c])  # first minimum, like PKG's tie rule
            loc[w] += sz
            loads[w] += sz
            used.add(k * self.p + w)
        np.add.at(self.seen, key_idx, count)
        self.seen_total += float(count.sum())
        return EpochResult(np.asarray(loads), float(len(used)))

    def describe(self):
        return super().describe() | {
            "provisional": True, "theta": f"{self.theta_factor}/P",
            "d_median": float(np.median(self.d_history)) if self.d_history else None,
        }  # fmt: skip


POLICIES = {
    "hash": HashPolicy,
    "shuffle": ShufflePolicy,
    "pkg": PKGPolicy,
    "dchoices": DChoicesPolicy,
}
