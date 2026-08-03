"""Study CRUD, versioning, questions, and deployment lifecycle tests."""
import pytest
from datetime import datetime, timedelta, timezone


@pytest.fixture
async def study(client, auth):
    """Create a minimal study and return its id."""
    r = await client.post("/api/v1/studies", json={
        "code": "ST001", "title": "Test Study", "method": "consumer",
    }, headers=auth)
    assert r.status_code == 201, r.text
    return r.json()


@pytest.fixture
async def version(client, auth, study):
    """Create version 1 for the study."""
    r = await client.post(
        f"/api/v1/studies/{study['id']}/versions", json={}, headers=auth,
    )
    assert r.status_code == 201, r.text
    return r.json()


class TestStudyCRUD:
    async def test_create_study(self, client, auth):
        r = await client.post("/api/v1/studies", json={
            "code": "NEW01", "title": "New Study", "method": "discrimination",
        }, headers=auth)
        assert r.status_code == 201
        body = r.json()
        assert body["code"] == "NEW01"
        assert body["title"] == "New Study"

    async def test_create_study_invalid_code(self, client, auth):
        r = await client.post("/api/v1/studies", json={
            "code": "invalid code!", "title": "X", "method": "consumer",
        }, headers=auth)
        assert r.status_code == 422

    async def test_list_studies(self, client, auth, study):
        r = await client.get("/api/v1/studies", headers=auth)
        assert r.status_code == 200
        studies = r.json()
        assert any(s["id"] == study["id"] for s in studies)

    async def test_unauthorized_study_list(self, client):
        r = await client.get("/api/v1/studies")
        assert r.status_code == 401


class TestVersions:
    async def test_create_version(self, client, auth, study):
        r = await client.post(
            f"/api/v1/studies/{study['id']}/versions", json={}, headers=auth,
        )
        assert r.status_code == 201
        body = r.json()
        # v1 is auto-created with the study, so an explicit POST yields v2
        assert body["version_no"] == 2
        assert body["status"] == "draft"

    async def test_list_versions(self, client, auth, study, version):
        r = await client.get(f"/api/v1/studies/{study['id']}/versions", headers=auth)
        assert r.status_code == 200
        assert len(r.json()) >= 1

    async def test_lock_version(self, client, auth, study, version):
        vid = version["id"]
        vno = version["version_no"]
        sid = study["id"]
        r = await client.post(
            f"/api/v1/studies/{sid}/versions/{vno}/lock", headers=auth,
        )
        assert r.status_code == 200
        assert r.json()["status"] == "locked"


class TestQuestions:
    async def test_create_question(self, client, auth, study, version):
        sid, vno = study["id"], version["version_no"]
        r = await client.post(f"/api/v1/studies/{sid}/versions/{vno}/questions", json={
            "order_no": 1,
            "type": "hedonic_9pt",
            "prompt": "How much do you like this sample?",
            "config": {},
            "per_sample": True,
            "is_required": True,
        }, headers=auth)
        assert r.status_code == 201
        body = r.json()
        assert body["type"] == "hedonic_9pt"
        assert body["order_no"] == 1

    async def test_patch_question_prompt(self, client, auth, study, version):
        sid, vno = study["id"], version["version_no"]
        r = await client.post(f"/api/v1/studies/{sid}/versions/{vno}/questions", json={
            "order_no": 1, "type": "hedonic_9pt",
            "prompt": "Original prompt", "config": {},
            "per_sample": True, "is_required": True,
        }, headers=auth)
        qid = r.json()["id"]

        r = await client.patch(
            f"/api/v1/studies/{sid}/versions/{vno}/questions/{qid}",
            json={"prompt": "Updated prompt"},
            headers=auth,
        )
        assert r.status_code == 200
        assert r.json()["prompt"] == "Updated prompt"

    async def test_patch_question_localization(self, client, auth, study, version):
        sid, vno = study["id"], version["version_no"]
        r = await client.post(f"/api/v1/studies/{sid}/versions/{vno}/questions", json={
            "order_no": 1, "type": "hedonic_9pt",
            "prompt": "How much do you like this?", "config": {},
            "per_sample": True, "is_required": True,
        }, headers=auth)
        qid = r.json()["id"]

        r = await client.patch(
            f"/api/v1/studies/{sid}/versions/{vno}/questions/{qid}",
            json={"prompt_localized": {"zh-TW": "您有多喜歡這個樣品？", "fr": "Comment aimez-vous cet échantillon ?"}},
            headers=auth,
        )
        assert r.status_code == 200
        localized = r.json()["prompt_localized"]
        assert localized["zh-TW"] == "您有多喜歡這個樣品？"
        assert localized["fr"] == "Comment aimez-vous cet échantillon ?"

    async def test_delete_question(self, client, auth, study, version):
        sid, vno = study["id"], version["version_no"]
        r = await client.post(f"/api/v1/studies/{sid}/versions/{vno}/questions", json={
            "order_no": 1, "type": "category",
            "prompt": "Pick one", "config": {"options": ["A", "B"]},
            "per_sample": False, "is_required": False,
        }, headers=auth)
        qid = r.json()["id"]

        r = await client.delete(
            f"/api/v1/studies/{sid}/versions/{vno}/questions/{qid}", headers=auth,
        )
        assert r.status_code == 204

        r = await client.get(f"/api/v1/studies/{sid}/versions/{vno}/questions", headers=auth)
        assert all(q["id"] != qid for q in r.json())


class TestSamples:
    async def test_add_sample(self, client, auth, study, version, ids):
        sid, vno = study["id"], version["version_no"]
        r = await client.post(f"/api/v1/studies/{sid}/versions/{vno}/samples", json={
            "sample_id": str(ids["sample_a"]),
            "internal_code": "SA",
        }, headers=auth)
        assert r.status_code == 201
        body = r.json()
        assert body["internal_code"] == "SA"

    async def test_remove_sample(self, client, auth, study, version, ids):
        sid, vno = study["id"], version["version_no"]
        r = await client.post(f"/api/v1/studies/{sid}/versions/{vno}/samples", json={
            "sample_id": str(ids["sample_a"]), "internal_code": "SA",
        }, headers=auth)
        ss_id = r.json()["id"]

        r = await client.delete(
            f"/api/v1/studies/{sid}/versions/{vno}/samples/{ss_id}", headers=auth,
        )
        assert r.status_code == 204


class TestDeployments:
    async def _locked_version(self, client, auth, study_id, version_no, ids):
        """Helper: add samples and lock the version."""
        base = f"/api/v1/studies/{study_id}/versions/{version_no}"
        for sid, code in [(str(ids["sample_a"]), "SA"), (str(ids["sample_b"]), "SB")]:
            await client.post(f"{base}/samples", json={"sample_id": sid, "internal_code": code}, headers=auth)
        await client.post(f"{base}/design-matrices", json={
            "design_type": "triangle", "parameters": {}, "n_panelists": 4,
        }, headers=auth)
        await client.post(f"{base}/lock", headers=auth)

    async def test_create_and_open_deployment(self, client, auth, study, version, ids):
        sid, vno = study["id"], version["version_no"]
        await self._locked_version(client, auth, sid, vno, ids)

        now = datetime.now(timezone.utc)
        r = await client.post(f"/api/v1/studies/{sid}/versions/{vno}/deployments", json={
            "name": "Beta Test",
            "mode": "online",
            "opens_at": now.isoformat(),
            "closes_at": (now + timedelta(days=7)).isoformat(),
        }, headers=auth)
        assert r.status_code == 201
        dep = r.json()
        assert dep["status"] == "scheduled"

        r = await client.post(f"/api/v1/deployments/{dep['id']}/open", headers=auth)
        assert r.status_code == 200
        opened = r.json()
        assert opened["status"] == "open"
        assert opened["access_token"] is not None

    async def _open_deployment(self, client, auth, study_id, version_no, ids, closes_in):
        """Create + open a deployment closing `closes_in` from now; return its dict."""
        await self._locked_version(client, auth, study_id, version_no, ids)
        now = datetime.now(timezone.utc)
        base = f"/api/v1/studies/{study_id}/versions/{version_no}"
        r = await client.post(f"{base}/deployments", json={
            "name": "Reopen Test", "mode": "online",
            "opens_at": now.isoformat(),
            "closes_at": (now + closes_in).isoformat(),
        }, headers=auth)
        assert r.status_code == 201, r.text
        dep = r.json()
        r = await client.post(f"/api/v1/deployments/{dep['id']}/open", headers=auth)
        assert r.status_code == 200, r.text
        return r.json()

    async def test_reopen_closed_with_new_closes_at(self, client, auth, study, version, ids):
        sid, vno = study["id"], version["version_no"]
        dep = await self._open_deployment(client, auth, sid, vno, ids, timedelta(days=1))

        r = await client.post(f"/api/v1/deployments/{dep['id']}/close", headers=auth)
        assert r.status_code == 200
        assert r.json()["status"] == "closed"

        new_close = datetime.now(timezone.utc) + timedelta(days=14)
        r = await client.post(
            f"/api/v1/deployments/{dep['id']}/open",
            json={"closes_at": new_close.isoformat()}, headers=auth,
        )
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "open"

    async def test_reopen_closed_keeps_future_closes_at(self, client, auth, study, version, ids):
        """Reopen with no payload succeeds while the existing closes_at is still future."""
        sid, vno = study["id"], version["version_no"]
        dep = await self._open_deployment(client, auth, sid, vno, ids, timedelta(days=7))

        await client.post(f"/api/v1/deployments/{dep['id']}/close", headers=auth)

        r = await client.post(f"/api/v1/deployments/{dep['id']}/open", headers=auth)
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "open"

    async def test_reopen_rejects_past_closes_at(self, client, auth, study, version, ids):
        sid, vno = study["id"], version["version_no"]
        dep = await self._open_deployment(client, auth, sid, vno, ids, timedelta(days=1))

        await client.post(f"/api/v1/deployments/{dep['id']}/close", headers=auth)

        past = datetime.now(timezone.utc) - timedelta(days=1)
        r = await client.post(
            f"/api/v1/deployments/{dep['id']}/open",
            json={"closes_at": past.isoformat()}, headers=auth,
        )
        assert r.status_code == 409, r.text

    async def test_delete_scheduled_deployment(self, client, auth, study, version, ids):
        sid, vno = study["id"], version["version_no"]
        await self._locked_version(client, auth, sid, vno, ids)

        now = datetime.now(timezone.utc)
        r = await client.post(f"/api/v1/studies/{sid}/versions/{vno}/deployments", json={
            "name": "Delete Me", "mode": "online",
            "opens_at": now.isoformat(),
            "closes_at": (now + timedelta(days=7)).isoformat(),
        }, headers=auth)
        assert r.status_code == 201, r.text
        dep_id = r.json()["id"]

        r = await client.delete(f"/api/v1/deployments/{dep_id}", headers=auth)
        assert r.status_code == 204, r.text

        r = await client.get(f"/api/v1/deployments/{dep_id}", headers=auth)
        assert r.status_code == 404

    async def test_delete_deployment_with_sessions_conflicts(self, client, auth, study, version, ids):
        from api.core.db import SessionFactory
        from sqlalchemy import text as sql_text

        dep = await self._open_deployment(client, auth, study["id"], version["version_no"], ids, timedelta(days=1))

        async with SessionFactory() as db:
            async with db.begin():
                await db.execute(sql_text("SET LOCAL app.role = 'system'"))
                await db.execute(sql_text("""
                    INSERT INTO sessions (id, deployment_id, panelist_id, status, created_at)
                    VALUES (gen_random_uuid(), :dep_id, :panelist_id, 'not_started', now())
                """), {"dep_id": dep["id"], "panelist_id": str(ids["panelist_1"])})

        r = await client.delete(f"/api/v1/deployments/{dep['id']}", headers=auth)
        assert r.status_code == 409, r.text

    async def test_create_duplicate_mode_deployment_conflicts(self, client, auth, study, version, ids):
        sid, vno = study["id"], version["version_no"]
        await self._locked_version(client, auth, sid, vno, ids)

        now = datetime.now(timezone.utc)
        payload = {
            "name": "First", "mode": "online",
            "opens_at": now.isoformat(),
            "closes_at": (now + timedelta(days=7)).isoformat(),
        }
        r = await client.post(f"/api/v1/studies/{sid}/versions/{vno}/deployments", json=payload, headers=auth)
        assert r.status_code == 201, r.text

        payload["name"] = "Second"
        r = await client.post(f"/api/v1/studies/{sid}/versions/{vno}/deployments", json=payload, headers=auth)
        assert r.status_code == 409, r.text

    async def test_create_different_mode_deployment_allowed(self, client, auth, study, version, ids):
        sid, vno = study["id"], version["version_no"]
        await self._locked_version(client, auth, sid, vno, ids)

        now = datetime.now(timezone.utc)
        base_payload = {
            "opens_at": now.isoformat(),
            "closes_at": (now + timedelta(days=7)).isoformat(),
        }
        r = await client.post(f"/api/v1/studies/{sid}/versions/{vno}/deployments", json={
            **base_payload, "name": "Online Run", "mode": "online",
        }, headers=auth)
        assert r.status_code == 201, r.text

        r = await client.post(f"/api/v1/studies/{sid}/versions/{vno}/deployments", json={
            **base_payload, "name": "Booth Run", "mode": "in_booth",
        }, headers=auth)
        assert r.status_code == 201, r.text

    async def test_create_after_closing_duplicate_mode_allowed(self, client, auth, study, version, ids):
        sid, vno = study["id"], version["version_no"]
        dep = await self._open_deployment(client, auth, sid, vno, ids, timedelta(days=1))
        assert dep["mode"] == "online"

        await client.post(f"/api/v1/deployments/{dep['id']}/close", headers=auth)

        now = datetime.now(timezone.utc)
        r = await client.post(f"/api/v1/studies/{sid}/versions/{vno}/deployments", json={
            "name": "Next Round", "mode": "online",
            "opens_at": now.isoformat(),
            "closes_at": (now + timedelta(days=7)).isoformat(),
        }, headers=auth)
        assert r.status_code == 201, r.text
