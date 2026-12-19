"""Scores any policy on a trace's per-epoch key counts, identically for all policies.

Units: each key k has a cost c_k in cost units (mean 1 over records). One cost unit takes tau
seconds (see ``time_scale``), chosen so that perfectly balanced workers run at utilisation
``load`` on average over the trace (busy periods then exceed it). Per epoch:
  λ_count, λ_cost   max/mean worker load in tuples and in busy time (λ_cost drives throughput)
  F                 fan-out: (key, worker) pairs with traffic = partial records per window
  latency           exact FIFO queue per worker (sim.queueing), Poisson arrivals within the epoch,
                    service = c_k·tau·LogNormal(1, service_cv); backlog carries across epochs
  SLO               T = slo_factor × uncontended p99 (the p99 of service time alone)
Summaries use epochs >= eval_from only (earlier epochs are warm-up / tuning segment).
An epoch with no events (only with fill_empty, docs/data_protocol.md) lets queues drain for
one window; it is not routed, not passed to the policy and not scored.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass

import numpy as np
import pandas as pd

from sim.data import EpochCounts
from sim.policies import Context, make_policy
from sim.queueing import simulate_worker


@dataclass
class EvalConfig:
    epoch_s: float = 10.0
    load: float = 0.75
    slo_factor: float = 5.0
    service_cv: float = 0.5
    sources: int = 8
    seed: int = 1
    latency: bool = True
    eval_from: int = 0
    lat_sample: int = 2000  # latencies kept per epoch for the pooled p99
    # capacity reference: "mean" sizes workers so the mean epoch runs at ``load``; "p95" sizes
    # them for the 95th-percentile epoch (provisioning for the daily peak of diurnal traces)
    load_ref: str = "mean"


def _lognormal(rng, n, cv):
    if cv <= 0:
        return np.ones(n)
    s2 = math.log1p(cv**2)
    return rng.lognormal(-s2 / 2, math.sqrt(s2), n)


def time_scale(ec: EpochCounts, cost: np.ndarray, num_workers: int, cfg: EvalConfig) -> float:
    """Seconds per cost unit (tau), chosen so that perfectly balanced workers run at utilisation
    ``cfg.load`` in the mean (or 95th-percentile) epoch of the trace."""
    per_epoch = np.add.reduceat(ec.count * cost[ec.key_idx], ec.offsets[:-1])
    if cfg.load_ref not in ("mean", "p95"):
        raise ValueError(f"load_ref must be mean or p95, not {cfg.load_ref!r}")
    mass = per_epoch.mean() if cfg.load_ref == "mean" else np.percentile(per_epoch, 95)
    return cfg.load * num_workers * cfg.epoch_s / mass


def uncontended_p99(ec: EpochCounts, cost: np.ndarray, tau: float, cfg: EvalConfig) -> float:
    """p99 of the service time alone (s): the latency with no queueing at all."""
    rng = np.random.default_rng([cfg.seed, 5])
    per_key = np.bincount(ec.key_idx, weights=ec.count, minlength=cost.size)
    ks = rng.choice(cost.size, size=200_000, p=per_key / per_key.sum())
    return float(np.quantile(cost[ks] * tau * _lognormal(rng, ks.size, cfg.service_cv), 0.99))


def evaluate(
    ec: EpochCounts,
    policy: str,
    num_workers: int,
    cost: np.ndarray,
    cfg: EvalConfig,
    on_epoch=None,
    **policy_kw,
) -> tuple[pd.DataFrame, dict]:
    """Route every epoch of ``ec`` with ``policy`` on ``num_workers`` workers and score it.
    Returns one row per epoch and a summary over epochs >= ``cfg.eval_from``. Latencies are in
    seconds. ``on_epoch(e, start, policy_obj, result)`` is called after routing each epoch."""
    p = num_workers
    tau = time_scale(ec, cost, p, cfg)
    t_slo = cfg.slo_factor * uncontended_p99(ec, cost, tau, cfg) if cfg.latency else None
    if policy.startswith("pace"):
        policy_kw.setdefault("t_slo", t_slo)
    pol = make_policy(policy, **policy_kw)
    pol.reset(Context(p, ec.keys, cost, tau, cfg.epoch_s, cfg.sources, cfg.seed))
    rng = np.random.default_rng([cfg.seed, p, 11])
    backlog = np.zeros(p)
    cum = np.zeros(p)
    rows, lat_pool = [], []
    for e, (start, k, c) in enumerate(ec.epochs()):
        if k.size == 0:  # empty window (fill_empty): time passes, nothing routed or scored
            backlog = np.maximum(0.0, backlog - cfg.epoch_s)
            rows.append({"epoch": e, "start": start, "events": 0, "keys": 0, "fanout": 0})
            continue
        res = pol.route_epoch(e, start, k, c)
        if on_epoch is not None:
            on_epoch(e, start, pol, res)
        cl = res.loads(p)
        cum += cl
        ul = res.loads(p, cost) * tau / cfg.epoch_s
        row = {
            "epoch": e,
            "start": start,
            "events": int(c.sum()),
            "keys": int(k.size),
            "lambda_count": cl.max() / cl.mean() if cl.mean() > 0 else np.nan,
            "lambda_cost": ul.max() / ul.mean() if ul.mean() > 0 else np.nan,
            "max_util": float(ul.max()),
            "fanout": res.fanout,
        }
        row.update({f"plan_{a}": b for a, b in res.info.items() if a != "start"})
        if cfg.latency:
            resp_all, svc_all = [], []
            for w in range(p):
                sel = res.worker == w
                n = int(res.count[sel].sum())
                if n == 0:
                    backlog[w] = max(0.0, backlog[w] - cfg.epoch_s)
                    continue
                svc = np.repeat(cost[res.key_idx[sel]] * tau, res.count[sel])
                svc = rng.permutation(svc) * _lognormal(rng, n, cfg.service_cv)
                arr = np.sort(rng.uniform(0, cfg.epoch_s, n))
                resp, backlog[w] = simulate_worker(arr, svc, backlog[w], cfg.epoch_s)
                resp_all.append(resp)
                svc_all.append(svc)
            resp = np.concatenate(resp_all)
            svc = np.concatenate(svc_all)
            p99 = float(np.quantile(resp, 0.99))
            es = float(svc.mean())
            row.update({"p50": float(np.median(resp)), "p99": p99, "slo_ok": p99 <= t_slo,
                        "backlog_max": float(backlog.max())})  # fmt: skip
            pol.feedback(e, {"p99": p99, "es": es, "scv": float(svc.var() / es**2),
                             "backlog": backlog.copy()})  # fmt: skip
            if e >= cfg.eval_from:
                lat_pool.append(
                    rng.choice(resp, size=min(cfg.lat_sample, resp.size), replace=False)
                )
        rows.append(row)
    df = pd.DataFrame(rows)
    ev = df[(df["epoch"] >= cfg.eval_from) & (df["events"] > 0)]  # empty windows not scored
    w = ev["events"] / ev["events"].sum()
    summary = {
        "policy": policy,
        "P": p,
        "epochs": len(ev),
        "lambda_count_median": float(ev["lambda_count"].median()),
        "lambda_cost_median": float(ev["lambda_cost"].median()),
        "lambda_cost_p95": float(ev["lambda_cost"].quantile(0.95)),
        "lambda_cost_wmean": float((ev["lambda_cost"] * w).sum()),
        "throughput_rel": float((1 / ev["lambda_cost"]).median()),
        "lambda_trace": float(cum.max() / cum.mean()) if cum.mean() > 0 else math.nan,
        "fanout_mean": float(ev["fanout"].mean()),
        "fanout_extra_mean": float((ev["fanout"] - ev["keys"]).mean()),
        "tau": tau,
        **{f"cfg_{a}": b for a, b in asdict(cfg).items()},
        **{f"pol_{a}": b for a, b in pol.describe().items() if a != "policy"},
    }
    if cfg.latency:
        pooled = np.concatenate(lat_pool) if lat_pool else np.array([np.nan])
        summary.update({
            "t_slo": t_slo,
            "p99": float(np.quantile(pooled, 0.99)),
            "p99_over_slo": float(np.quantile(pooled, 0.99) / t_slo),
            "slo_attainment": float(ev["slo_ok"].astype(bool).mean()),
        })  # fmt: skip
    return df, summary
