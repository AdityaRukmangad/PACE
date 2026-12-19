"""E0-lite: simulator fidelity against Flink (embedded MiniCluster) on the same trace.

For each policy and P, the simulator's per-epoch, per-worker record counts are compared with the
counts Flink's partial-stage subtasks actually received (side output of PartialAgg):
  * hash: the simulator's Flink key-group port must match exactly;
  * PACE / CheckCo: Flink replays the per-epoch routing tables the simulator's policy produced
    (plan replay); differences come only from how a key's records are split over its workers
    (simulator: even split; Flink: round-robin per source subtask);
  * PKG / shuffle: the simulator models S sources with local state; Flink's interleaving of
    records across sources differs, so agreement is statistical.
  * PACE-2 (opt-in, --policies): Flink replays the plan's holders and escalation thresholds and
    makes the per-record choices itself (Routers.pace2); the simulator deals records to sources
    in random order, so agreement is statistical as for PKG.
Counts are hardware-independent; this checks the routing model, not latency.
Output: experiments/results/e0_fidelity/{summary.csv, per_epoch.parquet, meta.json}.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from experiments.sim.run import _meta
from ingest.zipf_gen import ZipfConfig, write_trace
from sim.data import from_frame
from sim.evaluate import EvalConfig, evaluate
from sim.policies import PRESETS

JAVA = Path("java")
OUT = Path("experiments/results/e0_fidelity")
SIM_TO_FLINK = {
    "hash": "hash",
    "shuffle": "shuffle",
    "pkg": "pkg",
    "pace": "plan",
    "checkco": "plan",
    "pace2": "pace2",  # plan replay + PACE-2's per-record router in Flink (T09)
}


def classpath() -> str:
    cp = JAVA / "job/target/cp.txt"
    if not cp.exists():
        subprocess.run(["mvn", "-q", "-B", "-pl", "job", "-am", "install", "-DskipTests"],
                       cwd=JAVA, check=True)  # fmt: skip
        subprocess.run(["mvn", "-q", "-B", "-pl", "job", "dependency:build-classpath",
                        "-Dmdep.outputFile=target/cp.txt"], cwd=JAVA, check=True)  # fmt: skip
    return (
        str((JAVA / "job/target/classes").resolve()) + ":" + cp.read_text(encoding="utf-8").strip()
    )


def prepare(cfg: ZipfConfig, work: Path, epoch_ms: int):
    work.mkdir(parents=True, exist_ok=True)
    trace = write_trace(cfg, work)
    tsv = work / (trace.stem + ".tsv")
    con = duckdb.connect()
    con.sql(f"COPY (SELECT id, eventTime, key, f0, f1, f2, f3 FROM '{trace}' ORDER BY id) "
            f"TO '{tsv}' (DELIMITER '\t', HEADER false)")  # fmt: skip
    ec_df = con.sql(f"SELECT eventTime // {epoch_ms} * {epoch_ms} AS epoch_start, key, "
                    f"count(*) AS count FROM '{trace}' GROUP BY ALL").df()  # fmt: skip
    return tsv, from_frame(ec_df, trace.stem, synthetic=True)


def simulate(ec, policy, p, epoch_s, sources):
    """Simulated per-epoch loads plus what Flink needs to replay the policy: table rows
    (epoch, key, workers) and, for PACE-2, the escalation threshold per epoch."""
    loads, tables, thresholds = [], [], []

    def hook(e, start, pol, res):
        loads.append(res.loads(p))
        if policy == "pace2":  # the plan's holders, not the per-record outcome
            for k, ws in pol.routing_table.items():
                tables.append((start, ec.keys[k], ",".join(map(str, ws))))
            thr = float(pol.cfg.escalate * pol._records_per_worker)
            if np.isfinite(thr):  # no entry: no escalation, as an infinite threshold in Python
                thresholds.append((start, thr))
            return
        hw = pol.hash_worker[res.key_idx]
        moved = np.unique(res.key_idx[res.worker != hw])
        for k in moved.tolist():
            sel = res.key_idx == k
            ws = res.worker[sel][np.argsort(-res.count[sel], kind="stable")]
            tables.append((start, ec.keys[k], ",".join(map(str, ws.tolist()))))

    cfg = EvalConfig(epoch_s=epoch_s, sources=sources, latency=policy.startswith("pace"))
    name, kw = ("pace", PRESETS["pace2"]) if policy == "pace2" else (policy, {})
    evaluate(ec, name, p, np.ones(len(ec.keys)), cfg, on_epoch=hook, **kw)
    return np.array(loads), tables, thresholds


def flink(cp, tsv, policy, p, sources, epoch_ms, plan_rows, work, thresholds=()):
    out = work / f"flink_{policy}_P{p}.tsv"
    mods = ("java.util", "java.lang", "java.lang.reflect", "java.io", "java.nio", "java.time",
            "java.util.concurrent")  # fmt: skip
    opens = [f"--add-opens=java.base/{m}=ALL-UNNAMED" for m in mods]
    args = ["java", "-Xmx3g", *opens, "-cp", cp, "edu.rvce.pace.job.PaceJob", str(tsv), str(out),
            SIM_TO_FLINK[policy], str(p), str(sources), str(epoch_ms), "0"]  # fmt: skip
    if SIM_TO_FLINK[policy] in ("plan", "pace2"):
        plan = work / f"plan_{policy}_P{p}.tsv"
        plan.write_text("".join(f"{a}\t{b}\t{c}\n" for a, b, c in plan_rows), encoding="utf-8")
        args.append(str(plan))
    if SIM_TO_FLINK[policy] == "pace2":
        thr = work / f"epochs_{policy}_P{p}.tsv"
        thr.write_text("".join(f"{a}\t{b!r}\n" for a, b in thresholds), encoding="utf-8")
        args.append(str(thr))
    t0 = time.time()
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError(f"flink {policy} P={p} failed:\n{r.stderr[-3000:]}")
    wall = time.time() - t0
    rows = [
        ln.split("\t")[1:4]
        for ln in out.read_text(encoding="utf-8").splitlines()
        if ln.startswith("C\t")
    ]
    c = pd.DataFrame(rows, columns=["subtask", "window_end", "records"]).astype(np.int64)
    return c, wall


def run(ps=(4, 8, 16), policies=("hash", "pace", "checkco", "pkg", "shuffle"), sources=8, out=OUT):
    epoch_s = 10
    epoch_ms = epoch_s * 1000
    cfg = ZipfConfig(s=1.1, n_keys=20_000, rate=2000, duration_s=600, drift_period_s=300,
                     drift_mode="shuffle", seed=1)  # fmt: skip
    out.mkdir(parents=True, exist_ok=True)
    work = Path("data/fidelity")
    tsv, ec = prepare(cfg, work, epoch_ms)
    cp = classpath()
    rows, per_epoch = [], []
    for p in ps:
        for pol in policies:
            sim, tables, thr = simulate(ec, pol, p, epoch_s, sources)
            fl, wall = flink(cp, tsv, pol, p, sources, epoch_ms, tables, work, thr)
            m = np.zeros_like(sim)
            idx = ((fl.window_end - epoch_ms - ec.epoch_start[0]) // epoch_ms).to_numpy()
            np.add.at(m, (idx, fl.subtask.to_numpy()), fl.records.to_numpy())
            assert m.sum() == sim.sum() == ec.count.sum(), (pol, p)
            lam_s = sim.max(1) / sim.mean(1)
            lam_f = m.max(1) / m.mean(1)
            rel = np.abs(m - sim) / np.maximum(sim, 1)
            rows.append({"policy": pol, "flink_policy": SIM_TO_FLINK[pol], "P": p,
                         "epochs": len(sim), "exact_epochs": float((m == sim).all(1).mean()),
                         "max_rel_worker_diff": float(rel.max()),
                         "mean_rel_worker_diff": float(rel.mean()),
                         "lambda_sim_median": float(np.median(lam_s)),
                         "lambda_flink_median": float(np.median(lam_f)),
                         "lambda_abs_diff_max": float(np.abs(lam_s - lam_f).max()),
                         "plan_rows": len(tables), "flink_wall_s": wall})  # fmt: skip
            per_epoch.append(pd.DataFrame({"policy": pol, "P": p, "epoch": np.arange(len(sim)),
                                           "lambda_sim": lam_s,
                                           "lambda_flink": lam_f}))  # fmt: skip
            print(rows[-1], flush=True)
    s = pd.DataFrame(rows)
    s.to_csv(out / "summary.csv", index=False)
    pd.concat(per_epoch).to_parquet(out / "per_epoch.parquet")
    meta = _meta({"zipf": cfg.__dict__, "P": list(ps), "policies": list(policies),
                  "sources": sources, "epoch_s": epoch_s})  # fmt: skip
    meta["java"] = subprocess.run(["java", "-version"], capture_output=True, text=True).stderr
    meta["flink"] = "1.20.6 (embedded MiniCluster)"
    (out / "meta.json").write_text(json.dumps(meta, indent=1, default=str), encoding="utf-8")
    return s


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--P", type=int, nargs="+", default=[4, 8, 16])
    ap.add_argument("--policies", nargs="+", default=["hash", "pace", "checkco", "pkg", "shuffle"],
                    choices=list(SIM_TO_FLINK))  # fmt: skip
    ap.add_argument("--out", type=Path, default=OUT, help="keeps the stored E0 results intact")
    a = ap.parse_args(argv)
    print(run(tuple(a.P), tuple(a.policies), out=a.out).to_string())


if __name__ == "__main__":
    main()
