"""Experiment registry: one tidy row per run, with provenance, over every result set.

Reads experiments/results/<name>/{meta.json, summary.parquet, rows/} and the data manifests
(experiments/manifests/), and writes

    experiments/registry/runs.csv.gz one row per run (ok, failed or incomplete); gzip with a
                                     fixed header, so identical inputs give identical bytes
    experiments/registry/README.md   one row per experiment, with denominators

A run is "ok" (finished), "failed" (raised; error kept) or "incomplete" (asked for by the
config but has no result, e.g. an interrupted run). Failed and incomplete runs are listed,
never scored as zero. Every simulator number has metric_origin SIMULATED; Flink measurements
(MEASURED_FLINK) are kept in separate rows and never pooled with simulated ones. Columns are
defined in docs/glossary.md. Output is deterministic for fixed inputs (no wall-clock fields).

    uv run python -m experiments.registry            # make registry
    uv run python -m experiments.registry --check    # exit 1 if the committed files are stale
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import io
import json
import sys
from pathlib import Path

import pandas as pd
import yaml

from experiments.sim.run import _task_key, plan_tasks

RESULTS = Path("experiments/results")
MANIFESTS = Path("experiments/manifests")
OUT = Path("experiments/registry")
CONFIGS = Path("experiments/configs/sim")
SKIP = {"sim_smoke"}  # `make smoke` output: a pipeline check, not evidence

COLUMNS = [
    "experiment", "tier", "run", "status", "error", "metric_origin",
    "git_sha", "git_dirty", "config", "config_digest", "input", "input_sha256",
    "workload", "key_variant", "cost_model", "synthetic", "trace",
    "policy", "policy_impl", "P", "seed",
    "epoch_s", "warmup_windows", "scored_windows", "slice_duration_s", "scored_duration_s",
    "load", "capacity_ref", "slo_factor", "slo_target_s",
    "slo_attainment", "fanout_extra_mean", "lambda_cost_median", "lambda_count_median",
    "p99_s", "p99_over_slo", "throughput_rel_modelled", "output",
]  # fmt: skip


def digest(obj) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _manifests(root: Path) -> dict[str, dict]:
    out = {}
    for f in sorted((root / MANIFESTS).glob("*.json")):
        m = json.loads(f.read_text())
        out[Path(m["epoch_file"]).name] = m
    return out


def _config_paths(root: Path) -> dict[str, str]:
    """Config ``name:`` -> config file (results are stored under the name, not the file)."""
    out = {}
    for f in sorted((root / CONFIGS).rglob("*.yaml")):
        name = (yaml.safe_load(f.read_text()) or {}).get("name")
        if name:
            out.setdefault(name, f.relative_to(root).as_posix())
    return out


def _row(exp: str, tier: str, meta: dict, r: dict, man: dict[str, dict], cfg_path: str) -> dict:
    status = r.get("status") if isinstance(r.get("status"), str) else "ok"
    file = r.get("file") if isinstance(r.get("file"), str) else None
    m = man.get(file, {}) if file else {}
    trace = r.get("trace") if isinstance(r.get("trace"), str) else r.get("workload")
    epoch_s = r.get("ev_epoch_s")
    warm, scored = r.get("ev_eval_from"), r.get("epochs")
    have = status == "ok" and pd.notna(epoch_s) and pd.notna(scored)
    if file:
        workload = m.get("workload", file[:2].upper())
        key_variant = m.get("provenance", {}).get("key")
    else:  # generated in memory from the config (W4, labelled synthetic)
        workload, key_variant = "W4", "zipf"
    load_ref = r.get("ev_load_ref")
    return {
        "experiment": exp,
        "tier": tier,
        "run": r.get("run"),
        "status": status,
        "error": r.get("error") if status != "ok" else None,
        "metric_origin": "SIMULATED",
        "git_sha": (meta.get("git_sha") or "")[:12],
        "git_dirty": meta.get("git_dirty"),
        "config": cfg_path,
        "config_digest": digest(meta.get("config")),
        "input": file or "generated (synthetic, from config)",
        "input_sha256": m.get("epoch_file_sha256"),
        "workload": workload,
        "key_variant": key_variant,
        "cost_model": r.get("cost_model") if isinstance(r.get("cost_model"), str) else "synthetic",
        "synthetic": bool(r.get("synthetic")) if pd.notna(r.get("synthetic")) else None,
        "trace": trace,
        "policy": r.get("policy"),
        "policy_impl": r.get("policy_impl"),
        "P": r.get("P"),
        "seed": r.get("seed"),
        "epoch_s": epoch_s,
        "warmup_windows": warm,
        "scored_windows": scored,
        "slice_duration_s": (warm + scored) * epoch_s if have else None,
        "scored_duration_s": scored * epoch_s if have else None,
        "load": r.get("ev_load"),
        "capacity_ref": load_ref if isinstance(load_ref, str) else ("mean" if have else None),
        "slo_factor": r.get("ev_slo_factor"),
        "slo_target_s": r.get("t_slo"),
        "slo_attainment": r.get("slo_attainment"),
        "fanout_extra_mean": r.get("fanout_extra_mean"),
        "lambda_cost_median": r.get("lambda_cost_median"),
        "lambda_count_median": r.get("lambda_count_median"),
        "p99_s": r.get("p99"),
        "p99_over_slo": r.get("p99_over_slo"),
        "throughput_rel_modelled": r.get("throughput_rel"),
        "output": f"{RESULTS.as_posix()}/{exp}/epochs/{r.get('run')}.parquet" if have else None,
    }


def _incomplete(cfg: dict, d: Path) -> list[dict]:
    """Tasks the config asks for that have no finished row file."""
    out = []
    for wl, seed, p, ev, pols, _ in plan_tasks(cfg, d):
        key = _task_key(wl, seed, p, ev, pols)
        if (d / "rows" / f"{key}.json").exists():
            continue
        out += [{"run": f"task_{key}", "status": "incomplete", "policy": s["id"], "P": p,
                 "seed": seed, "error": "no result (run interrupted or not started)"}
                for s in pols]  # fmt: skip
    return out


def collect(root: Path = Path(".")) -> pd.DataFrame:
    man, cfg_paths = _manifests(root), _config_paths(root)
    rows = []
    for d in sorted((root / RESULTS).iterdir()):
        meta_f, summ_f = d / "meta.json", d / "summary.parquet"
        if not d.is_dir() or not meta_f.exists() or d.name in SKIP:
            continue
        meta = json.loads(meta_f.read_text())
        cfg = meta.get("config") or {}
        if "workloads" not in cfg or "flink" in meta:  # not a simulator sweep (e0, t09); README
            continue
        tier = cfg.get("tier", "historical")
        cfg_path = cfg_paths.get(d.name, "")
        runs = pd.read_parquet(summ_f).to_dict("records") if summ_f.exists() else []
        if not runs:  # interrupted before the summary: use the finished task files
            for f in sorted((d / "rows").glob("*.json")):
                runs += json.loads(f.read_text())
        if not summ_f.exists():  # the summary is written only when every task has run
            runs += _incomplete(cfg, d)
        rows += [_row(d.name, tier, meta, r, man, cfg_path) for r in runs]
    df = pd.DataFrame(rows, columns=COLUMNS)
    return df.sort_values(["experiment", "run"], kind="stable").reset_index(drop=True)


def index(df: pd.DataFrame, root: Path = Path(".")) -> str:
    """Per-experiment table with denominators."""
    g = df.groupby("experiment", sort=True)
    t = pd.DataFrame(
        {
            "tier": g.tier.first(),
            "origin": g.metric_origin.first(),
            "runs": g.size(),
            "ok": g.status.apply(lambda s: int((s == "ok").sum())),
            "failed": g.status.apply(lambda s: int((s == "failed").sum())),
            "incomplete": g.status.apply(lambda s: int((s == "incomplete").sum())),
            "policies": g.policy.nunique(),
            "P": g.P.apply(lambda s: ",".join(str(int(v)) for v in sorted(s.dropna().unique()))),
            "seeds": g.seed.nunique(),
            "inputs": g.trace.nunique(),
            "config": g.config.first(),
        }
    )
    fid = root / RESULTS / "e0_fidelity" / "summary.csv"
    note = (
        "\n`e0_fidelity` is not a simulator sweep and has no rows here: it compares the "
        "simulator's routing with the Flink MiniCluster's routing (counts per worker; no "
        "latency or throughput measured). Its table is analysis/tables/e0_fidelity.md.\n"
        if fid.exists()
        else ""
    )
    if (root / RESULTS / "t09_flink" / "summary.csv").exists():
        note += (
            "\n`t09_flink` is MEASURED_FLINK (MiniCluster throughput, latency and per-record "
            "cost; local, synthetic work) and has no rows here; its aggregates are "
            "web/public/data/flink_measured.csv and RESULTS.md §3b (docs/flink_measurement.md).\n"
        )
    return (
        "# Experiment registry\n\n"
        "Generated by `make registry` (experiments/registry.py). One row per run in "
        "`runs.csv.gz`; column definitions in docs/glossary.md. All rows are SIMULATED: "
        "latency comes from the trace-driven queue simulator, not a cluster. `make smoke` "
        "output is not listed. Tier "
        "`historical` means produced before the data protocol of 2026-12-19 "
        "(docs/data_protocol.md).\n\n"
        f"{len(df)} runs in {len(t)} experiments: {int((df.status == 'ok').sum())} ok, "
        f"{int((df.status == 'failed').sum())} failed, "
        f"{int((df.status == 'incomplete').sum())} incomplete.\n\n"
        + t.reset_index().to_markdown(index=False)
        + "\n"
        + note
    )


def _gzip(text: str) -> bytes:
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0, filename="") as f:
        f.write(text.encode())
    return buf.getvalue()


def render(root: Path = Path(".")) -> dict[Path, bytes]:
    df = collect(root)
    csv = df.to_csv(index=False, float_format="%.6g", lineterminator="\n")
    return {
        root / OUT / "runs.csv.gz": _gzip(csv),
        root / OUT / "README.md": index(df, root).encode(),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=Path("."))
    ap.add_argument("--check", action="store_true", help="fail if committed files are stale")
    a = ap.parse_args(argv)
    files = render(a.root)
    if a.check:
        stale = [p for p, data in files.items() if not p.exists() or p.read_bytes() != data]
        for p in stale:
            print(f"stale: {p}", file=sys.stderr)
        return 1 if stale else 0
    for p, data in files.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
    print(f"wrote {', '.join(str(p) for p in files)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
