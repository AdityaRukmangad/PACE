# PACE testbed. No Docker or Kafka: Flink runs embedded (MiniCluster), latency comes from the simulator.
SHELL := /bin/bash
.DEFAULT_GOAL := help
MVN ?= mvn
UV  ?= uv
POLICY ?= B1
WL ?= W4
EXP ?= e1

.PHONY: help build build-java build-py test test-java test-py lint fmt smoke exp exp-all fidelity figs paper ci clean w4 manifests registry demo check env-check release

help:  ## List targets
	@grep -E '^[a-zA-Z0-9_-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

build: build-java build-py  ## mvn package + Python env sync
build-java:
	cd java && $(MVN) -q -B -T1C package -DskipTests
build-py:
	$(UV) sync --frozen -q

test: test-java test-py  ## Java unit + MiniCluster tests, then Python tests
test-java:
	cd java && $(MVN) -q -B -T1C verify
test-py:
	$(UV) run pytest

lint:  ## Style checks (ruff, black, google-java-format)
	$(UV) run ruff check .
	$(UV) run black --check .
	cd java && $(MVN) -q -B spotless:check

fmt:  ## Auto-format Python and Java
	$(UV) run ruff check --fix .
	$(UV) run black .
	cd java && $(MVN) -q -B spotless:apply

w4:  ## Generate the default synthetic Zipf trace (W4)
	$(UV) run python -m ingest.zipf_gen --out data/traces

manifests:  ## Data manifests for every epoch file (experiments/manifests/, docs/data_protocol.md)
	$(UV) run python -m ingest.manifest

registry:  ## One row per run with provenance (experiments/registry/; docs/glossary.md)
	$(UV) run python -m experiments.registry

demo:  ## One-command demo: synthetic trace, 4 policies, recomputed from scratch (~10 s; no Docker, Kafka or credentials)
	rm -rf experiments/results/demo
	$(UV) run python -m experiments.sim.run experiments/configs/sim/smoke.yaml --out experiments/results/demo

check: test demo  ## Tests + demo + Flink routing check at P = 4 (~5 min); stored results untouched
	$(UV) run python -m experiments.fidelity.run --P 4 --out experiments/results/demo/e0_fidelity

smoke:  ## Quick end-to-end simulator run (synthetic, ~10 s); resumes from earlier rows, use `make demo` to recompute
	$(UV) run python -m experiments.sim.run experiments/configs/sim/smoke.yaml
exp:  ## Simulation experiment: make exp EXP=e2e3_regime (configs in experiments/configs/sim/)
	$(UV) run python -m experiments.sim.run experiments/configs/sim/$(EXP).yaml
exp-all:  ## All simulation experiments in order (several hours on 4 cores)
	scripts/run_sim_all.sh
fidelity:  ## E0-lite: simulator vs Flink MiniCluster routing fidelity (P = 4, 8, 16)
	$(UV) run python -m experiments.fidelity.run --P 4 8 16
figs:  ## Regenerate all figures and tables from results
	$(UV) run python -m analysis.figures
	$(UV) run python -m analysis.numbers
	$(UV) run python -m analysis.t11
	$(UV) run python -m analysis.t12_exact
	$(UV) run python -m analysis.paper_later
	$(UV) run python -m analysis.results_md
paper:  ## Build paper/main.pdf (needs pdflatex + bibtex)
	cd paper && pdflatex -interaction=nonstopmode main >/dev/null; bibtex main >/dev/null; pdflatex -interaction=nonstopmode main >/dev/null; pdflatex -interaction=nonstopmode main | grep -E "Warning|Error" | grep -v Font || true

env-check:  ## Report required and optional tools with versions
	./scripts/env_check.sh

release:  ## Clean archive of the committed tree in dist/ (no data, results or secrets)
	./scripts/release.sh

ci:  ## What CI runs
	./scripts/ci.sh

clean:
	cd java && $(MVN) -q clean
	rm -rf .pytest_cache .ruff_cache
