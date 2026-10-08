from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import ENUM as PG_ENUM
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.shared.base import Base


class StudyVersion(Base):
    __tablename__ = "study_versions"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    study_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("studies.id"), nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(PG_ENUM("draft", "locked", "archived", name="study_version_status", create_type=False), nullable=False, default="draft")
    schema_snapshot: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_by: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    locked_by: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id"), nullable=True)

    questions: Mapped[list["Question"]] = relationship(back_populates="study_version", lazy="select")
    study_samples: Mapped[list["StudySample"]] = relationship(back_populates="study_version", lazy="select")
    design_matrices: Mapped[list["DesignMatrix"]] = relationship(back_populates="study_version", lazy="select")


class Question(Base):
    __tablename__ = "questions"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    study_version_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("study_versions.id"), nullable=False)
    block_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    order_no: Mapped[int] = mapped_column(Integer, nullable=False)
    type: Mapped[str] = mapped_column(PG_ENUM("triangle", "duo_trio", "tetrad", "paired_comparison", "two_afc", "three_afc", "line_scale", "category", "cata", "rata", "jar", "hedonic_9pt", "hedonic_face", "rank", "tds", "ti", "free_text", "demographic", "dfc", "tcata", name="question_type", create_type=False), nullable=False)
    code: Mapped[str | None] = mapped_column(String, nullable=True)
    prompt: Mapped[str] = mapped_column(Text, nullable=False)
    prompt_localized: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    config: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    attribute_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("attributes.id"), nullable=True)
    per_sample: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_required: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    show_when: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    study_version: Mapped[StudyVersion] = relationship(back_populates="questions")
    options: Mapped[list["QuestionOption"]] = relationship(back_populates="question", lazy="select", cascade="all, delete-orphan")


class QuestionOption(Base):
    __tablename__ = "question_options"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    question_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("questions.id", ondelete="CASCADE"), nullable=False)
    order_no: Mapped[int] = mapped_column(Integer, nullable=False)
    label: Mapped[str] = mapped_column(Text, nullable=False)
    label_localized: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    value: Mapped[str | None] = mapped_column(String, nullable=True)
    attribute_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("attributes.id"), nullable=True)

    question: Mapped[Question] = relationship(back_populates="options")


class StudySample(Base):
    __tablename__ = "study_samples"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    study_version_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("study_versions.id"), nullable=False)
    sample_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("samples.id"), nullable=False)
    internal_code: Mapped[str] = mapped_column(String, nullable=False)
    default_blind_code: Mapped[str | None] = mapped_column(String, nullable=True)
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    study_version: Mapped[StudyVersion] = relationship(back_populates="study_samples")


class DesignMatrix(Base):
    __tablename__ = "design_matrices"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    study_version_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("study_versions.id"), nullable=False)
    design_type: Mapped[str] = mapped_column(PG_ENUM("williams", "balanced_incomplete_block", "complete_block", "random", "custom", "triangle", "duo_trio", "tetrad", "paired_comparison", "two_afc", "three_afc", name="design_type", create_type=False), nullable=False)
    parameters: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    assignment_table: Mapped[list] = mapped_column(JSONB, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    study_version: Mapped[StudyVersion] = relationship(back_populates="design_matrices")


class Deployment(Base):
    __tablename__ = "deployments"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    study_version_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("study_versions.id"), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    mode: Mapped[str] = mapped_column(PG_ENUM("in_booth", "online", "hybrid", name="deployment_mode", create_type=False), nullable=False)
    status: Mapped[str] = mapped_column(PG_ENUM("scheduled", "open", "closed", "cancelled", name="deployment_status", create_type=False), nullable=False, default="scheduled")
    opens_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    closes_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    target_n: Mapped[int | None] = mapped_column(Integer, nullable=True)
    access_token: Mapped[str | None] = mapped_column(String, unique=True, nullable=True)
    config: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    created_by: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
