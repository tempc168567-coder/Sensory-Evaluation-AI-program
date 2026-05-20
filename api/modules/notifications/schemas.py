from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class NotificationPublic(BaseModel):
    id: UUID
    channel: str
    subject: str | None
    body: str
    related_type: str | None
    related_id: UUID | None
    scheduled_for: datetime
    sent_at: datetime | None
    read_at: datetime | None

    model_config = {"from_attributes": True}


class NotificationCreate(BaseModel):
    user_id: UUID | None = None
    panelist_id: UUID | None = None
    channel: str = "in_app"
    subject: str | None = None
    body: str
    related_type: str | None = None
    related_id: UUID | None = None
    delivery_meta: dict[str, Any] = {}
