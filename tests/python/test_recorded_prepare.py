import json

import numpy as np
import pyarrow.parquet as pq
import pytest

from ingest import bsky_recorder as bsky
from ingest import wiki_recorder as wiki
from ingest.recorded_prepare import prepare
from ingest.recorder_common import RotatingJsonlWriter, hash53, salted_hash
from tests.python.test_recorders import SALT, _change, _like, _post


@pytest.fixture
def wiki_dir(tmp_path):
    d = tmp_path / "wiki"
    order = [0, 2, 1, 3, 3]  # event 1 arrives late; event 3 duplicated by a resume
    with RotatingJsonlWriter(d, "recentchange") as w:
        for i in order:
            w.write(wiki.transform(_change(i), SALT, 0))
        bad = wiki.transform(_change(9), SALT, 0)
        bad["dt"] = None
        w.write(bad)
    return d


def test_w2_wiki_key(wiki_dir, tmp_path):
    out = tmp_path / "w2.parquet"
    meta = prepare("W2", wiki_dir, out, "wiki")
    assert meta["rows_in"] == 6 and meta["duplicates_removed"] == 1
    assert meta["dropped"]["missing_event_time"] == 1 and meta["n_events"] == 4
    assert meta["out_of_order"]["fraction"] == pytest.approx(1 / 4)
    assert meta["out_of_order"]["lateness_s_max"] == pytest.approx(1.0)
    t = pq.read_table(out).to_pandas()
    assert list(t.id) == [0, 1, 2, 3] and np.all(np.diff(t.eventTime) >= 0)
    assert set(t.key) == {"enwiki"} and list(t.f0) == [0, 1, 2, 3]
    assert t.f3.iloc[0] == hash53(salted_hash(SALT, "203.0.113.7"))
    assert (t.text == "fix typo").all() and (t.wl == 2).all()


def test_w2_wiki_title_key(wiki_dir, tmp_path):
    out = tmp_path / "w2t.parquet"
    prepare("W2", wiki_dir, out, "wiki_title")
    assert pq.read_table(out).column("key").to_pylist()[0] == "enwiki:Page 0"


@pytest.fixture
def bsky_dir(tmp_path):
    d = tmp_path / "bsky"
    msgs = [
        _like(1_000_000, "l1"),
        _post(2_000_000, "p1"),  # tags flink, streams
        _post(1_500_000, "p2", tags=[], text="no tags here"),  # arrives late; no tags
        _like(3_000_000, "l2"),
        _like(3_000_000, "l2"),  # duplicate after cursor rewind
    ]
    with RotatingJsonlWriter(d, "jetstream") as w:
        for m in msgs:
            w.write(bsky.transform(m, SALT, 0))
    return d


def test_w3_like_subject(bsky_dir, tmp_path):
    out = tmp_path / "w3.parquet"
    meta = prepare("W3", bsky_dir, out, "like_subject")
    assert meta["duplicates_removed"] == 1 and meta["n_events"] == 2
    assert meta["dropped"]["not_a_like"] == 2
    t = pq.read_table(out).to_pandas()
    assert list(t.eventTime) == [1000, 3000] and t.text.isna().all()
    assert "did:" not in json.dumps(t.key.tolist())


def test_w3_hashtag_explodes_posts(bsky_dir, tmp_path):
    out = tmp_path / "w3h.parquet"
    meta = prepare("W3", bsky_dir, out, "hashtag")
    assert meta["dropped"] == {
        "missing_event_time": 0,
        "not_a_post": 2,
        "post_without_tag": 1,
    }
    t = pq.read_table(out).to_pandas()
    assert list(t.key) == ["flink", "streams"]  # one event per tag, in tag order
    assert (t.f1 == 1).all() and (t.f0 == len("hello #Flink and #flink #Streams")).all()


def test_bad_key_and_empty_dir(tmp_path):
    with pytest.raises(ValueError):
        prepare("W2", tmp_path, tmp_path / "x.parquet", "hashtag")
    with pytest.raises(ValueError, match="no finished"):
        prepare("W2", tmp_path, tmp_path / "x.parquet", "wiki")
