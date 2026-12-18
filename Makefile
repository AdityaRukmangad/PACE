# PACE testbed. Targets listed in CLAUDE.md; targets not built yet fail loudly with the task that adds them.
SHELL := /bin/bash
.DEFAULT_GOAL := help
MVN ?= mvn
UV  ?= uv
POLICY ?= B1
WL ?= W4
EXP ?= e1

.PHONY: help build build-java build-py test test-java test-py lint fmt up down smoke exp figs ci clean w4

help:  ## List targets
	@grep -E '^[a-zA-Z0-9_-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-12s %s\n", $$1, $$2}'

build: build-java build-py  ## mvn package + Python env sync
build-java:
	cd java && $(MVN) -q -B -T1C package -DskipTests
build-py:
	$(UV) sync -q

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

up:  ## Start local stack (Kafka, Flink, Prometheus, Grafana)
	@test -f infra/docker-compose.yml || { echo "make up: infra/docker-compose.yml not built yet (T1.1)"; exit 2; }
	docker compose -f infra/docker-compose.yml up -d
down:  ## Stop local stack
	@test -f infra/docker-compose.yml || { echo "make down: nothing to stop (T1.1)"; exit 2; }
	docker compose -f infra/docker-compose.yml down

smoke:  ## 5-minute run: make smoke POLICY=<id> WL=<id>
	@echo "make smoke: experiment runner not built yet (T1.8)"; exit 2
exp:  ## Full experiment: make exp EXP=e1
	@echo "make exp: batch runner not built yet (T4.1)"; exit 2
figs:  ## Regenerate all figures from results
	@echo "make figs: analysis scripts not built yet (T5.1)"; exit 2

ci:  ## What CI runs
	./scripts/ci.sh

clean:
	cd java && $(MVN) -q clean
	rm -rf .pytest_cache .ruff_cache
