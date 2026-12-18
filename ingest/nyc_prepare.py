"""W1: NYC TLC HVFHV monthly Parquet files -> one event-time-sorted trace (TASKS T0.2, spec §8).

Event time is ``pickup_datetime``. TLC timestamps are naive New York local time; they are
converted to UTC epoch ms (DST-aware, via DuckDB ICU). Columns:

    key  zone (PULocationID) | od ("PU-DO") | zone_hour ("PU@HH", local hour)   [Gate G0 candidates]
    f0   base_passenger_fare in integer cents (exact sums, decisions P0-5)
    f1   driver_pay in integer cents
    f2   trip_miles (t-digest input)
    f3   DOLocationID (HLL input)

Rows are dropped, with the first matching reason logged, if the pickup time is missing or outside
the month named in the file name, either zone is outside 1..263 (264/265 are "Unknown" and
"Outside of NYC", decisions P0-3), or fare, driver pay or miles are missing or negative.
Ties in pickup time are broken by (source file, row number in file), so output is deterministic.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import re
from pathlib import Path

import duckdb
import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq

from ingest.trace_schema import TRACE_SCHEMA, WORKLOAD_IDS, schema_with_metadata

PREPARE_VERSION = 1
TZ = "America/New_York"
VALID_ZONES = (1, 263)
KEY_EXPR = {
    "zone": "CAST(PULocationID AS VARCHAR)",
    "od": "CAST(PULocationID AS VARCHAR) || '-' || CAST(DOLocationID AS VARCHAR)",
    "zone_hour": (
        "CAST(PULocationID AS VARCHAR) || '@' "
        "|| lpad(CAST(hour(pickup_datetime) AS VARCHAR), 2, '0')"
    ),
}
DROP_RULES = [  # (reason, SQL condition), first match wins
    ("null_pickup", "pickup_datetime IS NULL"),
    (
        "outside_file_month",
        "m_start IS NOT NULL AND (pickup_datetime < m_start OR pickup_datetime >= m_end)",
    ),
    ("invalid_pu_zone", "PULocationID IS NULL OR PULocationID NOT BETWEEN {lo} AND {hi}"),
    ("invalid_do_zone", "DOLocationID IS NULL OR DOLocationID NOT BETWEEN {lo} AND {hi}"),
    ("invalid_fare", "base_passenger_fare IS NULL OR base_passenger_fare < 0"),
    ("invalid_driver_pay", "driver_pay IS NULL OR driver_pay < 0"),
    ("invalid_trip_miles", "trip_miles IS NULL OR trip_miles < 0"),
]
_MONTH_RE = re.compile(r"(\d{4})-(\d{2})")


def _file_months(files: list[Path]) -> list[tuple[str, dt.datetime | None, dt.datetime | None]]:
    out = []
    for f in files:
        m = _MONTH_RE.search(f.name)
        if not m:
            out.append((str(f), None, None))
            continue
        y, mo = int(m.group(1)), int(m.group(2))
        start = dt.datetime(y, mo, 1)
        end = dt.datetime(y + (mo == 12), mo % 12 + 1, 1)
        out.append((str(f), start, end))
    return out


def _connect(memory_limit: str, temp_dir: Path | None) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.sql(f"SET memory_limit = '{memory_limit}'")
    con.sql("SET preserve_insertion_order = true")
    if temp_dir:
        temp_dir.mkdir(parents=True, exist_ok=True)
        con.sql(f"SET temp_directory = '{temp_dir}'")
    return con


def _register_inputs(con: duckdb.DuckDBPyConnection, files: list[Path]) -> None:
    months = _file_months(files)
    fm = pa.table(
        {
            "_file": pa.array([m[0] for m in months], pa.string()),
            "m_start": pa.array([m[1] for m in months], pa.timestamp("us")),
            "m_end": pa.array([m[2] for m in months], pa.timestamp("us")),
        }
    )
    con.register("file_months_src", fm)
    con.sql("CREATE TEMP TABLE file_months AS SELECT * FROM file_months_src")
    con.unregister("file_months_src")
    reason = (
        "CASE "
        + " ".join(
            f"WHEN {cond.format(lo=VALID_ZONES[0], hi=VALID_ZONES[1])} THEN '{name}'"
            for name, cond in DROP_RULES
        )
        + " END"
    )
    file_list = ", ".join(f"'{f}'" for f in files)
    con.sql(f"""
        CREATE TEMP VIEW classified AS
        SELECT r.*, fm.m_start, fm.m_end, {reason} AS drop_reason
        FROM read_parquet([{file_list}], filename = true, file_row_number = true,
                          union_by_name = true) r
        LEFT JOIN file_months fm ON fm._file = r.filename
        """)


def _out_of_order(con: duckdb.DuckDBPyConnection) -> dict:
    """Fraction of kept rows whose pickup precedes an earlier row of the same file (file order is
    the only arrival-order proxy for TLC data), and lateness quantiles of those rows."""
    row = con.sql("""
        WITH t AS (
          SELECT pickup_datetime AS ts,
                 max(pickup_datetime) OVER (PARTITION BY filename ORDER BY file_row_number
                   ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING) AS prev_max
          FROM classified WHERE drop_reason IS NULL)
        SELECT count(*) AS n,
               count(*) FILTER (WHERE ts < prev_max) AS late,
               quantile_cont(epoch(prev_max - ts), [0.5, 0.99]) FILTER (WHERE ts < prev_max),
               max(epoch(prev_max - ts)) FILTER (WHERE ts < prev_max)
        FROM t
        """).fetchall()[0]
    n, late, q, mx = row
    return {
        "basis": "source file row order (TLC files are not arrival-ordered; indicative only)",
        "fraction": (late / n) if n else 0.0,
        "lateness_s_p50": q[0] if q else None,
        "lateness_s_p99": q[1] if q else None,
        "lateness_s_max": mx,
    }


def prepare(
    raw_files: list[Path],
    out_path: Path,
    key: str = "zone",
    memory_limit: str = "8GB",
    temp_dir: Path | None = None,
    batch_rows: int = 1_000_000,
) -> dict:
    """Write the W1 trace to ``out_path`` and ``<out>.meta.json``; returns the metadata."""
    if key not in KEY_EXPR:
        raise ValueError(f"key must be one of {sorted(KEY_EXPR)}")
    files = sorted(Path(f).resolve() for f in raw_files)
    if not files:
        raise ValueError("no input files")
    con = _connect(memory_limit, temp_dir)
    _register_inputs(con, files)

    counts = dict(
        con.sql(
            "SELECT coalesce(drop_reason, 'kept'), count(*) FROM classified GROUP BY 1"
        ).fetchall()
    )
    total = sum(counts.values())
    dropped = {r: counts.get(r, 0) for r, _ in DROP_RULES}
    ooo = _out_of_order(con)

    meta = {
        "workload": "W1",
        "synthetic": False,
        "source": "NYC TLC High Volume FHV trip records",
        "prepare": "ingest.nyc_prepare",
        "prepare_version": PREPARE_VERSION,
        "key": key,
        "event_time": f"pickup_datetime, local {TZ} converted to UTC epoch ms",
        "columns": {
            "f0": "base_passenger_fare (cents)",
            "f1": "driver_pay (cents)",
            "f2": "trip_miles",
            "f3": "DOLocationID",
        },
        "input_files": [{"name": f.name, "bytes": f.stat().st_size} for f in files],
        "rows_in": total,
        "dropped": dropped,
        "dropped_share": {r: (c / total if total else 0.0) for r, c in dropped.items()},
        "dropped_total_share": (sum(dropped.values()) / total) if total else 0.0,
        "out_of_order": ooo,
    }

    query = f"""
        SELECT epoch_ms(timezone('{TZ}', pickup_datetime)) AS eventTime,
               {KEY_EXPR[key]} AS key,
               CAST(round(base_passenger_fare * 100) AS DOUBLE) AS f0,
               CAST(round(driver_pay * 100) AS DOUBLE) AS f1,
               CAST(trip_miles AS DOUBLE) AS f2,
               CAST(DOLocationID AS DOUBLE) AS f3
        FROM classified
        WHERE drop_reason IS NULL
        ORDER BY eventTime, filename, file_row_number
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".parquet.tmp")
    n = 0
    reader = con.sql(query).to_arrow_reader(batch_rows)
    with pq.ParquetWriter(tmp, schema_with_metadata(meta), compression="zstd") as w:
        for batch in reader:
            m = batch.num_rows
            table = pa.table(
                {
                    "id": pa.array(np.arange(n, n + m, dtype=np.int64)),
                    "eventTime": batch.column("eventTime").cast(pa.int64()),
                    "key": batch.column("key"),
                    "f0": batch.column("f0"),
                    "f1": batch.column("f1"),
                    "f2": batch.column("f2"),
                    "f3": batch.column("f3"),
                    "text": pa.nulls(m, pa.string()),
                    "wl": pa.array(np.full(m, WORKLOAD_IDS["W1"], dtype=np.int32)),
                }
            )
            w.write_table(table.cast(TRACE_SCHEMA).replace_schema_metadata(w.schema.metadata))
            n += m
    tmp.replace(out_path)
    meta["n_events"] = n
    out_path.with_suffix(".meta.json").write_text(json.dumps(meta, indent=2, sort_keys=True))
    return meta


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description="Prepare the W1 (NYC HVFHV) trace")
    p.add_argument("inputs", nargs="+", type=Path, help="fhvhv_tripdata_YYYY-MM.parquet files")
    p.add_argument("--key", choices=sorted(KEY_EXPR), default="zone")
    p.add_argument("--out", type=Path, help="default data/traces/w1_nyc_<key>.parquet")
    p.add_argument("--memory-limit", default="8GB")
    p.add_argument("--temp-dir", type=Path, default=Path("data/tmp/duckdb"))
    a = p.parse_args(argv)
    out = a.out or Path(f"data/traces/w1_nyc_{a.key}.parquet")
    meta = prepare(a.inputs, out, a.key, a.memory_limit, a.temp_dir)
    print(
        f"wrote {out}: {meta['n_events']} events, dropped {meta['dropped_total_share']:.3%} "
        f"of {meta['rows_in']}; out-of-order {meta['out_of_order']['fraction']:.3%}"
    )


if __name__ == "__main__":
    main()
