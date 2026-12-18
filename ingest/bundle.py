"""One-shot local pipeline: prepare every available real workload, run EDA and the G0 hash table,
and pack the small aggregate outputs into one zip to hand over for the simulation study.

Only aggregates leave the machine: per-epoch key counts, per-key statistics, EDA figures/summaries
and trace metadata. No raw records, post text or identities are included (keys are already
hashed for W3 like-subjects; hashtags, wiki names and zone ids are public labels).

    uv run python -m ingest.bundle
"""

from __future__ import annotations

import argparse
import json
import zipfile
from pathlib import Path

from ingest import nyc_prepare, recorded_prepare
from ingest.eda import report

UPLOAD_KEYS = {"W1": ["zone"], "W2": ["wiki", "wiki_title"], "W3": ["like_subject", "hashtag"]}
G0_ONLY_KEYS = {"W1": ["od", "zone_hour"]}  # G0 table only; their epoch counts are large


def _prepare(root: Path, log: list[str]) -> list[tuple[str, str, Path]]:
    traces = []
    nyc = sorted((root / "data/raw/nyc").glob("fhvhv_tripdata_*.parquet"))
    if nyc:
        for key in UPLOAD_KEYS["W1"] + G0_ONLY_KEYS["W1"]:
            out = root / f"data/traces/w1_nyc_{key}.parquet"
            if not out.exists():
                nyc_prepare.prepare(nyc, out, key, temp_dir=root / "data/tmp/duckdb")
            traces.append(("W1", key, out))
    else:
        log.append("W1: no data/raw/nyc/fhvhv_tripdata_*.parquet found, skipped")
    for wl, sub in (("W2", "wiki"), ("W3", "bsky")):
        raw = root / "data/raw" / sub
        if not list(raw.glob(f"{recorded_prepare.PREFIX[wl]}-*.jsonl.gz*")):
            log.append(f"{wl}: no recording in {raw}, skipped")
            continue
        for key in UPLOAD_KEYS[wl]:
            out = root / f"data/traces/{wl.lower()}_{key}.parquet"
            recorded_prepare.prepare(wl, raw, out, key, finalize_parts=True)
            traces.append((wl, key, out))
    return traces


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--root", type=Path, default=Path("."))
    a = ap.parse_args(argv)
    root = a.root.resolve()
    log: list[str] = []
    traces = _prepare(root, log)
    if not traces:
        raise SystemExit("nothing to bundle:\n" + "\n".join(log))

    from sim.g0 import run as g0_run

    upload, g0_files, summaries = [], [], []
    for wl, key, trace in traces:
        s = report.run(trace, root / "docs/eda" / trace.stem, root / "data/epochs")
        summaries.append(s)
        g0_files.append(Path(s["epoch_counts_file"]))
        if key in UPLOAD_KEYS[wl]:
            upload += [Path(s["epoch_counts_file"]), Path(s["key_stats_file"])]
        upload += sorted((root / "docs/eda" / trace.stem).iterdir())
        upload.append(trace.with_suffix(".meta.json"))
    g0_run(g0_files, [8, 16, 32, 64], ["hash"], 1, root / "docs/eda")
    upload += [root / "docs/eda/g0_lambda.md", root / "docs/eda/g0_lambda.csv"]

    out = root / "data/upload/pace_upload.zip"
    out.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
        for f in upload:
            z.write(f, f.relative_to(root).as_posix())
        z.writestr("bundle_log.json", json.dumps({"log": log, "summaries": summaries}, default=str))
    print("\n".join(log))
    print(f"wrote {out} ({out.stat().st_size / 1e6:.1f} MB) -> upload this file")


if __name__ == "__main__":
    main()
