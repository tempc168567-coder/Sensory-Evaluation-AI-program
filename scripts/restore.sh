#!/usr/bin/env bash
# Sensory Platform — restore script (MinIO → PostgreSQL).
#
# Usage:
#   restore.sh                    # restore the latest backup
#   restore.sh sensory_20260520T060000Z.sql.gz
#
# The script drops the public schema and recreates it before restoring,
# so it performs a full replacement — NOT an incremental merge.
# Run migrations afterwards if the backup predates the current schema:
#   alembic upgrade head
#
# Environment variables:
#   DB_HOST, DB_PORT, DB_USER, DB_NAME, DB_PASSWORD
#   MINIO_ENDPOINT, MINIO_ACCESS_KEY, MINIO_SECRET_KEY
#   BACKUP_BUCKET  (default: sensory-backups)

set -euo pipefail

: "${DB_HOST:=db}"
: "${DB_PORT:=5432}"
: "${DB_USER:=sensory}"
: "${DB_NAME:=sensory}"
: "${BACKUP_BUCKET:=sensory-backups}"

# ── mc alias ─────────────────────────────────────────────────────────────────
mc alias set backup "http://${MINIO_ENDPOINT}" \
  "${MINIO_ACCESS_KEY}" "${MINIO_SECRET_KEY}" --quiet

# ── Resolve filename ─────────────────────────────────────────────────────────
if [[ -z "${1:-}" ]]; then
  echo "[restore] No filename specified — using latest backup."
  FILENAME=$(mc ls "backup/${BACKUP_BUCKET}" \
    | sort -k1,2 -r \
    | head -1 \
    | awk '{print $NF}')
  if [[ -z "${FILENAME}" ]]; then
    echo "[restore] ERROR: no backups found in minio://${BACKUP_BUCKET}" >&2
    exit 1
  fi
  echo "[restore] Selected: ${FILENAME}"
else
  FILENAME="$1"
fi

TMP_FILE="/tmp/${FILENAME}"

# ── Download ─────────────────────────────────────────────────────────────────
echo "[restore] Downloading minio://${BACKUP_BUCKET}/${FILENAME} …"
mc cp "backup/${BACKUP_BUCKET}/${FILENAME}" "${TMP_FILE}"
echo "[restore] Downloaded — $(du -sh "${TMP_FILE}" | cut -f1)"

# ── Safety prompt (skip in CI via RESTORE_FORCE=1) ───────────────────────────
if [[ "${RESTORE_FORCE:-0}" != "1" ]]; then
  echo ""
  echo "  !!  WARNING: This will DESTROY all data in ${DB_NAME}@${DB_HOST}  !!"
  echo ""
  read -r -p "  Type 'yes' to continue: " CONFIRM
  [[ "${CONFIRM}" == "yes" ]] || { echo "[restore] Aborted."; exit 1; }
fi

# ── Drop and recreate public schema ──────────────────────────────────────────
echo "[restore] Dropping existing schema …"
PGPASSWORD="${DB_PASSWORD}" psql \
  -h "${DB_HOST}" -p "${DB_PORT}" -U "${DB_USER}" -d "${DB_NAME}" \
  -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;" \
  --set ON_ERROR_STOP=on

# ── Restore ──────────────────────────────────────────────────────────────────
echo "[restore] Restoring …"
gunzip -c "${TMP_FILE}" \
  | PGPASSWORD="${DB_PASSWORD}" psql \
      -h "${DB_HOST}" -p "${DB_PORT}" -U "${DB_USER}" -d "${DB_NAME}" \
      --set ON_ERROR_STOP=on

rm -f "${TMP_FILE}"
echo "[restore] Done. Run 'alembic upgrade head' if migrations are pending."
