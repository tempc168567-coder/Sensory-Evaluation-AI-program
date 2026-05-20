from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class ImportJobPublic(BaseModel):
    id: UUID
    status: str
    total_rows: int
    imported_rows: int
    failed_rows: int
    errors: list[dict]
    created_at: datetime
    completed_at: datetime | None = None


# ── Panelist CRUD ─────────────────────────────────────────────────────────────

class PanelistPublic(BaseModel):
    id: UUID
    external_id: str | None = None
    display_name: str | None = None
    email: str | None = None
    phone: str | None = None
    is_active: bool
    tags: list[str] = []
    portal_token: UUID | None = None
    created_at: datetime
    anonymized_at: datetime | None = None


class PanelistUpdate(BaseModel):
    display_name: str | None = None
    is_active: bool | None = None
    email: str | None = None
    phone: str | None = None
    demographics: dict[str, Any] | None = None


class BulkTagRequest(BaseModel):
    panelist_ids: list[UUID]
    add_tags: list[str] = []
    remove_tags: list[str] = []


class BulkTagResult(BaseModel):
    updated: int
    tags_added: list[str]
    tags_removed: list[str]


class AnonymizeResponse(BaseModel):
    panelist_id: UUID
    anonymized_at: datetime
    notifications_deleted: int
    invitations_deleted: int
    slots_cancelled: int


# ── Panel CRUD ────────────────────────────────────────────────────────────────

class PanelPublic(BaseModel):
    id: UUID
    name: str
    type: str
    description: str | None = None
    member_count: int = 0
    created_at: datetime


class PanelCreate(BaseModel):
    name: str
    type: str = "consumer"
    description: str | None = None


class MemberPublic(BaseModel):
    membership_id: UUID
    panelist_id: UUID
    external_id: str | None = None
    display_name: str | None = None
    email: str | None = None
    status: str
    joined_at: datetime


class MemberAdd(BaseModel):
    panelist_id: UUID
    status: str = "active"
