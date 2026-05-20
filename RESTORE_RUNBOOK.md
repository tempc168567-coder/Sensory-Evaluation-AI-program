# Sensory Platform — Backup & Restore Runbook

## Overview

| Mechanism | Frequency | Retention | Location |
|-----------|-----------|-----------|----------|
| Logical backup (`pg_dump`) | Every 6 h (configurable) | `BACKUP_RETENTION_DAYS` (default 30 d) | MinIO bucket `sensory-backups` |
| WAL archive | Continuous (opt-in) | Manual | MinIO bucket `sensory-wal` |

The `backup` container runs `scripts/backup.sh` on a loop. WAL archiving
requires switching to the custom PostgreSQL image — see [Enabling WAL Archiving](#enabling-wal-archiving-optional).

---

## Quick reference

```bash
make backup            # trigger immediate pg_dump now
make list-backups      # show all backups in MinIO
make restore           # restore the latest backup (prompts for confirmation)
make restore FILENAME=sensory_20260520T060000Z.sql.gz  # restore specific file
make restore-drill     # quarterly integrity drill (non-destructive)
```

---

## 1. Before you restore

**Checklist — complete all items before touching the database:**

- [ ] Notify all active users and close deployments (or put the app in maintenance mode)
- [ ] Record the current DB state: `make list-backups` — note the latest backup name
- [ ] Confirm the target backup exists: `make list-backups | grep <date>`
- [ ] Ensure you have valid credentials in `.env` (`DB_PASSWORD`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`)
- [ ] Take a final emergency backup of the current state before overwriting:
  ```bash
  make backup
  ```

---

## 2. Restore the latest backup

```bash
make restore
```

The script will:
1. Configure `mc` with the MinIO credentials from `.env`
2. Download the most recent `sensory_*.sql.gz` from `sensory-backups`
3. Print a **WARNING** and prompt you to type `yes` to proceed
4. Drop and recreate the `public` schema
5. Pipe the decompressed SQL into `psql`

After restore, **always run migrations** in case the backup predates current schema:

```bash
make migrate
```

Then run the smoke test to verify:

```bash
docker compose -f docker-compose.prod.yml exec api \
  python -m pytest db/tests/test_rls_smoke.py -v
```

---

## 3. Restore a specific backup

```bash
make list-backups       # find the filename you want
make restore FILENAME=sensory_20260518T120000Z.sql.gz
```

---

## 4. Emergency non-interactive restore (CI / automation)

```bash
RESTORE_FORCE=1 make restore FILENAME=sensory_20260518T120000Z.sql.gz
```

`RESTORE_FORCE=1` skips the confirmation prompt. **Never use this against production
without a prior manual confirmation step.**

---

## 5. Point-in-time recovery (WAL archive)

WAL archiving must be enabled (see [below](#enabling-wal-archiving-optional)).
PITR requires three steps:

```
1. Restore the most recent base backup (logical or physical) before the target time.
2. Place a recovery.conf / recovery_target_time in the PostgreSQL data directory.
3. Start PostgreSQL — it replays WAL segments until the target time and stops.
```

### Step-by-step

```bash
# 1. Identify the base backup just before your target time
make list-backups

# 2. Restore it (skip the post-restore migration for now)
RESTORE_FORCE=1 make restore FILENAME=sensory_<BEFORE_TARGET>.sql.gz

# 3. List WAL segments in MinIO around your target time
docker compose -f docker-compose.prod.yml exec backup \
  sh -c 'mc alias set w http://$MINIO_ENDPOINT $MINIO_ACCESS_KEY $MINIO_SECRET_KEY --quiet && mc ls w/$WAL_BUCKET | grep <date>'

# 4. Download the WAL segments and place them in the PostgreSQL restore_wal/ directory.
#    Then configure restore_command in postgresql.conf:
#      restore_command = 'mc cp wal/<WAL_BUCKET>/%f %p'
#      recovery_target_time = '2026-05-20 14:30:00 UTC'
#      recovery_target_action = promote

# 5. Restart PostgreSQL and tail the logs until recovery completes
docker compose -f docker-compose.prod.yml restart db
docker compose -f docker-compose.prod.yml logs -f db

# 6. Run migrations once recovery is confirmed
make migrate
```

> **Note:** For the current single-VM docker-compose deployment, logical backups
> (pg_dump every 6 h) are the primary recovery path. WAL-based PITR is available
> when the custom PostgreSQL image is enabled.

---

## 6. Quarterly restore drill (mandatory)

Run the drill once per quarter to verify backup integrity without touching production:

```bash
make restore-drill
```

This command:
1. Creates a throw-away `sensory_drill` database on the production DB host
2. Restores the latest backup into it (`RESTORE_FORCE=1`)
3. Runs `alembic upgrade head` to verify schema compatibility
4. Drops `sensory_drill`
5. Exits non-zero on any failure

**Schedule:** Calendar event — first Tuesday of each quarter (Jan, Apr, Jul, Oct).
The drill takes 5–10 minutes. Record pass/fail in the incident log.

---

## 7. Enabling WAL archiving (optional)

By default the project uses `postgres:15` with no WAL archiving. To enable:

1. Switch the `db` service in `docker-compose.prod.yml` to the custom image:

```yaml
db:
  build:
    context: .
    dockerfile: docker/postgres/Dockerfile
  command: >
    postgres
      -c wal_level=replica
      -c archive_mode=on
      -c "archive_command=/archive.sh %p %f"
      -c max_wal_senders=3
      -c wal_keep_size=256
  environment:
    MINIO_ENDPOINT: ${MINIO_ENDPOINT}
    MINIO_ACCESS_KEY: ${MINIO_ACCESS_KEY}
    MINIO_SECRET_KEY: ${MINIO_SECRET_KEY}
    WAL_BUCKET: ${WAL_BUCKET:-sensory-wal}
```

2. Rebuild and restart:
```bash
docker compose -f docker-compose.prod.yml build db
docker compose -f docker-compose.prod.yml up -d db
```

3. Verify archiving is active:
```bash
docker compose -f docker-compose.prod.yml exec db \
  psql -U sensory sensory -c "SELECT pg_walfile_name(pg_current_wal_lsn());"
# Then after a few seconds, check MinIO:
docker compose -f docker-compose.prod.yml exec backup \
  sh -c 'mc alias set w http://$MINIO_ENDPOINT $MINIO_ACCESS_KEY $MINIO_SECRET_KEY --quiet && mc ls w/$WAL_BUCKET | tail -5'
```

---

## 8. Backup verification

Verify that recent backups are being created and are non-zero:

```bash
make list-backups
```

Expected output — at least one entry within the last 6 hours:
```
2026-05-20 06:00:03 UTC  45 MiB  sensory_20260520T060000Z.sql.gz
2026-05-20 00:00:02 UTC  44 MiB  sensory_20260520T000000Z.sql.gz
```

Alert condition: no backup newer than 8 hours → page on-call.

---

## 9. Key environment variables

| Variable | Default | Purpose |
|----------|---------|---------|
| `BACKUP_BUCKET` | `sensory-backups` | MinIO bucket for logical backups |
| `BACKUP_RETENTION_DAYS` | `30` | Delete backups older than N days |
| `WAL_BUCKET` | `sensory-wal` | MinIO bucket for WAL segments |
| `MINIO_ENDPOINT` | `minio:9000` | MinIO host:port (no scheme) |
| `MINIO_ACCESS_KEY` | — | MinIO access key |
| `MINIO_SECRET_KEY` | — | MinIO secret key |
| `DB_PASSWORD` | — | PostgreSQL password (also `PGPASSWORD`) |
| `RESTORE_FORCE` | `0` | Set to `1` to skip confirmation prompt |

---

## 10. Contacts & escalation

| Role | Action |
|------|--------|
| On-call engineer | First response — run `make list-backups`, attempt `make restore` |
| Database owner | Escalate if restore fails or WAL recovery needed |
| Platform lead | Data loss > 6 h or WAL archive gap detected |
