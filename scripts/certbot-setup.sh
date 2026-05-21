#!/usr/bin/env bash
# Sensory Platform — initial Let's Encrypt certificate issuance.
#
# Runs certbot in standalone mode (temporarily binds port 80) to obtain
# the initial TLS certificate before the application stack is started.
# Once certs are in place, the certbot service in docker-compose.prod.yml
# handles renewals automatically via webroot mode.
#
# Usage (on the cloud VM, before `make prod`):
#   bash scripts/certbot-setup.sh yourdomain.com [admin@yourdomain.com]
#
# Prerequisites:
#   - Port 80 is open and not in use (stop nginx/app stack first)
#   - Docker is installed
#   - DNS A record for the domain points to this VM

set -euo pipefail

DOMAIN="${1:?Usage: $0 <domain> [email]}"
EMAIL="${2:-admin@${DOMAIN}}"

echo "=== Sensory Platform — Let's Encrypt Certificate Setup ==="
echo "  Domain : ${DOMAIN}"
echo "  Email  : ${EMAIL}"
echo ""

# ── Stop any running app stack that may be using port 80 ─────────────────────
if docker compose -f docker-compose.prod.yml ps --services --filter status=running 2>/dev/null | grep -q web; then
  echo "Stopping web container to free port 80…"
  docker compose -f docker-compose.prod.yml stop web
fi

# ── Issue certificate in standalone mode ─────────────────────────────────────
echo "Requesting certificate…"
docker run --rm \
  -v /etc/letsencrypt:/etc/letsencrypt \
  -v /var/lib/letsencrypt:/var/lib/letsencrypt \
  -p 80:80 \
  certbot/certbot:latest certonly \
    --standalone \
    --non-interactive \
    --agree-tos \
    --email "${EMAIL}" \
    -d "${DOMAIN}"

echo ""
echo "✓ Certificate issued: /etc/letsencrypt/live/${DOMAIN}/"
echo ""

# ── Verify SSL_CERT_DIR is set in .env ───────────────────────────────────────
if [[ -f .env ]]; then
  CURRENT_DIR=$(grep '^SSL_CERT_DIR=' .env | cut -d= -f2 || true)
  EXPECTED_DIR="/etc/letsencrypt/live/${DOMAIN}"
  if [[ "${CURRENT_DIR}" != "${EXPECTED_DIR}" ]]; then
    echo "Updating SSL_CERT_DIR in .env…"
    if grep -q '^SSL_CERT_DIR=' .env; then
      sed -i "s|^SSL_CERT_DIR=.*|SSL_CERT_DIR=${EXPECTED_DIR}|" .env
    else
      echo "SSL_CERT_DIR=${EXPECTED_DIR}" >> .env
    fi
    echo "✓ SSL_CERT_DIR=${EXPECTED_DIR}"
  fi
fi

echo ""
echo "Next steps:"
echo "  1. make prod-build && make prod"
echo "  2. certbot renew is handled automatically by the certbot service"
echo "  3. Verify: curl -f https://${DOMAIN}/api/v1/health/healthz"
