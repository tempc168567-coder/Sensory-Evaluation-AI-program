from datetime import datetime
from uuid import UUID

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from api.shared.base import Base


class Lexicon(Base):
    __tablename__ = "lexicons"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    name: Mapped[str] = mapped_column(Text, nullable=False)
    domain: Mapped[str | None] = mapped_column(Text, nullable=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_published: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class Attribute(Base):
    __tablename__ = "attributes"

    id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), primary_key=True)
    organization_id: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    term: Mapped[str] = mapped_column(Text, nullable=False)
    term_localized: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    definition: Mapped[str | None] = mapped_column(Text, nullable=True)
    anchors: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)
    modality: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)


class AttributeLexiconMembership(Base):
    __tablename__ = "attribute_lexicon_memberships"

    lexicon_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("lexicons.id", ondelete="CASCADE"), primary_key=True
    )
    attribute_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("attributes.id", ondelete="CASCADE"), primary_key=True
    )
    display_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
