"""Routing policies on per-epoch key counts.

Every policy sees epoch e's (key, count) pairs and returns assignment triples (key, worker, count):
how many of the key's tuples each worker processed. ``sim.evaluate`` turns them into count and
cost loads, λ, fan-out and queue-simulated latency, so all policies are scored identically.
Policies that plan (CheckCo, salting, PACE) only use information from earlier epochs.

Approximation shared by the tuple-level policies (PKG, D-/W-Choices): an epoch's tuples are
replayed in "units" of up to ``unit`` tuples of one key, in a seeded random interleaving, dealt
round-robin to S sources (sources see uniform 1/S samples, spec §5.2). ``unit = 1`` is exact.
"""

from __future__ import annotations

import dataclasses
import math
from dataclasses import dataclass, field

import numpy as np

from sim.forecast import Forecaster
from sim.hashing import flink_operator_index, murmur_choices
from sim.planner import Plan, PlannerParams, plan
from sim.queueing import SloController

PKG_SEEDS = (13, 17)  # authors' implementation (github.com/gdfm/partial-key-grouping)


@dataclass
class EpochResult:
    key_idx: np.ndarray
    worker: np.ndarray
    count: np.ndarray
    info: dict = field(default_factory=dict)

    def loads(self, p: int, weights: np.ndarray | None = None) -> np.ndarray:
        w = self.count if weights is None else self.count * weights[self.key_idx]
        return np.bincount(self.worker, weights=w, minlength=p).astype(float)

    @property
    def fanout(self) -> int:
        return int(np.count_nonzero(self.count))


@dataclass
class Context:
    """What the evaluator tells a policy: P, keys, per-key true cost (cost units), the time per
    cost unit tau (s), epoch length (s), sources, seed."""

    num_workers: int
    keys: list[str]
    cost: np.ndarray
    tau: float
    epoch_s: float
    sources: int = 8
    seed: int = 1


def split_even(c: int, s: int) -> np.ndarray:
    base, rem = divmod(int(c), s)
    return np.full(s, base) + (np.arange(s) < rem)


class Policy:
    name = "base"

    def reset(self, ctx: Context) -> None:
        self.ctx = ctx
        self.num_workers = ctx.num_workers
        self.hash_worker = flink_operator_index(
            ctx.keys, ctx.num_workers
        )  # hash worker of every key

    def route_epoch(
        self, e: int, start: int, key_idx: np.ndarray, count: np.ndarray
    ) -> EpochResult:
        raise NotImplementedError

    def feedback(self, e: int, stats: dict) -> None:
        """Observed latency statistics of epoch e (used by the SLO controller)."""

    def describe(self) -> dict:
        return {"policy": self.name}


# ------------------------------------------------------------------ Flink built-ins / practice
class HashPolicy(Policy):
    """B1 / B1-2S: Flink ``keyBy`` on the String key (exact key-group assignment). B1-2S routes
    identically by construction (RouteKeyTable), so it differs only in Flink overhead."""

    name = "hash"

    def route_epoch(self, e, start, key_idx, count):
        return EpochResult(key_idx, self.hash_worker[key_idx], count)


class LocalGlobalPolicy(HashPolicy):
    """B2 local-global aggregation: a combiner in each source pre-aggregates mini-batches of 1000
    records, then hash routing. The keyed stage receives one record per (source, batch, key).
    Modelled for pure aggregation (all per-record work combinable): per-record work that needs
    keyed state cannot be pre-combined, and for such work B2 is just hash. See baseline_notes."""

    name = "local_global"

    def __init__(self, batch: int = 1000):
        self.batch = batch

    def route_epoch(self, e, start, key_idx, count):
        n = int(count.sum())
        s = self.ctx.sources
        per_src = n / s
        batches = max(1, math.ceil(per_src / self.batch))
        size = min(self.batch, per_src)
        pk = count / n if n else count * 0.0
        combined = s * batches * (1 - (1 - pk) ** size)
        combined = np.minimum(count, np.maximum(1, np.round(combined))).astype(np.int64)
        return EpochResult(key_idx, self.hash_worker[key_idx], combined, {"raw_records": n})


class ShufflePolicy(Policy):
    """B3: round-robin routing. Loads are balanced to within one tuple per source; each key's
    tuples go to consecutive workers from a rotating pointer (fan-out min(c, P))."""

    name = "shuffle"

    def reset(self, ctx):
        super().reset(ctx)
        self.ptr = 0

    def route_epoch(self, e, start, key_idx, count):
        p = self.num_workers
        ks, ws, cs = [], [], []
        for k, c in zip(key_idx.tolist(), count.tolist(), strict=True):
            full, rem = divmod(c, p)
            if full:
                ks.append(np.full(p, k))
                ws.append(np.arange(p))
                cs.append(np.full(p, full) + ((np.arange(p) - self.ptr) % p < rem))
            else:
                ks.append(np.full(rem, k))
                ws.append((self.ptr + np.arange(rem)) % p)
                cs.append(np.ones(rem, dtype=np.int64))
            self.ptr = (self.ptr + rem) % p
        return EpochResult(np.concatenate(ks), np.concatenate(ws), np.concatenate(cs))


class StaticSaltingPolicy(Policy):
    """B4: practitioner salting. Keys whose share in a profiling segment (the first
    ``profile_epochs`` epochs) exceeds (1+ε)/P get a fixed s = ⌈share·P/(1+ε)⌉ salts; salt j of
    key k goes where Flink hashes the string "k#j" (collisions are part of the practice)."""

    name = "salting"

    def __init__(self, eps: float = 0.1, profile_epochs: int = 30):
        self.eps, self.profile_epochs = eps, profile_epochs

    def reset(self, ctx):
        super().reset(ctx)
        self.prof = np.zeros(len(ctx.keys))
        self.salts: dict[int, np.ndarray] | None = None

    def route_epoch(self, e, start, key_idx, count):
        if self.salts is None and e >= self.profile_epochs:
            share = self.prof / max(1.0, self.prof.sum())
            hot = np.flatnonzero(share > (1 + self.eps) / self.num_workers)
            self.salts = {}
            for k in hot:
                s = min(self.num_workers, math.ceil(share[k] * self.num_workers / (1 + self.eps)))
                names = [f"{self.ctx.keys[k]}#{j}" for j in range(s)]
                self.salts[int(k)] = flink_operator_index(names, self.num_workers)
        if self.salts is None:
            np.add.at(self.prof, key_idx, count)
            return EpochResult(key_idx, self.hash_worker[key_idx], count)
        ks, ws, cs = [], [], []
        for k, c in zip(key_idx.tolist(), count.tolist(), strict=True):
            tgt = self.salts.get(k)
            if tgt is None:
                ks.append(k), ws.append(int(self.hash_worker[k])), cs.append(c)
            else:
                for w, part in zip(tgt.tolist(), split_even(c, len(tgt)).tolist(), strict=True):
                    ks.append(k), ws.append(w), cs.append(part)
        return EpochResult(np.asarray(ks), np.asarray(ws), np.asarray(cs))


# ------------------------------------------------------------ tuple-level literature baselines
class _UnitReplay(Policy):
    def __init__(self, max_units: int = 20_000):
        self.max_units = max_units
        self.units_used: list[int] = []

    def reset(self, ctx):
        super().reset(ctx)
        self.s = ctx.sources
        self.local = [[0.0] * ctx.num_workers for _ in range(self.s)]
        ch = murmur_choices(ctx.keys, ctx.num_workers, PKG_SEEDS)
        self.c1, self.c2 = ch[:, 0].tolist(), ch[:, 1].tolist()

    def _units(self, e, key_idx, count):
        n = int(count.sum())
        unit = max(1, math.ceil(n / self.max_units))
        self.units_used.append(unit)
        n_units = -(-count // unit)
        uk = np.repeat(key_idx, n_units)
        size = np.full(uk.size, unit, dtype=np.int64)
        last = np.cumsum(n_units) - 1
        size[last] = count - (n_units - 1) * unit
        order = np.random.default_rng([self.ctx.seed, e]).permutation(uk.size)
        return uk[order].tolist(), size[order].tolist()

    def _choose(self, k: int, loc: list[float]) -> int:
        a, b = self.c1[k], self.c2[k]
        return b if loc[a] > loc[b] else a

    def _before_epoch(self, key_idx, count) -> None:
        pass

    def route_epoch(self, e, start, key_idx, count):
        self._before_epoch(key_idx, count)
        uk, size = self._units(e, key_idx, count)
        acc: dict[int, int] = {}
        p, s_n = self.num_workers, self.s
        for i, (k, sz) in enumerate(zip(uk, size, strict=True)):
            loc = self.local[i % s_n]
            w = self._choose(k, loc)
            loc[w] += sz
            acc[k * p + w] = acc.get(k * p + w, 0) + sz
        kw = np.fromiter(acc.keys(), dtype=np.int64, count=len(acc))
        cnt = np.fromiter(acc.values(), dtype=np.int64, count=len(acc))
        self._after_epoch(key_idx, count)
        return EpochResult(kw // p, kw % p, cnt)

    def _after_epoch(self, key_idx, count) -> None:
        pass

    def describe(self):
        return {"policy": self.name, "unit_max": max(self.units_used, default=1)}


class PKGPolicy(_UnitReplay):
    """L1 Partial Key Grouping (Nasir et al., ICDE 2015), as the authors' Storm code: two
    murmur3_128 choices (seeds 13, 17), lower *local* count wins, ties to the first."""

    name = "pkg"


class _HeadPolicy(_UnitReplay):
    """Shared by D-Choices and W-Choices (Nasir et al., ICDE 2016) — PROVISIONAL: the head
    threshold θ = theta_factor/P and the d estimator are placeholders until the paper is
    checked; frequencies are exact merged counts of earlier epochs."""

    def __init__(self, max_units=20_000, theta_factor=0.2, eps=1e-4):
        super().__init__(max_units)
        self.theta_factor, self.eps = theta_factor, eps

    def reset(self, ctx):
        super().reset(ctx)
        self.seen = np.zeros(len(ctx.keys))
        self.head: set[int] = set()

    def _before_epoch(self, key_idx, count):
        tot = self.seen.sum()
        self.head = set()
        if tot > 0:
            f = self.seen / tot
            self.head = set(np.flatnonzero(f >= self.theta_factor / self.num_workers).tolist())
            self._on_head(f)

    def _on_head(self, f):
        pass

    def _after_epoch(self, key_idx, count):
        np.add.at(self.seen, key_idx, count)


class DChoicesPolicy(_HeadPolicy):
    name = "dchoices"

    def reset(self, ctx):
        super().reset(ctx)
        self.d, self._dch, self.d_hist = 2, {}, []

    def _on_head(self, f):
        hf = np.sort(f[list(self.head)])[::-1] if self.head else np.zeros(0)
        p, eps = self.num_workers, self.eps
        d = 2
        if hf.size:
            d = max(2, math.ceil(hf[0] * p / (1 + eps)))
            tail = 1 - hf.sum()
            while d < p:
                b = p - p * ((p - 1) / p) ** (hf.size * d)
                if hf.sum() + (b / p) ** 2 * tail <= (b / p) * (1 + eps):
                    break
                d += 1
        self.d = min(d, p)
        self.d_hist.append(self.d)

    def _choose(self, k, loc):
        if k not in self.head:
            return super()._choose(k, loc)
        c = self._dch.get(k)
        if c is None or len(c) < self.d:
            seeds = PKG_SEEDS + tuple(101 + i for i in range(max(0, self.d - 2)))
            c = murmur_choices([self.ctx.keys[k]], self.num_workers, seeds)[0].tolist()
            self._dch[k] = c
        return min(c[: self.d], key=lambda w: loc[w])

    def describe(self):
        d_med = float(np.median(self.d_hist)) if self.d_hist else 2.0
        return super().describe() | {"provisional": True, "d_median": d_med}


class WChoicesPolicy(_HeadPolicy):
    name = "wchoices"

    def _choose(self, k, loc):
        if k not in self.head:
            return super()._choose(k, loc)
        return min(range(self.num_workers), key=lambda w: loc[w])

    def describe(self):
        return super().describe() | {"provisional": True}


class CheckCoPolicy(Policy):
    """L4 CheckCo, implemented from the project spec's summary (the paper was not available):
    at each re-plan (= epoch, standing in for the checkpoint interval) the merged counts of the
    previous epoch ĉ are taken as the forecast; the top-K keys get σ(k) = ⌈ĉ(k)/L⌉ splits with
    L = Σĉ/P, and all pieces are packed LPT (largest first, least-loaded worker, distinct
    workers per key) on top of the hashed cold keys. Counts only; no keyed-state handling."""

    name = "checkco"

    def __init__(self, k: int = 1000):
        self.k = k

    def reset(self, ctx):
        super().reset(ctx)
        self.routing_table: dict[int, list[int]] = {}

    def route_epoch(self, e, start, key_idx, count):
        res = _route_with_table(self.routing_table, self.hash_worker, key_idx, count)
        # re-plan for the next epoch from this epoch's merged counts
        order = np.argsort(-count, kind="stable")
        top = order[: self.k]
        total = float(count.sum())
        L = total / self.num_workers if total else 1.0
        cold = np.bincount(self.hash_worker[np.delete(key_idx, top)], weights=np.delete(count, top),
                           minlength=self.num_workers).astype(float)  # fmt: skip
        loads = cold.copy()
        pieces = []
        for i in top:
            s = min(self.num_workers, max(1, math.ceil(count[i] / L)))
            pieces += [(count[i] / s, int(key_idx[i]), j, s) for j in range(s)]
        pieces.sort(key=lambda t: (-t[0], t[1], t[2]))
        table: dict[int, list[int]] = {}
        for size, k, _j, _s in pieces:
            used = table.setdefault(k, [])
            w = min(
                (i for i in range(self.num_workers) if i not in used), key=lambda i: (loads[i], i)
            )
            used.append(w)
            loads[w] += size
        self.routing_table = table
        return res


def route_records(
    keys, sizes, table, hash_worker, cost_weight, num_sources, num_workers,
    escalate_threshold, escalate, holder_choice=True,
) -> list[int]:  # fmt: skip
    """PACE-2's per-record router (C holder choice, E escalation) for one window.

    Record (or unit) ``i`` arrives at source ``i % num_sources``. Each source keeps its own
    cost-weighted send counts and per-key counts, reset every window. A split key's record goes
    to the holder with the lowest local load (ties: first in plan order); a single-holder key goes
    to its planned or hash worker unless E is on and its local count x ``num_sources`` exceeds
    ``escalate_threshold``, in which case it goes to the source's least-loaded worker (ties: lowest
    index). Returns the chosen worker per record. The Flink router (java/job Routers.pace2)
    implements the same rule; tests/golden/pace2_router.tsv pins the two together.
    """
    source_load = [[0.0] * num_workers for _ in range(num_sources)]
    source_key_count = [dict() for _ in range(num_sources)]
    rotation = [dict() for _ in range(num_sources)]
    out = []
    for i, (k, sz) in enumerate(zip(keys, sizes, strict=True)):
        holders = table.get(k)
        src = i % num_sources
        loc = source_load[src]
        if holders and len(holders) > 1:
            if holder_choice:
                w = min(holders, key=lambda x: loc[x])
            else:
                r = rotation[src].get(k, 0)
                rotation[src][k] = r + 1
                w = holders[(r + src) % len(holders)]
        else:
            w = holders[0] if holders else int(hash_worker[k])
            if escalate:
                seen = source_key_count[src].get(k, 0) + sz
                source_key_count[src][k] = seen
                if seen * num_sources > escalate_threshold:
                    w = min(range(num_workers), key=lambda x: loc[x])
        loc[w] += cost_weight[k] * sz
        out.append(w)
    return out


def _route_with_table(table, hw, key_idx, count) -> EpochResult:
    ks, ws, cs = [], [], []
    for k, c in zip(key_idx.tolist(), count.tolist(), strict=True):
        tgt = table.get(k)
        if not tgt:
            ks.append(k), ws.append(int(hw[k])), cs.append(c)
        else:
            for w, part in zip(tgt, split_even(c, len(tgt)).tolist(), strict=True):
                ks.append(k), ws.append(w), cs.append(part)
    return EpochResult(np.asarray(ks), np.asarray(ws), np.asarray(cs))


# ------------------------------------------------------------------ PACE and its modes
def finite_sample_cap(cap: float, u: float, z: float) -> float:
    """Largest rho with rho + z*sqrt(rho*u) <= cap: a worker at utilisation rho receives about
    rho/u records per window, whose Poisson spread adds z*sqrt(rho/u) records = z*sqrt(rho*u)
    utilisation. Few records per window (large u) lower the cap; many leave it unchanged."""
    if z <= 0 or u <= 0:
        return cap
    b = z * math.sqrt(u)
    x = (-b + math.sqrt(b * b + 4 * cap)) / 2
    return x * x


@dataclass
class PaceConfig:
    forecast: bool = True  # seasonal blend (A1, PACE); False = reactive EWMA (A2, A3)
    quantile: bool = True  # upper-quantile margin
    cost: bool = True  # loads × measured cost (A2, PACE); False = counts
    slo: bool = True  # SLO-derived cap with feedback (A3, PACE); False = fixed ε
    feedback: bool = True  # integral correction of the model cap
    stickiness: bool = True
    churn_limit: bool = True
    eps: float = 0.1  # fixed imbalance target when slo=False
    k: int = 1000
    q: float = 0.9
    g_min: float = 0.1
    eta: float = 0.05
    chi: float = 0.2
    t_slo: float | None = None  # seconds; set by the evaluator from the experiment
    lazy_split: bool = False  # see PlannerParams.lazy
    slo_setpoint: float = 0.8  # controller setpoint, fraction of T (frozen on the diagnostic trace)
    cost_noise: float = 0.0  # relative noise of the measured cost table (1/64 sampling)
    oracle: bool = False  # DIAGNOSTIC ONLY: plan on the epoch's true counts (not causal)
    # Low-rate fixes (revision after the W2 2 h loss; tuned on the first 12 h of W2/W3 24 h)
    fs_z: float = 0.0  # A: finite-sample cap, rho + z*sqrt(rho*u) <= cap (u = util per record)
    point_loads: bool = False  # B: place on point forecasts; the margin is per worker (A)
    per_record: bool = False  # C: records of a split key go to the least-loaded holder
    n_min: float = float("inf")  # C applies while forecast records per worker per window < n_min
    # Second revision (fresh-data evaluation; tuned on the diagnostic trace and tuning segments)
    drain: float = 0.0  # D: worker backlog (s of work) / epoch * drain is pre-assigned load
    escalate: float = 0.0  # E: a single-holder key whose in-window count, estimated from a
    #   source's local count x S, exceeds escalate x (forecast records per worker) is spread:
    #   its remaining records go to the source's least-loaded worker (0 = off)
    lazy_fallback: bool = False  # L: lazy piece count; if the plan is short, the g rule
    balance: bool = False  # P: least-loaded (LPT) placement of unsplit tracked keys
    holder_choice: bool = True  # on the per-record path (C or E): a split key's record goes to
    #   its least-loaded holder; False rotates over the holders (the table's even split), so
    #   the ablation can remove C while E stays on
    pooled_margin: bool = False  # M: per-key margins scaled by sqrt(sum m^2)/sum m, so the total
    #   margin is that of a sum of independent errors, not the sum of per-key quantiles
    # T10 exploratory variant (pace_adaptive): try cheaper plans first, each accepted only if
    # its predicted maximum utilisation stays <= (1 - adaptive_margin) x cap and it is neither
    # short nor at risk: (1) no extra pieces (whole keys placed and moved), (2) lazy pieces
    # ceil(load / cap) + repair, (3) otherwise the normal rule (PACE-2's plan)
    adaptive: bool = False
    adaptive_margin: float = 0.05


MODES = {
    "pace_f": dict(forecast=True, quantile=True, cost=False, slo=False),  # A1
    "pace_c": dict(forecast=False, quantile=False, cost=True, slo=False),  # A2
    "pace_s": dict(forecast=False, quantile=False, cost=False, slo=True),  # A3
    "pace": dict(forecast=True, quantile=True, cost=True, slo=True),  # full
}


class PacePolicy(Policy):
    def __init__(self, name: str = "pace", **overrides):
        self.name = name
        base = dict(MODES.get(name, MODES["pace"]))
        base.update(overrides)
        self.cfg = PaceConfig(**base)

    def reset(self, ctx):
        super().reset(ctx)
        c = self.cfg
        self.forecaster = Forecaster(q=c.q, track=2 * c.k, seasonal=c.forecast, quantile=c.quantile)
        rng = np.random.default_rng([ctx.seed, 99])
        noise = rng.normal(0, c.cost_noise, len(ctx.keys)) if c.cost_noise else 0.0
        self.cost_table = np.maximum(1e-9, ctx.cost * (1 + noise))
        self.key_pos = {k: i for i, k in enumerate(ctx.keys)}
        self.params = PlannerParams(
            min_piece_fraction=c.g_min,
            sticky_headroom=c.eta if c.stickiness else 0.0,
            churn_budget=c.chi if c.churn_limit else 1.0,
            lazy_split=c.lazy_split,
            balance_unsplit_keys=c.balance,
        )
        self.params_lazy = dataclasses.replace(self.params, lazy_split=True)
        self.params_whole = dataclasses.replace(self.params, max_pieces=1)
        # without an SLO (latency not modelled) the SLO modes fall back to the fixed-ε cap
        use_slo = c.slo and c.t_slo is not None
        self.ctrl = (
            SloController(c.t_slo, feedback=c.feedback, setpoint=c.slo_setpoint)
            if use_slo
            else None
        )
        self.previous_plan: Plan | None = None
        self.routing_table: dict[int, list[int]] = {}
        self.prev_cold = np.zeros(self.num_workers)
        self.prev_total = 0.0
        self.log: list[dict] = []
        self._stats: dict | None = None
        self._truth: dict | None = None
        self._records_per_worker = float("inf")

    def _utilization(self, counts: float, k: int | None) -> float:
        """Utilisation of ``counts`` records of key index ``k`` over one window:
        records × cost units × seconds per cost unit (tau) / window seconds. With ``cost`` off,
        or ``k`` None, the trace's mean cost per record is used."""
        c = self.cost_table[k] if (self.cfg.cost and k is not None) else self._mean_cost
        return counts * c * self.ctx.tau / self.ctx.epoch_s

    def _plan(self, start: int) -> None:
        """Build the routing table for the window starting at ``start`` (ms), from the forecast
        of earlier windows only (``oracle`` is a non-causal diagnostic)."""
        if self.cfg.oracle and self._truth is not None:
            point_counts = upper_counts = self._truth
            total_records = float(sum(self._truth.values()))
        else:
            point_counts, upper_counts, total_records = self.forecaster.forecast(start)
        self.routing_table = {}
        if not upper_counts:
            return

        def cost_of(k: str) -> float:
            return self.cost_table[self.key_pos[k]] if self.cfg.cost else 1

        hot_keys = sorted(upper_counts, key=lambda k: -upper_counts[k] * cost_of(k))
        hot_keys = hot_keys[: self.cfg.k]
        if self.cfg.pooled_margin:
            # M: the total margin of independent per-key errors grows like sqrt(sum m²), not sum m
            margin = {k: max(0.0, upper_counts[k] - point_counts.get(k, 0.0)) for k in hot_keys}
            total_margin = sum(margin.values())
            pool_factor = (
                math.sqrt(sum(v * v for v in margin.values())) / total_margin
                if total_margin > 0
                else 0.0
            )
            planned_counts = {
                k: point_counts.get(k, 0.0) + pool_factor * margin[k] for k in hot_keys
            }
        else:
            planned_counts = point_counts if self.cfg.point_loads else upper_counts
        key_loads = {k: self._utilization(planned_counts[k], self.key_pos[k]) for k in hot_keys}
        # cold load: last window's cold load per worker, scaled to the forecast total
        scale = total_records / self.prev_total if self.prev_total else 1.0
        cold_loads = (self.prev_cold * scale).tolist()
        total_load = sum(
            self._utilization(point_counts[k], self.key_pos[k]) for k in hot_keys
        ) + sum(cold_loads)
        mean_load = total_load / self.num_workers
        if self.ctrl is not None:
            st = self._stats or {}
            at_risk = bool(self.previous_plan and self.previous_plan.at_risk)
            es, scv = st.get("es", self._es0), st.get("scv", self._scv0)
            utilization_cap = self.ctrl.update(es, scv, st.get("p99"), at_risk)
        else:
            utilization_cap = (1 + self.cfg.eps) * mean_load
        if self.cfg.fs_z > 0:
            utilization_cap = finite_sample_cap(
                utilization_cap, self._utilization(1.0, None), self.cfg.fs_z
            )
        self._records_per_worker = total_records / self.num_workers
        hot_hash_worker = {k: int(self.hash_worker[self.key_pos[k]]) for k in hot_keys}
        if self.cfg.drain > 0 and self._stats and "backlog" in self._stats:
            # D: backlog (s of work) left on each worker, spread over this window, counts as load
            backlog_load = (
                np.asarray(self._stats["backlog"], float) / self.ctx.epoch_s * self.cfg.drain
            )
            cold_loads = (np.asarray(cold_loads, float) + backlog_load).tolist()
            total_load += float(backlog_load.sum())

        def plan_with(params: PlannerParams) -> Plan:
            return plan(
                key_loads,
                cold_loads,
                self.num_workers,
                utilization_cap,
                self.previous_plan,
                hot_hash_worker,
                params,
                total=total_load,
            )

        stage = "normal"
        if self.cfg.adaptive:
            new_plan, stage = self._adaptive_plan(plan_with)
        elif self.cfg.lazy_fallback:
            new_plan = plan_with(self.params_lazy)
            if new_plan.short:
                new_plan = plan_with(self.params)
        else:
            new_plan = plan_with(self.params)
        self.log.append(
            {
                "start": start,
                "cap": new_plan.cap,
                "at_risk": new_plan.at_risk,
                "fanout_extra": new_plan.fanout_extra,
                "pred_lambda": new_plan.pred_lambda(),
                "churn": new_plan.churn(self.previous_plan),
                "hot": len(hot_keys),
                "short": new_plan.short,
                "stage": stage,
            }
        )
        self.previous_plan = new_plan
        # only keys whose routing differs from hashing need a table entry
        self.routing_table = {
            self.key_pos[k]: ws
            for k, ws in new_plan.workers.items()
            if len(ws) > 1 or ws[0] != hot_hash_worker[k]
        }

    def _adaptive_plan(self, plan_with) -> tuple[Plan, str]:
        """T10: the cheapest of (whole keys, lazy pieces) whose prediction clears the margin,
        else the normal plan. Uses only the forecast-based inputs ``plan_with`` already has."""
        for stage, params in (("whole", self.params_whole), ("lazy", self.params_lazy)):
            cand = plan_with(params)
            if (
                not cand.short
                and not cand.at_risk
                and max(cand.pred_loads, default=0.0)
                <= (1 - self.cfg.adaptive_margin) * cand.cap + 1e-12
            ):
                return cand, stage
        return plan_with(self.params), "normal"

    def route_epoch(self, e, start, key_idx, count):
        if e == 0:
            w = count * self.ctx.cost[key_idx]
            self._mean_cost = float(w.sum() / max(1, count.sum()))
            svc = self.ctx.cost[key_idx] * self.ctx.tau
            self._es0 = float((count * svc).sum() / max(1, count.sum()))
            m2 = float((count * svc**2).sum() / max(1, count.sum()))
            self._scv0 = max(0.0, m2 / self._es0**2 - 1) if self._es0 > 0 else 1.0
        self._truth = (
            {
                self.ctx.keys[k]: int(c)
                for k, c in zip(key_idx.tolist(), count.tolist(), strict=True)
            }
            if self.cfg.oracle
            else None
        )
        self._plan(start)
        if self.cfg.escalate > 0:
            res = self._route_per_record(e, key_idx, count, escalate=True)
        elif self.cfg.per_record and self._records_per_worker < self.cfg.n_min:
            res = self._route_per_record(e, key_idx, count)
        else:
            res = _route_with_table(self.routing_table, self.hash_worker, key_idx, count)
        prev_w = self.previous_plan.workers if self.previous_plan is not None else {}
        kl, cl = key_idx.tolist(), count.tolist()
        cold_mask = np.array(
            [k not in self.routing_table and self.ctx.keys[k] not in prev_w for k in kl]
        )
        ck, cc = key_idx[cold_mask].tolist(), count[cold_mask].tolist()
        util = [self._utilization(c, k) for k, c in zip(ck, cc, strict=True)]
        self.prev_cold = np.bincount(
            self.hash_worker[key_idx[cold_mask]], weights=util, minlength=self.num_workers
        ).astype(float)
        self.prev_total = float(count.sum())
        self.forecaster.observe(
            start, {self.ctx.keys[k]: int(c) for k, c in zip(kl, cl, strict=True)}
        )
        if self.log:
            res.info = self.log[-1]
        return res

    def _route_per_record(self, e, key_idx, count, escalate: bool = False) -> EpochResult:
        """Route record by record (C, and E when ``escalate``). Records arrive in random order,
        dealt round-robin over the sources; each source keeps its own cost-weighted send counts
        for the current window (as the choice baselines keep local counts). A split key's record
        goes to the holder with the lowest local load (or rotates over its holders when
        ``holder_choice`` is off); an unsplit key's record goes to its planned (or hash) worker,
        unless E spreads it because its count passed the threshold."""
        n = int(count.sum())
        unit = max(1, math.ceil(n / 20_000))  # as the choice baselines: at most 20 000 units
        n_units = -(-count.astype(np.int64) // unit)
        unit_key = np.repeat(key_idx, n_units)
        size = np.full(unit_key.size, unit, dtype=np.int64)
        last = np.cumsum(n_units) - 1
        size[last] = count - (n_units - 1) * unit
        order = np.random.default_rng([self.ctx.seed, e, 7]).permutation(unit_key.size)
        unit_key, size = unit_key[order].tolist(), size[order].tolist()
        num_workers = self.num_workers
        escalate_threshold = (
            self.cfg.escalate * self._records_per_worker if escalate else float("inf")
        )
        cost_weight = self.cost_table if self.cfg.cost else np.ones(len(self.cost_table))
        workers = route_records(
            unit_key, size, self.routing_table, self.hash_worker, cost_weight,
            self.ctx.sources, num_workers, escalate_threshold, escalate, self.cfg.holder_choice,
        )  # fmt: skip
        sent: dict[int, int] = {}  # key index × P + worker -> records
        for k, sz, w in zip(unit_key, size, workers, strict=True):
            sent[k * num_workers + w] = sent.get(k * num_workers + w, 0) + sz
        kw = np.fromiter(sent.keys(), dtype=np.int64, count=len(sent))
        cnt = np.fromiter(sent.values(), dtype=np.int64, count=len(sent))
        return EpochResult(kw // num_workers, kw % num_workers, cnt)

    def feedback(self, e, stats):
        self._stats = stats

    def describe(self):
        return {"policy": self.name, **{k: v for k, v in self.cfg.__dict__.items()}}


# Named parameter sets for PacePolicy, referenced from configs as {id: ..., preset: <name>}.
# PACE-2 was frozen on 2026-12-18 on tuning data only (docs/decisions.md, "Second revision");
# never change these values: they define the evaluated method.
PRESETS: dict[str, dict] = {
    "pace2": {
        "per_record": True,  # C (with E on, every record takes the per-record path)
        "n_min": 100,
        "drain": 1.0,  # D
        "escalate": 1.0,  # E
        "balance": True,  # P
        "pooled_margin": True,  # M
        "slo_setpoint": 0.9,
    },
}
# T10 exploratory variant, NOT adopted (failed its pre-declared tuning rule; docs/decisions.md
# 2026-12-19 T10). Margin frozen at 0.10 for the characterisation test only.
PRESETS["pace_adaptive"] = {**PRESETS["pace2"], "adaptive": True, "adaptive_margin": 0.10}

POLICIES = {
    "hash": HashPolicy,
    "local_global": LocalGlobalPolicy,
    "shuffle": ShufflePolicy,
    "salting": StaticSaltingPolicy,
    "pkg": PKGPolicy,
    "dchoices": DChoicesPolicy,
    "wchoices": WChoicesPolicy,
    "checkco": CheckCoPolicy,
}


def make_policy(name: str, **kw) -> Policy:
    if name in MODES or name.startswith("pace"):
        return PacePolicy(name if name in MODES else "pace", **kw)
    return POLICIES[name](**kw)
