.PHONY: dev dev-build prod prod-build prod-down prod-logs migrate seed shell-api

# ── Development ───────────────────────────────────────────────────────────────

dev:
	docker compose up

dev-build:
	docker compose up --build

dev-down:
	docker compose down

# ── Production ────────────────────────────────────────────────────────────────

prod-build:
	docker compose -f docker-compose.prod.yml build

prod:
	docker compose -f docker-compose.prod.yml up -d

prod-down:
	docker compose -f docker-compose.prod.yml down

prod-logs:
	docker compose -f docker-compose.prod.yml logs -f

prod-restart:
	docker compose -f docker-compose.prod.yml restart api web

# ── Database ──────────────────────────────────────────────────────────────────

migrate:
	docker compose -f docker-compose.prod.yml run --rm migrate

migrate-dev:
	docker compose exec api alembic upgrade head

seed-dev:
	docker compose exec api python -m api.seed

# ── Utilities ─────────────────────────────────────────────────────────────────

shell-api:
	docker compose exec api bash

shell-db:
	docker compose exec db psql -U sensory sensory

# Generate a secure JWT secret
gen-secret:
	python3 -c "import secrets; print(secrets.token_urlsafe(48))"

# ── Backup & Restore ──────────────────────────────────────────────────────────

# Trigger an immediate pg_dump (the backup service normally runs every 6 h).
backup:
	docker compose -f docker-compose.prod.yml exec backup backup.sh

# List available backups in MinIO.
list-backups:
	docker compose -f docker-compose.prod.yml exec backup \
	  sh -c 'mc alias set b http://$$MINIO_ENDPOINT $$MINIO_ACCESS_KEY $$MINIO_SECRET_KEY --quiet && mc ls b/$$BACKUP_BUCKET | sort -r'

# Restore a specific backup (set FILENAME=sensory_20260520T....sql.gz, or leave
# blank to restore the latest).  Prompts for confirmation unless RESTORE_FORCE=1.
#   make restore                          # restore latest
#   make restore FILENAME=sensory_....gz  # restore specific
restore:
	docker compose -f docker-compose.prod.yml run --rm \
	  -e RESTORE_FORCE=$(RESTORE_FORCE) \
	  backup restore.sh $(FILENAME)

# Quarterly restore drill — restores the latest backup into a throw-away
# `sensory_drill` database and runs migrations to verify integrity.
# Exits non-zero if any step fails; safe to schedule in CI.
restore-drill:
	@echo "=== Quarterly restore drill ==="
	docker compose -f docker-compose.prod.yml exec db \
	  sh -c 'PGPASSWORD=$$POSTGRES_PASSWORD psql -U $$POSTGRES_USER -c "DROP DATABASE IF EXISTS sensory_drill; CREATE DATABASE sensory_drill;"'
	docker compose -f docker-compose.prod.yml run --rm \
	  -e DB_NAME=sensory_drill \
	  -e RESTORE_FORCE=1 \
	  backup restore.sh
	docker compose -f docker-compose.prod.yml run --rm \
	  -e DATABASE_URL=postgresql+asyncpg://$$DB_USER:$$DB_PASSWORD@db:5432/sensory_drill \
	  migrate alembic upgrade head
	docker compose -f docker-compose.prod.yml exec db \
	  sh -c 'PGPASSWORD=$$POSTGRES_PASSWORD psql -U $$POSTGRES_USER -c "DROP DATABASE sensory_drill;"'
	@echo "=== Drill passed ==="

# ── Tests ─────────────────────────────────────────────────────────────────────

# One-time setup: create the test DB and apply migrations.
# Requires PostgreSQL accessible at localhost:5432 (e.g., `docker compose up -d db`).
test-db-setup:
	@psql postgresql://sensory:sensory@localhost:5432/postgres \
	  -c "CREATE DATABASE sensory_test;" 2>/dev/null || true
	@DATABASE_URL=postgresql://sensory:sensory@localhost:5432/sensory_test \
	  alembic upgrade head

test:
	pytest -v

test-fast:
	pytest -v -m "not integration"

test-cov:
	pytest --cov=api --cov-report=term-missing --cov-report=html -v

# ── Load Tests (Epic 9.6) ──────────────────────────────────────────────────────
#
# Requires k6: https://grafana.com/docs/k6/latest/get-started/installation/
# The API must be running with seed data (make dev + make seed-dev).
#
# Examples:
#   make load-test                            # run against localhost
#   make load-test BASE_URL=http://staging    # run against staging
#   make load-test-ci                         # CI-friendly (no interactive output)

load-test:
	k6 run \
	  --env BASE_URL=$(or $(BASE_URL),http://localhost) \
	  tests/load/k6-panelist-session.js

# Output results as CSV for archiving; also prints pass/fail summary.
load-test-ci:
	@mkdir -p results
	k6 run \
	  --env BASE_URL=$(or $(BASE_URL),http://localhost) \
	  --out csv=results/load-$(shell date +%Y%m%dT%H%M%S).csv \
	  --quiet \
	  tests/load/k6-panelist-session.js

# Stream metrics directly into Prometheus → visible in Grafana load-test dashboard.
# Requires k6 built with xk6-prometheus-rw or the Prometheus remote-write output extension.
load-test-grafana:
	k6 run \
	  --env BASE_URL=$(or $(BASE_URL),http://localhost) \
	  --out experimental-prometheus-rw=http://localhost:9090/api/v1/write \
	  tests/load/k6-panelist-session.js
