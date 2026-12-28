"""PlacementDrive ORM model."""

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
    Numeric,
    String,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class DriveStatus(str, Enum):
    DRAFT = "draft"
    PUBLISHED = "published"
    CLOSED = "closed"
    CANCELLED = "cancelled"


class PlacementDrive(Base):
    __tablename__ = "placement_drives"
    __table_args__ = (
        CheckConstraint(
            "min_cgpa >= 0 AND min_cgpa <= 10",
            name="ck_placement_drives_min_cgpa",
        ),
        CheckConstraint(
            "status IN ('draft', 'published', 'closed', 'cancelled')",
            name="ck_placement_drives_status",
        ),
        Index("ix_placement_drives_status_grad_year", "status", "graduation_year"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    company_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    role_offered: Mapped[str] = mapped_column(String(150), nullable=False)
    min_cgpa: Mapped[float] = mapped_column(Numeric(4, 2), nullable=False)
    allowed_branches: Mapped[list[str]] = mapped_column(
        ARRAY(String(50)), nullable=False
    )
    graduation_year: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default=DriveStatus.DRAFT.value
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    company = relationship("Company")
    rounds = relationship(
        "InterviewRound",
        back_populates="drive",
        cascade="all, delete-orphan",
        order_by="InterviewRound.sequence",
    )
