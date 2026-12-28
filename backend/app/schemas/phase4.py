"""Pydantic schemas for student profiles, companies, and recruiters."""

from datetime import datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.schemas.auth import _normalize_email

ALLOWED_BRANCHES = ["CSE", "IT", "ECE", "EEE", "MECH", "CIVIL", "AI/ML", "DS"]


class StudentProfileUpsert(BaseModel):
    register_no: str = Field(min_length=2, max_length=50)
    branch: str = Field(min_length=2, max_length=50)
    cgpa: Decimal = Field(ge=Decimal("0.00"), le=Decimal("10.00"))
    graduation_year: int = Field(ge=2000, le=2100)

    @field_validator("register_no")
    @classmethod
    def clean_register_no(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if len(cleaned) < 2:
            raise ValueError("Register number must be at least 2 characters.")
        return cleaned

    @field_validator("branch")
    @classmethod
    def clean_branch(cls, v: str) -> str:
        return v.strip().upper()


class StudentProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: int
    register_no: str
    branch: str
    cgpa: float
    graduation_year: int
    verified: bool
    resume_path: str | None = None
    updated_at: datetime


class AdminStudentItem(BaseModel):
    id: int
    name: str
    email: str
    profile: StudentProfileResponse | None = None


class VerifyStudentRequest(BaseModel):
    verified: bool = True


class AdminProfileCorrectionRequest(BaseModel):
    register_no: str = Field(min_length=2, max_length=50)
    branch: str = Field(min_length=2, max_length=50)
    cgpa: Decimal = Field(ge=Decimal("0.00"), le=Decimal("10.00"))
    graduation_year: int = Field(ge=2000, le=2100)
    reason: str = Field(min_length=5, max_length=500)

    @field_validator("register_no")
    @classmethod
    def clean_register_no(cls, v: str) -> str:
        cleaned = v.strip().upper()
        if len(cleaned) < 2:
            raise ValueError("Register number must be at least 2 characters.")
        return cleaned

    @field_validator("branch")
    @classmethod
    def clean_branch(cls, v: str) -> str:
        return v.strip().upper()

    @field_validator("reason")
    @classmethod
    def clean_reason(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 5:
            raise ValueError("Correction reason must be at least 5 characters.")
        return cleaned


class CompanyCreate(BaseModel):
    name: str = Field(min_length=2, max_length=200)
    description: str = Field(default="", max_length=2000)

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Company name must be at least 2 characters.")
        return cleaned


class CompanyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    description: str
    created_at: datetime


class RecruiterCreate(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    email: str = Field(max_length=255)
    password: str = Field(min_length=8, max_length=128)

    @field_validator("email")
    @classmethod
    def validate_email(cls, v: str) -> str:
        return _normalize_email(v)


class PaginatedResponse(BaseModel):
    items: list
    total: int
    page: int
    page_size: int
