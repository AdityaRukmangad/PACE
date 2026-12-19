"""Simulation experiments from a YAML config (``make exp EXP=e2``).

Config keys:
  name, notes
  workloads: list of
    {kind: w4, zipf: {<ZipfConfig fields>; lists expand}, epoch_s: 10, daily: false}
    {kind: file, path: data/epochs/<stem>_e10s.parquet, cost: keystats|ones,
     from_s, to_s, rebin_s, fill_empty: false (true: insert empty windows, new tier only)}
  policies: list of ids, or {id, policy, kw} for variants (e.g. PACE with q = 0.5)
  P: list;  seeds: list (W4: generator seed and evaluator seed; file: evaluator seed only)
  eval: {<EvalConfig fields>; lists expand; eval_from_s replaces eval_from}
  pace_defaults: kwargs every PACE-family policy receives (e.g. cost_noise)
  tier: historical (default) | new | extended   (docs/data_protocol.md)

Every run differs from its comparators only in the routing policy (rule 1): same epochs, P,
sources, service model, SLO, seed. Output under experiments/results/<name>/:
  summary.parquet (one row per run), epochs/<run>.parquet, meta.json (config, git SHA, versions,
  hardware), rows/<task>.json (finished tasks; a rerun resumes from them).
A run that raises is kept with status "failed" and its error, never scored as zero; the
command exits 1. Every run's provenance is collected by experiments/registry.py.
"""

from __future__ import annotations

import argparse
import dataclasses
import hashlib
import itertools
import json
import multiprocessing
import os
import platform
import subprocess
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

from ingest.zipf_gen import ZipfConfig
from sim.data import EpochCounts, load_epoch_counts
from sim.evaluate import EvalConfig, evaluate
from sim.policies import PRESETS
from sim.synth import synth_cost, synth_epochs

RESULTS = Path("experiments/results")


def _expand(d: dict) -> list[dict]:
    keys = list(d)
    vals = [v if isinstance(v, list) else [v] for v in d.values()]
    return [dict(zip(keys, combo, strict=True)) for combo in itertools.product(*vals)]


def _policies(cfg: dict) -> list[dict]:
    out = []
    pace_kw = cfg.get("pace_defaults", {})
    for p in cfg["policies"]:
        spec = {"id": p, "policy": p, "kw": {}} if isinstance(p, str) else dict(p)
        spec.setdefault("kw", {})
        preset = spec.pop("preset", None)  # named PACE settings, sim.policies.PRESETS
        if preset is not None:
            spec.setdefault("policy", "pace")
            spec["kw"] = {**PRESETS[preset], **spec["kw"]}
        if spec["policy"].startswith("pace"):
            spec["kw"] = {**pace_kw, **spec["kw"]}
        out.append(spec)
    return out


def _load_workload(wl: dict, seed: int) -> tuple[EpochCounts, np.ndarray, dict]:
    if wl["kind"] == "w4":
        z = ZipfConfig(**{**wl["zipf"], "seed": seed})
        ec = synth_epochs(z, wl.get("epoch_s", 10), wl.get("daily", False))
        desc = {**{f"z_{k}": v for k, v in wl["zipf"].items()}, "daily": wl.get("daily", False)}
        return ec, synth_cost(z), desc
    path = Path(wl["path"])
    fill = (wl.get("rebin_s") or wl.get("epoch_s", 10)) if wl.get("fill_empty") else None
    ec = load_epoch_counts(path, wl.get("from_s"), wl.get("to_s"), wl.get("rebin_s"), fill)
    cost = np.ones(len(ec.keys))
    if wl.get("cost") == "keystats":  # measured mean work per key (e.g. W2 text length)
        ks_path = Path(str(path).rsplit("_e", 1)[0] + "_keystats.parquet")
        ks = pd.read_parquet(ks_path).set_index("key")
        col = wl.get("cost_col", "f0_mean")
        m = ks[col].reindex(ec.keys).fillna(ks[col].mean()).to_numpy(float)
        cost = m / np.average(m, weights=ks["count"].reindex(ec.keys).fillna(0) + 1e-12)
    desc = {"file": path.name, "trace": ec.name, "cost_model": wl.get("cost", "uniform"),
            "cost_col": wl.get("cost_col") if wl.get("cost") == "keystats" else None}  # fmt: skip
    return ec, cost, desc


def _plain(o):
    return o.item() if hasattr(o, "item") else str(o)


def _task_key(wl, seed, p, ev, pols) -> str:
    blob = json.dumps([wl, seed, p, ev, pols], sort_keys=True, default=str)
    return hashlib.sha1(blob.encode()).hexdigest()[:16]


def _task(args) -> list[dict]:
    wl, seed, p, ev, pols, out_dir = args
    done = out_dir / "rows" / f"{_task_key(wl, seed, p, ev, pols)}.json"
    if done.exists():  # resume: this task finished in an earlier, interrupted run
        rows = json.loads(done.read_text(encoding="utf-8"))
        return [{**r, "status": r.get("status", "ok")} for r in rows]  # written only if all ok
    ev = dict(ev)
    if "eval_from_s" in ev:
        ev["eval_from"] = int(ev.pop("eval_from_s") // wl.get("epoch_s", 10))
    ev_tag = hashlib.sha1(json.dumps(ev, sort_keys=True).encode()).hexdigest()[:6]
    try:
        ec, cost, desc = _load_workload(wl, seed)
    except Exception as e:  # noqa: BLE001 - recorded as a failed run, never as a zero score
        name = Path(wl.get("path", "w4")).stem
        return [_failed(f"{name}__P{p}__{s['id']}__s{seed}__{ev_tag}", s, seed, p, e) for s in pols]
    ecfg = EvalConfig(**{**ev, "seed": seed, "epoch_s": wl.get("epoch_s", ev.get("epoch_s", 10))})
    rows = []
    for spec in pols:
        t0 = time.time()
        run_id = f"{ec.name}__P{p}__{spec['id']}__s{seed}__{ev_tag}"
        try:
            df, s = evaluate(ec, spec["policy"], p, cost, ecfg, **spec["kw"])
        except Exception as e:  # noqa: BLE001
            rows.append(_failed(run_id, spec, seed, p, e, workload=ec.name))
            continue
        df.to_parquet(out_dir / "epochs" / f"{run_id}.parquet")
        rows.append({"run": run_id, "workload": ec.name, "synthetic": ec.synthetic, "P": p,
                     "policy": spec["id"], "seed": seed, **desc,
                     **{f"ev_{k}": v for k, v in dataclasses.asdict(ecfg).items()},
                     **{k: v for k, v in s.items() if k != "policy"},
                     "policy_impl": s["policy"], "wall_s": time.time() - t0,
                     "status": "ok"})  # fmt: skip
    if all(r["status"] == "ok" for r in rows):  # a failed task is retried on the next run
        done.parent.mkdir(parents=True, exist_ok=True)
        done.write_text(json.dumps(rows, default=_plain), encoding="utf-8")
    return rows


def _failed(run_id: str, spec: dict, seed: int, p: int, err: BaseException, **extra) -> dict:
    return {"run": run_id, "P": p, "policy": spec["id"], "seed": seed, **extra,
            "status": "failed", "error": f"{type(err).__name__}: {err}"}  # fmt: skip


def _meta(cfg: dict) -> dict:
    def sh(cmd):
        try:
            return subprocess.run(cmd, capture_output=True, text=True, timeout=20).stdout.strip()
        except Exception as e:  # noqa: BLE001
            return f"unavailable: {e}"

    return {
        "config": cfg,
        "git_sha": sh(["git", "rev-parse", "HEAD"]),
        "git_dirty": bool(sh(["git", "status", "--porcelain", "sim", "experiments"])),
        "python": sys.version,
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "platform": platform.platform(),
        "lscpu": sh(["lscpu"]),
        "mem": sh(["free", "-g"]),
        "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
    }


def plan_tasks(cfg: dict, out: Path) -> list[tuple]:
    """Every (workload, seed, P, eval settings, [policy]) task a config asks for."""
    pols = _policies(cfg)
    wls = [
        wl_i
        for wl in cfg["workloads"]
        for wl_i in (
            [{**wl, "zipf": z} for z in _expand(wl["zipf"])] if wl["kind"] == "w4" else [wl]
        )
    ]
    return [
        (wl_i, seed, p, ev, [spec], out)
        for wl_i in wls
        for seed in cfg.get("seeds", [1])
        for p in cfg.get("P", [16])
        for ev in _expand(cfg.get("eval", {}))
        for spec in pols
    ]  # fmt: skip


def run(config: Path, workers: int | None = None, out_root: Path = RESULTS) -> pd.DataFrame:
    cfg = yaml.safe_load(config.read_text(encoding="utf-8"))
    out = out_root / cfg["name"]
    (out / "epochs").mkdir(parents=True, exist_ok=True)
    meta = _meta(cfg)
    tasks = plan_tasks(cfg, out)
    rows: list[dict] = []
    workers = workers or min(len(tasks), os.cpu_count() or 1)
    t0 = time.time()
    # forkserver, not fork: a forked worker inherits the parent's native-library objects
    # (DuckDB, HiGHS) and can segfault when it garbage-collects them (seen in the test suite)
    ctx = multiprocessing.get_context("forkserver")
    with ProcessPoolExecutor(workers, mp_context=ctx) as ex:
        futs = {ex.submit(_task, t): t for t in tasks}
        for i, f in enumerate(as_completed(futs), 1):
            try:
                rows += f.result()
            except Exception as e:  # noqa: BLE001 - e.g. a worker process died
                _, seed, p, _, pols, _ = futs[f]
                key = _task_key(*futs[f][:5])
                rows += [_failed(f"task_{key}", s, seed, p, e) for s in pols]
            print(f"[{cfg['name']}] {i}/{len(tasks)} tasks, {time.time() - t0:.0f}s", flush=True)
    table = pd.DataFrame(rows)
    table = table.sort_values([c for c in ["workload", "P", "seed", "policy"] if c in table])
    table.to_parquet(out / "summary.parquet")
    meta["finished"] = time.strftime("%Y-%m-%dT%H:%M:%S%z")
    (out / "meta.json").write_text(json.dumps(meta, indent=1, default=str), encoding="utf-8")
    return table


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("config", type=Path)
    ap.add_argument("--workers", type=int)
    ap.add_argument("--out", type=Path, default=RESULTS)
    a = ap.parse_args(argv)
    t = run(a.config, a.workers, a.out)
    failed = t[t["status"] == "failed"]
    if len(failed):  # visible, and the rows are kept in summary.parquet
        print(failed[["run", "error"]].to_string(index=False), file=sys.stderr)
        print(f"{len(failed)} of {len(t)} runs failed", file=sys.stderr)
    t = t[t["status"] == "ok"]
    cols = ["workload", "P", "policy", "lambda_count_median", "fanout_mean", "slo_attainment"]
    cols = [c for c in cols if c in t]
    print(t.groupby(["workload", "P", "policy"])[cols[3:]].mean().round(3).to_string())
    return 1 if len(failed) else 0


if __name__ == "__main__":
    sys.exit(main())
