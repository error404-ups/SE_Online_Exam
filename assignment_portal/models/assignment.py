"""
models/assignment.py
--------------------
Pydantic models for the Assignment entity.

AssignmentStatus mirrors the DB ENUM exactly.
All request/response shapes are defined here — import into routes + services.
"""

from pydantic import BaseModel, EmailStr
from typing import Optional
from datetime import datetime
from enum import Enum


class AssignmentStatus(str, Enum):
    PENDING   = "pending"
    CONFIRMED = "confirmed"
    DECLINED  = "declined"
    REVOKED   = "revoked"
    EXPIRED   = "expired"


# ── Request Bodies ────────────────────────────────────────────────────────────

class SingleAssignRequest(BaseModel):
    """Teacher assigns one student by email to an exam."""
    student_email: EmailStr
    exam_id: str
    instructor_id: str


class BulkAssignRequest(BaseModel):
    """
    Teacher assigns multiple students at once.
    Used after CSV is parsed — frontend sends the parsed rows + exam_id.
    """
    students: list[dict]          # list of {name, email, enrollment_id}
    exam_id: str
    instructor_id: str


class RevokeRequest(BaseModel):
    """Teacher revokes a specific assignment."""
    assignment_id: str


class ReInviteRequest(BaseModel):
    """Teacher re-sends an invite to a declined/expired student."""
    assignment_id: str


# ── Response Shapes ───────────────────────────────────────────────────────────

class AssignmentOut(BaseModel):
    """What the API returns when showing assignment info."""
    id: str
    exam_id: str
    student_email: str
    student_name: Optional[str] = None
    status: AssignmentStatus
    created_at: datetime
    confirmed_at: Optional[datetime] = None
    token_expires_at: Optional[datetime] = None


class BulkAssignResult(BaseModel):
    """Summary returned after a bulk assignment operation."""
    total: int
    success: int
    failed: int
    failed_emails: list[str] = []


# ── Confirmation / Decline ────────────────────────────────────────────────────

class ConfirmRequest(BaseModel):
    """Student submits this when confirming or declining via the link."""
    token: str
    action: str     # "confirm" or "decline"


class ConfirmResponse(BaseModel):
    """What student sees after confirming/declining."""
    success: bool
    message: str
    exam_name: Optional[str] = None
    instructor_name: Optional[str] = None