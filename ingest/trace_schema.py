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
