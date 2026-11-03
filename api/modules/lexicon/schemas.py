from datetime import datetime
from uuid import UUID

from pydantic import BaseModel

# ── Attribute ─────────────────────────────────────────────────────────────────

class AttributePublic(BaseModel):
    id: UUID
    term: str
    term_localized: dict
    definition: str | None = None
    anchors: dict
    modality: str | None = None
    created_at: datetime


class AttributeCreate(BaseModel):
    term: str
    term_localized: dict = {}
    definition: str | None = None
    anchors: dict = {}
    modality: str | None = None


class AttributePatch(BaseModel):
    term: str | None = None
    term_localized: dict | None = None
    definition: str | None = None
    anchors: dict | None = None
    modality: str | None = None


# ── Lexicon ───────────────────────────────────────────────────────────────────

class LexiconPublic(BaseModel):
    id: UUID
    name: str
    domain: str | None = None
    description: str | None = None
    is_published: bool
    attribute_count: int = 0
    created_at: datetime
    updated_at: datetime


class LexiconDetail(LexiconPublic):
    attributes: list[AttributePublic] = []


class LexiconCreate(BaseModel):
    name: str
    domain: str | None = None
    description: str | None = None


class LexiconPatch(BaseModel):
    name: str | None = None
    domain: str | None = None
    description: str | None = None


class MembershipAdd(BaseModel):
    lexicon_id: UUID
    display_order: int = 0


# ── Attribute import (Excel) ────────────────────────────────────────────────────

class ImportRowError(BaseModel):
    row: int
    field: str | None = None
    message: str


class AttributeImportResult(BaseModel):
    total_rows: int
    imported_rows: int
    failed_rows: int
    errors: list[ImportRowError] = []
