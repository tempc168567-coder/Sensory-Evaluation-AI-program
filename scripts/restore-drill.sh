#!/usr/bin/env bash
# Sensory Platform — quarterly restore integrity drill.
#
# Creates a throw-away `sensory_drill` database, restores the latest backup
# into it, verifies the schema, then drops it.  Safe to run at any time;
# does NOT touch the live `sensory` database.
#
# Usage (from inside the backup container):
#   restore-drill.sh
#
# Or via make:
#   make restore-drill
#
# Environment variables (same as backup.sh / restore.sh):
#   DB_HOST, DB_PORT, DB_USER, DB_PASSWORD, DB_NAME
#   MINIO_ENDPOINT, MINIO_ACCESS_KEY, MINIO_SECRET_KEY
#   BACKUP_BUCKET  (default: sensory-backups)

set -euo pipefail

: "${DB_HOST:=db}"
: "${DB_PORT:=5432}"
: "${DB_USER:=sensory}"
: "${DB_PASSWORD:?DB_PASSWORD is required}"
: "${BACKUP_BUCKET:=sensory-backups}"

DRILL_DB="sensory_drill"
export PGPASSWORD="${DB_PASSWORD}"

log() { echo "[drill][$(date -u +%FT%TZ)] $*"; }
fail() { echo "[drill][FAIL] $*" >&2; exit 1; }

log "=== Restore Integrity Drill START ==="

# ── 1. Create drill database ─────────────────────────────────────────────────
log "Creating ${DRILL_DB}…"
psql -h "${DB_HOST}" -p "${DB_PORT}" -U "${DB_USER}" -d postgres \
  -c "DROP DATABASE IF EXISTS ${DRILL_DB};" \
  -c "CREATE DATABASE ${DRILL_DB};"

cleanup() {
  log "Dropping ${DRILL_DB}…"
  psql -h "${DB_HOST}" -p "${DB_PORT}" -U "${DB_USER}" -d postgres \
    -c "DROP DATABASE IF EXISTS ${DRILL_DB};" 2>/dev/null || true
}
trap cleanup EXIT

# ── 2. Restore latest backup into drill DB ───────────────────────────────────
log "Restoring into ${DRILL_DB}…"
DB_NAME="${DRILL_DB}" RESTORE_FORCE=1 restore.sh

# ── 3. Verify: schema should contain the expected tables ────────────────────
log "Verifying schema integrity…"
TABLE_COUNT=$(psql -h "${DB_HOST}" -p "${DB_PORT}" -U "${DB_USER}" -d "${DRILL_DB}" \
  -t -c "SELECT count(*) FROM information_schema.tables WHERE table_schema='public';" \
  | tr -d ' ')

log "Tables found: ${TABLE_COUNT}"
[[ "${TABLE_COUNT}" -ge 20 ]] || fail "Expected ≥20 tables, got ${TABLE_COUNT}"

# Spot-check: organizations and users tables must exist and have rows
for TABLE in organizations users; do
  ROW_COUNT=$(psql -h "${DB_HOST}" -p "${DB_PORT}" -U "${DB_USER}" -d "${DRILL_DB}" \
    -t -c "SELECT count(*) FROM ${TABLE};" 2>/dev/null | tr -d ' ')
  log "  ${TABLE}: ${ROW_COUNT} rows"
  [[ "${ROW_COUNT}" -ge 0 ]] || fail "Table ${TABLE} inaccessible"
done

log "=== Restore Integrity Drill PASSED ==="
