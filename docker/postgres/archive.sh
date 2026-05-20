#!/usr/bin/env bash
# WAL archive command — called by PostgreSQL as:
#   archive_command = '/archive.sh %p %f'
#
# %p = full path to the WAL segment file
# %f = filename only (e.g. 000000010000000000000001)
#
# PostgreSQL retries the archive_command until it exits 0.
# Any non-zero exit causes PostgreSQL to retry later.

set -euo pipefail

WAL_FILE_PATH="$1"
WAL_FILE_NAME="$2"

: "${MINIO_ENDPOINT:?MINIO_ENDPOINT not set}"
: "${MINIO_ACCESS_KEY:?MINIO_ACCESS_KEY not set}"
: "${MINIO_SECRET_KEY:?MINIO_SECRET_KEY not set}"
: "${WAL_BUCKET:=sensory-wal}"

# Configure mc alias (idempotent; --quiet suppresses startup messages)
mc alias set wal "http://${MINIO_ENDPOINT}" \
  "${MINIO_ACCESS_KEY}" "${MINIO_SECRET_KEY}" --quiet

mc mb --ignore-existing "wal/${WAL_BUCKET}"

mc cp "${WAL_FILE_PATH}" "wal/${WAL_BUCKET}/${WAL_FILE_NAME}"
