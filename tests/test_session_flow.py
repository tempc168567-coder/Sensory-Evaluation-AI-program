"""End-to-end session flow tests.

These tests require Redis to be available at the configured REDIS_URL.
They are marked `integration` and can be skipped with:

    pytest -m "not integration"
"""
import pytest

from tests.conftest import build_triangle_deployment


def _redis_available() -> bool:
    import os

    import redis as sync_redis
    try:
        r = sync_redis.from_url(os.environ.get("REDIS_URL", "redis://localhost:6379/15"))
        r.ping()
        r.close()
        return True
    except Exception:
        return False


pytestmark = pytest.mark.skipif(
    not _redis_available(),
    reason="Redis not available — skipping session flow tests",
)


class TestDeploymentInfo:
    async def test_get_deployment_info(self, client, auth, ids):
        dep = await build_triangle_deployment(client, auth, ids)
        token = dep["access_token"]

        r = await client.get(
            "/api/v1/run/deployment-info",
            headers={"X-Deployment-Token": token},
        )
        assert r.status_code == 200
        body = r.json()
        assert body["name"] == "Test Run"
        assert body["mode"] == "online"
        assert "organization_name" in body

    async def test_invalid_token(self, client):
        r = await client.get(
            "/api/v1/run/deployment-info",
            headers={"X-Deployment-Token": "bad-token"},
        )
        assert r.status_code in (403, 410)

    async def test_missing_token(self, client):
        r = await client.get("/api/v1/run/deployment-info")
        assert r.status_code == 403


class TestFullSessionFlow:
    async def test_start_submit_complete(self, client, auth, ids):
        dep = await build_triangle_deployment(client, auth, ids)
        token = dep["access_token"]

        # Start session
        r = await client.post("/api/v1/run/sessions", json={
            "external_id": "TP001",
            "locale": "en",
        }, headers={"X-Deployment-Token": token})
        assert r.status_code == 201, r.text
        session_data = r.json()

        session_id = session_data["session_id"]
        session_token = session_data["session_token"]
        questionnaire = session_data["questionnaire"]

        assert len(questionnaire["questions"]) >= 1
        assert len(questionnaire["servings"]) >= 1

        question = questionnaire["questions"][0]
        serving = questionnaire["servings"][0]

        # Submit response (pick the first serving's blind code)
        r = await client.post(
            f"/api/v1/run/sessions/{session_id}/responses",
            json={
                "question_id": question["id"],
                "serving_id": serving["id"],
                "duration_ms": 3500,
                "values": [{"value_type": "text", "text_value": serving["blind_code"]}],
            },
            headers={"X-Session-Token": session_token},
        )
        assert r.status_code == 201
        assert r.json()["accepted"] is True

        # Complete session
        r = await client.post(
            f"/api/v1/run/sessions/{session_id}/complete",
            headers={"X-Session-Token": session_token},
        )
        assert r.status_code == 200
        assert r.json()["status"] == "completed"

    async def test_unknown_external_id_returns_404(self, client, auth, ids):
        dep = await build_triangle_deployment(client, auth, ids)
        token = dep["access_token"]

        r = await client.post("/api/v1/run/sessions", json={
            "external_id": "NO-SUCH-EVALUATOR", "locale": "en",
        }, headers={"X-Deployment-Token": token})
        assert r.status_code == 404, r.text

    async def test_missing_both_identifiers_returns_422(self, client, auth, ids):
        dep = await build_triangle_deployment(client, auth, ids)
        token = dep["access_token"]

        r = await client.post("/api/v1/run/sessions", json={
            "locale": "en",
        }, headers={"X-Deployment-Token": token})
        assert r.status_code == 422, r.text

    async def test_cannot_reuse_session_token_after_complete(self, client, auth, ids):
        dep = await build_triangle_deployment(client, auth, ids)
        token = dep["access_token"]

        r = await client.post("/api/v1/run/sessions", json={
            "external_id": "TP001", "locale": "en",
        }, headers={"X-Deployment-Token": token})
        session_id = r.json()["session_id"]
        session_token = r.json()["session_token"]

        # Complete immediately (skip response)
        await client.post(
            f"/api/v1/run/sessions/{session_id}/complete",
            headers={"X-Session-Token": session_token},
        )

        # Attempt to complete again — token should be invalidated
        r = await client.post(
            f"/api/v1/run/sessions/{session_id}/complete",
            headers={"X-Session-Token": session_token},
        )
        assert r.status_code in (401, 403, 404)
