from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import ENUM as PG_ENUM
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from api.shared.base import Base


class SessionPlan(Base):
    __tablename__ = "session_plans"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    design_matrix_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("design_matrices.id"), nullable=False)
    deployment_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("deployments.id"), nullable=False)
    panelist_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("panelists.id"), nullable=False)
    session_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    slot_no: Mapped[int | None] = mapped_column(Integer, nullable=True)
    correct_blind_code: Mapped[str | None] = mapped_column(String, nullable=True)
    schedule_slot_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    servings: Mapped[list["Serving"]] = relationship(back_populates="session_plan", lazy="select")


class Serving(Base):
    __tablename__ = "servings"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    session_plan_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("session_plans.id", ondelete="CASCADE"), nullable=False)
    study_sample_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("study_samples.id"), nullable=False)
    position: Mapped[int] = mapped_column(Integer, nullable=False)
    blind_code: Mapped[str] = mapped_column(String, nullable=False)
    served_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    session_plan: Mapped[SessionPlan] = relationship(back_populates="servings")


class Session(Base):
    __tablename__ = "sessions"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    deployment_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("deployments.id"), nullable=False)
    panelist_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("panelists.id"), nullable=False)
    session_plan_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("session_plans.id"), nullable=True)
    session_no: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    status: Mapped[str] = mapped_column(PG_ENUM("not_started", "in_progress", "completed", "abandoned", "invalidated", name="session_status", create_type=False), nullable=False, default="not_started")
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(Text, nullable=True)
    ip_hash: Mapped[str | None] = mapped_column(String, nullable=True)
    invalidation_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    responses: Mapped[list["Response"]] = relationship(back_populates="session", lazy="select")


class Response(Base):
    __tablename__ = "responses"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    session_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False)
    question_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("questions.id"), nullable=False)
    serving_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("servings.id"), nullable=True)
    responded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    session: Mapped[Session] = relationship(back_populates="responses")
    values: Mapped[list["ResponseValue"]] = relationship(back_populates="response", lazy="select", cascade="all, delete-orphan")


class ResponseValue(Base):
    __tablename__ = "response_values"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    response_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("responses.id", ondelete="CASCADE"), nullable=False)
    attribute_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("attributes.id"), nullable=True)
    option_id: Mapped[UUID | None] = mapped_column(PG_UUID(as_uuid=True), ForeignKey("question_options.id"), nullable=True)
    value_type: Mapped[str] = mapped_column(PG_ENUM("numeric", "integer", "text", "boolean", "json", "timeseries_ref", name="value_type", create_type=False), nullable=False)
    numeric_value: Mapped[float | None] = mapped_column(Numeric, nullable=True)
    integer_value: Mapped[int | None] = mapped_column(Integer, nullable=True)
    text_value: Mapped[str | None] = mapped_column(Text, nullable=True)
    bool_value: Mapped[bool | None] = mapped_column(Boolean, nullable=True)
    json_value: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    response: Mapped[Response] = relationship(back_populates="values")
