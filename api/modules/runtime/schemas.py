from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, model_validator


class DeploymentInfoResponse(BaseModel):
    name: str
    mode: str
    organization_name: str
    consent_text: str
    consent_version: str


class AnonymousPanelistCreate(BaseModel):
    consent_version: str
    client_info: dict[str, Any] = {}


class AnonymousPanelistResponse(BaseModel):
    panelist_id: UUID


class SessionStartRequest(BaseModel):
    # Named panelists identify themselves by their known external_id (e.g.
    # employee number). Anonymous panelists (created via /run/anonymous-panelist)
    # already know their generated UUID and pass it as panelist_id instead.
    panelist_id: UUID | None = None
    external_id: str | None = None
    consent_version: str | None = None
    locale: str = "en"
    client_info: dict[str, Any] = {}

    @model_validator(mode="after")
    def _require_one_identifier(self):
        if not self.panelist_id and not self.external_id:
            raise ValueError("Either panelist_id or external_id is required")
        return self


class ServingPublic(BaseModel):
    id: UUID
    position: int
    blind_code: str
    study_sample_id: UUID


class SessionStartResponse(BaseModel):
    session_id: UUID
    session_token: str
    expires_at: datetime
    questionnaire: dict[str, Any]  # questions + servings for this panelist


class ResponseValueSubmit(BaseModel):
    attribute_id: UUID | None = None
    option_id: UUID | None = None
    value_type: str  # numeric | integer | text | boolean | json | timeseries_ref
    numeric_value: float | None = None
    integer_value: int | None = None
    text_value: str | None = None
    bool_value: bool | None = None
    json_value: dict[str, Any] | None = None


class ResponseSubmit(BaseModel):
    question_id: UUID
    serving_id: UUID | None = None
    duration_ms: int | None = None
    responded_at: datetime | None = None
    values: list[ResponseValueSubmit]


class ResponseResult(BaseModel):
    response_id: UUID
    accepted: bool
    # 'in_progress' | 'screened_out' | 'quota_full' — terminal statuses mean
    # the screener ended the session and the session token has been revoked.
    session_status: str = "in_progress"


class SessionStatus(BaseModel):
    session_id: UUID
    status: str
    started_at: datetime | None = None
    completed_at: datetime | None = None


class TimeseriesPoint(BaseModel):
    t_ms: int
    attribute_id: UUID | None = None
    event: str | None = None       # "start" | "dominant" | "stop" (TDS); "check" | "uncheck" (TCATA)
    intensity: float | None = None  # TI


class TimeseriesUploadRequest(BaseModel):
    question_id: UUID
    serving_id: UUID | None = None
    duration_ms: int | None = None
    points: list[TimeseriesPoint]


class TimeseriesUploadResult(BaseModel):
    response_id: UUID
    accepted: bool
    points_saved: int
