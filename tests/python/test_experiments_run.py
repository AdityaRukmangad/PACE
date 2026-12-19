"""Runner: variant ids survive into the summary (regression: the evaluator's `policy` field
used to overwrite the configured id, so every PACE variant read as "pace")."""

import yaml

from experiments.sim import run as run_module
from experiments.sim.run import run


def test_variant_ids_label_summary_rows(tmp_path):
    cfg = {
        "name": "t_ids",
        "workloads": [{"kind": "w4", "epoch_s": 10,
                       "zipf": {"s": 1.1, "n_keys": 2000, "rate": 200, "duration_s": 300,
                                "drift_period_s": 0, "drift_mode": "shuffle", "cost_cv": 0.0}}],
        "policies": ["hash", {"id": "pace_lazy", "policy": "pace", "kw": {"lazy_split": True}}],
        "P": [4], "seeds": [1], "eval": {"load": 0.75, "slo_factor": 5, "eval_from_s": 100},
    }  # fmt: skip
    f = tmp_path / "c.yaml"
    f.write_text(yaml.safe_dump(cfg))
    t = run(f, workers=1, out_root=tmp_path)
    assert sorted(t.policy) == ["hash", "pace_lazy"]
    assert sorted(t.policy_impl) == ["hash", "pace"]
    assert all(t.run.str.split("__").str[2] == t.policy)


def test_pace2_preset_resolves_to_the_frozen_settings():
    """The configs name PACE-2 by preset; it must resolve to the values frozen on 2026-12-18."""
    frozen = {"per_record": True, "n_min": 100, "drain": 1.0, "escalate": 1.0, "balance": True,
              "pooled_margin": True, "slo_setpoint": 0.9}  # fmt: skip
    cfg = {"pace_defaults": {"cost_noise": 0.1},
           "policies": [{"id": "pace2", "preset": "pace2"},
                        {"id": "pace2_nod", "preset": "pace2", "kw": {"drain": 0.0}}]}  # fmt: skip
    full, nod = run_module._policies(cfg)
    assert full == {"id": "pace2", "policy": "pace", "kw": {**frozen, "cost_noise": 0.1}}
    assert nod["kw"] == {**frozen, "drain": 0.0, "cost_noise": 0.1}
