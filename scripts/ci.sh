#!/usr/bin/env bash
# CI entry point: build + all tests. Used locally (`make ci`) and by .github/workflows/ci.yml.
set -euo pipefail
cd "$(dirname "$0")/.."
command -v uv >/dev/null || { echo "uv not found"; exit 1; }
command -v mvn >/dev/null || { echo "mvn not found"; exit 1; }
uv sync --frozen -q
make demo
make test
uv run ruff check .
