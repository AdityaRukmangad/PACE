"""T05: scoring rule and tie policy, failed-run records, registry provenance and determinism."""

import gzip
import io
import json

import pandas as pd
import pytest
import yaml

from analysis import scoring
from experiments import registry
from experiments.sim import run as run_module
from experiments.sim.run import run


def cell(**pols):
    return pd.DataFrame(pols, index=["att", "fan"]).T


def test_fewest_partials_among_qualifiers_wins():
    r = scoring.cell_winner(cell(a=(0.95, 10.0), b=(0.91, 3.0), c=(0.80, 0.0)))
    assert r["winners"] == ["b"] and r["met"] and not r["shared"] and r["tied"] == []


def test_no_qualifier_goes_to_highest_attainment():
    r = scoring.cell_winner(cell(a=(0.5, 1.0), b=(0.7, 9.0)))
    assert r["winners"] == ["b"] and not r["met"]


def test_local_global_is_excluded_even_when_best():
    r = scoring.cell_winner(cell(local_global=(1.0, 0.0), a=(0.95, 4.0)))
    assert r["winners"] == ["a"] and r["n_pol"] == 1


def test_tie_broken_by_attainment_then_shared():
    g = cell(b=(0.92, 0.0), a=(0.97, 0.0), c=(0.99, 5.0))
    assert scoring.cell_winner(g)["winners"] == ["a"]
    assert scoring.cell_winner(g)["tied"] == ["a", "b"]
    both = scoring.cell_winner(cell(b=(0.95, 0.0), a=(0.95, 0.0)))
    assert both["winners"] == ["a", "b"] and both["shared"] and both["winner"] == "a+b"


def test_historical_alphabetical_rule_reproduces_old_behaviour():
    g = cell(pace2=(0.99, 0.0), checkco=(0.92, 0.0))
    assert scoring.cell_winner(g, "alphabetical")["winners"] == ["checkco"]
    assert scoring.cell_winner(g)["winners"] == ["pace2"]
    with pytest.raises(ValueError):
        scoring.cell_winner(g, "random")


def test_tally_counts_sole_and_shared_wins_with_denominator():
    m = pd.DataFrame(
        [
            ("x", "a", 0.95, 1.0), ("x", "b", 0.95, 1.0),
            ("y", "a", 0.95, 2.0), ("y", "b", 0.95, 1.0),
        ],
        columns=["cell", "policy", "att", "fan"],
    )  # fmt: skip
    w = scoring.score_cells(m, ["cell"])
    t = scoring.tally(w, m)
    assert t.loc["b", "wins"] == 1 and t.loc["a", "wins"] == 0
    assert t.loc["a", "shared_wins"] == 1 and t.loc["b", "shared_wins"] == 1
    assert t.attrs["cells"] == 2


def _cfg(tmp_path, policies, name="t5"):
    cfg = {
        "name": name,
        "workloads": [{"kind": "w4", "zipf": {"s": 1.2, "n_keys": 500, "rate": 300,
                                              "duration_s": 120}, "epoch_s": 10}],
        "policies": policies,
        "P": [4],
        "seeds": [1],
        "eval": {"load": 0.75, "slo_factor": 5, "eval_from_s": 30},
    }  # fmt: skip
    path = tmp_path / f"{name}.yaml"
    path.write_text(yaml.safe_dump(cfg))
    return path


def test_failed_run_is_recorded_not_scored(tmp_path, capsys):
    cfg = _cfg(tmp_path, ["hash", "no_such_policy"])
    out = tmp_path / "experiments/results"
    t = run(cfg, workers=1, out_root=out)
    assert sorted(t.status) == ["failed", "ok"]
    bad = t[t.status == "failed"].iloc[0]
    assert bad.policy == "no_such_policy" and "Error" in bad.error
    assert pd.isna(bad.get("slo_attainment"))
    assert len(list((out / "t5" / "rows").glob("*.json"))) == 1  # the failure is retried
    assert run_module.main([str(cfg), "--workers", "1", "--out", str(out)]) == 1

    reg = registry.collect(tmp_path)
    assert sorted(reg.status) == ["failed", "ok"]
    assert reg.loc[reg.status == "failed", "output"].isna().all()


def test_registry_rows_carry_provenance_and_are_deterministic(tmp_path):
    texts = []
    for root in (tmp_path / "a", tmp_path / "b"):
        root.mkdir()
        run(_cfg(root, ["hash", "pace"]), workers=1, out_root=root / "experiments/results")
        files = registry.render(root)
        csv = gzip.open(io.BytesIO(files[root / registry.OUT / "runs.csv.gz"])).read().decode()
        texts.append(csv)
        df = pd.read_csv(io.StringIO(csv))
        r = df[df.policy == "pace"].iloc[0]
        assert (r.status, r.metric_origin, r.workload, r.tier) == (
            "ok",
            "SIMULATED",
            "W4",
            "historical",
        )
        assert r.scored_windows == 9 and r.warmup_windows == 3 and r.epoch_s == 10
        assert r.scored_duration_s == 90 and r.slice_duration_s == 120
        assert r.slo_target_s > 0 and r.capacity_ref == "mean" and len(r.config_digest) == 16
    assert texts[0] == texts[1]


def test_interrupted_run_lists_missing_tasks_as_incomplete(tmp_path):
    root = tmp_path
    out = root / "experiments/results"
    cfg_path = _cfg(root, ["hash", "pkg"])
    run(cfg_path, workers=1, out_root=out)
    d = out / "t5"
    (d / "summary.parquet").unlink()  # as if interrupted before the end
    sorted((d / "rows").glob("*.json"))[0].unlink()
    reg = registry.collect(root)
    assert sorted(reg.status) == ["incomplete", "ok"]
    assert reg.loc[reg.status == "incomplete", "slo_attainment"].isna().all()
    meta = json.loads((d / "meta.json").read_text())
    assert meta["config"]["name"] == "t5"
