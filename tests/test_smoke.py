"""End-to-end smoke test for the walking skeleton.

Runs against a live container stack:
  docker compose up -d
  pytest tests/test_smoke.py -m smoke

Verifies the happy path: login → me → create study → list studies.
"""
import os

import httpx
import pytest

pytestmark = pytest.mark.smoke

BASE = os.environ.get("API_BASE", "http://localhost:8000")


@pytest.fixture(scope="module")
def client():
    return httpx.Client(base_url=BASE, timeout=10.0)


def test_healthz(client: httpx.Client) -> None:
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["status"] == "alive"


def test_readyz(client: httpx.Client) -> None:
    r = client.get("/readyz")
    assert r.status_code == 200
    body = r.json()
    assert body["ready"] is True
    assert body["checks"]["db"] == "ok"
    assert body["checks"]["redis"] == "ok"


def test_login_and_create_study(client: httpx.Client) -> None:
    r = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.com", "password": "admin1234"},
    )
    assert r.status_code == 200, r.text
    auth = r.json()
    token = auth["access_token"]
    assert auth["user"]["email"] == "admin@example.com"
    org_id = auth["user"]["organizations"][0]["id"]

    headers = {
        "Authorization": f"Bearer {token}",
        "X-Organization-Id": org_id,
    }

    r = client.get("/api/v1/auth/me", headers=headers)
    assert r.status_code == 200, r.text

    code = f"SMK-{os.urandom(3).hex().upper()}"
    r = client.post(
        "/api/v1/studies",
        headers=headers,
        json={
            "code": code,
            "title": "Smoke test study",
            "method": "consumer",
            "description": "created by E2E test",
        },
    )
    assert r.status_code == 201, r.text
    study = r.json()
    assert study["code"] == code

    r = client.get("/api/v1/studies", headers=headers)
    assert r.status_code == 200, r.text
    assert any(s["code"] == code for s in r.json())
