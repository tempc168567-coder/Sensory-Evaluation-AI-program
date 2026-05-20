"""Auth flow tests — login, /me, token validation."""
import pytest


class TestLogin:
    async def test_success(self, client):
        r = await client.post("/api/v1/auth/login", json={
            "email": "testadmin@example.com",
            "password": "testpassword123",
        })
        assert r.status_code == 200
        body = r.json()
        assert "access_token" in body
        assert body["access_token"]
        assert body["expires_in"] > 0

    async def test_wrong_password(self, client):
        r = await client.post("/api/v1/auth/login", json={
            "email": "testadmin@example.com",
            "password": "wrongpassword",
        })
        assert r.status_code == 401

    async def test_unknown_email(self, client):
        r = await client.post("/api/v1/auth/login", json={
            "email": "nobody@example.com",
            "password": "any",
        })
        assert r.status_code == 401

    async def test_missing_body(self, client):
        r = await client.post("/api/v1/auth/login", json={})
        assert r.status_code == 422


class TestMe:
    async def test_ok(self, client, auth):
        r = await client.get("/api/v1/auth/me", headers=auth)
        assert r.status_code == 200
        body = r.json()
        assert body["email"] == "testadmin@example.com"
        assert len(body["organizations"]) == 1

    async def test_missing_token(self, client):
        r = await client.get("/api/v1/auth/me")
        assert r.status_code == 401

    async def test_invalid_token(self, client):
        r = await client.get("/api/v1/auth/me",
                             headers={"Authorization": "Bearer garbage.token.value"})
        assert r.status_code == 401

    async def test_malformed_header(self, client):
        r = await client.get("/api/v1/auth/me",
                             headers={"Authorization": "NotBearer abc"})
        assert r.status_code == 401
