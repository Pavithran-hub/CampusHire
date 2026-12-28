"""Pydantic schemas for placement drives, eligibility, interview rounds, and slots."""

from datetime import datetime, timezone
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


def _normalize_branches(branches: list[str]) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for b in branches:
        token = b.strip().upper()
        if token and token not in seen:
            seen.add(token)
            cleaned.append(token)
    if not cleaned:
        raise ValueError("At least one allowed branch is required.")
    return cleaned


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        raise ValueError("Timestamps must include a timezone offset (e.g. Z or +05:30).")
    return dt.astimezone(timezone.utc)


class DriveCreate(BaseModel):
    company_id: int | None = None  # Ignored for recruiters; required for admins.
    title: str = Field(min_length=2, max_length=200)
    role_offered: str = Field(min_length=2, max_length=150)
    min_cgpa: Decimal = Field(ge=Decimal("0.00"), le=Decimal("10.00"))
    allowed_branches: list[str] = Field(min_length=1)
    graduation_year: int = Field(ge=2000, le=2100)

    @field_validator("title", "role_offered")
    @classmethod
    def clean_text(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Value must be at least 2 characters.")
        return cleaned

    @field_validator("allowed_branches")
    @classmethod
    def clean_branches(cls, v: list[str]) -> list[str]:
        return _normalize_branches(v)


class DriveUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    role_offered: str | None = Field(default=None, min_length=2, max_length=150)
    min_cgpa: Decimal | None = Field(default=None, ge=Decimal("0.00"), le=Decimal("10.00"))
    allowed_branches: list[str] | None = None
    graduation_year: int | None = Field(default=None, ge=2000, le=2100)

    @field_validator("allowed_branches")
    @classmethod
    def clean_branches(cls, v: list[str] | None) -> list[str] | None:
        if v is None:
            return None
        return _normalize_branches(v)


class DriveResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    company_name: str
    title: str
    role_offered: str
    min_cgpa: float
    allowed_branches: list[str]
    graduation_year: int
    status: str
    created_at: datetime


class EligibilityResponse(BaseModel):
    drive_id: int
    eligible: bool
    reasons: list[str]


class RoundCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    sequence: int = Field(ge=1)

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Round name must be at least 2 characters.")
        return cleaned


class RoundResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    drive_id: int
    name: str
    sequence: int


class SlotCreate(BaseModel):
    start_time: datetime
    end_time: datetime
    capacity: int = Field(gt=0)
    status: str = Field(default="draft", pattern="^(draft|published)$")

    @field_validator("start_time", "end_time")
    @classmethod
    def check_tz(cls, v: datetime) -> datetime:
        return _ensure_utc(v)

    @model_validator(mode="after")
    def check_order(self) -> "SlotCreate":
        if self.end_time <= self.start_time:
            raise ValueError("end_time must be after start_time.")
        return self


class SlotUpdate(BaseModel):
    start_time: datetime | None = None
    end_time: datetime | None = None
    capacity: int | None = Field(default=None, gt=0)
    status: str | None = Field(default=None, pattern="^(draft|published)$")

    @field_validator("start_time", "end_time")
    @classmethod
    def check_tz(cls, v: datetime | None) -> datetime | None:
        if v is None:
            return None
        return _ensure_utc(v)


class SlotResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    round_id: int
    start_time: datetime
    end_time: datetime
    capacity: int
    status: str
    seats_taken: int = 0
    seats_left: int = 0
