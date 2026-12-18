import json

import numpy as np
import pandas as pd
import pytest

from ingest.eda.report import hourly_churn, run, topk_share_per_epoch, zipf_fit
from ingest.zipf_gen import ZipfConfig, expected_top_share, write_trace


@pytest.fixture(scope="module")
def drift_trace(tmp_path_factory):
    d = tmp_path_factory.mktemp("tr")
    cfg = ZipfConfig(
        s=1.2, n_keys=2000, rate=200, duration_s=4 * 3600, drift_period_s=7200,
        drift_mode="rotate", drift_shift=500, start_ms=1_767_225_600_000,
    )  # fmt: skip
    return write_trace(cfg, d), cfg


def test_run_outputs_and_consistency(drift_trace, tmp_path):
    trace, cfg = drift_trace
    s = run(trace, tmp_path / "eda", tmp_path / "epochs")
    for f in ("key_share.png", "topk_share.png", "churn.png", "rate.png", "summary.md"):
        assert (tmp_path / "eda" / f).stat().st_size > 0
    assert s["synthetic"] and "SYNTHETIC" in (tmp_path / "eda" / "summary.md").read_text()
    ec = pd.read_parquet(s["epoch_counts_file"])
    assert ec["count"].sum() == s["n_events"] == 200 * 4 * 3600
    assert (ec["epoch_start"] % 10_000 == 0).all()  # aligned like Flink tumbling windows
    assert s["epochs"] == 4 * 360
    assert s["mean_rate_eps"] == pytest.approx(200, rel=0.01)
    assert s["epoch_top1_share_median"] == pytest.approx(expected_top_share(1.2, 2000), abs=0.05)
    assert json.loads((tmp_path / "eda" / "summary.json").read_text())["n_keys"] == s["n_keys"]
    ks = pd.read_parquet(s["key_stats_file"])
    assert ks["count"].sum() == s["n_events"] and len(ks) == s["n_keys"]
    assert (ks["f0_mean"] == 1.0).all() and (ks["text_len_mean"] == 0).all()


def test_churn_spikes_at_drift(drift_trace, tmp_path):
    trace, cfg = drift_trace
    ec = pd.read_parquet(run(trace, tmp_path / "e", tmp_path / "ep")["epoch_counts_file"])
    ch = hourly_churn(ec).set_index("hour")["churn"]
    shift_hour = cfg.start_ms + 2 * 3_600_000
    assert ch.loc[shift_hour] > 0.9  # disjoint hot set after the rotate shift
    assert ch.drop(shift_hour).max() < 0.6  # same hot set, only sampling noise


def test_zipf_fit_recovers_exponent():
    r = np.arange(1, 5001)
    counts = (1e7 * r**-1.1).round()
    assert zipf_fit(counts) == pytest.approx(1.1, abs=0.02)


def test_topk_and_churn_small():
    ec = pd.DataFrame(
        {"epoch_start": [0, 0, 0, 10, 10], "key": ["a", "b", "c", "a", "d"],
         "count": [6, 3, 1, 5, 5]}
    )  # fmt: skip
    tk = topk_share_per_epoch(ec, ks=(1, 2)).set_index("epoch_start")
    assert tk.loc[0, "top1"] == 0.6 and tk.loc[0, "top2"] == 0.9 and tk.loc[10, "top1"] == 0.5
    hours = pd.DataFrame(
        {"epoch_start": [0, 3_600_000, 3 * 3_600_000], "key": ["a", "a", "b"], "count": [1, 1, 1]}
    )
    ch = hourly_churn(hours, top=1)
    assert list(ch["churn"]) == [0.0]  # the gap between hour 1 and hour 3 is skipped
