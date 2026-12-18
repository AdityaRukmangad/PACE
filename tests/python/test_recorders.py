import asyncio
import gzip
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from ingest import bsky_recorder as bsky
from ingest import wiki_recorder as wiki
from ingest.recorder_common import (
    Backoff,
    ResumeState,
    RotatingJsonlWriter,
    finalize_stale_parts,
    hash53,
    load_salt,
    read_jsonl_gz_tolerant,
    salt_fingerprint,
    salted_hash,
)

SALT = b"0123456789abcdef-test-salt"
RAW_DID = "did:plc:abcdefghijklmnopqrstuvwx"
RAW_DID2 = "did:plc:zyxwvutsrqponmlkjihgfedc"


class FakeClock:
    def __init__(self, t=1_800_000_000.0):
        self.t = t

    def __call__(self):
        return self.t


def _read_all(dir_, pattern="*.jsonl.gz"):
    out = []
    for f in sorted(dir_.glob(pattern)):
        lines, _ = read_jsonl_gz_tolerant(f)
        out += [json.loads(x) for x in lines]
    return out


# ------------------------------------------------------------------ common
def test_hashing():
    h = salted_hash(SALT, RAW_DID)
    assert h == salted_hash(SALT, RAW_DID) and len(h) == 16
    assert h != salted_hash(b"another-salt-of-16+bytes", RAW_DID)
    assert 0 <= hash53(h) < 2**52 and float(hash53(h)) == hash53(h)


def test_load_salt(tmp_path, monkeypatch):
    monkeypatch.delenv("PACE_SALT", raising=False)
    with pytest.raises(SystemExit):
        load_salt()
    (tmp_path / "s").write_bytes(SALT + b"\n")
    assert load_salt(tmp_path / "s") == SALT
    monkeypatch.setenv("PACE_SALT", "short")
    with pytest.raises(SystemExit):
        load_salt()


def test_rotating_writer(tmp_path):
    clock = FakeClock(3600 * 500 + 3590)  # 10 s before an hour boundary
    with RotatingJsonlWriter(tmp_path, "x", rotate_s=3600, clock=clock) as w:
        w.write({"a": 1})
        assert len(list(tmp_path.glob("*.part"))) == 1
        clock.t += 20
        w.write({"a": 2})
        w.write({"a": 3})
    files = sorted(tmp_path.glob("x-*.jsonl.gz"))
    assert len(files) == 2 and not list(tmp_path.glob("*.part"))
    assert [r["q"] for r in _read_all(tmp_path)] == [0, 1, 2]


def test_truncated_part_recovered(tmp_path):
    live, crash = tmp_path / "live", tmp_path / "crash"
    with RotatingJsonlWriter(live, "x", flush_every=1) as w:
        for i in range(5):
            w.write({"i": i})
        (part,) = live.glob("*.part")
        crash.mkdir()
        # what a crash leaves behind: sync-flushed data, no gzip trailer, a few bytes cut off
        (crash / part.name).write_bytes(part.read_bytes()[:-3])
    lines, truncated = read_jsonl_gz_tolerant(crash / part.name)
    assert truncated and len(lines) >= 4
    (fixed,) = finalize_stale_parts(crash, "x")
    assert not list(crash.glob("*.part"))
    assert [r["i"] for r in _read_all(crash)] == list(range(len(lines)))
    with gzip.open(fixed, "rt") as fh:  # a complete gzip file now
        assert fh.read().count("\n") == len(lines)


def test_resume_state_salt_guard(tmp_path):
    st = ResumeState(tmp_path / "s.json", salt_fingerprint(SALT))
    st.save("tok-1")
    assert ResumeState(tmp_path / "s.json", salt_fingerprint(SALT)).token == "tok-1"
    with pytest.raises(SystemExit):
        ResumeState(tmp_path / "s.json", salt_fingerprint(b"a-different-salt-123"))
    assert "tok-1" in (tmp_path / "s.json").read_text()
    assert SALT.decode() not in (tmp_path / "s.json").read_text()


def test_backoff():
    b = Backoff(1, 8)
    assert [b.next_delay() for _ in range(5)] == [1, 2, 4, 8, 8]
    b.reset()
    assert b.next_delay() == 1


# ------------------------------------------------------------------ wiki
def _change(i, user="203.0.113.7", domain="en.wikipedia.org"):
    return {
        "meta": {"id": f"uuid-{i}", "dt": f"2026-12-18T05:00:0{i}.000Z", "domain": domain},
        "timestamp": 1797570000 + i,
        "type": "edit",
        "namespace": 0,
        "wiki": "enwiki",
        "title": f"Page {i}",
        "user": user,
        "bot": False,
        "length": {"old": 100, "new": 100 + i},
        "comment": "fix typo",
    }


def _sse(i, change):
    return [f'id: [{{"offset":{i}}}]\n', "event: message\n", f"data: {json.dumps(change)}\n", "\n"]


def test_sse_parser():
    p = wiki.SseParser()
    lines = [":ok\n", "retry: 2000\n", "id: 7\n", 'data: {"a":\n', "data: 1}\n", "\n"]
    events = [e for e in (p.feed(x) for x in lines) if e]
    assert len(events) == 1
    assert events[0].data == '{"a":\n1}' and events[0].id == "7" and events[0].retry_ms == 2000


def test_wiki_transform_hashes_user_and_drops_canary():
    rec = wiki.transform(_change(1), SALT, 5)
    assert rec["user_h"] == salted_hash(SALT, "203.0.113.7") and "user" not in rec
    assert rec["len_new"] - rec["len_old"] == 1 and rec["wiki"] == "enwiki"
    assert wiki.transform(_change(1, domain="canary"), SALT, 5) is None


def test_wiki_record_resumes_with_last_event_id(tmp_path):
    calls = []

    def opener(url, ua, last_id, timeout):
        calls.append(last_id)
        if len(calls) == 1:
            for i in range(3):
                yield from _sse(i, _change(i))
            raise ConnectionError("dropped")
        for i in range(2, 5):  # server replays event 2 after resume
            yield from _sse(i, _change(i))

    n = wiki.record(
        tmp_path, "test@example.org", SALT, hours=1, clock=FakeClock(), sleep=lambda s: None,
        max_events=6, stream_opener=opener,
    )  # fmt: skip
    assert n == 6 and calls == [None, '[{"offset":2}]']
    recs = _read_all(tmp_path)
    assert [r["mid"] for r in recs] == ["uuid-0", "uuid-1", "uuid-2", "uuid-2", "uuid-3", "uuid-4"]
    assert "203.0.113.7" not in json.dumps(recs)
    assert json.loads((tmp_path / "recentchange.state.json").read_text())["token"]


def test_wiki_open_stream_sends_headers():
    seen = {}

    class H(BaseHTTPRequestHandler):
        def do_GET(self):
            seen["ua"] = self.headers.get("User-Agent")
            seen["last_id"] = self.headers.get("Last-Event-ID")
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            self.wfile.write("".join(_sse(1, _change(1))).encode())

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{srv.server_address[1]}/stream"
        lines = list(wiki.open_stream(url, wiki.user_agent("me@example.org"), "[1]", 5))
    finally:
        srv.shutdown()
        srv.server_close()
    assert "me@example.org" in seen["ua"] and seen["last_id"] == "[1]"
    assert any(x.startswith("data: ") for x in lines)


def test_wiki_requires_contact(monkeypatch):
    monkeypatch.delenv("PACE_UA_CONTACT", raising=False)
    with pytest.raises(SystemExit, match="contact"):
        wiki.main([])


# ------------------------------------------------------------------ bluesky
def _post(t_us, rkey, did=RAW_DID, text="hello #Flink and #flink #Streams", tags=None):
    facets = [{"features": [{"$type": "app.bsky.richtext.facet#mention", "did": RAW_DID2}]}]
    if tags is None:  # default post carries a facet tag plus a record tag
        facets.append({"features": [{"$type": "app.bsky.richtext.facet#tag", "tag": "Flink"}]})
    return {
        "did": did, "time_us": t_us, "kind": "commit",
        "commit": {"operation": "create", "collection": "app.bsky.feed.post", "rkey": rkey,
                   "record": {"text": text, "langs": ["en"], "facets": facets,
                              "tags": tags if tags is not None else ["streams"],
                              "createdAt": "2026-12-18T05:00:00Z"}},
    }  # fmt: skip


def _like(t_us, rkey, did=RAW_DID, subject_did=RAW_DID2):
    uri = f"at://{subject_did}/app.bsky.feed.post/3kpost"
    return {
        "did": did, "time_us": t_us, "kind": "commit",
        "commit": {"operation": "create", "collection": "app.bsky.feed.like", "rkey": rkey,
                   "record": {"subject": {"uri": uri, "cid": "x"},
                              "createdAt": "2026-12-18T05:00:00Z"}},
    }  # fmt: skip


def test_bsky_transform_never_emits_raw_dids():
    p = bsky.transform(_post(1, "r1"), SALT, 0)
    lk = bsky.transform(_like(2, "r2"), SALT, 0)
    blob = json.dumps([p, lk])
    assert RAW_DID not in blob and RAW_DID2 not in blob and "did:" not in blob
    assert p["tags"] == ["flink", "streams"] and p["c"] == "post"
    assert lk["s"] == f"{salted_hash(SALT, RAW_DID2)}/3kpost"
    assert lk["s_coll"] == "app.bsky.feed.post"
    assert bsky.transform({"kind": "identity", "did": RAW_DID}, SALT, 0) is None
    delete = _like(3, "r3")
    delete["commit"]["operation"] = "delete"
    assert bsky.transform(delete, SALT, 0) is None


def test_bsky_subscribe_url_rewinds_cursor():
    u = bsky.subscribe_url("wss://h/subscribe", 10_000_000)
    assert "wantedCollections=app.bsky.feed.post" in u and "cursor=8000000" in u
    assert "cursor" not in bsky.subscribe_url("wss://h/subscribe", None)


def test_bsky_record_reconnects_with_cursor(tmp_path):
    from websockets.asyncio.server import serve

    paths = []

    async def handler(ws):
        paths.append(ws.request.path)
        base = 10_000_000 * len(paths)
        for i in range(3):
            await ws.send(json.dumps(_like(base + i, f"r{len(paths)}{i}")))
        await ws.close()

    async def run():
        async with serve(handler, "127.0.0.1", 0) as srv:
            port = srv.sockets[0].getsockname()[1]
            return await bsky.record_async(
                tmp_path, SALT, hours=1, url=f"ws://127.0.0.1:{port}/subscribe",
                clock=FakeClock(), max_events=5, sleep=lambda s: asyncio.sleep(0),
            )  # fmt: skip

    n = asyncio.run(run())
    assert n == 5 and len(paths) == 2
    assert "cursor" not in paths[0] and "cursor=8000002" in paths[1]
    recs = _read_all(tmp_path)
    assert len(recs) == 5 and RAW_DID not in json.dumps(recs)


def test_wiki_replay_starts_at_since_and_stops_at_until(tmp_path):
    urls = []

    def opener(url, ua, last_id, timeout):
        urls.append(url)
        for i in range(8):
            yield from _sse(i, _change(i))

    since = 1_797_570_000_000  # 2026-12-18T05:00:00Z
    n = wiki.record(
        tmp_path, "test@example.org", SALT, hours=1, clock=FakeClock(), sleep=lambda s: None,
        stream_opener=opener, since_ms=since, until_ms=since + 4_000, past_until=3,
    )  # fmt: skip
    assert urls == [wiki.URL + "?since=2026-12-18T05:00:00Z"]
    assert n == 4  # events at 0..3 s kept; 4, 5, 6 s dropped, the third ends the replay
    recs = _read_all(tmp_path)
    assert max(wiki.event_ms(r) for r in recs) < since + 4_000
    assert wiki.event_ms({"dt": "2026-12-18T05:00:04.000Z"}) == since + 4_000


def test_bsky_replay_starts_at_cursor_and_stops_at_until(tmp_path):
    from websockets.asyncio.server import serve

    paths = []

    async def handler(ws):
        paths.append(ws.request.path)
        for i in range(10):
            await ws.send(json.dumps(_like(50_000_000 + i * 1_000_000, f"r{i}")))
        await ws.close()

    async def run():
        async with serve(handler, "127.0.0.1", 0) as srv:
            port = srv.sockets[0].getsockname()[1]
            return await bsky.record_async(
                tmp_path, SALT, hours=1, url=f"ws://127.0.0.1:{port}/subscribe",
                clock=FakeClock(), sleep=lambda s: asyncio.sleep(0),
                since_us=50_000_000, until_us=54_000_000,
            )  # fmt: skip

    n = asyncio.run(run())
    assert len(paths) == 1 and "cursor=48000000" in paths[0]  # 2 s rewind
    assert n == 4
