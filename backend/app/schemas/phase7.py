"""Pydantic schemas for attendance, results, admin overrides, and candidates."""

from datetime import datetime

from pydantic import BaseModel, Field


class CandidateResponse(BaseModel):
    booking_id: int
    student_id: int
    name: str
    email: str
    register_no: str | None = None
    branch: str | None = None
    cgpa: float | None = None
    graduation_year: int | None = None
    status: str
    result: str
    hold_expires_at: datetime | None = None
    created_at: datetime


class AttendanceUpdate(BaseModel):
    status: str = Field(pattern="^(attended|no_show)$")


class ResultUpdate(BaseModel):
    result: str = Field(pattern="^(pending|selected|rejected)$")
    override: bool = False
    reason: str | None = Field(default=None, max_length=500)


class ResultUpdateResponse(BaseModel):
    booking_id: int
    status: str
    result: str
    cancelled_later_booking_ids: list[int] = Field(default_factory=list)
    kept_processed_booking_ids: list[int] = Field(default_factory=list)
