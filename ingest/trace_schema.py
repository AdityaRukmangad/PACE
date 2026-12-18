"""Common on-disk layout for every prepared trace (W1-W4).

Traces are event-time-sorted Parquet files. Columns mirror the Avro ``Event`` (spec §12.1), with
the ``f`` array flattened into ``f0..f3`` so DuckDB reference queries and the replay producer can
read them without list handling. The producer maps ``f0..f3`` back to ``Event.f``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pyarrow as pa

WORKLOAD_IDS = {"W1": 1, "W2": 2, "W3": 3, "W4": 4}

TRACE_SCHEMA = pa.schema(
    [
        pa.field("id", pa.int64(), nullable=False),
        pa.field("eventTime", pa.int64(), nullable=False),  # epoch milliseconds, UTC
        pa.field("key", pa.string(), nullable=False),
        pa.field("f0", pa.float64(), nullable=False),
        pa.field("f1", pa.float64(), nullable=False),
        pa.field("f2", pa.float64(), nullable=False),
        pa.field("f3", pa.float64(), nullable=False),
        pa.field("text", pa.string(), nullable=True),
        pa.field("wl", pa.int32(), nullable=False),
    ]
)


def schema_with_metadata(meta: dict[str, Any]) -> pa.Schema:
    """Attach run metadata (JSON) to the Parquet schema so the file is self-describing."""
    return TRACE_SCHEMA.with_metadata({b"pace.meta": json.dumps(meta, sort_keys=True).encode()})


def read_meta(path: str | Path) -> dict[str, Any]:
    import pyarrow.parquet as pq

    raw = pq.read_schema(path).metadata or {}
    return json.loads(raw.get(b"pace.meta", b"{}"))


def write_trace_stream(batches, out_path: Path, meta: dict[str, Any], wl: str) -> int:
    """Write record batches holding eventTime, key, f0..f3 and optionally text, already in
    event-time order, as a trace with ids 0..n-1. Writes ``<out>.meta.json`` with ``n_events``.
    Returns the number of events."""
    import numpy as np
    import pyarrow.parquet as pq

    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_path.with_suffix(".parquet.tmp")
    schema = schema_with_metadata(meta)
    n = 0
    with pq.ParquetWriter(tmp, schema, compression="zstd") as w:
        for batch in batches:
            m = batch.num_rows
            names = batch.schema.names
            cols = {
                "id": pa.array(np.arange(n, n + m, dtype=np.int64)),
                "eventTime": batch.column("eventTime"),
                "key": batch.column("key"),
                **{f: batch.column(f) for f in ("f0", "f1", "f2", "f3")},
                "text": batch.column("text") if "text" in names else pa.nulls(m, pa.string()),
                "wl": pa.array(np.full(m, WORKLOAD_IDS[wl], dtype=np.int32)),
            }
            w.write_table(
                pa.table(cols).cast(TRACE_SCHEMA).replace_schema_metadata(schema.metadata)
            )
            n += m
    tmp.replace(out_path)
    full = dict(meta, n_events=n)
    out_path.with_suffix(".meta.json").write_text(
        json.dumps(full, indent=2, sort_keys=True), encoding="utf-8"
    )
    return n
