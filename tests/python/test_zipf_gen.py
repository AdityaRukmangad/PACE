import dataclasses
import json

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from ingest.trace_schema import TRACE_SCHEMA, read_meta
from ingest.zipf_gen import (
    ZipfConfig,
    expected_top_share,
    generate,
    main,
    per_key_cost,
    write_trace,
)


def _table(cfg: ZipfConfig) -> pa.Table:
    return pa.concat_tables(list(generate(cfg)))


def _small(**kw) -> ZipfConfig:
    base = dict(n_keys=1000, rate=2000, duration_s=60, chunk_events=7_000)
    base.update(kw)
    return ZipfConfig(**base)


def test_deterministic_and_seed_sensitive():
    a, b = _table(_small(seed=3)), _table(_small(seed=3))
    assert a.equals(b)
    assert not a.column("key").equals(_table(_small(seed=4)).column("key"))


def test_chunk_size_does_not_change_output():
    cfg = _small(drift_period_s=10, drift_mode="shuffle", arrivals="poisson")
    assert _table(cfg).equals(_table(dataclasses.replace(cfg, chunk_events=50_000)))


def test_constant_arrivals_shape_and_order():
    cfg = _small()
    t = _table(cfg)
    assert t.num_rows == 2000 * 60
    ts = t.column("eventTime").to_numpy()
    assert np.all(np.diff(ts) >= 0)
    assert ts[0] == cfg.start_ms and ts[-1] < cfg.start_ms + 60_000
    assert np.array_equal(t.column("id").to_numpy(), np.arange(t.num_rows))
    assert [(f.name, f.type) for f in t.schema] == [(f.name, f.type) for f in TRACE_SCHEMA]


def test_poisson_rate():
    t = _table(_small(arrivals="poisson", rate=5000, duration_s=40))
    assert abs(t.num_rows / 40 - 5000) < 5000 * 0.02  # ~0.7 % std at 200k events
    assert np.all(np.diff(t.column("eventTime").to_numpy()) >= 0)


@pytest.mark.parametrize("s", [0.0, 0.8, 1.2, 2.0])
def test_rank_frequencies_match_zipf(s):
    cfg = _small(s=s, rate=5000, duration_s=60)  # 300k events, no drift
    counts = np.sort(np.unique(_table(cfg).column("key").to_numpy(), return_counts=True)[1])[::-1]
    n = counts.sum()
    for k in (1, 10, 100):
        want = expected_top_share(s, cfg.n_keys, k)
        got = counts[:k].sum() / n
        sd = np.sqrt(want * (1 - want) / n)
        # order statistics bias the empirical top-k upward when ranks are near-tied (s ~ 0)
        assert got == pytest.approx(want, abs=6 * sd + (0.01 if s < 0.5 else 0))


def test_rotate_drift_changes_hot_set_on_schedule(tmp_path):
    cfg = _small(s=1.2, drift_period_s=20, drift_mode="rotate", drift_shift=100)
    path = write_trace(cfg, tmp_path)
    meta = json.loads(path.with_suffix(".meta.json").read_text())
    t = pq.read_table(path).to_pandas()
    shifts = meta["drift_shifts"]
    assert [s_["start_ms"] - cfg.start_ms for s_ in shifts] == [0, 20_000, 40_000]
    tops = []
    for sh in shifts:
        seg = t[(t.eventTime >= sh["start_ms"]) & (t.eventTime < sh["start_ms"] + 20_000)]
        top = seg.key.value_counts().index[0]
        assert int(top) == sh["top_keys"][0]
        tops.append(set(seg.key.value_counts().index[:10].astype(int)))
    assert tops[0].isdisjoint(tops[1]) and tops[1].isdisjoint(tops[2])  # shift 100 > top-10


def test_shuffle_drift_top_keys_recorded(tmp_path):
    cfg = _small(s=1.5, drift_period_s=30, drift_mode="shuffle")
    path = write_trace(cfg, tmp_path)
    meta = json.loads(path.with_suffix(".meta.json").read_text())
    t = pq.read_table(path).to_pandas()
    for sh in meta["drift_shifts"]:
        seg = t[(t.eventTime >= sh["start_ms"]) & (t.eventTime < sh["start_ms"] + 30_000)]
        assert int(seg.key.value_counts().index[0]) == sh["top_keys"][0]


@pytest.mark.parametrize("cv", [0.5, 1.0, 2.0])
def test_cost_cv(cv):
    c = per_key_cost(ZipfConfig(n_keys=200_000, cost_cv=cv))
    assert c.mean() == pytest.approx(1.0, rel=0.03 * max(1, cv))
    assert c.std() / c.mean() == pytest.approx(cv, rel=0.1)


def test_cost_constant_and_attached_per_key():
    t = _table(_small(cost_cv=0.0)).to_pandas()
    assert (t.f0 == 1.0).all()
    t = _table(_small(cost_cv=1.0)).to_pandas()
    assert (t.groupby("key").f0.nunique() == 1).all()  # cost is a property of the key


def test_streams_independent_of_cost_cv():
    a, b = _table(_small(cost_cv=0.0)), _table(_small(cost_cv=2.0))
    for col in ("id", "eventTime", "key", "f1"):
        assert a.column(col).equals(b.column(col))


def test_values_are_exact_integers():
    f1 = _table(_small()).column("f1").to_numpy()
    assert f1.min() >= 1 and f1.max() <= 100 and np.all(f1 == np.round(f1))


def test_cli_writes_labelled_synthetic_files(tmp_path):
    main(
        ["--s", "1.0", "--keys", "500", "--rate", "100", "--duration", "10", "--out", str(tmp_path)]
    )
    (path,) = tmp_path.glob("*.parquet")
    assert "synthetic" in path.name
    meta = read_meta(path)
    assert meta["synthetic"] is True and meta["workload"] == "W4"
    sidecar = json.loads(path.with_suffix(".meta.json").read_text())
    assert sidecar["n_events"] == pq.read_metadata(path).num_rows == 1000


def test_rejects_unlabelled_name(tmp_path):
    with pytest.raises(ValueError, match="synthetic"):
        write_trace(_small(), tmp_path, name="w4_zipf")


def test_invalid_config():
    with pytest.raises(ValueError):
        ZipfConfig(s=-1)
    with pytest.raises(ValueError):
        ZipfConfig(drift_mode="random")
