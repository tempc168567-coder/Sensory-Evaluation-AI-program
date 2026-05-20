from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class ExportRequest(BaseModel):
    resource_type: str = "deployment"
    resource_id: UUID
    export_type: str = "csv"
    options: dict[str, Any] = {}


class ExportPublic(BaseModel):
    id: UUID
    resource_type: str
    resource_id: UUID
    export_type: str
    status: str
    download_url: str | None = None
    expires_at: datetime | None = None
    error_detail: str | None = None
    created_at: datetime

    model_config = {"from_attributes": True}
