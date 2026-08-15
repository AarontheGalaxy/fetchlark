# Fetchlark developer tasks.
#
# `make check` runs exactly what continuous integration runs, in the same
# order, so a green run here means a green run there.

SHELL := /bin/sh
UV := uv
PYTHON_VERSION := 3.12
COVERAGE_FLOOR := 80
LOCKED_REQUIREMENTS := requirements-locked.txt

# Qt needs an offscreen platform plugin where there is no display.
export QT_QPA_PLATFORM ?= offscreen

.DEFAULT_GOAL := help
.PHONY: help install run cli test cov lint typecheck audit check clean

help: ## Show this help
	@grep -hE '^[a-z-]+:.*?## ' $(MAKEFILE_LIST) \
		| awk 'BEGIN {FS = ":.*?## "}; {printf "  %-12s %s\n", $$1, $$2}'

install: ## Create the environment and install every dependency
	$(UV) sync --dev --python $(PYTHON_VERSION)
	$(UV) run pre-commit install

run: ## Start the graphical interface
	QT_QPA_PLATFORM= $(UV) run python -m fetchlark

cli: ## Show the command-line help
	$(UV) run fetchlark --help

test: ## Run the test suite
	$(UV) run pytest

cov: ## Run the test suite with a coverage report
	$(UV) run pytest --cov --cov-report=term-missing --cov-fail-under=$(COVERAGE_FLOOR)

lint: ## Check formatting and lint rules
	$(UV) run ruff check .
	$(UV) run ruff format --check .

typecheck: ## Run mypy in strict mode
	$(UV) run mypy

audit: ## Audit the locked dependencies for known vulnerabilities
	$(UV) export --frozen --no-emit-project --all-extras \
		--format requirements-txt --output-file $(LOCKED_REQUIREMENTS)
	$(UV)x pip-audit --strict --requirement $(LOCKED_REQUIREMENTS)

check: lint typecheck cov audit ## Run everything CI runs, in CI's order

clean: ## Remove caches, coverage output and build artefacts
	rm -rf .pytest_cache .ruff_cache .mypy_cache .hypothesis htmlcov build dist
	rm -f .coverage coverage.xml $(LOCKED_REQUIREMENTS)
	find . -name '__pycache__' -type d -prune -exec rm -rf {} +
	find . -name '*.egg-info' -type d -prune -exec rm -rf {} +
