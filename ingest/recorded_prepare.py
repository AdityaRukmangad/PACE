"""W2/W3: recorded JSONL (from wiki_recorder / bsky_recorder) -> event-time-sorted trace.

Steps: read every finished ``*.jsonl.gz`` of the recording, drop duplicates caused by resume
(first copy in receive order wins), drop records the chosen key cannot use (counted by reason),
measure out-of-order arrival against exact receive order (file, ``q``), sort by event time with
receive order (then tag position) as tie-break, and write the common trace layout.

W2 (Wikimedia recentchange)                    W3 (Bluesky Jetstream)
  event time  meta.dt                            time_us (Jetstream receive time)
  key         wiki | wiki_title                  like_subject (likes) | hashtag (posts, one
                                                 event per distinct tag)
  f0          |len_new - len_old| (0 if absent)  post text length (0 for likes)
  f1          bot flag                           1 post / 0 like
  f2          namespace                          0
  f3          user hash (52-bit int, HLL input)  author DID hash (52-bit int, HLL input)
  text        edit comment                       post text (hashtag key only; local only, P0-1)
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb

from ingest.recorder_common import finalize_stale_parts
from ingest.trace_schema import write_trace_stream

PREPARE_VERSION = 1

W2_COLUMNS = {
    "rt": "BIGINT", "dt": "VARCHAR", "mid": "VARCHAR", "ts": "BIGINT", "type": "VARCHAR",
    "ns": "BIGINT", "wiki": "VARCHAR", "title": "VARCHAR", "user_h": "VARCHAR",
    "bot": "BOOLEAN", "len_old": "BIGINT", "len_new": "BIGINT", "comment": "VARCHAR",
    "q": "BIGINT",
}  # fmt: skip
W3_COLUMNS = {
    "rt": "BIGINT", "t_us": "BIGINT", "c": "VARCHAR", "did_h": "VARCHAR", "rkey": "VARCHAR",
    "ca": "VARCHAR", "s": "VARCHAR", "s_coll": "VARCHAR", "text": "VARCHAR",
    "langs": "VARCHAR[]", "tags": "VARCHAR[]", "q": "BIGINT",
}  # fmt: skip

KEYS = {"W2": ("wiki", "wiki_title"), "W3": ("like_subject", "hashtag")}
PREFIX = {"W2": "recentchange", "W3": "jetstream"}


def _hash53(col: str) -> str:
    return f"CAST(('0x' || substr({col}, 1, 13))::BIGINT AS DOUBLE)"


def _source_sql(wl: str, files: list[Path]) -> str:
    cols = W2_COLUMNS if wl == "W2" else W3_COLUMNS
    spec = ", ".join(f"{k}: '{v}'" for k, v in cols.items())
    flist = ", ".join(f"'{f}'" for f in files)
    dedup = "coalesce(mid, filename || ':' || q)" if wl == "W2" else "did_h, c, rkey"
    return f"""
        SELECT *, row_number() OVER (ORDER BY filename, q) AS recv
        FROM read_ndjson([{flist}], filename = true, columns = {{{spec}}})
        QUALIFY row_number() OVER (PARTITION BY {dedup} ORDER BY filename, q) = 1
    """


def _events_sql(wl: str, key: str) -> tuple[str, dict[str, str]]:
    """SELECT producing eventTime, key, f0..f3, text, recv for usable rows, plus drop rules
    (reason -> SQL condition on the deduplicated source, evaluated in order)."""
    if wl == "W2":
        drops = {
            "missing_event_time": "dt IS NULL",
            "missing_wiki": "wiki IS NULL",
            "missing_title": "title IS NULL" if key == "wiki_title" else "FALSE",
        }
        key_expr = "wiki" if key == "wiki" else "wiki || ':' || title"
        sel = f"""
            SELECT epoch_ms(CAST(dt AS TIMESTAMPTZ)) AS eventTime, {key_expr} AS key,
                   CAST(abs(coalesce(len_new, 0) - coalesce(len_old, 0)) AS DOUBLE) AS f0,
                   CAST(coalesce(bot, FALSE) AS DOUBLE) AS f1,
                   CAST(coalesce(ns, 0) AS DOUBLE) AS f2,
                   coalesce({_hash53('user_h')}, 0.0) AS f3,
                   comment AS text, recv, 0 AS sub
            FROM src WHERE drop_reason IS NULL
        """
        return sel, drops
    if key == "like_subject":
        drops = {
            "missing_event_time": "t_us IS NULL",
            "not_a_like": "c <> 'like'",
            "subject_not_a_post": "s IS NULL OR s_coll IS DISTINCT FROM 'app.bsky.feed.post'",
        }
        sel = f"""
            SELECT t_us // 1000 AS eventTime, s AS key, 0.0 AS f0, 0.0 AS f1, 0.0 AS f2,
                   {_hash53('did_h')} AS f3, CAST(NULL AS VARCHAR) AS text, recv, 0 AS sub
            FROM src WHERE drop_reason IS NULL
        """
        return sel, drops
    drops = {
        "missing_event_time": "t_us IS NULL",
        "not_a_post": "c <> 'post'",
        "post_without_tag": "tags IS NULL OR len(tags) = 0",
    }
    sel = f"""
        SELECT t_us // 1000 AS eventTime, unnest(tags) AS key,
               CAST(length(coalesce(text, '')) AS DOUBLE) AS f0, 1.0 AS f1, 0.0 AS f2,
               {_hash53('did_h')} AS f3, text, recv, generate_subscripts(tags, 1) AS sub
        FROM src WHERE drop_reason IS NULL
    """
    return sel, drops


def prepare(
    wl: str,
    raw_dir: Path,
    out_path: Path,
    key: str,
    memory_limit: str = "8GB",
    batch_rows: int = 1_000_000,
    finalize_parts: bool = False,
) -> dict:
    if wl not in KEYS or key not in KEYS[wl]:
        raise ValueError(f"{wl}: key must be one of {KEYS.get(wl)}")
    raw_dir = Path(raw_dir)
    if finalize_parts:
        finalize_stale_parts(raw_dir, PREFIX[wl])
    files = sorted(raw_dir.glob(f"{PREFIX[wl]}-*.jsonl.gz"))
    if not files:
        raise ValueError(f"no finished {PREFIX[wl]}-*.jsonl.gz files in {raw_dir}")
    skipped_parts = sorted(p.name for p in raw_dir.glob(f"{PREFIX[wl]}-*.jsonl.gz.part"))

    con = duckdb.connect()
    con.sql(f"SET memory_limit = '{memory_limit}'")
    rows_raw = con.sql(
        "SELECT count(*) FROM read_ndjson(["
        + ", ".join(f"'{f}'" for f in files)
        + "], columns = {q: 'BIGINT'})"
    ).fetchall()[0][0]
    sel, drops = _events_sql(wl, key)
    reason = "CASE " + " ".join(f"WHEN {c} THEN '{r}'" for r, c in drops.items()) + " END"
    con.sql(f"CREATE TEMP TABLE dedup AS {_source_sql(wl, files)}")
    con.sql(f"CREATE TEMP VIEW src AS SELECT *, {reason} AS drop_reason FROM dedup")
    rows_dedup = con.sql("SELECT count(*) FROM dedup").fetchall()[0][0]
    by_reason = dict(
        con.sql(
            "SELECT drop_reason, count(*) FROM src WHERE drop_reason IS NOT NULL GROUP BY 1"
        ).fetchall()
    )
    con.sql(f"CREATE TEMP TABLE events AS {sel}")
    n_rows, late, q50, q99, mx = con.sql("""
        WITH t AS (SELECT eventTime, max(eventTime) OVER (ORDER BY recv
                     ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS prev_max FROM events),
             l AS (SELECT CASE WHEN eventTime < prev_max
                               THEN (prev_max - eventTime) / 1000.0 END AS late_s FROM t)
        SELECT count(*), count(late_s), quantile_cont(late_s, 0.5),
               quantile_cont(late_s, 0.99), max(late_s)
        FROM l
        """).fetchall()[0]  # fmt: skip
    meta = {
        "workload": wl,
        "synthetic": False,
        "source": "Wikimedia EventStreams recentchange" if wl == "W2" else "Bluesky Jetstream",
        "prepare": "ingest.recorded_prepare",
        "prepare_version": PREPARE_VERSION,
        "key": key,
        "input_files": [f.name for f in files],
        "skipped_part_files": skipped_parts,
        "rows_in": rows_raw,
        "duplicates_removed": rows_raw - rows_dedup,
        "dropped": {r: by_reason.get(r, 0) for r in drops},
        "dropped_total_share": (sum(by_reason.values()) / rows_dedup) if rows_dedup else 0.0,
        "out_of_order": {
            "basis": "exact receive order (file, q)",
            "fraction": late / n_rows if n_rows else 0.0,
            "lateness_s_p50": q50,
            "lateness_s_p99": q99,
            "lateness_s_max": mx,
        },
    }
    reader = con.sql(
        "SELECT eventTime, key, f0, f1, f2, f3, text FROM events ORDER BY eventTime, recv, sub"
    ).to_arrow_reader(batch_rows)
    meta["n_events"] = write_trace_stream(reader, out_path, meta, wl)
    return meta


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Prepare W2/W3 traces from recordings")
    p.add_argument("wl", choices=sorted(KEYS))
    p.add_argument("raw_dir", type=Path)
    p.add_argument("--key", help="W2: wiki | wiki_title; W3: like_subject | hashtag")
    p.add_argument("--out", type=Path)
    p.add_argument("--memory-limit", default="8GB")
    p.add_argument(
        "--finalize-parts",
        action="store_true",
        help="recover .part files first (only when no recorder is running)",
    )
    a = p.parse_args(argv)
    key = a.key or KEYS[a.wl][0]
    out = a.out or Path(f"data/traces/{a.wl.lower()}_{key}.parquet")
    meta = prepare(a.wl, a.raw_dir, out, key, a.memory_limit, finalize_parts=a.finalize_parts)
    print(
        f"wrote {out}: {meta['n_events']} events; duplicates {meta['duplicates_removed']}; "
        f"dropped {meta['dropped_total_share']:.2%}; out-of-order "
        f"{meta['out_of_order']['fraction']:.3%}"
    )


if __name__ == "__main__":
    main()
