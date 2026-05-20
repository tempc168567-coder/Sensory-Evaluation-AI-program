#!/usr/bin/env bash
# Sensory Platform — logical backup script (pg_dump → MinIO).
#
# Runs automatically every 6 h inside the `backup` Docker service.
# Can also be triggered manually:
#   make backup                      # via docker exec
#   docker compose -f docker-compose.prod.yml exec backup backup.sh
#
# Environment variables (all provided by docker-compose env_file):
#   DB_HOST, DB_PORT, DB_USER, DB_NAME, DB_PASSWORD
#   MINIO_ENDPOINT, MINIO_ACCESS_KEY, MINIO_SECRET_KEY
#   BACKUP_BUCKET          (default: sensory-backups)
#   BACKUP_RETENTION_DAYS  (default: 30)

set -euo pipefail

: "${DB_HOST:=db}"
: "${DB_PORT:=5432}"
: "${DB_USER:=sensory}"
: "${DB_NAME:=sensory}"
: "${BACKUP_BUCKET:=sensory-backups}"
: "${BACKUP_RETENTION_DAYS:=30}"

TIMESTAMP=$(date -u +"%Y%m%dT%H%M%SZ")
FILENAME="sensory_${TIMESTAMP}.sql.gz"
TMP_FILE="/tmp/${FILENAME}"

echo "[backup][$(date -u +%FT%TZ)] Starting pg_dump → ${FILENAME}"

# ── 1. Dump ──────────────────────────────────────────────────────────────────
PGPASSWORD="${DB_PASSWORD}" pg_dump \
  -h "${DB_HOST}" \
  -p "${DB_PORT}" \
  -U "${DB_USER}" \
  -d "${DB_NAME}" \
  --no-owner \
  --no-acl \
  --format=plain \
  | gzip -9 > "${TMP_FILE}"

SIZE=$(du -sh "${TMP_FILE}" | cut -f1)
echo "[backup] Dump complete — ${SIZE}"

# ── 2. Configure mc and upload ───────────────────────────────────────────────
mc alias set backup "http://${MINIO_ENDPOINT}" \
  "${MINIO_ACCESS_KEY}" "${MINIO_SECRET_KEY}" --quiet

mc mb --ignore-existing "backup/${BACKUP_BUCKET}"

mc cp "${TMP_FILE}" "backup/${BACKUP_BUCKET}/${FILENAME}"
echo "[backup] Uploaded → minio://${BACKUP_BUCKET}/${FILENAME}"

rm -f "${TMP_FILE}"

# ── 3. Prune backups older than BACKUP_RETENTION_DAYS ───────────────────────
RETENTION_HOURS=$(( BACKUP_RETENTION_DAYS * 24 ))
PRUNED=$(mc rm --recursive --force \
  --older-than "${RETENTION_HOURS}h" \
  "backup/${BACKUP_BUCKET}/" 2>&1 || true)
[[ -n "${PRUNED}" ]] && echo "[backup] Pruned: ${PRUNED}"

echo "[backup] Done."
