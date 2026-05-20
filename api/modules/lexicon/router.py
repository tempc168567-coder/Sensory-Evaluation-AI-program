"""Lexicon and Attribute management API."""
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Query
from sqlalchemy import delete, func, select

from api.core.db import tenant_session
from api.core.deps import AuthContext, require_role
from api.core.errors import NotFound

from .models import Attribute, AttributeLexiconMembership, Lexicon
from .schemas import (
    AttributeCreate,
    AttributePatch,
    AttributePublic,
    LexiconCreate,
    LexiconDetail,
    LexiconPatch,
    LexiconPublic,
    MembershipAdd,
)

router = APIRouter(tags=["Lexicons"])


# ── Lexicons ──────────────────────────────────────────────────────────────────

@router.get("/lexicons", response_model=list[LexiconPublic])
async def list_lexicons(
    domain: str | None = Query(None),
    q: str | None = Query(None),
    auth: AuthContext = Depends(require_role("researcher", "panel_manager", "admin")),
) -> list[LexiconPublic]:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        count_sq = (
            select(func.count())
            .select_from(AttributeLexiconMembership)
            .where(AttributeLexiconMembership.lexicon_id == Lexicon.id)
            .correlate(Lexicon)
            .scalar_subquery()
        )
        stmt = select(Lexicon, count_sq.label("attribute_count")).where(
            Lexicon.organization_id == auth.org_id
        )
        if domain:
            stmt = stmt.where(Lexicon.domain == domain)
        if q:
            stmt = stmt.where(Lexicon.name.ilike(f"%{q}%"))
        stmt = stmt.order_by(Lexicon.name)
        rows = (await db.execute(stmt)).all()
        return [
            LexiconPublic(
                id=lex.id,
                name=lex.name,
                domain=lex.domain,
                description=lex.description,
                is_published=lex.is_published,
                attribute_count=cnt or 0,
                created_at=lex.created_at,
                updated_at=lex.updated_at,
            )
            for lex, cnt in rows
        ]


@router.post("/lexicons", response_model=LexiconPublic, status_code=201)
async def create_lexicon(
    body: LexiconCreate,
    auth: AuthContext = Depends(require_role("researcher", "admin")),
) -> LexiconPublic:
    now = datetime.now(timezone.utc)
    lex = Lexicon(
        id=uuid4(),
        organization_id=auth.org_id,
        name=body.name,
        domain=body.domain,
        description=body.description,
        is_published=False,
        created_at=now,
        updated_at=now,
    )
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        db.add(lex)
    return LexiconPublic(
        id=lex.id, name=lex.name, domain=lex.domain, description=lex.description,
        is_published=False, attribute_count=0, created_at=now, updated_at=now,
    )


@router.get("/lexicons/{lexicon_id}", response_model=LexiconDetail)
async def get_lexicon(
    lexicon_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager", "admin")),
) -> LexiconDetail:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        lex = await db.get(Lexicon, lexicon_id)
        if not lex or lex.organization_id != auth.org_id:
            raise NotFound("lexicon", lexicon_id)

        attrs_stmt = (
            select(Attribute)
            .join(AttributeLexiconMembership, AttributeLexiconMembership.attribute_id == Attribute.id)
            .where(AttributeLexiconMembership.lexicon_id == lexicon_id)
            .order_by(AttributeLexiconMembership.display_order, Attribute.term)
        )
        attrs = (await db.execute(attrs_stmt)).scalars().all()

        return LexiconDetail(
            id=lex.id, name=lex.name, domain=lex.domain, description=lex.description,
            is_published=lex.is_published, attribute_count=len(attrs),
            created_at=lex.created_at, updated_at=lex.updated_at,
            attributes=[AttributePublic.model_validate(a, from_attributes=True) for a in attrs],
        )


@router.patch("/lexicons/{lexicon_id}", response_model=LexiconPublic)
async def patch_lexicon(
    lexicon_id: UUID,
    body: LexiconPatch,
    auth: AuthContext = Depends(require_role("researcher", "admin")),
) -> LexiconPublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        lex = await db.get(Lexicon, lexicon_id)
        if not lex or lex.organization_id != auth.org_id:
            raise NotFound("lexicon", lexicon_id)

        updates = body.model_dump(exclude_none=True)
        updates["updated_at"] = datetime.now(timezone.utc)
        for k, v in updates.items():
            setattr(lex, k, v)

        count_stmt = select(func.count()).select_from(AttributeLexiconMembership).where(
            AttributeLexiconMembership.lexicon_id == lexicon_id
        )
        cnt = (await db.execute(count_stmt)).scalar_one()

        return LexiconPublic(
            id=lex.id, name=lex.name, domain=lex.domain, description=lex.description,
            is_published=lex.is_published, attribute_count=cnt,
            created_at=lex.created_at, updated_at=lex.updated_at,
        )


@router.delete("/lexicons/{lexicon_id}", status_code=204)
async def delete_lexicon(
    lexicon_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "admin")),
) -> None:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        lex = await db.get(Lexicon, lexicon_id)
        if not lex or lex.organization_id != auth.org_id:
            raise NotFound("lexicon", lexicon_id)
        await db.delete(lex)


@router.post("/lexicons/{lexicon_id}/publish", response_model=LexiconPublic)
async def publish_lexicon(
    lexicon_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "admin")),
) -> LexiconPublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        lex = await db.get(Lexicon, lexicon_id)
        if not lex or lex.organization_id != auth.org_id:
            raise NotFound("lexicon", lexicon_id)
        lex.is_published = True
        lex.updated_at = datetime.now(timezone.utc)

        count_stmt = select(func.count()).select_from(AttributeLexiconMembership).where(
            AttributeLexiconMembership.lexicon_id == lexicon_id
        )
        cnt = (await db.execute(count_stmt)).scalar_one()

        return LexiconPublic(
            id=lex.id, name=lex.name, domain=lex.domain, description=lex.description,
            is_published=True, attribute_count=cnt,
            created_at=lex.created_at, updated_at=lex.updated_at,
        )


@router.post("/lexicons/{lexicon_id}/clone", response_model=LexiconPublic, status_code=201)
async def clone_lexicon(
    lexicon_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "admin")),
) -> LexiconPublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        src = await db.get(Lexicon, lexicon_id)
        if not src or src.organization_id != auth.org_id:
            raise NotFound("lexicon", lexicon_id)

        now = datetime.now(timezone.utc)
        clone = Lexicon(
            id=uuid4(),
            organization_id=auth.org_id,
            name=f"{src.name} (copy)",
            domain=src.domain,
            description=src.description,
            is_published=False,
            created_at=now,
            updated_at=now,
        )
        db.add(clone)
        await db.flush()

        memberships_stmt = select(AttributeLexiconMembership).where(
            AttributeLexiconMembership.lexicon_id == lexicon_id
        )
        memberships = (await db.execute(memberships_stmt)).scalars().all()
        for m in memberships:
            db.add(AttributeLexiconMembership(
                lexicon_id=clone.id,
                attribute_id=m.attribute_id,
                display_order=m.display_order,
            ))

        return LexiconPublic(
            id=clone.id, name=clone.name, domain=clone.domain, description=clone.description,
            is_published=False, attribute_count=len(memberships),
            created_at=now, updated_at=now,
        )


# ── Lexicon membership (add/remove attribute from lexicon) ────────────────────

@router.post("/lexicons/{lexicon_id}/attributes/{attribute_id}", status_code=204)
async def add_attribute_to_lexicon(
    lexicon_id: UUID,
    attribute_id: UUID,
    display_order: int = Query(0),
    auth: AuthContext = Depends(require_role("researcher", "admin")),
) -> None:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        lex = await db.get(Lexicon, lexicon_id)
        if not lex or lex.organization_id != auth.org_id:
            raise NotFound("lexicon", lexicon_id)
        attr = await db.get(Attribute, attribute_id)
        if not attr or attr.organization_id != auth.org_id:
            raise NotFound("attribute", attribute_id)

        existing = await db.get(AttributeLexiconMembership, (lexicon_id, attribute_id))
        if not existing:
            db.add(AttributeLexiconMembership(
                lexicon_id=lexicon_id,
                attribute_id=attribute_id,
                display_order=display_order,
            ))


@router.delete("/lexicons/{lexicon_id}/attributes/{attribute_id}", status_code=204)
async def remove_attribute_from_lexicon(
    lexicon_id: UUID,
    attribute_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "admin")),
) -> None:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        lex = await db.get(Lexicon, lexicon_id)
        if not lex or lex.organization_id != auth.org_id:
            raise NotFound("lexicon", lexicon_id)
        await db.execute(
            delete(AttributeLexiconMembership).where(
                AttributeLexiconMembership.lexicon_id == lexicon_id,
                AttributeLexiconMembership.attribute_id == attribute_id,
            )
        )


# ── Attributes ────────────────────────────────────────────────────────────────

@router.get("/attributes", response_model=list[AttributePublic])
async def list_attributes(
    q: str | None = Query(None, description="Search term (trigram)"),
    modality: str | None = Query(None),
    auth: AuthContext = Depends(require_role("researcher", "panel_manager", "admin")),
) -> list[AttributePublic]:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        stmt = select(Attribute).where(Attribute.organization_id == auth.org_id)
        if modality:
            stmt = stmt.where(Attribute.modality == modality)
        if q:
            stmt = stmt.where(Attribute.term.ilike(f"%{q}%"))
        stmt = stmt.order_by(Attribute.term)
        attrs = (await db.execute(stmt)).scalars().all()
        return [AttributePublic.model_validate(a, from_attributes=True) for a in attrs]


@router.post("/attributes", response_model=AttributePublic, status_code=201)
async def create_attribute(
    body: AttributeCreate,
    auth: AuthContext = Depends(require_role("researcher", "admin")),
) -> AttributePublic:
    attr = Attribute(
        id=uuid4(),
        organization_id=auth.org_id,
        term=body.term,
        term_localized=body.term_localized,
        definition=body.definition,
        anchors=body.anchors,
        modality=body.modality,
        created_at=datetime.now(timezone.utc),
    )
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        db.add(attr)
    return AttributePublic.model_validate(attr, from_attributes=True)


@router.get("/attributes/{attribute_id}", response_model=AttributePublic)
async def get_attribute(
    attribute_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "panel_manager", "admin")),
) -> AttributePublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        attr = await db.get(Attribute, attribute_id)
        if not attr or attr.organization_id != auth.org_id:
            raise NotFound("attribute", attribute_id)
        return AttributePublic.model_validate(attr, from_attributes=True)


@router.patch("/attributes/{attribute_id}", response_model=AttributePublic)
async def patch_attribute(
    attribute_id: UUID,
    body: AttributePatch,
    auth: AuthContext = Depends(require_role("researcher", "admin")),
) -> AttributePublic:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        attr = await db.get(Attribute, attribute_id)
        if not attr or attr.organization_id != auth.org_id:
            raise NotFound("attribute", attribute_id)
        for k, v in body.model_dump(exclude_none=True).items():
            setattr(attr, k, v)
        return AttributePublic.model_validate(attr, from_attributes=True)


@router.delete("/attributes/{attribute_id}", status_code=204)
async def delete_attribute(
    attribute_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "admin")),
) -> None:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        attr = await db.get(Attribute, attribute_id)
        if not attr or attr.organization_id != auth.org_id:
            raise NotFound("attribute", attribute_id)
        await db.delete(attr)


# ── Attribute membership (from attribute side) ────────────────────────────────

@router.post("/attributes/{attribute_id}/lexicons", status_code=204)
async def add_to_lexicon(
    attribute_id: UUID,
    body: MembershipAdd,
    auth: AuthContext = Depends(require_role("researcher", "admin")),
) -> None:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        attr = await db.get(Attribute, attribute_id)
        if not attr or attr.organization_id != auth.org_id:
            raise NotFound("attribute", attribute_id)
        lex = await db.get(Lexicon, body.lexicon_id)
        if not lex or lex.organization_id != auth.org_id:
            raise NotFound("lexicon", body.lexicon_id)
        existing = await db.get(AttributeLexiconMembership, (body.lexicon_id, attribute_id))
        if not existing:
            db.add(AttributeLexiconMembership(
                lexicon_id=body.lexicon_id,
                attribute_id=attribute_id,
                display_order=body.display_order,
            ))


@router.delete("/attributes/{attribute_id}/lexicons/{lexicon_id}", status_code=204)
async def remove_from_lexicon(
    attribute_id: UUID,
    lexicon_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "admin")),
) -> None:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        await db.execute(
            delete(AttributeLexiconMembership).where(
                AttributeLexiconMembership.lexicon_id == lexicon_id,
                AttributeLexiconMembership.attribute_id == attribute_id,
            )
        )
