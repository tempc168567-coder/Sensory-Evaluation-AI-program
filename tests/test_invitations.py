"""Invitation endpoint tests — create, upsert, panelist-without-email skipped."""
from unittest.mock import patch

import pytest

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

        with patch("rq.Queue"):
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

        with patch("rq.Queue"):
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

        with patch("rq.Queue"):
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

    async def test_invite_non_online_deployment(self, client, auth, ids):
        """Invitations should be rejected for in-booth deployments."""
        dep = await build_triangle_deployment(client, auth, ids, mode="in_booth", code="INP01")

        r = await client.post(
            f"/api/v1/deployments/{dep['id']}/invitations",
            json={"panelist_ids": ["00000000-0000-0000-0000-000000000001"]},
            headers=auth,
        )
        assert r.status_code == 422
