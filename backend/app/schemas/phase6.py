"""Pydantic schemas for bookings."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class BookingResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    student_id: int
    slot_id: int
    round_id: int
    status: str
    hold_expires_at: datetime | None = None
    result: str
    created_at: datetime
    updated_at: datetime


class StudentBookingDetail(BaseModel):
    id: int
    slot_id: int
    round_id: int
    round_name: str
    round_sequence: int
    drive_id: int
    drive_title: str
    company_name: str
    start_time: datetime
    end_time: datetime
    status: str
    hold_expires_at: datetime | None = None
    result: str
    created_at: datetime
