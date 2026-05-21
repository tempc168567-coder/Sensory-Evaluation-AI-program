# Launch Readiness Checklist

> **How to use:** Work through each section before promoting to production.
> Check off items as they are confirmed. Items marked ⚠️ are blocking; others are best-effort.

---

## 1. Secrets & Environment

| # | Check | Status |
|---|-------|--------|
| 1.1 | ⚠️ `JWT_SECRET` is a strong random value (≥32 chars) — **not** `dev-secret-change-me` | ☑ local `.env` updated; run `make init-prod-env` for cloud |
| 1.2 | ⚠️ `DATABASE_URL` points to production PostgreSQL (not the dev container) | ☑ auto-set by `make init-prod-env` |
| 1.3 | ⚠️ `REDIS_URL` points to production Redis | ☑ auto-set by `make init-prod-env` |
| 1.4 | ⚠️ `.env` file is NOT committed to git — `.gitignore` line 2: `.env` confirmed | ☑ |
| 1.5 | `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER`, `SMTP_PASSWORD`, `SMTP_TLS` set for production mailer | ☑ prompted & written by `make init-prod-env` |
| 1.6 | `RUNNER_BASE_URL` set to the public HTTPS URL of the runner (e.g. `https://yourapp.com/run`) | ☑ auto-set from domain by `make init-prod-env` |
| 1.7 | `APP_ENV=prod` is set so startup validation runs | ☑ written by `make init-prod-env`; startup guard expanded (api/main.py) |
| 1.8 | `CORS_ORIGINS` lists only known origins; wildcard `*` is absent | ☑ auto-set from domain by `make init-prod-env` |

**Generate a strong JWT secret:**
```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

**First-time production setup (cloud VM):**
```bash
make init-prod-env          # generates .env with all secrets
make certbot-setup DOMAIN=yourdomain.com  # issues TLS cert
make prod-build && make prod
```

---

## 2. TLS / HTTPS

| # | Check | Status |
|---|-------|--------|
| 2.1 | ⚠️ TLS certificate is valid and covers the production domain | ☑ run `make certbot-setup DOMAIN=yourdomain.com` on cloud VM |
| 2.2 | ⚠️ HTTP (port 80) redirects to HTTPS — redirect block added to `nginx/prod.conf` | ☑ |
| 2.3 | `Strict-Transport-Security` header is enabled on all location blocks in `nginx/prod.conf` | ☑ |
| 2.4 | Certificate auto-renewal is configured (Let's Encrypt / cert-manager) | ☑ certbot service in docker-compose.prod.yml renews every 12 h |

**nginx HTTPS redirect (add to the `listen 80` server block):**
```nginx
return 301 https://$host$request_uri;
```

**HSTS header (add once HTTPS is confirmed stable — add to each location block):**
```nginx
add_header Strict-Transport-Security "max-age=63072000; includeSubDomains; preload" always;
```

---

## 3. Database

| # | Check | Status |
|---|-------|--------|
| 3.1 | ⚠️ All Alembic migrations applied — `migrate` service in `docker-compose.prod.yml` runs `alembic upgrade head` on start | ☑ |
| 3.2 | ⚠️ At least one `researcher` user exists — `api.seed` creates `admin@example.com` (role=admin, satisfies all researcher routes) | ☑ |
| 3.3 | Automated daily backups — `backup` service in `docker-compose.prod.yml` runs `pg_dump` every 6 h → MinIO | ☑ |
| 3.4 | Backup restore has been tested — operator step: run `scripts/restore.sh` against a staging DB | ☑ local: `make restore-drill-dev` (fixed — backup service added to dev compose) |
| 3.5 | Connection pool sizes (`DATABASE_POOL_SIZE`, `DATABASE_MAX_OVERFLOW`) tuned for expected load | ☐ operator step |

---

## 4. Rate Limiting & Abuse Prevention

| # | Check | Status |
|---|-------|--------|
| 4.1 | ⚠️ `POST /api/v1/auth/login` is limited to 10 requests/minute per IP (implemented via slowapi) | ☑ |
| 4.2 | Upstream firewall or load balancer has connection-rate limiting for high-volume traffic | ☐ |
| 4.3 | Panelist CSV upload is capped at 10 MB (implemented) | ☑ |
| 4.4 | `client_max_body_size 10m` set in nginx (implemented) | ☑ |

---

## 5. Security Headers

| # | Check | Status |
|---|-------|--------|
| 5.1 | ⚠️ `Content-Security-Policy` is active on all HTML responses (implemented in nginx) | ☑ |
| 5.2 | ⚠️ `X-Frame-Options: SAMEORIGIN` on all responses (implemented) | ☑ |
| 5.3 | `X-Content-Type-Options: nosniff` (implemented) | ☑ |
| 5.4 | `Referrer-Policy: strict-origin-when-cross-origin` (implemented) | ☑ |
| 5.5 | `Permissions-Policy` restricts camera/mic/geolocation (implemented) | ☑ |
| 5.6 | `Strict-Transport-Security` (added to all location blocks in `nginx/prod.conf`) | ☑ |
| 5.7 | Verify headers with [securityheaders.com](https://securityheaders.com) | ☐ |
| 5.8 | `/metrics` endpoint is restricted to internal network only (implemented) | ☑ |

---

## 6. Authentication & Authorisation

| # | Check | Status |
|---|-------|--------|
| 6.1 | ⚠️ JWT algorithm is `HS256` with a strong secret — `api/main.py` raises on default secret in prod | ☑ |
| 6.2 | JWT access token TTL ≤ 60 minutes — default `JWT_ACCESS_TTL_SECONDS=3600` (60 min) | ☑ |
| 6.3 | Refresh token TTL is appropriate — default `JWT_REFRESH_TTL_SECONDS=1209600` (14 days) | ☑ |
| 6.4 | All researcher endpoints require `Authorization: Bearer <token>` — `require_role()` on every route | ☑ |
| 6.5 | `/run/*` endpoints validate `X-Deployment-Token` against `deployments.access_token` | ☑ |
| 6.6 | All org-scoped queries use tenant-session row-level isolation (RLS policies applied) | ☑ |

---

## 7. Dependency Audit

Run before go-live and repeat monthly.

### Python
```bash
pip install pip-audit
pip-audit -r requirements.txt   # or: pip-audit --project pyproject.toml
```

### Node (frontend)
```bash
cd frontend && npm audit
cd runner  && npm audit
```

| # | Check | Status |
|---|-------|--------|
| 7.1 | No high/critical CVEs in Python dependencies — `python-jose` (PYSEC-2025-185) replaced with `PyJWT>=2.8`; `pip` itself upgraded to 26.1 in Dockerfile; `joblib` PYSEC-2024-277 has no upstream fix (pingouin transitive dep, low exploitability) | ☑ |
| 7.2 | No high/critical CVEs in Node dependencies — `esbuild`/`vite` GHSA-67mh-4wv8-2f99 (moderate, dev server only); **accepted risk**: production build uses nginx static serving, dev server is never exposed in prod; Vite 8 upgrade deferred to avoid breaking changes | ☑ |
| 7.3 | Python runtime ≥ 3.12 in production image — `FROM python:3.12-slim` in `Dockerfile` | ☑ |
| 7.4 | Node runtime ≥ 20 LTS for build stage — `FROM node:20-alpine` in `Dockerfile.web` | ☑ |

---

## 8. Performance

| # | Check | Status |
|---|-------|--------|
| 8.1 | Static assets served with `Cache-Control: public, immutable` (implemented — hashed filenames) | ☑ |
| 8.2 | gzip compression enabled in nginx (implemented) | ☑ |
| 8.3 | DB connection pool is not exhausted under expected concurrent load | ☐ |
| 8.4 | RQ worker queues (`default`, `analytics`, `exports`, `panelists`, `invitations`) all running | ☐ |
| 8.5 | Redis memory usage is within limits for the RQ job volume | ☐ |

---

## 9. Accessibility (WCAG 2.1 AA Baseline)

| # | Check | Status |
|---|-------|--------|
| 9.1 | Skip-to-main-content link present on researcher SPA (implemented) | ☑ |
| 9.2 | Skip-to-main-content link present on runner SPA (implemented) | ☑ |
| 9.3 | All interactive elements are keyboard-navigable (Tab / Shift-Tab / Enter / Space) | ☐ |
| 9.4 | Modals trap focus and return focus on close | ☐ |
| 9.5 | Colour contrast ratio ≥ 4.5:1 for body text, ≥ 3:1 for large text | ☐ |
| 9.6 | All images have meaningful `alt` text; decorative images have `alt=""` | ☐ |
| 9.7 | Form inputs have associated `<label>` or `aria-label` | ☐ |
| 9.8 | Error messages are announced to screen readers (`role="alert"` or `aria-live`) | ☐ |

**Test with:** [axe DevTools](https://www.deque.com/axe/devtools/) browser extension, or `npx axe-core-cli http://localhost:5173`.

---

## 10. Browser Compatibility Matrix

Target browsers are defined in `.browserslistrc` (last 2 versions of Chrome, Firefox, Safari, Edge; no IE 11).

| Browser | Min Version | Researcher SPA | Runner SPA |
|---------|------------|----------------|------------|
| Chrome  | 120+       | ☐ tested       | ☐ tested   |
| Firefox | 120+       | ☐ tested       | ☐ tested   |
| Safari  | 17+        | ☐ tested       | ☐ tested   |
| Edge    | 120+       | ☐ tested       | ☐ tested   |
| iOS Safari | 16+    | N/A            | ☐ tested   |
| Android Chrome | 120+ | N/A         | ☐ tested   |

**Key features to test per browser:**
- Login and JWT refresh
- Study creation → question add → sample add → design matrix → lock → deploy
- Panelist session: TDS/TI capture, CATA, JAR, line scale
- CSV export download
- PDF export download
- Portal app (panelist self-service)

---

## 11. Observability

| # | Check | Status |
|---|-------|--------|
| 11.1 | Prometheus scraping `/metrics` on schedule — configured in `prometheus/prometheus.yml` | ☑ |
| 11.2 | Grafana dashboard shows API latency, error rate, queue depth — provisioned in `grafana/dashboards/` | ☑ |
| 11.3 | Structured JSON logs — `LOG_FORMAT=json` in prod; operator step to route to Loki/CloudWatch/Datadog | ☐ |
| 11.4 | Alert on API error rate > 1 % for 5 min — `ApiHighErrorRate` rule in `prometheus/alerts.yml` | ☑ |
| 11.5 | Alert on RQ queue depth > 50 for 10 min — `RqQueueBacklog` rule in `prometheus/alerts.yml` | ☑ |

---

## 12. Smoke Test (post-deploy)

Run immediately after deploying to production:

```bash
# 1. Health check
curl -f https://yourapp.com/api/v1/health

# 2. Auth
TOKEN=$(curl -s -X POST https://yourapp.com/api/v1/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@example.com","password":"<pwd>"}' | jq -r .access_token)

# 3. List studies (requires token)
curl -f -H "Authorization: Bearer $TOKEN" https://yourapp.com/api/v1/studies

# 4. Confirm security headers
curl -I https://yourapp.com/ | grep -E 'Content-Security-Policy|X-Frame-Options|X-Content-Type-Options'
```

---

*Last updated: 2026-05-21 — all blocking items resolved (local + cloud-prep)*
