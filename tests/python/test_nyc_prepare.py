import datetime as dt
import json

import numpy as np
import pyarrow as pa
import pyarrow.parquet as pq
import pytest

from ingest.nyc_prepare import main, prepare
from ingest.trace_schema import read_meta

T = dt.datetime


def _write(path, rows):
    cols = list(zip(*rows, strict=True))
    pq.write_table(
        pa.table(
            {
                "hvfhs_license_num": pa.array(["HV0003"] * len(rows)),
                "pickup_datetime": pa.array(cols[0], pa.timestamp("us")),
                "PULocationID": pa.array(cols[1], pa.int64()),
                "DOLocationID": pa.array(cols[2], pa.int64()),
                "base_passenger_fare": pa.array(cols[3], pa.float64()),
                "driver_pay": pa.array(cols[4], pa.float64()),
                "trip_miles": pa.array(cols[5], pa.float64()),
            }
        ),
        path,
    )


@pytest.fixture
def raw(tmp_path):
    jan = tmp_path / "fhvhv_tripdata_2026-01.parquet"
    feb = tmp_path / "fhvhv_tripdata_2026-02.parquet"
    _write(
        jan,
        [
            (T(2026, 1, 5, 8, 0, 2), 138, 230, 45.10, 30.33, 9.5),  # kept, out of order in file
            (T(2026, 1, 5, 8, 0, 1), 132, 1, 70.07, 50.01, 17.2),  # kept
            (T(2026, 1, 31, 23, 59, 59), 161, 237, 12.0, 9.0, 1.1),  # kept, tie with feb row
            (T(2026, 2, 1, 0, 0, 5), 161, 237, 12.0, 9.0, 1.1),  # outside_file_month
            (None, 161, 237, 12.0, 9.0, 1.1),  # null_pickup
            (T(2026, 1, 6, 9, 0, 0), 264, 237, 12.0, 9.0, 1.1),  # invalid_pu_zone
            (T(2026, 1, 6, 9, 0, 0), 161, 265, 12.0, 9.0, 1.1),  # invalid_do_zone
            (T(2026, 1, 6, 9, 0, 0), 161, 237, -3.0, 9.0, 1.1),  # invalid_fare
            (T(2026, 1, 6, 9, 0, 0), 161, 237, 3.0, None, 1.1),  # invalid_driver_pay
            (T(2026, 1, 6, 9, 0, 0), 161, 237, 3.0, 2.0, -1.0),  # invalid_trip_miles
        ],
    )
    _write(
        feb,
        [
            (T(2026, 2, 3, 17, 30), 236, 237, 20.0, 15.0, 2.0),
            (T(2026, 1, 31, 23, 59, 59), 1, 2, 99.99, 80.0, 20.0),  # outside month (Jan in Feb)
        ],
    )
    return [feb, jan]  # unsorted on purpose


def test_drops_logged_by_reason(raw, tmp_path):
    meta = prepare(raw, tmp_path / "w1.parquet", temp_dir=tmp_path / "tmp")
    assert meta["rows_in"] == 12
    assert meta["n_events"] == 4
    assert meta["dropped"] == {
        "null_pickup": 1,
        "outside_file_month": 2,
        "invalid_pu_zone": 1,
        "invalid_do_zone": 1,
        "invalid_fare": 1,
        "invalid_driver_pay": 1,
        "invalid_trip_miles": 1,
    }
    assert meta["dropped_total_share"] == pytest.approx(8 / 12)
    assert json.loads((tmp_path / "w1.meta.json").read_text())["n_events"] == 4


def test_sorted_utc_cents_and_ids(raw, tmp_path):
    out = tmp_path / "w1.parquet"
    prepare(raw, out)
    t = pq.read_table(out).to_pandas()
    assert list(t.id) == [0, 1, 2, 3]
    assert np.all(np.diff(t.eventTime) >= 0)
    # 2026-01-05 08:00:01 EST = 13:00:01 UTC
    first_utc = dt.datetime(2026, 1, 5, 13, 0, 1, tzinfo=dt.UTC)
    assert t.eventTime[0] == int(first_utc.timestamp() * 1000)
    assert list(t.key) == ["132", "138", "161", "236"]
    assert t.f0[0] == 7007.0 and t.f1[0] == 5001.0  # cents, exact
    assert t.f3[0] == 1.0 and t.f2[0] == pytest.approx(17.2)
    assert t.text.isna().all() and (t.wl == 1).all()
    assert read_meta(out)["workload"] == "W1"


def test_key_variants(raw, tmp_path):
    od = pq.read_table(prepare_path(raw, tmp_path, "od")).column("key").to_pylist()
    assert od[0] == "132-1"
    zh = pq.read_table(prepare_path(raw, tmp_path, "zone_hour")).column("key").to_pylist()
    assert zh[0] == "132@08"  # local hour, not UTC


def prepare_path(raw, tmp_path, key):
    out = tmp_path / f"w1_{key}.parquet"
    prepare(raw, out, key=key)
    return out


def test_out_of_order_from_file_order(raw, tmp_path):
    meta = prepare(raw, tmp_path / "w1.parquet")
    ooo = meta["out_of_order"]
    # jan kept rows in file order: 08:00:02, 08:00:01 (late by 1 s), Jan 31 -> 1 of 4 kept rows
    assert ooo["fraction"] == pytest.approx(1 / 4)
    assert ooo["lateness_s_max"] == pytest.approx(1.0)


def test_deterministic(raw, tmp_path):
    a, b = tmp_path / "a.parquet", tmp_path / "b.parquet"
    prepare(raw, a)
    prepare(list(reversed(raw)), b)
    assert pq.read_table(a).equals(pq.read_table(b))


def test_cli_and_bad_key(raw, tmp_path):
    out = tmp_path / "cli.parquet"
    main([*map(str, raw), "--out", str(out), "--temp-dir", str(tmp_path / "t")])
    assert pq.read_metadata(out).num_rows == 4
    with pytest.raises(ValueError):
        prepare(raw, out, key="borough")
