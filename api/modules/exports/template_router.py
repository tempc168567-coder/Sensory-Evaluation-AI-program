"""Per-organisation PDF report template management."""
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import text

from api.core.db import tenant_session
from api.core.deps import AuthContext, require_role
from api.core.errors import NotFound

router = APIRouter(prefix="/report-templates", tags=["Report Templates"])


class TemplateCreate(BaseModel):
    name: str
    css_override: str | None = None
    header_html: str | None = None
    is_default: bool = False


class TemplatePatch(BaseModel):
    name: str | None = None
    css_override: str | None = None
    header_html: str | None = None
    is_default: bool | None = None


class TemplatePublic(BaseModel):
    id: UUID
    organization_id: UUID
    name: str
    css_override: str | None
    header_html: str | None
    is_default: bool
    created_by: UUID
    created_at: datetime


@router.get("", response_model=list[TemplatePublic])
async def list_templates(
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> list[TemplatePublic]:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        rows = await db.execute(
            text(
                "SELECT id, organization_id, name, css_override, header_html, "
                "is_default, created_by, created_at "
                "FROM report_templates WHERE organization_id=:org "
                "ORDER BY is_default DESC, created_at DESC"
            ),
            {"org": str(auth.org_id)},
        )
        return [TemplatePublic(**dict(r)) for r in rows.mappings().all()]


@router.post("", response_model=TemplatePublic, status_code=201)
async def create_template(
    payload: TemplateCreate,
    auth: AuthContext = Depends(require_role("researcher")),
) -> TemplatePublic:
    now = datetime.now(timezone.utc)
    tid = uuid4()
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        if payload.is_default:
            await db.execute(
                text("UPDATE report_templates SET is_default=false WHERE organization_id=:org"),
                {"org": str(auth.org_id)},
            )
        await db.execute(
            text(
                "INSERT INTO report_templates "
                "(id, organization_id, name, css_override, header_html, is_default, created_by, created_at) "
                "VALUES (:id, :org, :name, :css, :header, :def, :by, :at)"
            ),
            {
                "id": str(tid),
                "org": str(auth.org_id),
                "name": payload.name,
                "css": payload.css_override,
                "header": payload.header_html,
                "def": payload.is_default,
                "by": str(auth.user_id),
                "at": now,
            },
        )
    return TemplatePublic(
        id=tid,
        organization_id=auth.org_id,
        name=payload.name,
        css_override=payload.css_override,
        header_html=payload.header_html,
        is_default=payload.is_default,
        created_by=auth.user_id,
        created_at=now,
    )


@router.get("/{template_id}", response_model=TemplatePublic)
async def get_template(
    template_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager")),
) -> TemplatePublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        row = await db.execute(
            text(
                "SELECT id, organization_id, name, css_override, header_html, "
                "is_default, created_by, created_at "
                "FROM report_templates WHERE id=:id AND organization_id=:org"
            ),
            {"id": str(template_id), "org": str(auth.org_id)},
        )
        t = row.mappings().first()
        if not t:
            raise NotFound("ReportTemplate", str(template_id))
        return TemplatePublic(**dict(t))


@router.patch("/{template_id}", response_model=TemplatePublic)
async def update_template(
    template_id: UUID,
    payload: TemplatePatch,
    auth: AuthContext = Depends(require_role("researcher")),
) -> TemplatePublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        row = await db.execute(
            text(
                "SELECT id FROM report_templates WHERE id=:id AND organization_id=:org"
            ),
            {"id": str(template_id), "org": str(auth.org_id)},
        )
        if not row.mappings().first():
            raise NotFound("ReportTemplate", str(template_id))

        updates: dict = {}
        if payload.name is not None:
            updates["name"] = payload.name
        if payload.css_override is not None:
            updates["css_override"] = payload.css_override
        if payload.header_html is not None:
            updates["header_html"] = payload.header_html
        if payload.is_default is not None:
            updates["is_default"] = payload.is_default
            if payload.is_default:
                await db.execute(
                    text(
                        "UPDATE report_templates SET is_default=false "
                        "WHERE organization_id=:org AND id!=:id"
                    ),
                    {"org": str(auth.org_id), "id": str(template_id)},
                )

        if updates:
            set_clause = ", ".join(f"{k}=:{k}" for k in updates)
            await db.execute(
                text(f"UPDATE report_templates SET {set_clause} WHERE id=:id"),
                {**updates, "id": str(template_id)},
            )

        row2 = await db.execute(
            text(
                "SELECT id, organization_id, name, css_override, header_html, "
                "is_default, created_by, created_at "
                "FROM report_templates WHERE id=:id"
            ),
            {"id": str(template_id)},
        )
        return TemplatePublic(**dict(row2.mappings().first()))


@router.delete("/{template_id}", status_code=204)
async def delete_template(
    template_id: UUID,
    auth: AuthContext = Depends(require_role("researcher")),
) -> None:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        result = await db.execute(
            text("DELETE FROM report_templates WHERE id=:id AND organization_id=:org"),
            {"id": str(template_id), "org": str(auth.org_id)},
        )
        if result.rowcount == 0:
            raise NotFound("ReportTemplate", str(template_id))
