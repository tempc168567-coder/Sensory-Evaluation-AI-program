from datetime import datetime
from uuid import UUID

from pydantic import BaseModel


class ProductCreate(BaseModel):
    name: str
    brand: str | None = None
    category: str | None = None


class ProductPublic(BaseModel):
    id: UUID
    name: str
    brand: str | None = None
    category: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}


class SampleCreate(BaseModel):
    lot_code: str | None = None
    formulation_version: str | None = None
    notes: str | None = None


class CatalogSampleCreate(BaseModel):
    """Create a product + sample in one shot (for quick-add from study form)."""
    product_name: str
    lot_code: str | None = None
    notes: str | None = None


class SamplePublic(BaseModel):
    id: UUID
    product_id: UUID
    product_name: str
    lot_code: str | None = None
    formulation_version: str | None = None
    notes: str | None = None
    created_at: datetime
