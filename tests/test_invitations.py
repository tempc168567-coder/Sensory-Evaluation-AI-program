"""Invitation endpoint tests — create, upsert, panelist-without-email skipped."""
import pytest
from unittest.mock import patch

from tests.conftest import build_triangle_deployment


@pytest.fixture
async def open_dep(client, auth, ids):
    return await build_triangle_deployment(client, auth, ids)


class TestInvitations:
    async def test_list_empty(self, client, auth, open_dep):
        dep_id = open_dep["id"]
        r = await client.get(f"/api/v1/deployments/{dep_id}/invitations", headers=auth)
        assert r.status_code == 200
        assert r.json() == []

    async def test_invite_panelist_with_email(self, client, auth, open_dep, ids):
        dep_id = open_dep["id"]
        panelist_id = str(ids["panelist_1"])  # has email

        with patch("api.modules.studies.invitation_router.Queue"):
            r = await client.post(
                f"/api/v1/deployments/{dep_id}/invitations",
                json={"panelist_ids": [panelist_id]},
                headers=auth,
            )
        assert r.status_code == 201, r.text
        invitations = r.json()
        assert len(invitations) == 1
        assert invitations[0]["email"] == "p1@test.com"
        assert invitations[0]["status"] == "queued"

    async def test_invite_panelist_without_email_is_skipped(self, client, auth, open_dep, ids):
        dep_id = open_dep["id"]
        panelist_id = str(ids["panelist_2"])  # no email

        with patch("api.modules.studies.invitation_router.Queue"):
            r = await client.post(
                f"/api/v1/deployments/{dep_id}/invitations",
                json={"panelist_ids": [panelist_id]},
                headers=auth,
            )
        assert r.status_code == 201
        # Silently skipped — no invitation created
        assert r.json() == []

    async def test_invite_upserts_to_queued(self, client, auth, open_dep, ids):
        dep_id = open_dep["id"]
        panelist_id = str(ids["panelist_1"])

        with patch("api.modules.studies.invitation_router.Queue"):
            # First invite
            r = await client.post(
                f"/api/v1/deployments/{dep_id}/invitations",
                json={"panelist_ids": [panelist_id]},
                headers=auth,
            )
            assert r.status_code == 201
            first_id = r.json()[0]["id"]

            # Second invite — should upsert, not duplicate
            r = await client.post(
                f"/api/v1/deployments/{dep_id}/invitations",
                json={"panelist_ids": [panelist_id]},
                headers=auth,
            )
        assert r.status_code == 201
        invitations = r.json()
        assert len(invitations) == 1
        assert invitations[0]["id"] == first_id  # same row, reset to queued
        assert invitations[0]["status"] == "queued"

    async def test_invite_empty_list_rejected(self, client, auth, open_dep):
        dep_id = open_dep["id"]
        r = await client.post(
            f"/api/v1/deployments/{dep_id}/invitations",
            json={"panelist_ids": []},
            headers=auth,
        )
        assert r.status_code == 422

    async def test_invite_non_online_deployment(self, client, auth, study_id=None, ids=None):
        """Invitations should be rejected for in-person deployments."""
        from datetime import datetime, timedelta, timezone

        # Build an in-person (not online/hybrid) deployment
        r = await client.post("/api/v1/studies", json={
            "code": "INP01", "title": "In-Person Study", "method": "discrimination",
        }, headers=auth)
        sid = r.json()["id"]

        r = await client.post(f"/api/v1/studies/{sid}/versions", json={}, headers=auth)
        vno = r.json()["version_no"]
        base = f"/api/v1/studies/{sid}/versions/{vno}"

        await client.post(f"{base}/questions", json={
            "order_no": 1, "type": "triangle", "prompt": "Q",
            "config": {}, "per_sample": False, "is_required": True,
        }, headers=auth)
        await client.post(f"{base}/lock", headers=auth)

        now = datetime.now(timezone.utc)
        r = await client.post(f"{base}/deployments", json={
            "name": "In-Person Run", "mode": "in_person",
            "opens_at": now.isoformat(),
            "closes_at": (now + timedelta(days=1)).isoformat(),
        }, headers=auth)
        dep_id = r.json()["id"]

        r = await client.post(f"/api/v1/deployments/{dep_id}/open", headers=auth)
        dep_id = r.json()["id"]

        r = await client.post(
            f"/api/v1/deployments/{dep_id}/invitations",
            json={"panelist_ids": ["00000000-0000-0000-0000-000000000001"]},
            headers=auth,
        )
        assert r.status_code == 422
