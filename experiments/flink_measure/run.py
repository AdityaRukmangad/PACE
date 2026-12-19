"""T09 measured Flink runs: Hash, Shuffle and PACE-2 on the embedded MiniCluster (local).

What is measured, per run (one JVM, one machine; MiniCluster = local execution, not a
distributed deployment):
  * per-record processing cost: 1 in 64 records (record id % 64 == 0, after the warm-up
    records) are timed with System.nanoTime around their synthetic work plus state update in the
    partial stage. The work is SYNTHETIC: f0 work units × unit_iters steps of an integer loop;
  * per-event latency (paced runs only): from the record's scheduled ingestion time to the end of
    its partial-stage update. No window waiting is included; window completion is not measured;
  * max throughput (unpaced runs): post-warm-up records / span of their sampled completion times;
  * process CPU time and RSS (/proc, every 250 ms), GC, partial counts (per subtask and window),
    and an exact-result digest that must be identical for every policy on a workload.
PACE-2 here is plan replay + in-band routing: holders, escalation thresholds and per-key cost
weights come from the simulator's PACE-2 policy run offline on the same trace; the Flink router
makes the per-record choices. It is not a live adaptive system (no online re-planning).

    uv run python -m experiments.flink_measure.run --workloads w4 w2 \\
        --rates-w4 50000 90000 --rates-w2 60000 130000 --repeats 3
Output: experiments/results/t09_flink/{runs.csv, summary.csv, meta.json, raw/}.
"""

from __future__ import annotations

import argparse
import json
import random
import subprocess
import time
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from experiments.fidelity.run import classpath
from experiments.sim.run import _meta
from ingest.zipf_gen import ZipfConfig, write_trace
from sim.data import from_frame
from sim.evaluate import EvalConfig, evaluate
from sim.policies import PRESETS

OUT = Path("experiments/results/t09_flink")
WORK = Path("data/t09")
P, S = 4, 2
SAMPLE_EVERY = 64
WARMUP_FRACTION = 0.2
N_MIN_KEY = 20  # samples a key needs for its own cost estimate; fewer → global mean (fallback)
W4 = ZipfConfig(s=1.2, n_keys=20_000, rate=2000, duration_s=600, drift_period_s=300,
                drift_mode="shuffle", cost_cv=1.0, seed=1)  # fmt: skip
W2_SOURCE = Path("data/traces/w2_24h_wiki.parquet")
W2_EVENTS = 1_200_000
WORKLOADS = {
    # name: (epoch_s, description)
    "w4": (10, "W4 synthetic Zipf s=1.2, 20k keys, 600 s, hot set shuffled at 300 s, "
               "synthetic per-key cost lognormal CV 1 (f0)"),  # fmt: skip
    "w2": (600, f"W2 Wikimedia recentchange by wiki: first {W2_EVENTS} events of the 24 h "
                "recording in event-time order, ids renumbered; work = 1 unit per record "
                "(no cost model for W2)"),  # fmt: skip
}
POLICIES = ("hash", "shuffle", "pace2")


def prepare(name: str):
    """Trace TSV (id order = replay order), per-epoch counts and per-key cost for the simulator."""
    epoch_ms = WORKLOADS[name][0] * 1000
    WORK.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    if name == "w4":
        src = write_trace(W4, WORK)
        sel = f"SELECT id, eventTime, key, f0, f1, f2, f3 FROM '{src}' ORDER BY id"
        tsv = WORK / (src.stem + ".tsv")
    else:
        sel = (
            "SELECT row_number() OVER (ORDER BY eventTime, id) - 1 AS id, eventTime, key, "
            f"1.0 AS f0, f1, f2, f3 FROM '{W2_SOURCE}' ORDER BY eventTime, id LIMIT {W2_EVENTS}"
        )
        tsv = WORK / f"w2_24h_wiki_first{W2_EVENTS}.tsv"
    con.sql(f"CREATE TABLE t AS {sel}")
    if not tsv.exists():
        con.sql(f"COPY (SELECT * FROM t ORDER BY id) TO '{tsv}' (DELIMITER '\t', HEADER false)")
    ec_df = con.sql(f"SELECT eventTime // {epoch_ms} * {epoch_ms} AS epoch_start, key, "
                    "count(*) AS count FROM t GROUP BY ALL").df()  # fmt: skip
    ec = from_frame(ec_df, tsv.stem, synthetic=(name == "w4"))
    kc = dict(con.sql("SELECT key, avg(f0) FROM t GROUP BY key").fetchall())
    cost = np.array([kc[k] for k in ec.keys], dtype=float)
    n = con.sql("SELECT count(*) FROM t").fetchall()[0][0]
    return tsv, ec, cost, n


def plan_pace2(ec, cost, epoch_s, work: Path):
    """Offline PACE-2 (simulator) on the trace: holders, thresholds, cost weights for replay."""
    tables, thresholds = [], []

    def hook(e, start, pol, res):
        for k, ws in pol.routing_table.items():
            tables.append(f"{start}\t{ec.keys[k]}\t{','.join(map(str, ws))}\n")
        thr = float(pol.cfg.escalate * pol._records_per_worker)
        if np.isfinite(thr):
            thresholds.append(f"{start}\t{thr!r}\n")

    t0 = time.perf_counter()
    cfg = EvalConfig(epoch_s=epoch_s, sources=S, latency=True)
    evaluate(ec, "pace", P, cost, cfg, on_epoch=hook, **PRESETS["pace2"])
    wall = time.perf_counter() - t0
    files = [work / "plan_pace2.tsv", work / "epochs_pace2.tsv", work / "cost_pace2.tsv"]
    files[0].write_text("".join(tables), encoding="utf-8")
    files[1].write_text("".join(thresholds), encoding="utf-8")
    files[2].write_text(
        "".join(f"{k}\t{float(c)!r}\n" for k, c in zip(ec.keys, cost, strict=True)),
        encoding="utf-8",
    )
    return files, {"sim_wall_s": wall, "epochs": int(len(ec.offsets) - 1),
                   "plan_rows": len(tables)}  # fmt: skip


def bench(cp, tsv, policy, epoch_ms, rate, unit_iters, warmup_id, out, extra=()):
    mods = ("java.util", "java.lang", "java.lang.reflect", "java.io", "java.nio", "java.time",
            "java.util.concurrent")  # fmt: skip
    opens = [f"--add-opens=java.base/{m}=ALL-UNNAMED" for m in mods]
    args = ["java", "-Xms3g", "-Xmx3g", *opens, "-cp", cp, "edu.rvce.pace.job.Bench", str(tsv),
            str(out), policy, str(P), str(S), str(epoch_ms), str(rate), str(unit_iters),
            str(warmup_id), str(SAMPLE_EVERY), *map(str, extra)]  # fmt: skip
    t0 = time.time()
    r = subprocess.run(args, capture_output=True, text=True)
    return r.returncode, r.stderr[-2000:], time.time() - t0


def parse(out: Path, n: int, warmup_id: int, paced: bool) -> dict:
    """Run metrics from Bench's output (see Bench.java for the line formats)."""
    rows = {"S": [], "C": [], "M": []}
    extra = {}
    for ln in out.read_text(encoding="utf-8").splitlines():
        t = ln.split("\t")
        if t[0] in rows:
            rows[t[0]].append(t[1:])
        else:
            extra[t[0]] = t[1:]
    s = pd.DataFrame(rows["S"], columns=["sub", "id", "key", "work", "svc", "lat", "done", "b"])
    s = s.astype({"sub": int, "id": np.int64, "work": float, "svc": np.int64, "lat": np.int64,
                  "done": np.int64})  # fmt: skip
    c = pd.DataFrame(rows["C"], columns=["sub", "we", "records", "keys"]).astype(np.int64)
    m = pd.DataFrame(rows["M"], columns=["t", "ticks", "rss"]).astype(np.int64)
    x = extra["X"]
    src = list(map(int, extra["SRC"]))
    gc_n, gc_ms = map(int, extra["G"])
    post = n - warmup_id
    span = (s.done.max() - s.done.min()) / 1e9
    per_unit = s.svc / s.work.clip(lower=1e-9)
    by_key = s.groupby("key").svc
    cnt = by_key.size()
    rich = cnt[cnt >= N_MIN_KEY].index
    cv_key = (by_key.std(ddof=1) / by_key.mean())[rich]
    lam = c.groupby("we").records.agg(lambda r: r.max() / r.mean() if r.mean() else np.nan)
    secs = (m.t.iloc[-1] - m.t.iloc[0]) / 1e9 if len(m) > 1 else np.nan
    q = np.quantile(s.lat, [0.5, 0.95, 0.99]) / 1e6 if paced else [np.nan] * 3
    return {
        "results": int(x[0]), "records_in_results": int(x[1]), "digest": x[2],
        "wall_s": int(x[3]) / 1e9,
        "records_counted_partial": int(c.records.sum()),
        "conserved": int(x[1]) == n == int(c.records.sum()),
        "samples": len(s), "samples_expected": sum(1 for i in range(warmup_id, n)
                                                   if i % SAMPLE_EVERY == 0),
        "throughput_rps": post / span if span > 0 else np.nan,
        "src_emit_rps": (src[4] - 1) / ((src[2] - src[1]) / 1e9) if src[2] > src[1] else np.nan,
        "src_max_lag_ms": src[3] / 1e6 if src[3] >= 0 else np.nan,
        "lat_p50_ms": q[0], "lat_p95_ms": q[1], "lat_p99_ms": q[2],
        "lat_max_ms": s.lat.max() / 1e6 if paced else np.nan,
        "svc_mean_us": s.svc.mean() / 1e3, "svc_cv": s.svc.std(ddof=1) / s.svc.mean(),
        "svc_per_unit_us": per_unit.mean() / 1e3,
        "svc_per_unit_cv": per_unit.std(ddof=1) / per_unit.mean(),
        "svc_per_unit_p50_us": per_unit.median() / 1e3,
        "svc_per_unit_p90_us": per_unit.quantile(0.9) / 1e3,
        "svc_per_unit_p99_us": per_unit.quantile(0.99) / 1e3,
        "spearman_work_svc": float(s[["work", "svc"]].corr("spearman").iloc[0, 1]),
        "keys_sampled": int(cnt.size), "keys_with_own_estimate": int(rich.size),
        "per_key_cv_median": float(cv_key.median()) if rich.size else np.nan,
        "rare_key_fallback_share": float(1 - cnt[rich].sum() / cnt.sum()),
        "partials": int(c["keys"].sum()),
        "lambda_count_median": float(lam.median()),
        "cpu_cores_mean": (m.ticks.iloc[-1] - m.ticks.iloc[0]) / 100 / secs if secs else np.nan,
        "rss_max_mb": m.rss.max() / 1024,
        "gc_count": gc_n, "gc_ms": gc_ms,
    }  # fmt: skip


SUMMARY_COLS = {
    "throughput_rps": "unpaced", "lat_p50_ms": "paced", "lat_p95_ms": "paced",
    "lat_p99_ms": "paced", "lat_max_ms": "paced", "src_max_lag_ms": "paced",
    "partials": "all", "lambda_count_median": "all", "cpu_cores_mean": "all",
    "rss_max_mb": "all", "gc_ms": "all", "svc_per_unit_p50_us": "all",
    "svc_per_unit_p99_us": "all", "svc_per_unit_cv": "all", "per_key_cv_median": "all",
    "spearman_work_svc": "all", "rare_key_fallback_share": "all",
    "keys_with_own_estimate": "all", "keys_sampled": "all",
}  # fmt: skip


def summarize(df: pd.DataFrame) -> pd.DataFrame:
    """Mean and sample SD over repeats per (workload, policy, rate); failed runs are counted,
    never averaged. digest_ok: every ok run of the workload produced the same exact results."""
    ok = df[df.status == "ok"]
    same = ok.groupby("workload").digest.nunique().eq(1)
    out = []
    for (wl, pol, rate), g in df.groupby(["workload", "policy", "rate"], sort=True):
        o = g[g.status == "ok"]
        row = {"workload": wl, "policy": pol, "rate": rate, "runs": len(g), "ok": len(o),
               "failed": int((g.status == "failed").sum()),
               "conserved": bool(o.conserved.all()) if len(o) else False,
               "digest_ok": bool(same.get(wl, False)),
               "samples_per_run": int(o.samples.min()) if len(o) else 0}  # fmt: skip
        for c, when in SUMMARY_COLS.items():
            if when == "all" or (when == "paced") == (rate > 0):
                row[f"{c}_mean"] = o[c].mean()
                row[f"{c}_sd"] = o[c].std(ddof=1)
        out.append(row)
    return pd.DataFrame(out)


def run(workloads, rates: dict, repeats: int, unit_iters: int, out: Path = OUT, seed: int = 1):
    cp = classpath()
    raw = out / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    rows, plans = [], {}
    rng = random.Random(seed)
    for wl in workloads:
        epoch_s = WORKLOADS[wl][0]
        tsv, ec, cost, n = prepare(wl)
        warmup_id = int(WARMUP_FRACTION * n)
        work = WORK / wl
        work.mkdir(parents=True, exist_ok=True)
        files, plans[wl] = plan_pace2(ec, cost, epoch_s, work)
        plans[wl]["records"] = n
        modes = [0.0, *rates.get(wl, [])]
        for rep in range(repeats):
            order = [(pol, r) for r in modes for pol in POLICIES]
            rng.shuffle(order)  # interleave policies so machine drift does not favour one
            for pol, rate in order:
                tag = f"{wl}_{pol}_r{int(rate)}_rep{rep}"
                o = raw / f"{tag}.tsv"
                extra = files if pol == "pace2" else ()
                code, err, wall = bench(cp, tsv, pol, epoch_s * 1000, rate, unit_iters,
                                        warmup_id, o, extra)  # fmt: skip
                row = {"workload": wl, "policy": pol, "rate": rate, "repeat": rep,
                       "status": "ok" if code == 0 else "failed", "error": err if code else "",
                       "process_wall_s": wall}  # fmt: skip
                if code == 0:
                    row |= parse(o, n, warmup_id, rate > 0)
                rows.append(row)
                print({k: row[k] for k in row if k != "error"}, flush=True)
                pd.DataFrame(rows).to_csv(out / "runs.csv", index=False)
    df = pd.DataFrame(rows)
    summarize(df).to_csv(out / "summary.csv", index=False)
    meta = _meta({"P": P, "S": S, "sample_every": SAMPLE_EVERY, "warmup_fraction":
                  WARMUP_FRACTION, "n_min_key": N_MIN_KEY, "unit_iters": unit_iters,
                  "rates": rates, "repeats": repeats, "workloads": {w: WORKLOADS[w] for w in
                  workloads}, "w4_zipf": W4.__dict__, "jvm": "-Xms3g -Xmx3g",
                  "buffer_timeout_ms": 1,
                  "policies": POLICIES})  # fmt: skip
    meta["java"] = subprocess.run(["java", "-version"], capture_output=True, text=True).stderr
    meta["flink"] = "1.20.6 (embedded MiniCluster, local execution)"
    meta["pace2_offline_plan"] = plans
    (out / "meta.json").write_text(json.dumps(meta, indent=1, default=str), encoding="utf-8")
    return df


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--workloads", nargs="+", default=["w4", "w2"], choices=list(WORKLOADS))
    ap.add_argument("--rates-w4", type=float, nargs="*", default=[])
    ap.add_argument("--rates-w2", type=float, nargs="*", default=[])
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--unit-iters", type=int, default=12_000)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--summarize-only", action="store_true", help="rebuild summary.csv")
    a = ap.parse_args(argv)
    if a.summarize_only:
        s = summarize(pd.read_csv(a.out / "runs.csv", dtype={"digest": str}))
        s.to_csv(a.out / "summary.csv", index=False)
        print(s.to_string())
        return
    rates = {"w4": a.rates_w4, "w2": a.rates_w2}
    df = run(a.workloads, rates, a.repeats, a.unit_iters, a.out)
    print(df.drop(columns=["error"]).to_string())


if __name__ == "__main__":
    main()
