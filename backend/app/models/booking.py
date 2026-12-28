"""Booking ORM model with composite FK and partial unique index."""

from datetime import datetime
from enum import Enum

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Index,
    String,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class BookingStatus(str, Enum):
    HELD = "held"
    CONFIRMED = "confirmed"
    EXPIRED = "expired"
    CANCELLED = "cancelled"
    ATTENDED = "attended"
    NO_SHOW = "no_show"


class BookingResult(str, Enum):
    PENDING = "pending"
    SELECTED = "selected"
    REJECTED = "rejected"


ACTIVE_BOOKING_STATUSES = ("held", "confirmed", "attended", "no_show")
SEAT_HOLDING_FINAL_STATUSES = ("confirmed", "attended", "no_show")


class Booking(Base):
    __tablename__ = "bookings"
    __table_args__ = (
        # Composite FK guarantees bookings.round_id ALWAYS matches slots.round_id.
        ForeignKeyConstraint(
            ["slot_id", "round_id"],
            ["slots.id", "slots.round_id"],
            name="fk_bookings_slot_round",
            ondelete="CASCADE",
        ),
        # At most one active booking per student per round.
        Index(
            "uq_student_active_round",
            "student_id",
            "round_id",
            unique=True,
            postgresql_where=text("status IN ('held', 'confirmed', 'attended', 'no_show')"),
        ),
        Index("ix_bookings_slot_status_expires", "slot_id", "status", "hold_expires_at"),
        CheckConstraint(
            "status IN ('held', 'confirmed', 'expired', 'cancelled', 'attended', 'no_show')",
            name="ck_bookings_status",
        ),
        CheckConstraint(
            "result IN ('pending', 'selected', 'rejected')",
            name="ck_bookings_result",
        ),
        CheckConstraint(
            "result = 'pending' OR status = 'attended'",
            name="ck_bookings_result_only_when_attended",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    student_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    slot_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    round_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=BookingStatus.HELD.value
    )
    hold_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    result: Mapped[str] = mapped_column(
        String(20), nullable=False, default=BookingResult.PENDING.value
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )

    student = relationship("User")
    slot = relationship(
        "Slot",
        foreign_keys=[slot_id],
        primaryjoin="Booking.slot_id == Slot.id",
    )
    round = relationship(
        "InterviewRound",
        foreign_keys=[round_id],
        primaryjoin="Booking.round_id == InterviewRound.id",
    )
