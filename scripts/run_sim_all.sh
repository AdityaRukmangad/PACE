#!/usr/bin/env bash
# Runs every simulation experiment config in order (synthetic W4 unless the config says otherwise).
set -euo pipefail
cd "$(dirname "$0")/.."
for c in ${@:-e2e3_regime e2e3_regime_pace e5_cost e4_drift e7_ablation e6_slo e10_sensitivity e4_periodic}; do
  echo "=== $c $(date +%T)"
  uv run python -m experiments.sim.run "experiments/configs/sim/$c.yaml" --workers "${WORKERS:-4}" | tail -3
done
echo "=== done $(date +%T)"
