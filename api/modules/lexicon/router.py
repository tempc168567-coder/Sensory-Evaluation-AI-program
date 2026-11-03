"""Lexicon and Attribute management API."""
import json
from datetime import UTC, datetime
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from fastapi.responses import Response
from sqlalchemy import delete, func, select, text

from api.core.db import tenant_session
from api.core.deps import AuthContext, require_role
from api.core.errors import NotFound

from .models import Attribute, AttributeLexiconMembership, Lexicon
from .schemas import (
    AttributeCreate,
    AttributeImportResult,
    AttributePatch,
    AttributePublic,
    ImportRowError,
    LexiconCreate,
    LexiconDetail,
    LexiconPatch,
    LexiconPublic,
    MembershipAdd,
)
from .xlsx_import import build_attribute_import_template, parse_attribute_rows

router = APIRouter(tags=["Lexicons"])

_MAX_IMPORT_BYTES = 10 * 1024 * 1024  # 10 MB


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
    now = datetime.now(UTC)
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
        updates["updated_at"] = datetime.now(UTC)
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
        lex.updated_at = datetime.now(UTC)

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

        now = datetime.now(UTC)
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


# ── Attribute import (Excel) ────────────────────────────────────────────────────

@router.post(
    "/lexicons/{lexicon_id}/attributes/import",
    response_model=AttributeImportResult,
)
async def import_attributes(
    lexicon_id: UUID,
    file: UploadFile = File(
        ..., description="Excel (.xlsx) with a 'term' column, plus optional "
        "modality, definition, term_<lang>, anchor_<key>, display_order"
    ),
    auth: AuthContext = Depends(require_role("researcher", "admin")),
) -> AttributeImportResult:
    """Bulk create/update attributes from an uploaded spreadsheet and attach
    them all to this lexicon. Existing attributes (matched by term, per org)
    are updated rather than duplicated; existing localized/anchor keys not
    present in the row are preserved via a JSONB merge."""
    contents = await file.read()
    if len(contents) > _MAX_IMPORT_BYTES:
        raise HTTPException(status_code=413, detail="Upload exceeds 10 MB limit.")

    try:
        parsed_rows = parse_attribute_rows(contents)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        lex = await db.get(Lexicon, lexicon_id)
        if not lex or lex.organization_id != auth.org_id:
            raise NotFound("lexicon", lexicon_id)

        org_id = str(auth.org_id)
        now = datetime.now(UTC)
        imported = 0
        failed = 0
        errors: list[ImportRowError] = []

        for position, row in enumerate(parsed_rows):
            if not row.term:
                errors.append(ImportRowError(
                    row=row.row, field="term", message="Required field is empty",
                ))
                failed += 1
                continue

            try:
                async with db.begin_nested():
                    existing = (await db.execute(
                        text(
                            "SELECT id FROM attributes "
                            "WHERE organization_id = :org AND term = :term"
                        ),
                        {"org": org_id, "term": row.term},
                    )).mappings().first()

                    if existing:
                        attribute_id = existing["id"]
                        await db.execute(
                            text(
                                "UPDATE attributes SET "
                                "term_localized = term_localized || CAST(:loc AS JSONB), "
                                "anchors = anchors || CAST(:anc AS JSONB), "
                                "definition = COALESCE(:definition, definition), "
                                "modality = COALESCE(:modality, modality) "
                                "WHERE id = :id"
                            ),
                            {
                                "loc": json.dumps(row.term_localized),
                                "anc": json.dumps(row.anchors),
                                "definition": row.definition,
                                "modality": row.modality,
                                "id": attribute_id,
                            },
                        )
                    else:
                        attribute_id = uuid4()
                        await db.execute(
                            text(
                                "INSERT INTO attributes "
                                "(id, organization_id, term, term_localized, definition, "
                                " anchors, modality, created_at) "
                                "VALUES (:id, :org, :term, CAST(:loc AS JSONB), :definition, "
                                "        CAST(:anc AS JSONB), :modality, :now)"
                            ),
                            {
                                "id": attribute_id,
                                "org": org_id,
                                "term": row.term,
                                "loc": json.dumps(row.term_localized),
                                "definition": row.definition,
                                "anc": json.dumps(row.anchors),
                                "modality": row.modality,
                                "now": now,
                            },
                        )

                    display_order = row.display_order if row.display_order is not None else position
                    member = await db.get(AttributeLexiconMembership, (lexicon_id, attribute_id))
                    if member:
                        if row.display_order is not None:
                            member.display_order = row.display_order
                    else:
                        db.add(AttributeLexiconMembership(
                            lexicon_id=lexicon_id,
                            attribute_id=attribute_id,
                            display_order=display_order,
                        ))

                imported += 1
            except Exception as exc:  # noqa: BLE001 — isolate one bad row, keep importing the rest
                errors.append(ImportRowError(row=row.row, field=None, message=str(exc)))
                failed += 1

        return AttributeImportResult(
            total_rows=imported + failed,
            imported_rows=imported,
            failed_rows=failed,
            errors=errors,
        )


@router.get("/attributes/import-template")
async def download_attribute_import_template(
    auth: AuthContext = Depends(require_role("researcher", "panel_manager", "admin")),
) -> Response:
    content = build_attribute_import_template()
    return Response(
        content=content,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": 'attachment; filename="attribute_import_template.xlsx"'},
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
        created_at=datetime.now(UTC),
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
