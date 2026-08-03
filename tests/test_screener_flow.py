"""Screener / quota engine + show_when validation tests.

API-level tests (validation) run against the test DB only; the full runtime
flow tests need Redis and are skipped when it is unavailable (same pattern as
test_session_flow.py).
"""
from datetime import datetime, timedelta, timezone

import pytest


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


# ── Scaffold: consumer study (screener question + hedonic), no design matrix ──

async def build_consumer_deployment(client, auth, screener=None, code_suffix=""):
    r = await client.post("/api/v1/studies", json={
        "code": f"SCR{code_suffix or datetime.now().strftime('%H%M%S%f')[:10]}",
        "title": "Screener Study", "method": "consumer",
    }, headers=auth)
    assert r.status_code == 201, r.text
    study_id = r.json()["id"]

    r = await client.post(f"/api/v1/studies/{study_id}/versions", json={}, headers=auth)
    assert r.status_code == 201, r.text
    version_no = r.json()["version_no"]
    base = f"/api/v1/studies/{study_id}/versions/{version_no}"

    r = await client.post(f"{base}/questions", json={
        "order_no": 1, "type": "demographic", "code": "AGE",
        "prompt": "How old are you?",
        "config": {"field_type": "number"},
    }, headers=auth)
    assert r.status_code == 201, r.text
    age_qid = r.json()["id"]

    r = await client.post(f"{base}/questions", json={
        "order_no": 2, "type": "hedonic_9pt", "code": "OVERALL",
        "prompt": "Overall liking",
        "config": {},
    }, headers=auth)
    assert r.status_code == 201, r.text
    hedonic_qid = r.json()["id"]

    r = await client.post(f"{base}/lock", headers=auth)
    assert r.status_code == 200, r.text

    now = datetime.now(timezone.utc)
    dep_payload = {
        "name": "Screener Run",
        "mode": "online",
        "opens_at": now.isoformat(),
        "closes_at": (now + timedelta(days=7)).isoformat(),
        "config": {"screener": screener} if screener else {},
    }
    r = await client.post(f"{base}/deployments", json=dep_payload, headers=auth)
    assert r.status_code == 201, r.text
    dep_id = r.json()["id"]

    r = await client.post(f"/api/v1/deployments/{dep_id}/open", headers=auth)
    assert r.status_code == 200, r.text
    dep = r.json()
    dep["age_question_id"] = age_qid
    dep["hedonic_question_id"] = hedonic_qid
    dep["base"] = base
    return dep


async def _start(client, dep_token, external_id="TP001"):
    r = await client.post("/api/v1/run/sessions", json={
        "external_id": external_id, "locale": "en",
    }, headers={"X-Deployment-Token": dep_token})
    assert r.status_code == 201, r.text
    return r.json()


async def _answer_age(client, session, age_qid, age: int):
    r = await client.post(
        f"/api/v1/run/sessions/{session['session_id']}/responses",
        json={
            "question_id": age_qid,
            "values": [{"value_type": "integer", "integer_value": age}],
        },
        headers={"X-Session-Token": session["session_token"]},
    )
    assert r.status_code == 201, r.text
    return r.json()


# ── show_when validation (no Redis needed) ────────────────────────────────────

class TestShowWhenValidation:
    async def test_invalid_op_rejected(self, client, auth):
        r = await client.post("/api/v1/studies", json={
            "code": "SW01", "title": "ShowWhen Study", "method": "consumer",
        }, headers=auth)
        study_id = r.json()["id"]
        r = await client.post(f"/api/v1/studies/{study_id}/versions", json={}, headers=auth)
        version_no = r.json()["version_no"]
        base = f"/api/v1/studies/{study_id}/versions/{version_no}"

        r = await client.post(f"{base}/questions", json={
            "order_no": 1, "type": "free_text", "code": "Q1",
            "prompt": "Q1", "config": {},
            "show_when": {"question_code": "X", "op": "NOT_AN_OP", "value": 1},
        }, headers=auth)
        assert r.status_code == 422, r.text

    async def test_lock_rejects_unknown_reference(self, client, auth):
        r = await client.post("/api/v1/studies", json={
            "code": "SW02", "title": "ShowWhen Study 2", "method": "consumer",
        }, headers=auth)
        study_id = r.json()["id"]
        r = await client.post(f"/api/v1/studies/{study_id}/versions", json={}, headers=auth)
        version_no = r.json()["version_no"]
        base = f"/api/v1/studies/{study_id}/versions/{version_no}"

        r = await client.post(f"{base}/questions", json={
            "order_no": 1, "type": "free_text", "code": "Q1", "prompt": "Q1", "config": {},
        }, headers=auth)
        assert r.status_code == 201

        r = await client.post(f"{base}/questions", json={
            "order_no": 2, "type": "free_text", "code": "Q2", "prompt": "Q2", "config": {},
            "show_when": {"question_code": "NO_SUCH", "op": "eq", "value": "yes"},
        }, headers=auth)
        assert r.status_code == 201

        r = await client.post(f"{base}/lock", headers=auth)
        assert r.status_code == 422
        assert "NO_SUCH" in r.text

    async def test_valid_show_when_locks(self, client, auth):
        r = await client.post("/api/v1/studies", json={
            "code": "SW03", "title": "ShowWhen Study 3", "method": "consumer",
        }, headers=auth)
        study_id = r.json()["id"]
        r = await client.post(f"/api/v1/studies/{study_id}/versions", json={}, headers=auth)
        version_no = r.json()["version_no"]
        base = f"/api/v1/studies/{study_id}/versions/{version_no}"

        r = await client.post(f"{base}/questions", json={
            "order_no": 1, "type": "free_text", "code": "Q1", "prompt": "Q1", "config": {},
        }, headers=auth)
        assert r.status_code == 201
        r = await client.post(f"{base}/questions", json={
            "order_no": 2, "type": "free_text", "code": "Q2", "prompt": "Q2", "config": {},
            "show_when": {"and": [
                {"question_code": "Q1", "op": "eq", "value": "yes"},
            ]},
        }, headers=auth)
        assert r.status_code == 201

        r = await client.post(f"{base}/lock", headers=auth)
        assert r.status_code == 200, r.text


# ── Screener config validation (no Redis needed) ──────────────────────────────

class TestScreenerConfigValidation:
    async def test_invalid_screener_rejected(self, client, auth):
        r = await client.post("/api/v1/studies", json={
            "code": "SCV1", "title": "Screener Validation", "method": "consumer",
        }, headers=auth)
        study_id = r.json()["id"]
        r = await client.post(f"/api/v1/studies/{study_id}/versions", json={}, headers=auth)
        version_no = r.json()["version_no"]
        base = f"/api/v1/studies/{study_id}/versions/{version_no}"
        r = await client.post(f"{base}/questions", json={
            "order_no": 1, "type": "free_text", "code": "Q1", "prompt": "Q1", "config": {},
        }, headers=auth)
        r = await client.post(f"{base}/lock", headers=auth)
        assert r.status_code == 200, r.text

        now = datetime.now(timezone.utc)
        r = await client.post(f"{base}/deployments", json={
            "name": "Bad Screener", "mode": "online",
            "opens_at": now.isoformat(),
            "closes_at": (now + timedelta(days=1)).isoformat(),
            "config": {"screener": {"quotas": [{"name": "q", "when": {"bogus": True}, "limit": 0}]}},
        }, headers=auth)
        assert r.status_code == 422, r.text


# ── Full runtime flow (needs Redis) ───────────────────────────────────────────

@pytest.mark.integration
@pytest.mark.skipif(not _redis_available(), reason="Redis not available")
class TestScreenerRuntime:
    async def test_disqualify_and_quota(self, client, auth):
        screener = {
            "disqualify_when": {"question_code": "AGE", "op": "lt", "value": 18},
            "quotas": [
                {"name": "adults", "when": {"question_code": "AGE", "op": "gte", "value": 18}, "limit": 1},
            ],
        }
        dep = await build_consumer_deployment(client, auth, screener=screener)
        token = dep["access_token"]
        age_qid = dep["age_question_id"]

        # Session A: under 18 → screened out
        sess_a = await _start(client, token, "TP001")
        result = await _answer_age(client, sess_a, age_qid, 17)
        assert result["session_status"] == "screened_out"

        # Token revoked → further submissions rejected
        r = await client.post(
            f"/api/v1/run/sessions/{sess_a['session_id']}/responses",
            json={"question_id": dep["hedonic_question_id"],
                  "values": [{"value_type": "integer", "integer_value": 7}]},
            headers={"X-Session-Token": sess_a["session_token"]},
        )
        assert r.status_code == 403

        # Session B: adult → claims the only quota slot, stays in progress
        sess_b = await _start(client, token, "TP002")
        result = await _answer_age(client, sess_b, age_qid, 30)
        assert result["session_status"] == "in_progress"

        r = await client.post(
            f"/api/v1/run/sessions/{sess_b['session_id']}/complete",
            headers={"X-Session-Token": sess_b["session_token"]},
        )
        assert r.status_code == 200

        # Session C: adult but quota full → terminated
        sess_c = await _start(client, token, "TP001")
        result = await _answer_age(client, sess_c, age_qid, 40)
        assert result["session_status"] == "quota_full"

        # Stats reflect quota usage and terminations
        r = await client.get(f"/api/v1/deployments/{dep['id']}/stats", headers=auth)
        assert r.status_code == 200
        stats = r.json()
        assert stats["screened_out_count"] == 1
        assert stats["quota_full_count"] == 1
        assert stats["quotas"] == [{"name": "adults", "limit": 1, "claimed": 1}]

    async def test_no_screener_config_is_noop(self, client, auth):
        dep = await build_consumer_deployment(client, auth, screener=None)
        sess = await _start(client, dep["access_token"], "TP001")
        result = await _answer_age(client, sess, dep["age_question_id"], 17)
        assert result["session_status"] == "in_progress"
