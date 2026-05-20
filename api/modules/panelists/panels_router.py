"""Panels API — panel groups and membership management."""
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from sqlalchemy import text

from api.core.db import system_session
from api.core.deps import AuthContext, require_role
from api.core.errors import NotFound

from .schemas import MemberAdd, MemberPublic, PanelCreate, PanelPublic

router = APIRouter(prefix="/panels", tags=["Panels"])

_PANEL_TYPES = {"descriptive", "consumer", "expert", "screening_pool"}


def _row_to_panel(r) -> PanelPublic:
    return PanelPublic(
        id=r["id"],
        name=r["name"],
        type=r["type"],
        description=r["description"],
        member_count=r["member_count"],
        created_at=r["created_at"],
    )


def _row_to_member(r) -> MemberPublic:
    return MemberPublic(
        membership_id=r["membership_id"],
        panelist_id=r["panelist_id"],
        external_id=r["external_id"],
        display_name=r["display_name"],
        email=r["email"],
        status=r["status"],
        joined_at=r["joined_at"],
    )


@router.get("", response_model=list[PanelPublic])
async def list_panels(
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> list[PanelPublic]:
    async with system_session() as db:
        rows = await db.execute(
            text(
                "SELECT p.id, p.name, p.type, p.description, p.created_at, "
                "COUNT(pm.id) AS member_count "
                "FROM panels p "
                "LEFT JOIN panel_memberships pm ON pm.panel_id = p.id "
                "WHERE p.organization_id = :org "
                "GROUP BY p.id ORDER BY p.created_at DESC"
            ),
            {"org": str(auth.org_id)},
        )
        return [_row_to_panel(r) for r in rows.mappings()]


@router.post("", response_model=PanelPublic, status_code=201)
async def create_panel(
    payload: PanelCreate,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> PanelPublic:
    if payload.type not in _PANEL_TYPES:
        from api.core.errors import Validation
        raise Validation(errors=[{"path": "type", "code": "invalid", "message": f"type must be one of {sorted(_PANEL_TYPES)}"}])

    panel_id = uuid4()
    now = datetime.now(timezone.utc)
    async with system_session() as db:
        await db.execute(
            text(
                "INSERT INTO panels (id, organization_id, name, type, description, created_at) "
                "VALUES (:id, :org, :name, :type, :desc, :now)"
            ),
            {
                "id": str(panel_id),
                "org": str(auth.org_id),
                "name": payload.name,
                "type": payload.type,
                "desc": payload.description,
                "now": now,
            },
        )
    return PanelPublic(
        id=panel_id,
        name=payload.name,
        type=payload.type,
        description=payload.description,
        member_count=0,
        created_at=now,
    )


@router.get("/{panel_id}/members", response_model=list[MemberPublic])
async def list_members(
    panel_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> list[MemberPublic]:
    async with system_session() as db:
        # Verify panel belongs to this org
        chk = await db.execute(
            text("SELECT id FROM panels WHERE id = :id AND organization_id = :org"),
            {"id": str(panel_id), "org": str(auth.org_id)},
        )
        if not chk.mappings().first():
            raise NotFound("Panel", str(panel_id))

        rows = await db.execute(
            text(
                "SELECT pm.id AS membership_id, pm.panelist_id, pm.status, pm.joined_at, "
                "pa.external_id, pa.display_name, pa.contact->>'email' AS email "
                "FROM panel_memberships pm "
                "JOIN panelists pa ON pa.id = pm.panelist_id "
                "WHERE pm.panel_id = :panel_id "
                "ORDER BY pm.joined_at DESC"
            ),
            {"panel_id": str(panel_id)},
        )
        return [_row_to_member(r) for r in rows.mappings()]


@router.post("/{panel_id}/members", response_model=MemberPublic, status_code=201)
async def add_member(
    panel_id: UUID,
    payload: MemberAdd,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> MemberPublic:
    async with system_session() as db:
        # Verify panel belongs to org
        chk = await db.execute(
            text("SELECT id FROM panels WHERE id = :id AND organization_id = :org"),
            {"id": str(panel_id), "org": str(auth.org_id)},
        )
        if not chk.mappings().first():
            raise NotFound("Panel", str(panel_id))

        # Verify panelist belongs to org
        pan = await db.execute(
            text(
                "SELECT id, external_id, display_name, contact->>'email' AS email "
                "FROM panelists WHERE id = :id AND organization_id = :org AND deleted_at IS NULL"
            ),
            {"id": str(payload.panelist_id), "org": str(auth.org_id)},
        )
        pan_row = pan.mappings().first()
        if not pan_row:
            raise NotFound("Panelist", str(payload.panelist_id))

        membership_id = uuid4()
        now = datetime.now(timezone.utc)
        await db.execute(
            text(
                "INSERT INTO panel_memberships (id, panel_id, panelist_id, status, joined_at) "
                "VALUES (:id, :panel, :panelist, :status, :now) "
                "ON CONFLICT (panel_id, panelist_id) DO UPDATE SET status = :status"
            ),
            {
                "id": str(membership_id),
                "panel": str(panel_id),
                "panelist": str(payload.panelist_id),
                "status": payload.status,
                "now": now,
            },
        )
        # Fetch actual membership_id (may differ if ON CONFLICT hit)
        actual = await db.execute(
            text("SELECT id, joined_at FROM panel_memberships WHERE panel_id = :p AND panelist_id = :pa"),
            {"p": str(panel_id), "pa": str(payload.panelist_id)},
        )
        act = actual.mappings().first()

    return MemberPublic(
        membership_id=act["id"] if act else membership_id,
        panelist_id=payload.panelist_id,
        external_id=pan_row["external_id"],
        display_name=pan_row["display_name"],
        email=pan_row["email"],
        status=payload.status,
        joined_at=act["joined_at"] if act else now,
    )


@router.delete("/{panel_id}/members/{membership_id}", status_code=204)
async def remove_member(
    panel_id: UUID,
    membership_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> None:
    async with system_session() as db:
        chk = await db.execute(
            text("SELECT id FROM panels WHERE id = :id AND organization_id = :org"),
            {"id": str(panel_id), "org": str(auth.org_id)},
        )
        if not chk.mappings().first():
            raise NotFound("Panel", str(panel_id))

        result = await db.execute(
            text("DELETE FROM panel_memberships WHERE id = :id AND panel_id = :panel"),
            {"id": str(membership_id), "panel": str(panel_id)},
        )
        if result.rowcount == 0:
            raise NotFound("Membership", str(membership_id))
