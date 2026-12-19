"""Data manifests: one JSON file per epoch-count input, plus an index table.

For every ``data/epochs/<id>_e<N>s.parquet`` this records what the input is (source, key,
provenance from ``data/traces/<id>.meta.json``), a sha256 of the epoch file, its time span
in UTC, window length, event and key counts, missing windows, whether every window start is
aligned to a multiple of the window length in UTC, and which experiment configs use it with
which tuning / warm-up / scored boundaries. Manifests hold aggregates only: no key names, no
raw records, no identifiers.

    uv run python -m ingest.manifest            # writes experiments/manifests/
    uv run python -m ingest.manifest --check    # exits 1 if a committed manifest is stale
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import yaml

EPOCH_FILE = re.compile(r"^(?P<id>.+)_e(?P<win>\d+)s\.parquet$")
# Meta fields copied as provenance (anything else in the meta file is left out).
META_FIELDS = (
    "workload",
    "source",
    "key",
    "synthetic",
    "event_time",
    "n_events",
    "rows_in",
    "dropped",
    "dropped_total_share",
    "duplicates_removed",
    "out_of_order",
    "prepare",
    "prepare_version",
    "generator",
    "generator_version",
    "config",
)
PRIVACY = {
    "W1": "public NYC TLC trip records; zone ids only, no trip-level fields kept",
    "W2": "public Wikimedia recentchange events; keys are wiki ids or page titles",
    "W3": "Bluesky Jetstream; every DID (incl. the author DID in a like's subject URI) is "
    "salted-hashed at record time; no post text kept",
    "W4": "synthetic (ingest.zipf_gen); no real data",
}


def iso(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def epoch_stats(path: Path, window_s: int) -> dict:
    """Span, counts, missing windows and UTC alignment of one epoch file."""
    df = pd.read_parquet(path, columns=["epoch_start", "key", "count"])
    win_ms = window_s * 1000
    starts = pd.Series(df["epoch_start"].unique()).sort_values()
    first, last = int(starts.iloc[0]), int(starts.iloc[-1])
    expected = (last - first) // win_ms + 1
    gaps = starts.diff().dropna()
    missing = int(((gaps // win_ms) - 1).clip(lower=0).sum())
    return {
        "window_s": window_s,
        "first_window_utc": iso(first),
        "end_utc": iso(last + win_ms),
        "duration_s": (last + win_ms - first) // 1000,
        "windows_present": int(starts.size),
        "windows_expected": int(expected),
        "missing_windows": missing,
        "utc_aligned": bool((starts % win_ms == 0).all()),
        "events": int(df["count"].sum()),
        "distinct_keys": int(df["key"].nunique()),
        "first_window_ms": first,
    }


def config_uses(configs_dir: Path, epoch_rel: str, first_ms: int) -> list[dict]:
    """Every config workload that reads this epoch file, with absolute UTC boundaries.

    Configs under ``history/`` are tuning or diagnostic runs; the rest are evaluations. All
    results produced before T04 are historical (docs/data_protocol.md)."""
    uses = []
    for cfg_path in sorted(configs_dir.rglob("*.yaml")):
        cfg = yaml.safe_load(cfg_path.read_text()) or {}
        ev = cfg.get("eval") or {}
        warm_s = ev.get("eval_from_s", 0)
        for wl in cfg.get("workloads") or []:
            if wl.get("kind") != "file" or wl.get("path") != epoch_rel:
                continue
            lo_s = wl.get("from_s") or 0
            hi_s = wl.get("to_s")
            name = cfg_path.relative_to(configs_dir).with_suffix("").as_posix()
            use = {
                "config": name,
                "role": "tuning/diagnostic" if name.startswith("history/") else "evaluation",
                "slice_start_utc": iso(first_ms + int(lo_s * 1000)),
                "slice_end_utc": iso(first_ms + int(hi_s * 1000)) if hi_s is not None else "end",
                "warmup_s": warm_s,
                "scored_from_utc": iso(first_ms + int((lo_s + warm_s) * 1000)),
            }
            if wl.get("rebin_s"):
                use["rebin_s"] = wl["rebin_s"]
            if wl.get("cost"):
                use["cost"] = wl["cost"]
            if use not in uses:
                uses.append(use)
    return uses


def build(epoch_path: Path, traces_dir: Path, configs_dir: Path, root: Path) -> dict:
    m = EPOCH_FILE.match(epoch_path.name)
    assert m, epoch_path
    trace_id, window_s = m["id"], int(m["win"])
    meta_path = traces_dir / f"{trace_id}.meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    stats = epoch_stats(epoch_path, window_s)
    rel = (
        epoch_path.relative_to(root).as_posix()
        if epoch_path.is_relative_to(root)
        else str(epoch_path)
    )
    provenance = {k: meta[k] for k in META_FIELDS if k in meta}
    if "input_files" in meta:
        provenance["input_files"] = [
            f["name"] if isinstance(f, dict) else f for f in meta["input_files"]
        ]
    workload = meta.get("workload") or trace_id[:2].upper()
    checks = {
        "utc_aligned": stats["utc_aligned"],
        "no_missing_windows": stats["missing_windows"] == 0,
        "events_match_meta": ("n_events" not in meta) or stats["events"] == meta["n_events"],
    }
    first_ms = stats.pop("first_window_ms")
    return {
        "id": trace_id,
        "workload": workload,
        "synthetic": bool(meta.get("synthetic", "synthetic" in trace_id)),
        "epoch_file": rel,
        "epoch_file_sha256": sha256(epoch_path),
        "time_basis": "event time, UTC; windows [t, t + window_s)",
        **stats,
        "checks": checks,
        "provenance": provenance,
        "privacy": PRIVACY.get(workload, "see docs/data_protocol.md"),
        "used_by": config_uses(configs_dir, rel, first_ms),
    }


def index_table(manifests: list[dict]) -> str:
    head = (
        "# Data manifests\n\n"
        "Generated by `make manifests` (ingest/manifest.py). Do not edit by hand. "
        "Rules: docs/data_protocol.md.\n\n"
        "| id | workload | window | first window (UTC) | duration | events | keys | missing |"
        " aligned | used by |\n|---|---|---|---|---|---|---|---|---|---|\n"
    )
    rows = []
    for m in manifests:
        hours = m["duration_s"] / 3600
        used = ", ".join(sorted({u["config"] for u in m["used_by"]})) or "-"
        rows.append(
            f"| {m['id']} | {m['workload']}{' (synthetic)' if m['synthetic'] else ''} "
            f"| {m['window_s']} s | {m['first_window_utc']} | {hours:.2f} h | {m['events']:,} "
            f"| {m['distinct_keys']:,} | {m['missing_windows']} "
            f"| {'yes' if m['utc_aligned'] else 'NO'} | {used} |"
        )
    return head + "\n".join(rows) + "\n"


def render(root: Path) -> dict[Path, str]:
    """All manifest files (path -> text) for the epoch files under ``root/data/epochs``."""
    epochs_dir, out = root / "data/epochs", root / "experiments/manifests"
    manifests = [
        build(p, root / "data/traces", root / "experiments/configs/sim", root)
        for p in sorted(epochs_dir.glob("*.parquet"))
        if EPOCH_FILE.match(p.name)
    ]
    files = {
        out / f"{m['id']}.json": json.dumps(m, indent=2, sort_keys=False) + "\n" for m in manifests
    }
    files[out / "README.md"] = index_table(manifests)
    return files


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--root", type=Path, default=Path("."))
    ap.add_argument("--check", action="store_true", help="fail if committed manifests are stale")
    args = ap.parse_args(argv)
    files = render(args.root)
    if args.check:
        stale = [p for p, text in files.items() if not p.exists() or p.read_text() != text]
        for p in stale:
            print(f"stale: {p}", file=sys.stderr)
        return 1 if stale else 0
    for p, text in files.items():
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
    print(f"wrote {len(files)} files to {args.root / 'experiments/manifests'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
