"""Slot ORM model."""

from datetime import datetime
from enum import Enum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class SlotStatus(str, Enum):
    DRAFT = "draft"
    PUBLISHED = "published"
    CANCELLED = "cancelled"


class Slot(Base):
    __tablename__ = "slots"
    __table_args__ = (
        # Composite unique key supports bookings(slot_id, round_id) composite FK in Phase 6.
        UniqueConstraint("id", "round_id", name="uq_slots_id_round_id"),
        CheckConstraint("capacity > 0", name="ck_slots_capacity_pos"),
        CheckConstraint("end_time > start_time", name="ck_slots_end_after_start"),
        CheckConstraint(
            "status IN ('draft', 'published', 'cancelled')",
            name="ck_slots_status",
        ),
        Index("ix_slots_round_start_time", "round_id", "start_time"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    round_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("interview_rounds.id", ondelete="CASCADE"),
        nullable=False,
    )
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    capacity: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=SlotStatus.DRAFT.value
    )

    round = relationship("InterviewRound", back_populates="slots")
