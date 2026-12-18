"""W2 recorder: Wikimedia EventStreams ``recentchange`` (SSE) -> rotating gzip JSONL (TASKS T0.3).

Record once, replay many times (CLAUDE.md rule 7). Sends a descriptive User-Agent with a contact
address, as Wikimedia's User-Agent policy asks, and resumes after disconnects with
``Last-Event-ID`` so no events are skipped (duplicates are removed by the prepare step).
User names are salted-hashed at record time (decisions P0-4): anonymous editors appear as IPs.
Canary events (``meta.domain == "canary"``) are dropped.

Run on an always-on machine, e.g. for 7 days:
    PACE_UA_CONTACT=you@example.org uv run python -m ingest.wiki_recorder \\
        --salt-file ~/.pace_salt --hours 168 --out data/raw/wiki
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import time
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass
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

URL = "https://stream.wikimedia.org/v2/stream/recentchange"
PREFIX = "recentchange"
VERSION = "0.1"
log = logging.getLogger("wiki_recorder")


@dataclass
class SseEvent:
    id: str | None
    event: str
    data: str
    retry_ms: int | None = None


class SseParser:
    """Line-based Server-Sent Events parser (WHATWG HTML §9.2.6, the subset EventStreams uses)."""

    def __init__(self) -> None:
        self._data: list[str] = []
        self._event = "message"
        self._id: str | None = None
        self._retry: int | None = None

    def feed(self, line: str) -> SseEvent | None:
        line = line.rstrip("\r\n")
        if line == "":
            if not self._data:
                self._event, self._retry = "message", None
                return None
            ev = SseEvent(self._id, self._event, "\n".join(self._data), self._retry)
            self._data, self._event, self._retry = [], "message", None
            return ev
        if line.startswith(":"):
            return None
        field, _, value = line.partition(":")
        value = value[1:] if value.startswith(" ") else value
        if field == "data":
            self._data.append(value)
        elif field == "event":
            self._event = value
        elif field == "id":
            self._id = value  # persists across events, as in the spec
        elif field == "retry" and value.isdigit():
            self._retry = int(value)
        return None


def user_agent(contact: str) -> str:
    return f"PACE-stream-recorder/{VERSION} (academic research; contact: {contact}) python-urllib"


def open_stream(url: str, ua: str, last_id: str | None, timeout_s: float) -> Iterator[str]:
    headers = {"User-Agent": ua, "Accept": "text/event-stream"}
    if last_id:
        headers["Last-Event-ID"] = last_id
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        for raw in resp:
            yield raw.decode("utf-8", errors="replace")


def replay_url(url: str, since_ms: int) -> str:
    ts = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(since_ms / 1000))
    return f"{url}{'&' if '?' in url else '?'}since={ts}"


def event_ms(rec: dict) -> int:
    """Event time of a transformed record (meta.dt, ISO 8601) in ms; -1 when missing."""
    dt = rec.get("dt")
    if not dt:
        return -1
    from datetime import datetime

    return int(datetime.fromisoformat(dt.replace("Z", "+00:00")).timestamp() * 1000)


def transform(change: dict, salt: bytes, received_ms: int) -> dict | None:
    """Keep only the fields W2 needs; hash the user name. None for canary/irrelevant events."""
    meta = change.get("meta") or {}
    if meta.get("domain") == "canary":
        return None
    length = change.get("length") or {}
    user = change.get("user")
    return {
        "rt": received_ms,
        "dt": meta.get("dt"),
        "mid": meta.get("id"),
        "ts": change.get("timestamp"),
        "type": change.get("type"),
        "ns": change.get("namespace"),
        "wiki": change.get("wiki"),
        "title": change.get("title"),
        "user_h": salted_hash(salt, user) if user is not None else None,
        "bot": bool(change.get("bot", False)),
        "len_old": length.get("old"),
        "len_new": length.get("new"),
        "comment": change.get("comment"),
    }


def record(
    out_dir: Path,
    contact: str,
    salt: bytes,
    hours: float,
    url: str = URL,
    read_timeout_s: float = 60.0,
    rotate_s: int = 3600,
    clock: Callable[[], float] = time.time,
    sleep: Callable[[float], None] = time.sleep,
    max_events: int | None = None,
    stream_opener: Callable[..., Iterator[str]] = open_stream,
    since_ms: int | None = None,
    until_ms: int | None = None,
    past_until: int = 3000,
) -> int:
    """Record until ``hours`` elapse (or ``max_events``, for tests). Returns events written.

    Replay: with ``since_ms`` the stream starts at that event time (EventStreams ``since``;
    only when there is no resume token). The stream merges per-datacentre topics that are not
    in time order, so records at or after ``until_ms`` are dropped and recording stops after
    ``past_until`` such records in a row (the replay has caught up with the present).
    ``hours`` then only bounds the wall-clock run time."""
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    finalize_stale_parts(out_dir, PREFIX)
    state = ResumeState(out_dir / f"{PREFIX}.state.json", salt_fingerprint(salt))
    ua = user_agent(contact)
    deadline = clock() + hours * 3600
    backoff = Backoff()
    n = 0
    reached = False
    late = 0
    with RotatingJsonlWriter(out_dir, PREFIX, rotate_s=rotate_s, clock=clock) as out:
        while not reached and clock() < deadline and (max_events is None or n < max_events):
            parser = SseParser()
            src = url if (since_ms is None or state.token) else replay_url(url, since_ms)
            try:
                for line in stream_opener(src, ua, state.token, read_timeout_s):
                    ev = parser.feed(line)
                    if ev is None:
                        continue
                    if ev.retry_ms is not None:
                        backoff.base = max(0.1, ev.retry_ms / 1000)
                    if ev.event != "message" or not ev.data:
                        continue
                    rec = transform(json.loads(ev.data), salt, int(clock() * 1000))
                    if until_ms is not None and rec is not None:
                        if event_ms(rec) >= until_ms:
                            late += 1
                            if late >= past_until:
                                reached = True
                                break
                            rec = None
                        else:
                            late = 0
                    if ev.id:
                        state.token = ev.id
                    if rec is not None:
                        out.write(rec)
                        n += 1
                        if n % 1000 == 0:  # data is flushed before the token that covers it
                            out.flush()
                            state.save(state.token)
                    backoff.reset()
                    if clock() >= deadline or (max_events is not None and n >= max_events):
                        break
                else:
                    log.warning("stream ended; reconnecting")
            except Exception as e:  # network errors, timeouts, bad JSON lines
                log.warning("stream error: %s", e)
            out.flush()
            state.save(state.token)
            if not reached and clock() < deadline and (max_events is None or n < max_events):
                sleep(backoff.next_delay())
    return n


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Record Wikimedia recentchange (W2)")
    p.add_argument("--out", type=Path, default=Path("data/raw/wiki"))
    p.add_argument("--hours", type=float, default=168.0)
    p.add_argument("--contact", default=os.environ.get("PACE_UA_CONTACT"))
    p.add_argument("--salt-file", type=Path)
    p.add_argument("--url", default=URL)
    p.add_argument(
        "--replay-last",
        type=float,
        metavar="H",
        help="replay the last H hours (ending 10 min ago) instead of recording live",
    )
    p.add_argument(
        "--replay-from",
        metavar="ISO",
        help="replay a past window starting at this UTC time (with --replay-hours)",
    )
    p.add_argument("--replay-hours", type=float, default=24.0)
    a = p.parse_args(argv)
    if not a.contact:
        raise SystemExit("a contact (email or URL) is required: --contact or $PACE_UA_CONTACT")
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    kw = {}
    if a.replay_from:
        from datetime import datetime

        t0 = datetime.fromisoformat(a.replay_from.replace("Z", "+00:00")).timestamp()
        kw = dict(since_ms=int(t0 * 1000), until_ms=int((t0 + a.replay_hours * 3600) * 1000))
    elif a.replay_last:
        until = int((time.time() - 600) * 1000)
        kw = dict(since_ms=until - int(a.replay_last * 3600_000), until_ms=until)
        log.info("replaying %s .. %s", *(time.strftime("%Y-%m-%dT%H:%M:%SZ",
                 time.gmtime(t / 1000)) for t in (kw["since_ms"], until)))  # fmt: skip
    n = record(a.out, a.contact, load_salt(a.salt_file), a.hours, url=a.url, **kw)
    log.info("recorded %d events", n)


if __name__ == "__main__":
    main()
