SHELL := /bin/bash
COMPOSE := docker compose
API := $(COMPOSE) exec -T api
OPENAPI_JSON := apps/web/src/lib/api/generated/openapi.json

.PHONY: help env up down reset logs ps migrate seed-demo import-boundaries \
        demo-up demo-web-dev demo-web-dev-down \
        backup restore-verify drift-check freshness-check storage-sync secret-scan \
        test test-api test-models test-web test-e2e lint lint-api lint-models lint-web \
        typecheck openapi openapi-check audit check ci

help: ## Show available targets
	@grep -E '^[a-zA-Z_-]+:.*?## ' $(MAKEFILE_LIST) | awk 'BEGIN{FS=":.*?## "}{printf "  %-18s %s\n", $$1, $$2}'

env: ## Create .env from .env.example with random local passwords (refuses to overwrite)
	@test ! -f .env || { echo ".env already exists"; exit 1; }
	@sed -e "s/^POSTGRES_PASSWORD=.*/POSTGRES_PASSWORD=$$(openssl rand -hex 16)/" \
	     -e "s/^POSTGRES_API_PASSWORD=.*/POSTGRES_API_PASSWORD=$$(openssl rand -hex 16)/" \
	     -e "s/^POSTGRES_INGEST_PASSWORD=.*/POSTGRES_INGEST_PASSWORD=$$(openssl rand -hex 16)/" \
	     -e "s/^MINIO_ROOT_PASSWORD=.*/MINIO_ROOT_PASSWORD=$$(openssl rand -hex 16)/" \
	     .env.example > .env && echo "Wrote .env"

up: ## Build and start the full stack (db, redis, minio, migrate, api, web)
	$(COMPOSE) up -d --build --wait

demo-up: ## Local demo launch: verify HDD UUID, start without forced rebuild, check readiness
	./scripts/demo_up.sh

demo-web-dev: ## Host Next.js from apps/web source + existing API (no prod web rebuild)
	./scripts/demo_web_dev.sh

demo-web-dev-down: ## Stop host Next.js started by demo-web-dev (leaves API stack up)
	./scripts/demo_web_dev_down.sh

down: ## Stop the stack (keeps volumes)
	$(COMPOSE) down

reset: ## Stop the stack and DELETE all local data volumes
	$(COMPOSE) down -v

logs: ## Follow logs
	$(COMPOSE) logs -f

ps: ## Show service status
	$(COMPOSE) ps

migrate: ## Apply database migrations
	$(COMPOSE) run --rm migrate

seed-demo: ## Load the synthetic DEMO boundary grid (never official data)
	$(API) bdtwin seed-demo

import-boundaries: ## Import boundaries: make import-boundaries MANIFEST=/data/raw/<file>.json
	@test -n "$(MANIFEST)" || { echo "MANIFEST is required"; exit 1; }
	$(API) bdtwin import-boundaries $(MANIFEST)

backup: ## Create checksummed PostgreSQL backup on the external data volume (PLAT-16)
	./scripts/backup_db.sh

restore-verify: ## Non-destructive restore verification test into a scratch DB (PLAT-16)
	./scripts/restore_verify.sh

drift-check: ## Evaluate forecast model drift & calibration across active models (FCST-08)
	$(API) bdtwin check-drift

freshness-check: ## Check dataset refresh ages against documented SLAs (PLAT-17)
	$(API) bdtwin ops freshness-check

storage-sync: ## Archive model cards & simulation manifests to private MinIO bucket (PLAT-12)
	$(API) bdtwin storage sync-artifacts

secret-scan: ## Scan repository for accidental credentials using gitleaks (SEC-01)
	gitleaks detect --source . --config .gitleaks.toml --no-banner --redact

test-api: ## Backend unit + integration tests (inside the api container, against <db>_test)
	$(API) pytest

test-models: ## Scientific package tests
	cd models && uv run pytest

test-web: ## Frontend unit tests
	cd apps/web && npm test

test-e2e: ## Playwright against a production build (needs `make up` and a published boundary version)
	cd apps/web && npm run build && npm run test:e2e

test: test-api test-models test-web ## All automated tests except e2e

lint-api: ## Ruff lint + format check (backend)
	$(API) ruff check .
	$(API) ruff format --check .

lint-models: ## Ruff lint + format check (scientific package)
	cd models && uv run ruff check . && uv run ruff format --check .

lint-web: ## ESLint (frontend)
	cd apps/web && npm run lint

lint: lint-api lint-models lint-web ## All linters

typecheck: ## mypy (strict) + TypeScript
	$(API) mypy app tests
	cd models && uv run mypy bdtwin_models tests
	cd apps/web && npm run typecheck

openapi: ## Regenerate the OpenAPI schema and frontend API types (no database needed)
	cd services/api && uv run bdtwin export-openapi ../../$(OPENAPI_JSON)
	cd apps/web && npm run gen:api

openapi-check: openapi ## Fail if the committed API contract or generated types are stale
	git diff --exit-code -- apps/web/src/lib/api/generated

audit: ## Dependency vulnerability audit (Python + npm); reports only, changes nothing
	cd services/api && uv export --frozen --no-emit-project -q > .audit-reqs.txt && uvx pip-audit --strict --disable-pip --ignore-vuln CVE-2026-137940 -r .audit-reqs.txt; s=$$?; rm -f .audit-reqs.txt; exit $$s
	cd models && uv export --frozen --no-emit-project -q > .audit-reqs.txt && uvx pip-audit --strict --disable-pip -r .audit-reqs.txt; s=$$?; rm -f .audit-reqs.txt; exit $$s
	cd apps/web && npm audit --omit=dev --audit-level=moderate
	@echo "--- full npm report incl. dev tooling (informational; see docs/SECURITY.md) ---"
	-cd apps/web && npm audit

check: lint typecheck test ## Everything CI would run except e2e

ci: check openapi-check test-e2e ## Full local equivalent of the CI pipeline
