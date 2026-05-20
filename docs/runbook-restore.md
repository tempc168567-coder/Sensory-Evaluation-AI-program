# Sensory Platform — Backup & Restore Runbook

## Overview

Two complementary backup tiers:

| Tier | Method | Frequency | Recovery point | Where stored |
|---|---|---|---|---|
| 1 | `pg_dump` (logical) | Every 6 h (automatic) | ≤ 6 h ago | MinIO `sensory-backups` |
| 2 | WAL archive (physical) | Continuous (opt-in) | Any point in time | MinIO `sensory-wal` |

Tier 1 is enabled by default. Tier 2 requires the custom PostgreSQL image (see [Enabling WAL Archiving](#enabling-wal-archiving-tier-2)).

---

## Quick Reference

```bash
# List available backups
make list-backups

# Restore latest backup (prompts for confirmation)
make restore

# Restore specific backup
make restore FILENAME=sensory_20260520T060000Z.sql.gz

# Skip confirmation prompt (for CI/automation)
make restore RESTORE_FORCE=1

# Run quarterly restore drill (non-destructive, uses a temp DB)
make restore-drill
```

---

## Tier 1 — pg_dump Restore

### When to use
- You need to recover from data loss or corruption.
- You are migrating to a new host.
- RPO (Recovery Point Objective) of ≤ 6 h is acceptable.

### Procedure

**Step 1 — Assess the situation**
```bash
# Check what backups are available
make list-backups
# Output: sorted newest-first, e.g.
#   2026-05-20T18:00:00Z  sensory_20260520T180000Z.sql.gz  45.2 MiB
#   2026-05-20T12:00:00Z  sensory_20260520T120000Z.sql.gz  44.9 MiB
```

**Step 2 — Stop the application** (prevents new writes during restore)
```bash
docker compose -f docker-compose.prod.yml stop api worker-analysis \
  worker-exports worker-panelists worker-invitations
```

**Step 3 — Restore**
```bash
# Restore the latest backup
make restore

# Or restore a specific point in time
make restore FILENAME=sensory_20260520T120000Z.sql.gz
```

The script will:
1. Download the selected backup from MinIO.
2. Prompt `"Type 'yes' to continue"` — verify the correct target DB.
3. Drop and recreate the `public` schema.
4. Pipe the decompressed dump through `psql`.

**Step 4 — Apply any pending migrations**
```bash
make migrate
```

**Step 5 — Restart the application**
```bash
docker compose -f docker-compose.prod.yml up -d
```

**Step 6 — Verify**
```bash
# Smoke-check: list studies should return HTTP 200
curl -s -o /dev/null -w "%{http_code}" \
  -H "Authorization: Bearer <token>" \
  http://localhost/api/v1/studies
```

---

## Tier 2 — WAL Archive (Point-in-Time Recovery)

### Enabling WAL Archiving

The `docker/postgres/Dockerfile` builds a custom PostgreSQL image with `mc` pre-installed.

**Step 1 — Build the custom image**
```bash
docker build -t sensory-postgres docker/postgres/
```

**Step 2 — Switch `docker-compose.prod.yml`**

Replace the `db` service `image:` line with a `build:` block and add the WAL configuration flags:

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
  restart: unless-stopped
  env_file: .env
  environment:
    POSTGRES_USER:     ${DB_USER:-sensory}
    POSTGRES_PASSWORD: ${DB_PASSWORD:?}
    POSTGRES_DB:       ${DB_NAME:-sensory}
    MINIO_ENDPOINT:    ${MINIO_ENDPOINT}
    MINIO_ACCESS_KEY:  ${MINIO_ACCESS_KEY}
    MINIO_SECRET_KEY:  ${MINIO_SECRET_KEY}
    WAL_BUCKET:        ${WAL_BUCKET:-sensory-wal}
  volumes:
    - db-data:/var/lib/postgresql/data
  healthcheck:
    test: ["CMD-SHELL", "pg_isready -U ${DB_USER:-sensory}"]
    interval: 10s
    retries: 10
```

**Step 3 — Take a base backup**

After enabling archiving, take an initial base backup. WAL segments after this point can be replayed during recovery:

```bash
docker compose -f docker-compose.prod.yml exec db \
  sh -c 'PGPASSWORD=$POSTGRES_PASSWORD pg_basebackup \
    -h localhost -U $POSTGRES_USER \
    -D /tmp/basebackup \
    -Ft -z -Xs -P'
# Upload the base backup to MinIO
docker compose -f docker-compose.prod.yml exec db \
  sh -c 'mc alias set wal http://$MINIO_ENDPOINT $MINIO_ACCESS_KEY $MINIO_SECRET_KEY --quiet && \
         mc cp /tmp/basebackup/base.tar.gz wal/$WAL_BUCKET/base/$(date -u +%Y%m%dT%H%M%SZ).tar.gz'
```

### PITR Restore Procedure

**Step 1 — Stop the application**
```bash
docker compose -f docker-compose.prod.yml stop api \
  worker-analysis worker-exports worker-panelists worker-invitations
```

**Step 2 — Download and extract the base backup**
```bash
docker compose -f docker-compose.prod.yml exec db bash -c '
  mc alias set wal http://$MINIO_ENDPOINT $MINIO_ACCESS_KEY $MINIO_SECRET_KEY --quiet
  # List base backups and pick the one before your target time
  mc ls wal/$WAL_BUCKET/base/ | sort -r | head -5

  # Download and extract
  mc cp wal/$WAL_BUCKET/base/<chosen>.tar.gz /tmp/base.tar.gz
  rm -rf /var/lib/postgresql/data/*
  tar -xzf /tmp/base.tar.gz -C /var/lib/postgresql/data/
  rm /tmp/base.tar.gz
'
```

**Step 3 — Create `recovery.conf` (PostgreSQL 12+: `recovery.signal` + `postgresql.conf`)**
```bash
docker compose -f docker-compose.prod.yml exec db bash -c '
  cat > /var/lib/postgresql/data/postgresql.auto.conf <<EOF
restore_command = '"'"'mc cp wal/$WAL_BUCKET/%f %p'"'"'
recovery_target_time = '"'"'2026-05-20 15:30:00 UTC'"'"'
recovery_target_action = '"'"'promote'"'"'
EOF
  touch /var/lib/postgresql/data/recovery.signal
'
```

Replace `2026-05-20 15:30:00 UTC` with your target time.

**Step 4 — Start PostgreSQL** (it will replay WAL until the target time)
```bash
docker compose -f docker-compose.prod.yml start db
# Watch logs — recovery is done when you see "database system is ready to accept connections"
docker compose -f docker-compose.prod.yml logs -f db
```

**Step 5 — Run migrations and restart**
```bash
make migrate
docker compose -f docker-compose.prod.yml up -d
```

---

## Quarterly Restore Drill

The drill restores the latest backup into a throw-away database (`sensory_drill`) and verifies that migrations apply cleanly. It does **not** affect the production database.

```bash
make restore-drill
```

**Schedule:** Run this drill once per quarter (e.g., first Monday of Jan/Apr/Jul/Oct).

**Record the result:**

| Date | Duration | Backup used | Outcome | Notes |
|---|---|---|---|---|
| 2026-07-07 | 4 min 12 s | sensory_20260707T060000Z.sql.gz | Pass | — |

Keep this table in your team's ops wiki or incident log.

---

## Backup Retention Policy

| Tier | Retention | Managed by |
|---|---|---|
| pg_dump | `BACKUP_RETENTION_DAYS` (default: 30 days) | `backup.sh` — prunes automatically after each run |
| WAL archive | Manual | Review and prune `sensory-wal` in MinIO console (`:9001`) every 90 days |

---

## Monitoring Backup Health

The `backup` service logs to stdout. Check that recent runs completed:

```bash
docker compose -f docker-compose.prod.yml logs --tail=50 backup
# Expected output contains "[backup] Done." every ~6 hours
```

Verify the latest backup exists and is fresh:

```bash
make list-backups
# The most recent entry should be within the last 6 hours
```

Alert if no backup appears within 8 hours — set up a MinIO notification or a simple cron health check in your monitoring system.

---

## Emergency Contacts

| Role | Responsibility |
|---|---|
| On-call engineer | Trigger restore, validate application |
| Database admin | PITR recovery, WAL triage |
| Product owner | Approve data-loss tradeoffs during recovery |
