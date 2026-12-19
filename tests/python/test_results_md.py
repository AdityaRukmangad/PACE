"""RESULTS.md must match what analysis/results_md.py generates from the committed aggregates."""

from pathlib import Path

from analysis import results_md


def test_results_md_is_current():
    assert (
        Path("RESULTS.md").read_text(encoding="utf-8") == results_md.render()
    ), "RESULTS.md is stale: run `uv run python -m analysis.results_md`"
