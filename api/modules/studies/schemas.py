from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


# ---------- StudyVersion ----------

class StudyVersionSummary(BaseModel):
    id: UUID
    study_id: UUID
    version_no: int
    status: str
    notes: str | None = None
    created_at: datetime
    locked_at: datetime | None = None

    model_config = {"from_attributes": True}


class StudyVersionCreate(BaseModel):
    from_version_no: int | None = None
    notes: str | None = None


class StudyVersionLockRequest(BaseModel):
    notes: str | None = None


# ---------- Question ----------

class QuestionOptionCreate(BaseModel):
    order_no: int
    label: str
    label_localized: dict[str, str] = {}
    value: str | None = None
    attribute_id: UUID | None = None


class QuestionOptionPublic(BaseModel):
    id: UUID
    order_no: int
    label: str
    value: str | None = None
    attribute_id: UUID | None = None

    model_config = {"from_attributes": True}


class QuestionCreate(BaseModel):
    order_no: int
    type: str = Field(
        description="Question type. One of: line_scale, category, multi_select, ranking, jar_scale, text, tds, time_intensity"
    )
    code: str | None = None
    prompt: str
    prompt_localized: dict[str, str] = {}
    config: dict[str, Any] = Field(
        default={},
        description="Type-specific config. line_scale: {min, max, anchor_lo, anchor_hi}; category/multi_select/ranking: pass options list; jar_scale: {n_points, anchor_lo, anchor_hi}",
    )
    attribute_id: UUID | None = None
    per_sample: bool = False
    is_required: bool = True
    show_when: dict[str, Any] | None = None
    options: list[QuestionOptionCreate] = []

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "summary": "9-point line scale (per-sample)",
                    "value": {
                        "order_no": 1,
                        "type": "line_scale",
                        "code": "OVERALL",
                        "prompt": "Overall liking",
                        "per_sample": True,
                        "is_required": True,
                        "config": {"min": 0, "max": 15, "anchor_lo": "Dislike extremely", "anchor_hi": "Like extremely"},
                    },
                },
                {
                    "summary": "CATA multi-select",
                    "value": {
                        "order_no": 2,
                        "type": "multi_select",
                        "code": "CATA_Q",
                        "prompt": "Which attributes describe this sample? (select all that apply)",
                        "per_sample": True,
                        "is_required": False,
                        "config": {},
                        "options": [
                            {"order_no": 1, "label": "Sweet"},
                            {"order_no": 2, "label": "Bitter"},
                            {"order_no": 3, "label": "Fruity"},
                        ],
                    },
                },
                {
                    "summary": "JAR scale",
                    "value": {
                        "order_no": 3,
                        "type": "jar_scale",
                        "code": "JAR_SWEET",
                        "prompt": "Sweetness level",
                        "per_sample": True,
                        "is_required": True,
                        "config": {"n_points": 5, "anchor_lo": "Not sweet enough", "anchor_hi": "Too sweet"},
                    },
                },
            ]
        }
    }


class QuestionPatch(BaseModel):
    prompt: str | None = None
    prompt_localized: dict[str, str] | None = None
    config: dict[str, Any] | None = None
    per_sample: bool | None = None
    is_required: bool | None = None
    order_no: int | None = None
    show_when: dict[str, Any] | None = None


class QuestionPublic(BaseModel):
    id: UUID
    study_version_id: UUID
    order_no: int
    type: str
    code: str | None = None
    prompt: str
    prompt_localized: dict[str, str] = {}
    config: dict[str, Any]
    attribute_id: UUID | None = None
    per_sample: bool
    is_required: bool
    show_when: dict[str, Any] | None = None
    options: list[QuestionOptionPublic] = []

    model_config = {"from_attributes": True}


# ---------- StudySample ----------

class StudySampleCreate(BaseModel):
    sample_id: UUID
    internal_code: str = Field(pattern=r"^[A-Z0-9_]+$")
    default_blind_code: str | None = None
    display_order: int = 0


class StudySamplePublic(BaseModel):
    id: UUID
    sample_id: UUID
    internal_code: str
    default_blind_code: str | None = None
    display_order: int

    model_config = {"from_attributes": True}


# ---------- DesignMatrix ----------

class DesignMatrixCreate(BaseModel):
    design_type: str
    parameters: dict[str, Any] = {}
    n_panelists: int = Field(gt=0)
    random_seed: int | None = None


class DesignMatrixPublic(BaseModel):
    id: UUID
    design_type: str
    parameters: dict[str, Any]
    assignment_table: list[dict[str, Any]]
    generated_at: datetime

    model_config = {"from_attributes": True}


# ---------- Deployment ----------

class StudySampleBulkCreate(BaseModel):
    samples: list[StudySampleCreate]


class StudySampleCopyFrom(BaseModel):
    source_version_id: UUID


class DeploymentCreate(BaseModel):
    name: str
    mode: str = Field(
        pattern=r"^(in_booth|online|hybrid)$",
        description="Deployment mode: `in_booth` (scheduled booth sessions), `online` (self-serve URL), `hybrid`",
    )
    opens_at: datetime
    closes_at: datetime
    target_n: int | None = None
    config: dict[str, Any] = {}

    model_config = {
        "json_schema_extra": {
            "example": {
                "name": "Panel A — June 2024",
                "mode": "in_booth",
                "opens_at": "2024-06-01T08:00:00Z",
                "closes_at": "2024-06-30T18:00:00Z",
                "target_n": 60,
                "config": {},
            }
        }
    }


class DeploymentReopen(BaseModel):
    closes_at: datetime | None = None


class DeploymentPublic(BaseModel):
    id: UUID
    study_version_id: UUID
    name: str
    mode: str
    status: str
    opens_at: datetime
    closes_at: datetime
    target_n: int | None = None
    access_token: str | None = None

    model_config = {"from_attributes": True}
