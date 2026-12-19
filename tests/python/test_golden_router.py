"""tests/golden/pace2_router.tsv must be what the current Python router produces; the Java
router is checked against the same file (Pace2RouterTest)."""

from pathlib import Path

from sim import golden_router


def test_router_golden_file_is_current(tmp_path, monkeypatch):
    out = tmp_path / "pace2_router.tsv"
    monkeypatch.setattr(golden_router, "OUT", out)
    golden_router.main()
    assert out.read_text() == Path("tests/golden/pace2_router.tsv").read_text()
