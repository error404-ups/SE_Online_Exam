"""
api/teacher_routes.py
---------------------
All endpoints the Teacher/Instructor frontend calls.

Endpoints:
  POST   /teacher/assign/single     → assign one student by email
  POST   /teacher/assign/csv        → upload CSV + bulk assign
  GET    /teacher/assignments        → get status board for an exam
  PATCH  /teacher/assignments/{id}/revoke    → revoke
  PATCH  /teacher/assignments/{id}/reinvite  → re-send invite

All routes are prefixed with /teacher when mounted in main.py.

Authentication:
  Pass instructor's Supabase JWT in Authorization: Bearer <token> header.
  The get_current_instructor() dependency validates it.
"""

from fastapi import APIRouter, UploadFile, File, HTTPException, Depends, Query
from models.assignment import (
    SingleAssignRequest, BulkAssignRequest,
    AssignmentOut, BulkAssignResult,
    RevokeRequest, ReInviteRequest,
)
from models.student import CSVParseResult
from services.csv_service import parse_student_csv
from services.assignment_service import (
    create_assignment,
    bulk_create_assignments,
    get_assignments_for_exam,
    revoke_assignment,
    reinvite_student,
)
from services.email_service import send_invite_email, send_reinvite_email
from core.supabase_client import get_supabase

router = APIRouter(prefix="/teacher", tags=["Teacher"])


# ── Auth dependency ───────────────────────────────────────────────────────────

async def get_current_instructor(
    # In your existing app, replace this with your actual auth dependency.
    # This is a placeholder that expects instructor_id in a header for now.
    # Example real usage: decode Supabase JWT from Authorization header.
    instructor_id: str = Query(..., description="Instructor's Supabase user ID"),
) -> str:
    """
    Placeholder auth — swap this with your existing auth middleware.
    Returns instructor_id string.
    """
    if not instructor_id:
        raise HTTPException(status_code=401, detail="Not authenticated.")
    return instructor_id


def _get_instructor_info(instructor_id: str) -> dict:
    """Fetch instructor name + email from profiles table."""
    supabase = get_supabase()
    result = supabase.table("profiles")\
        .select("name, email")\
        .eq("id", instructor_id)\
        .single()\
        .execute()
    return result.data or {"name": "Instructor", "email": ""}


def _get_exam_info(exam_id: str) -> dict:
    """Fetch exam title from exams table."""
    supabase = get_supabase()
    result = supabase.table("exams")\
        .select("title")\
        .eq("id", exam_id)\
        .single()\
        .execute()
    return result.data or {"title": "Exam"}


# ── POST /teacher/assign/single ───────────────────────────────────────────────

@router.post("/assign/single", summary="Assign one student by email")
async def assign_single_student(
    body: SingleAssignRequest,
    instructor_id: str = Depends(get_current_instructor),
):
    """
    Teacher manually types one student email and assigns them to an exam.
    Sends invite email immediately.
    """
    instructor = _get_instructor_info(instructor_id)
    exam = _get_exam_info(body.exam_id)

    # Create assignment + token
    assignment = create_assignment(
        instructor_id=instructor_id,
        student_email=body.student_email,
        exam_id=body.exam_id,
    )

    # Send invite email
    sent = send_invite_email(
        student_email=body.student_email,
        student_name=body.student_email,          # name unknown yet for single invite
        instructor_name=instructor.get("name", "Instructor"),
        exam_name=exam.get("title", "Exam"),
        token=assignment["token"],
    )

    return {
        "success": True,
        "assignment_id": assignment["id"],
        "email_sent": sent,
        "message": f"Invite sent to {body.student_email}",
    }


# ── POST /teacher/assign/csv ──────────────────────────────────────────────────

@router.post("/assign/csv", summary="Upload CSV and bulk-assign all students")
async def assign_from_csv(
    exam_id: str = Query(...),
    instructor_id: str = Depends(get_current_instructor),
    file: UploadFile = File(..., description="CSV with columns: name, email, enrollment_id"),
):
    """
    Teacher uploads a CSV file.

    Flow:
      1. Parse + validate CSV
      2. Create assignment rows for all valid students
      3. Send invite emails to each student
      4. Return summary (how many succeeded, failed, etc.)

    CSV format:
      name,email,enrollment_id
      John Doe,john@example.com,ENR001
      Jane Smith,jane@example.com,ENR002
    """
    if not file.filename.endswith(".csv"):
        raise HTTPException(status_code=400, detail="File must be a .csv")

    # ── Step 1: Parse CSV ──────────────────────────────────────────────────
    file_bytes = await file.read()
    parse_result: CSVParseResult = parse_student_csv(file_bytes)

    if parse_result.valid_rows == 0:
        return {
            "success": False,
            "parse_result": parse_result,
            "message": "No valid students found in CSV.",
        }

    instructor = _get_instructor_info(instructor_id)
    exam = _get_exam_info(exam_id)

    # ── Step 2: Bulk create assignments ───────────────────────────────────
    bulk_result: BulkAssignResult = bulk_create_assignments(
        instructor_id=instructor_id,
        exam_id=exam_id,
        students=parse_result.students,
    )

    # ── Step 3: Send invite emails ─────────────────────────────────────────
    # Re-fetch created assignments to get tokens
    from core.supabase_client import get_supabase
    supabase = get_supabase()
    created = supabase.table("assignments")\
        .select("id, student_email, token")\
        .eq("exam_id", exam_id)\
        .eq("instructor_id", instructor_id)\
        .eq("status", "pending")\
        .execute()

    # Build email lookup: email → token
    token_map = {row["student_email"]: row["token"] for row in created.data}
    student_name_map = {s.email.lower(): s.name for s in parse_result.students}

    emails_sent = 0
    for student in parse_result.students:
        email = student.email.lower()
        token = token_map.get(email)
        if token:
            ok = send_invite_email(
                student_email=email,
                student_name=student.name,
                instructor_name=instructor.get("name", "Instructor"),
                exam_name=exam.get("title", "Exam"),
                token=token,
            )
            if ok:
                emails_sent += 1

    return {
        "success": True,
        "parse_result": parse_result,
        "assign_result": bulk_result,
        "emails_sent": emails_sent,
        "message": f"Assigned {bulk_result.success} students. {emails_sent} invite emails sent.",
    }


# ── GET /teacher/assignments ──────────────────────────────────────────────────

@router.get("/assignments", summary="Get student status board for an exam")
async def get_status_board(
    exam_id: str = Query(...),
    instructor_id: str = Depends(get_current_instructor),
):
    """
    Returns all assignments for an exam with current status.
    Use this to populate the teacher's status board/dashboard.

    Statuses: pending | confirmed | declined | revoked | expired
    """
    assignments = get_assignments_for_exam(
        instructor_id=instructor_id,
        exam_id=exam_id,
    )
    return {
        "exam_id": exam_id,
        "total": len(assignments),
        "assignments": assignments,
    }


# ── PATCH /teacher/assignments/{id}/revoke ────────────────────────────────────

@router.patch("/assignments/{assignment_id}/revoke", summary="Revoke a student assignment")
async def revoke(
    assignment_id: str,
    instructor_id: str = Depends(get_current_instructor),
):
    """
    Revokes the assignment. Student can no longer confirm.
    Invalidates their confirmation link immediately.
    """
    updated = revoke_assignment(
        assignment_id=assignment_id,
        instructor_id=instructor_id,
    )
    return {"success": True, "assignment": updated}


# ── PATCH /teacher/assignments/{id}/reinvite ──────────────────────────────────

@router.patch("/assignments/{assignment_id}/reinvite", summary="Re-send invite to student")
async def reinvite(
    assignment_id: str,
    instructor_id: str = Depends(get_current_instructor),
):
    """
    Generates a fresh 24hr confirmation link and emails it to the student.
    Use when student declined or original link expired.
    """
    updated = reinvite_student(
        assignment_id=assignment_id,
        instructor_id=instructor_id,
    )

    instructor = _get_instructor_info(instructor_id)

    # Get exam info via assignment
    exam = _get_exam_info(updated.get("exam_id", ""))

    sent = send_reinvite_email(
        student_email=updated["student_email"],
        student_name=updated.get("student_name", updated["student_email"]),
        instructor_name=instructor.get("name", "Instructor"),
        exam_name=exam.get("title", "Exam"),
        token=updated["token"],
    )

    return {
        "success": True,
        "email_sent": sent,
        "message": f"New invite sent to {updated['student_email']}",
    }