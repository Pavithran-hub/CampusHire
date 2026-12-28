"""InterviewRound ORM model."""

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    Identity,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class InterviewRound(Base):
    __tablename__ = "interview_rounds"
    __table_args__ = (
        UniqueConstraint("drive_id", "sequence", name="uq_interview_rounds_drive_seq"),
        CheckConstraint("sequence >= 1", name="ck_interview_rounds_sequence_pos"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    drive_id: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("placement_drives.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name: Mapped[str] = mapped_column(String(150), nullable=False)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)

    drive = relationship("PlacementDrive", back_populates="rounds")
    slots = relationship(
        "Slot",
        back_populates="round",
        cascade="all, delete-orphan",
        order_by="Slot.start_time",
    )
