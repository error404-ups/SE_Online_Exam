"""
models/student.py
-----------------
Pydantic models for Student / Profile data.

StudentCSVRow  — one row from an uploaded CSV
StudentProfile — the profiles table shape
"""

from pydantic import BaseModel, EmailStr
from typing import Optional
from datetime import datetime


class StudentCSVRow(BaseModel):
    """
    Expected columns in the uploaded CSV.
    Extra columns are ignored — only these three are required.
    enrollment_id is optional but recommended.
    """
    name: str
    email: EmailStr
    enrollment_id: Optional[str] = None

    class Config:
        # strips whitespace from string fields automatically
        str_strip_whitespace = True


class StudentProfile(BaseModel):
    """
    Maps to the profiles table in Supabase.
    Upserted when a student confirms their assignment.
    """
    id: Optional[str] = None
    name: str
    email: EmailStr
    enrollment_id: Optional[str] = None
    role: str = "student"
    organization: Optional[str] = None
    photo_url: Optional[str] = None
    created_at: Optional[datetime] = None


class CSVParseResult(BaseModel):
    """Returned to teacher after CSV upload — shows a preview before assigning."""
    total_rows: int
    valid_rows: int
    invalid_rows: int
    errors: list[str] = []          # e.g. ["Row 3: invalid email format"]
    students: list[StudentCSVRow] = []