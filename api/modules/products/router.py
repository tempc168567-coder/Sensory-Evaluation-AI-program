"""Products & Samples catalog API."""
from datetime import datetime, timezone
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends
from sqlalchemy import select

from api.core.db import tenant_session
from api.core.deps import AuthContext, require_role
from api.core.errors import NotFound
from api.shared.stubs import Product, Sample

from .schemas import (
    CatalogSampleCreate,
    ProductCreate,
    ProductPublic,
    SampleCreate,
    SamplePublic,
)

router = APIRouter(tags=["Products"])


# ── Products ──────────────────────────────────────────────────────────────────

@router.get("/products", response_model=list[ProductPublic])
async def list_products(
    auth: AuthContext = Depends(require_role("researcher", "viewer", "panel_manager")),
) -> list[ProductPublic]:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        stmt = select(Product).where(Product.organization_id == auth.org_id).order_by(Product.name)
        products = (await db.execute(stmt)).scalars().all()
        return [ProductPublic.model_validate(p, from_attributes=True) for p in products]


@router.post("/products", response_model=ProductPublic, status_code=201)
async def create_product(
    body: ProductCreate,
    auth: AuthContext = Depends(require_role("researcher")),
) -> ProductPublic:
    now = datetime.now(timezone.utc)
    product = Product(
        id=uuid4(),
        organization_id=auth.org_id,
        name=body.name,
        brand=body.brand,
        category=body.category,
        created_at=now,
    )
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        db.add(product)
    return ProductPublic.model_validate(product, from_attributes=True)


# ── Samples under a product ───────────────────────────────────────────────────

@router.get("/products/{product_id}/samples", response_model=list[SamplePublic])
async def list_product_samples(
    product_id: UUID,
    auth: AuthContext = Depends(require_role("researcher", "viewer", "panel_manager")),
) -> list[SamplePublic]:
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        product = await db.get(Product, product_id)
        if not product or product.organization_id != auth.org_id:
            raise NotFound("Product", str(product_id))
        stmt = select(Sample).where(Sample.product_id == product_id).order_by(Sample.created_at.desc())
        samples = (await db.execute(stmt)).scalars().all()
        return [
            SamplePublic(
                id=s.id,
                product_id=s.product_id,
                product_name=product.name,
                lot_code=s.lot_code,
                formulation_version=s.formulation_version,
                notes=s.notes,
                created_at=s.created_at,
            )
            for s in samples
        ]


@router.post("/products/{product_id}/samples", response_model=SamplePublic, status_code=201)
async def create_product_sample(
    product_id: UUID,
    body: SampleCreate,
    auth: AuthContext = Depends(require_role("researcher")),
) -> SamplePublic:
    now = datetime.now(timezone.utc)
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        product = await db.get(Product, product_id)
        if not product or product.organization_id != auth.org_id:
            raise NotFound("Product", str(product_id))
        sample = Sample(
            id=uuid4(),
            product_id=product_id,
            lot_code=body.lot_code,
            formulation_version=body.formulation_version,
            notes=body.notes,
            created_at=now,
        )
        db.add(sample)
        await db.flush()
        return SamplePublic(
            id=sample.id,
            product_id=sample.product_id,
            product_name=product.name,
            lot_code=sample.lot_code,
            formulation_version=sample.formulation_version,
            notes=sample.notes,
            created_at=sample.created_at,
        )


# ── Catalog: flat sample list + quick-create ──────────────────────────────────

@router.get("/catalog/samples", response_model=list[SamplePublic])
async def list_catalog_samples(
    auth: AuthContext = Depends(require_role("researcher", "viewer", "panel_manager")),
) -> list[SamplePublic]:
    """Flat list of all org samples with product name — for study form dropdowns."""
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        stmt = (
            select(Sample, Product.name.label("product_name"))
            .join(Product, Product.id == Sample.product_id)
            .where(Product.organization_id == auth.org_id)
            .order_by(Product.name, Sample.created_at.desc())
        )
        rows = (await db.execute(stmt)).all()
        return [
            SamplePublic(
                id=s.id,
                product_id=s.product_id,
                product_name=product_name,
                lot_code=s.lot_code,
                formulation_version=s.formulation_version,
                notes=s.notes,
                created_at=s.created_at,
            )
            for s, product_name in rows
        ]


@router.post("/catalog/samples", response_model=SamplePublic, status_code=201)
async def create_catalog_sample(
    body: CatalogSampleCreate,
    auth: AuthContext = Depends(require_role("researcher")),
) -> SamplePublic:
    """Create a sample under a product, reusing an existing same-named product.

    Quick-add from the study form: repeated adds of the same product name reuse
    the existing catalog product instead of piling up duplicate rows.
    """
    now = datetime.now(timezone.utc)
    async with tenant_session(org_id=auth.org_id, user_id=auth.user_id, role=auth.role) as db:
        existing = (
            await db.execute(
                select(Product).where(
                    Product.organization_id == auth.org_id,
                    Product.name == body.product_name,
                )
            )
        ).scalars().first()
        if existing is not None:
            product = existing
        else:
            product = Product(
                id=uuid4(),
                organization_id=auth.org_id,
                name=body.product_name,
                created_at=now,
            )
            db.add(product)
            await db.flush()
        sample = Sample(
            id=uuid4(),
            product_id=product.id,
            lot_code=body.lot_code,
            notes=body.notes,
            created_at=now,
        )
        db.add(sample)
        await db.flush()
        return SamplePublic(
            id=sample.id,
            product_id=sample.product_id,
            product_name=product.name,
            lot_code=sample.lot_code,
            formulation_version=sample.formulation_version,
            notes=sample.notes,
            created_at=sample.created_at,
        )
