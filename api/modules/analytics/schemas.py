from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


SUPPORTED_METHODS = [
    "descriptive_stats",
    "binomial_discrimination",
    "dprime_thurstonian",
    "anova_oneway",
    "anova_mixed",
    "cata_cochran",
    "correspondence_analysis",
    "jar_penalty",
    "spider_plot",
    "pca",
    "mfa",
    "tds_dominance_curves",
    "tcata_curves",
    "ti_parameters",
    "dfc",
    "friedman_rank",
    "bradley_terry",
    "preference_mapping",
    "text_frequency",
]


class AnalysisRequest(BaseModel):
    study_version_id: UUID
    deployment_id: UUID | None = None
    method: str = Field(
        description=(
            "Analysis method name. Supported: "
            + ", ".join(f"`{m}`" for m in SUPPORTED_METHODS)
        ),
    )
    parameters: dict[str, Any] = Field(
        default={},
        description=(
            "Method-specific parameters. Examples: "
            "`{question_code: 'OVERALL'}` for anova_oneway; "
            "`{question_codes: ['SWEET','BITTER']}` for pca; "
            "`{blocks: {'Panel A': ['SWEET_A','BITTER_A']}}` for mfa."
        ),
    )

    model_config = {
        "json_schema_extra": {
            "examples": [
                {
                    "summary": "One-way ANOVA",
                    "value": {
                        "study_version_id": "00000000-0000-0000-0000-000000000001",
                        "deployment_id": "00000000-0000-0000-0000-000000000002",
                        "method": "anova_oneway",
                        "parameters": {"question_code": "OVERALL"},
                    },
                },
                {
                    "summary": "PCA biplot",
                    "value": {
                        "study_version_id": "00000000-0000-0000-0000-000000000001",
                        "deployment_id": "00000000-0000-0000-0000-000000000002",
                        "method": "pca",
                        "parameters": {"question_codes": ["SWEET", "BITTER", "AROMA", "TEXTURE"]},
                    },
                },
                {
                    "summary": "MFA (two panels)",
                    "value": {
                        "study_version_id": "00000000-0000-0000-0000-000000000001",
                        "method": "mfa",
                        "parameters": {
                            "blocks": {
                                "Panel A": ["SWEET_A", "BITTER_A", "AROMA_A"],
                                "Panel B": ["SWEET_B", "BITTER_B", "AROMA_B"],
                            },
                            "n_components": 2,
                        },
                    },
                },
                {
                    "summary": "External PREFMAP (vector model)",
                    "value": {
                        "study_version_id": "00000000-0000-0000-0000-000000000001",
                        "method": "preference_mapping",
                        "parameters": {
                            "qda_deployment_id": "00000000-0000-0000-0000-000000000002",
                            "consumer_deployment_id": "00000000-0000-0000-0000-000000000003",
                            "qda_question_codes": ["SWEET", "BITTER", "AROMA"],
                            "hedonic_question_code": "OVERALL",
                            "model": "vector",
                        },
                    },
                },
            ]
        }
    }


class AnalysisPublic(BaseModel):
    id: UUID
    study_version_id: UUID
    deployment_id: UUID | None = None
    method: str
    parameters: dict[str, Any]
    status: str
    progress: float
    result: dict[str, Any] | None = None
    error_detail: str | None = None
    created_at: datetime
    started_at: datetime | None = None
    completed_at: datetime | None = None

    model_config = {"from_attributes": True}
