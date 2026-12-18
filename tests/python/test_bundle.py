import zipfile

from ingest import wiki_recorder as wiki
from ingest.bundle import main
from ingest.recorder_common import RotatingJsonlWriter
from tests.python.test_nyc_prepare import T, _write
from tests.python.test_recorders import SALT, _change


def test_bundle_packs_aggregates_only(tmp_path):
    nyc = tmp_path / "data/raw/nyc"
    nyc.mkdir(parents=True)
    rows = [(T(2026, 1, 5, 8, m, s), 100 + (m % 7), 200, 10.0, 8.0, 1.0)
            for m in range(30) for s in range(0, 60, 7)]  # fmt: skip
    _write(nyc / "fhvhv_tripdata_2026-01.parquet", rows)
    with RotatingJsonlWriter(tmp_path / "data/raw/wiki", "recentchange") as w:
        for i in range(9):
            w.write(wiki.transform(_change(i), SALT, 0))
    main(["--root", str(tmp_path)])
    z = zipfile.ZipFile(tmp_path / "data/upload/pace_upload.zip")
    names = z.namelist()
    assert "data/epochs/w1_nyc_zone_e60s.parquet" in names
    assert "data/epochs/w1_nyc_zone_keystats.parquet" in names
    assert not any("w1_nyc_od_e60s" in n for n in names)  # G0-only keys stay local
    assert "data/epochs/w2_wiki_title_e10s.parquet" in names and "docs/eda/g0_lambda.md" in names
    assert not any(n.startswith("data/traces/") and n.endswith(".parquet") for n in names)
    assert not any(n.startswith("data/raw/") for n in names)
