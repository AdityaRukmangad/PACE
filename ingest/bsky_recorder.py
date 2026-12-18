"""W3 recorder: Bluesky Jetstream (WebSocket) posts and likes -> rotating gzip JSONL (TASKS T0.3).

Privacy (CLAUDE.md rule 6): every DID is salted-hashed before anything is written, including the
author DID embedded in a like's subject URI (``at://<did>/app.bsky.feed.post/<rkey>``). Post text
is kept only in local recordings/traces under ``data/`` (decisions P0-1) because the W3 operator's
per-record cost depends on it; it never enters results. Mentions and facets other than hashtags are
not stored.

Only ``commit`` events with ``operation == "create"`` are kept. Event time downstream is Jetstream's
``time_us`` (server receive time); the client-supplied ``createdAt`` is kept for lag statistics.
On reconnect the cursor rewinds 2 s so nothing is missed; duplicates are removed when preparing.

Run on an always-on machine, e.g. for 48 h:
    uv run python -m ingest.bsky_recorder --salt-file ~/.pace_salt --hours 48 --out data/raw/bsky
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import time
import urllib.parse
from collections.abc import Callable
from pathlib import Path

from ingest.recorder_common import (
    Backoff,
    ResumeState,
    RotatingJsonlWriter,
    finalize_stale_parts,
    load_salt,
    salt_fingerprint,
    salted_hash,
)

URL = "wss://jetstream2.us-east.bsky.network/subscribe"
PREFIX = "jetstream"
COLLECTIONS = {"app.bsky.feed.post": "post", "app.bsky.feed.like": "like"}
REWIND_US = 2_000_000
VERSION = "0.1"
log = logging.getLogger("bsky_recorder")


def subscribe_url(base: str, cursor_us: int | None) -> str:
    params = [("wantedCollections", c) for c in COLLECTIONS]
    if cursor_us is not None:
        params.append(("cursor", str(max(0, cursor_us - REWIND_US))))
    return base + "?" + urllib.parse.urlencode(params)


def hash_at_uri(salt: bytes, uri: str) -> tuple[str | None, str | None]:
    """``at://<did>/<collection>/<rkey>`` -> ("<did-hash>/<rkey>", collection). The raw DID is
    never returned."""
    if not isinstance(uri, str) or not uri.startswith("at://"):
        return None, None
    parts = uri[5:].split("/")
    if len(parts) != 3 or not parts[0]:
        return None, None
    did, coll, rkey = parts
    return f"{salted_hash(salt, did)}/{rkey}", coll


def post_tags(record: dict) -> list[str]:
    """Hashtags from rich-text facets and the record's own ``tags`` field, lowercased, in order."""
    seen: list[str] = []
    for facet in record.get("facets") or []:
        for feat in facet.get("features") or []:
            if feat.get("$type") == "app.bsky.richtext.facet#tag" and feat.get("tag"):
                seen.append(str(feat["tag"]))
    seen.extend(str(t) for t in (record.get("tags") or []) if t)
    out: list[str] = []
    for t in seen:
        t = t.lstrip("#").lower()
        if t and t not in out:
            out.append(t)
    return out


def transform(msg: dict, salt: bytes, received_ms: int) -> dict | None:
    if msg.get("kind") != "commit":
        return None
    commit = msg.get("commit") or {}
    kind = COLLECTIONS.get(commit.get("collection"))
    if commit.get("operation") != "create" or kind is None or not msg.get("did"):
        return None
    record = commit.get("record") or {}
    out = {
        "rt": received_ms,
        "t_us": msg.get("time_us"),
        "c": kind,
        "did_h": salted_hash(salt, msg["did"]),
        "rkey": commit.get("rkey"),
        "ca": record.get("createdAt"),
    }
    if kind == "like":
        subject, subject_coll = hash_at_uri(salt, (record.get("subject") or {}).get("uri"))
        out["s"] = subject
        out["s_coll"] = subject_coll
    else:
        out["text"] = record.get("text") or ""
        out["langs"] = record.get("langs") or []
        out["tags"] = post_tags(record)
    return out


async def record_async(
    out_dir: Path,
    salt: bytes,
    hours: float,
    url: str = URL,
    rotate_s: int = 3600,
    clock: Callable[[], float] = time.time,
    max_events: int | None = None,
    open_timeout_s: float = 30.0,
    sleep: Callable[[float], object] = asyncio.sleep,
    since_us: int | None = None,
    until_us: int | None = None,
) -> int:
    """Replay: with ``since_us`` (and no resume token) the subscription starts at that cursor;
    recording stops at the first message with ``time_us >= until_us``."""
    from websockets.asyncio.client import connect

    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    finalize_stale_parts(out_dir, PREFIX)
    state = ResumeState(out_dir / f"{PREFIX}.state.json", salt_fingerprint(salt))
    cursor = int(state.token) if state.token else since_us
    deadline = clock() + hours * 3600
    backoff = Backoff()
    n = 0

    def done() -> bool:
        if until_us is not None and cursor is not None and cursor >= until_us:
            return True
        return clock() >= deadline or (max_events is not None and n >= max_events)

    with RotatingJsonlWriter(out_dir, PREFIX, rotate_s=rotate_s, clock=clock) as out:
        while not done():
            try:
                async with connect(
                    subscribe_url(url, cursor),
                    user_agent_header=f"PACE-stream-recorder/{VERSION} (academic research)",
                    max_size=2**22,
                    open_timeout=open_timeout_s,
                ) as ws:
                    async for raw in ws:
                        msg = json.loads(raw)
                        if isinstance(msg.get("time_us"), int):
                            cursor = msg["time_us"]
                        if done():
                            break
                        rec = transform(msg, salt, int(clock() * 1000))
                        if rec is not None:
                            out.write(rec)
                            n += 1
                            if n % 1000 == 0:
                                out.flush()
                                state.save(str(cursor))
                        backoff.reset()
                        if done():
                            break
            except Exception as e:  # connection drops, handshake failures, bad frames
                log.warning("stream error: %s", e)
            out.flush()
            if cursor is not None:
                state.save(str(cursor))
            if not done():
                await sleep(backoff.next_delay())
    return n


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Record Bluesky Jetstream posts and likes (W3)")
    p.add_argument("--out", type=Path, default=Path("data/raw/bsky"))
    p.add_argument("--hours", type=float, default=48.0)
    p.add_argument("--salt-file", type=Path)
    p.add_argument("--url", default=URL)
    p.add_argument(
        "--replay-last",
        type=float,
        metavar="H",
        help="replay the last H hours (ending 10 min ago) from the Jetstream cursor",
    )
    p.add_argument(
        "--replay-from",
        metavar="ISO",
        help="replay a past window starting at this UTC time (with --replay-hours)",
    )
    p.add_argument("--replay-hours", type=float, default=24.0)
    a = p.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    kw = {}
    if a.replay_from:
        from datetime import datetime

        t0 = datetime.fromisoformat(a.replay_from.replace("Z", "+00:00")).timestamp()
        kw = dict(since_us=int(t0 * 1e6), until_us=int((t0 + a.replay_hours * 3600) * 1e6))
    elif a.replay_last:
        until = int((time.time() - 600) * 1e6)
        kw = dict(since_us=until - int(a.replay_last * 3600e6), until_us=until)
    n = asyncio.run(record_async(a.out, load_salt(a.salt_file), a.hours, url=a.url, **kw))
    log.info("recorded %d events", n)


if __name__ == "__main__":
    main()
