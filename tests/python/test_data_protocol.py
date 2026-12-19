"""T04 data protocol: empty-window filling and data manifests."""

import json

import numpy as np
import pandas as pd
import yaml

from experiments.sim.run import run
from ingest import manifest
from sim.data import load_epoch_counts

T0 = 1_767_225_600_000  # 2026-01-01T00:00:00Z


def gapped_trace(path, windows=(0, 1, 2, 5, 6), step_s=10, keys=("a", "b", "c")):
    """Epoch file with windows 3 and 4 missing (no events)."""
    rows = [
        {"epoch_start": T0 + w * step_s * 1000, "key": k, "count": 10 * (i + 1)}
        for w in windows
        for i, k in enumerate(keys)
    ]
    pd.DataFrame(rows).to_parquet(path)
    return rows


def test_default_loader_skips_empty_windows(tmp_path):
    p = tmp_path / "t_e10s.parquet"
    gapped_trace(p)
    ec = load_epoch_counts(p)
    assert ec.n_epochs == 5
    assert ec.name == "t_e10s"


def test_fill_empty_inserts_windows_and_keeps_counts(tmp_path):
    p = tmp_path / "t_e10s.parquet"
    gapped_trace(p)
    plain, filled = load_epoch_counts(p), load_epoch_counts(p, fill_empty_s=10)
    assert filled.n_epochs == 7
    assert filled.name.endswith("_filled")
    assert list(filled.totals()) == [60, 60, 60, 0, 0, 60, 60]
    assert np.array_equal(np.diff(filled.epoch_start), np.full(6, 10_000))
    assert filled.count.sum() == plain.count.sum()
    present = [(s, list(k), list(c)) for s, k, c in plain.epochs()]
    assert [(s, list(k), list(c)) for s, k, c in filled.epochs() if len(k)] == present


def test_fill_empty_after_cut_starts_at_the_cut(tmp_path):
    p = tmp_path / "t_e10s.parquet"
    gapped_trace(p)
    ec = load_epoch_counts(p, from_s=30, fill_empty_s=10)  # windows 3..6
    assert ec.n_epochs == 4
    assert list(ec.totals()) == [0, 0, 60, 60]


def test_simulator_runs_on_filled_trace(tmp_path):
    p = tmp_path / "t_e10s.parquet"
    gapped_trace(p, windows=(*range(20), *range(23, 40)))
    cfg = {
        "name": "fill",
        "workloads": [{"kind": "file", "path": str(p), "epoch_s": 10, "fill_empty": True}],
        "policies": ["hash", "pace"],
        "P": [2],
        "seeds": [1],
        "eval": {"load": 0.75, "slo_factor": 5, "eval_from_s": 50},
    }
    cfg_path = tmp_path / "fill.yaml"
    cfg_path.write_text(yaml.safe_dump(cfg))
    summary = run(cfg_path, out_root=tmp_path / "out")
    assert len(summary) == 2
    assert summary["slo_attainment"].between(0, 1).all()


def test_manifest_reports_gaps_alignment_and_uses(tmp_path):
    (tmp_path / "data/epochs").mkdir(parents=True)
    (tmp_path / "data/traces").mkdir(parents=True)
    cfg_dir = tmp_path / "experiments/configs/sim/history"
    cfg_dir.mkdir(parents=True)
    rows = gapped_trace(tmp_path / "data/epochs/w9_x_e10s.parquet")
    meta = {"workload": "W2", "source": "test", "n_events": sum(r["count"] for r in rows)}
    (tmp_path / "data/traces/w9_x.meta.json").write_text(json.dumps(meta))
    wl = {"kind": "file", "path": "data/epochs/w9_x_e10s.parquet", "from_s": 10, "to_s": 60}
    cfg = {"workloads": [wl], "eval": {"eval_from_s": 20}}
    (cfg_dir / "tune.yaml").write_text(yaml.safe_dump(cfg))

    files = manifest.render(tmp_path)
    m = json.loads(files[tmp_path / "experiments/manifests/w9_x.json"])
    assert m["window_s"] == 10 and m["duration_s"] == 70
    assert (m["windows_present"], m["windows_expected"], m["missing_windows"]) == (5, 7, 2)
    assert m["checks"] == {
        "utc_aligned": True,
        "no_missing_windows": False,
        "events_match_meta": True,
    }
    assert m["first_window_utc"] == "2026-01-01T00:00:00Z"
    (use,) = m["used_by"]
    assert use["config"] == "history/tune" and use["role"] == "tuning/diagnostic"
    assert use["slice_start_utc"] == "2026-01-01T00:00:10Z"
    assert use["slice_end_utc"] == "2026-01-01T00:01:00Z"
    assert use["scored_from_utc"] == "2026-01-01T00:00:30Z"
    assert "key" not in m and "keys" not in m  # aggregates only
    assert "w9_x" in files[tmp_path / "experiments/manifests/README.md"]


def test_manifest_flags_misaligned_windows(tmp_path):
    p = tmp_path / "m_e10s.parquet"
    pd.DataFrame(
        {"epoch_start": [T0 + 3000, T0 + 13000], "key": ["a", "a"], "count": [1, 1]}
    ).to_parquet(p)
    assert manifest.epoch_stats(p, 10)["utc_aligned"] is False
