"""
api/student_routes.py
---------------------
Endpoints the Student / confirmation page calls.

Endpoints:
  GET   /student/confirm/preview   → decode token, return exam + instructor info
                                     (so frontend can show "You're being assigned to X by Y")
  POST  /student/confirm           → student confirms assignment
  POST  /student/decline           → student declines assignment

No auth required for these endpoints — the token IS the authentication.
The signed JWT proves the student received the invite email.
"""

from fastapi import APIRouter, HTTPException
from core.security import verify_confirmation_token
from services.assignment_service import (
    get_assignment_by_id,
    confirm_assignment,
    decline_assignment,
)
from services.email_service import (
    send_confirmed_to_instructor,
    send_declined_to_instructor,
)
from core.supabase_client import get_supabase
from models.assignment import AssignmentStatus

router = APIRouter(prefix="/student", tags=["Student"])


# ── Helper: fetch instructor info by ID ──────────────────────────────────────

def _get_instructor_info(instructor_id: str) -> dict:
    supabase = get_supabase()
    result = supabase.table("profiles")\
        .select("name, email")\
        .eq("id", instructor_id)\
        .single()\
        .execute()
    return result.data or {"name": "Instructor", "email": ""}


# ── GET /student/confirm/preview ──────────────────────────────────────────────

@router.get("/confirm/preview", summary="Preview assignment details before confirming")
async def preview_confirmation(token: str):
    """
    Called when the student first opens the confirmation link.
    Returns exam name, instructor name, and current assignment status.

    Frontend uses this to render the confirmation page BEFORE the student
    clicks Confirm or Decline.

    Returns 400 if token is expired or invalid.
    """
    # Validate JWT (raises HTTPException if bad/expired)
    payload = verify_confirmation_token(token)
    assignment_id = payload["assignment_id"]

    # Fetch assignment from DB
    assignment = get_assignment_by_id(assignment_id)
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found.")

    # Check if already actioned
    current_status = assignment["status"]
    if current_status == AssignmentStatus.CONFIRMED.value:
        return {
            "already_actioned": True,
            "status": "confirmed",
            "message": "You have already confirmed this assignment.",
        }
    if current_status == AssignmentStatus.DECLINED.value:
        return {
            "already_actioned": True,
            "status": "declined",
            "message": "You already declined this assignment. Contact your instructor for a new invite.",
        }
    if current_status == AssignmentStatus.REVOKED.value:
        return {
            "already_actioned": True,
            "status": "revoked",
            "message": "This assignment has been revoked by your instructor.",
        }

    # Get instructor + exam details for display
    instructor = _get_instructor_info(assignment["instructor_id"])
    exam_info = assignment.get("exams") or {}

    return {
        "already_actioned": False,
        "assignment_id": assignment_id,
        "student_email": payload["student_email"],
        "exam_name": exam_info.get("title", "Exam"),
        "instructor_name": instructor.get("name", "Instructor"),
        "status": current_status,
        "token_expires_at": assignment.get("token_expires_at"),
    }


# ── POST /student/confirm ─────────────────────────────────────────────────────

@router.post("/confirm", summary="Student confirms the assignment")
async def confirm(token: str, student_name: str = "", enrollment_id: str = ""):
    """
    Student confirms their exam assignment.

    Flow:
      1. Validate JWT token
      2. Check assignment is still Pending
      3. Update status → Confirmed, nullify token
      4. Upsert student profile (name + enrollment_id if provided)
      5. Notify instructor by email

    student_name and enrollment_id are optional — provide them if the student
    fills in a name field on the confirmation page (useful for new students).
    """
    # ── 1. Validate token ──────────────────────────────────────────────────
    payload = verify_confirmation_token(token)
    assignment_id = payload["assignment_id"]
    student_email = payload["student_email"]

    # ── 2. Fetch & guard assignment ────────────────────────────────────────
    assignment = get_assignment_by_id(assignment_id)
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found.")

    if assignment["status"] != AssignmentStatus.PENDING.value:
        raise HTTPException(
            status_code=400,
            detail=f"This assignment is already '{assignment['status']}'. Cannot confirm again.",
        )

    # ── 3 & 4. Confirm + upsert profile ────────────────────────────────────
    student_data = {
        "email": student_email,
        "name": student_name or student_email,
        "enrollment_id": enrollment_id or None,
    }
    confirm_assignment(assignment_id=assignment_id, student_data=student_data)

    # ── 5. Notify instructor ───────────────────────────────────────────────
    instructor = _get_instructor_info(assignment["instructor_id"])
    exam_info = assignment.get("exams") or {}

    send_confirmed_to_instructor(
        instructor_email=instructor.get("email", ""),
        instructor_name=instructor.get("name", "Instructor"),
        student_name=student_name or student_email,
        student_email=student_email,
        exam_name=exam_info.get("title", "Exam"),
    )

    return {
        "success": True,
        "status": "confirmed",
        "exam_name": exam_info.get("title", "Exam"),
        "instructor_name": instructor.get("name", "Instructor"),
        "message": "You have successfully confirmed your exam assignment!",
    }


# ── POST /student/decline ─────────────────────────────────────────────────────

@router.post("/decline", summary="Student declines the assignment")
async def decline(token: str):
    """
    Student declines their exam assignment.

    Flow:
      1. Validate JWT token
      2. Check assignment is still Pending
      3. Update status → Declined, nullify token
      4. Notify instructor by email

    Instructor can re-invite after a decline.
    """
    # ── 1. Validate token ──────────────────────────────────────────────────
    payload = verify_confirmation_token(token)
    assignment_id = payload["assignment_id"]
    student_email = payload["student_email"]

    # ── 2. Fetch & guard ───────────────────────────────────────────────────
    assignment = get_assignment_by_id(assignment_id)
    if not assignment:
        raise HTTPException(status_code=404, detail="Assignment not found.")

    if assignment["status"] != AssignmentStatus.PENDING.value:
        raise HTTPException(
            status_code=400,
            detail=f"This assignment is already '{assignment['status']}'.",
        )

    # ── 3. Decline ─────────────────────────────────────────────────────────
    decline_assignment(assignment_id=assignment_id)

    # ── 4. Notify instructor ───────────────────────────────────────────────
    instructor = _get_instructor_info(assignment["instructor_id"])
    exam_info = assignment.get("exams") or {}

    send_declined_to_instructor(
        instructor_email=instructor.get("email", ""),
        instructor_name=instructor.get("name", "Instructor"),
        student_name=student_email,
        student_email=student_email,
        exam_name=exam_info.get("title", "Exam"),
    )

    return {
        "success": True,
        "status": "declined",
        "message": "You have declined this exam assignment. Your instructor has been notified.",
    }