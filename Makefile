# Developer shortcuts. Run `make help` for the list.
PY ?= python3
VENV := .venv
BIN := $(VENV)/bin
DEMO_DB := sqlite:///./vendoriq.db

.PHONY: help install lint test test-pg score demo dev-api dev-web up down sample

help:  ## Show targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  %-9s %s\n", $$1, $$2}'

install:  ## Virtualenv with the package in editable mode, plus web dependencies
	$(PY) -m venv $(VENV) && $(BIN)/pip install -e ".[dev]"
	cd web && npm ci

lint:  ## Ruff + mypy + TypeScript
	$(BIN)/ruff check . && $(BIN)/ruff format --check . && $(BIN)/mypy
	cd web && npm run typecheck

test:  ## Tests on SQLite with coverage
	$(BIN)/pytest --cov --cov-report=term-missing

test-pg:  ## Tests on PostgreSQL (VIQ_TEST_DATABASE_URL must point at a throwaway database)
	VIQ_TEST_DATABASE_URL=$${VIQ_TEST_DATABASE_URL:?set VIQ_TEST_DATABASE_URL} $(BIN)/pytest

score:  ## Score the example vendor profile with the CLI
	$(BIN)/vendoriq score examples/vendor-profile.json

demo:  ## Local SQLite database with the fictional sample tenant
	VIQ_DATABASE_URL=$(DEMO_DB) $(BIN)/vendoriq migrate
	VIQ_DATABASE_URL=$(DEMO_DB) $(BIN)/vendoriq load-sample --replace

dev-api:  ## API with auto-reload on :8000 (SQLite)
	VIQ_DATABASE_URL=$(DEMO_DB) $(BIN)/uvicorn vendoriq.api.main:app --reload

dev-web:  ## Vite dev server on :5173 (proxies /api to :8000)
	cd web && npm run dev

up:  ## Full stack in Docker (needs .env)
	docker compose up --build -d

down:  ## Stop the Docker stack
	docker compose down

sample:  ## Load the sample tenant into the Docker stack
	docker compose run --rm api vendoriq load-sample --replace
