"""
services/assignment_service.py
-------------------------------
All database operations for assignments.
This is the only file that talks to Supabase for assignment logic.

Functions:
  create_assignment()         → single student
  bulk_create_assignments()   → many students at once (from CSV)
  get_assignments_for_exam()  → teacher status board
  revoke_assignment()         → set status = revoked
  reinvite_student()          → generate new token, reset to pending
  confirm_assignment()        → student confirms (updates DB + upserts profile)
  decline_assignment()        → student declines
  get_assignment_by_token()   → look up by JWT token string (for validation)
"""

from datetime import datetime, timezone
from core.supabase_client import get_supabase
from core.security import create_confirmation_token
from models.assignment import AssignmentStatus, BulkAssignResult
from models.student import StudentCSVRow


# ── Internal helper ───────────────────────────────────────────────────────────

def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


# ── Single Assignment ─────────────────────────────────────────────────────────

def create_assignment(
    instructor_id: str,
    student_email: str,
    exam_id: str,
    student_name: str = "Student",
) -> dict:
    """
    Creates one assignment row + generates its confirmation token.
    Returns the created assignment row dict.
    """
    supabase = get_supabase()

    # Insert row first (we need the UUID to embed in the token)
    result = supabase.table("assignments").insert({
        "instructor_id": instructor_id,
        "student_email": student_email.lower().strip(),
        "exam_id": exam_id,
        "status": AssignmentStatus.PENDING.value,
        "created_at": _now_iso(),
    }).execute()

    assignment = result.data[0]
    assignment_id = assignment["id"]

    # Generate token now that we have the ID
    token = create_confirmation_token(assignment_id, student_email)

    # Store token + expiry back in the row
    from core.config import get_settings
    from datetime import timedelta
    settings = get_settings()
    token_expires_at = (
        datetime.now(timezone.utc) + timedelta(hours=settings.token_expire_hours)
    ).isoformat()

    updated = supabase.table("assignments").update({
        "token": token,
        "token_expires_at": token_expires_at,
    }).eq("id", assignment_id).execute()

    return updated.data[0]


# ── Bulk Assignment (from CSV) ────────────────────────────────────────────────

def bulk_create_assignments(
    instructor_id: str,
    exam_id: str,
    students: list[StudentCSVRow],
) -> BulkAssignResult:
    """
    Creates one assignment row per student in a single batch.
    Skips students who already have an active assignment for this exam.

    Returns BulkAssignResult with counts and any failed emails.
    """
    supabase = get_supabase()
    failed: list[str] = []
    success_count = 0

    # Check which students already have a non-revoked assignment for this exam
    emails = [s.email.lower() for s in students]
    existing = supabase.table("assignments")\
        .select("student_email")\
        .eq("exam_id", exam_id)\
        .neq("status", AssignmentStatus.REVOKED.value)\
        .in_("student_email", emails)\
        .execute()
    already_assigned = {row["student_email"] for row in existing.data}

    # Process each student
    for student in students:
        email = student.email.lower().strip()

        if email in already_assigned:
            failed.append(f"{email} (already assigned)")
            continue

        try:
            create_assignment(
                instructor_id=instructor_id,
                student_email=email,
                exam_id=exam_id,
                student_name=student.name,
            )
            success_count += 1
        except Exception as e:
            print(f"[assignment_service] Failed for {email}: {e}")
            failed.append(email)

    return BulkAssignResult(
        total=len(students),
        success=success_count,
        failed=len(failed),
        failed_emails=failed,
    )


# ── Get Assignments (Teacher Status Board) ────────────────────────────────────

def get_assignments_for_exam(instructor_id: str, exam_id: str) -> list[dict]:
    """
    Returns all assignments for an exam by this instructor.
    Joins with profiles to get student name where available.
    """
    supabase = get_supabase()

    result = supabase.table("assignments")\
        .select("*, profiles(name, enrollment_id)")\
        .eq("instructor_id", instructor_id)\
        .eq("exam_id", exam_id)\
        .order("created_at", desc=False)\
        .execute()

    return result.data


# ── Revoke ────────────────────────────────────────────────────────────────────

def revoke_assignment(assignment_id: str, instructor_id: str) -> dict:
    """
    Revokes an assignment. Student can no longer confirm.
    Only the instructor who created it can revoke.
    """
    supabase = get_supabase()

    result = supabase.table("assignments").update({
        "status": AssignmentStatus.REVOKED.value,
        "token": None,          # invalidate existing link immediately
    })\
        .eq("id", assignment_id)\
        .eq("instructor_id", instructor_id)\
        .execute()

    if not result.data:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Assignment not found or not yours.")

    return result.data[0]


# ── Re-invite ─────────────────────────────────────────────────────────────────

def reinvite_student(assignment_id: str, instructor_id: str) -> dict:
    """
    Generates a fresh token for a Declined or Expired assignment.
    Resets status back to Pending.
    Returns the updated row (caller will use token to send email).
    """
    supabase = get_supabase()
    from core.config import get_settings
    from datetime import timedelta

    # Fetch the assignment first to get student_email
    fetch = supabase.table("assignments")\
        .select("*")\
        .eq("id", assignment_id)\
        .eq("instructor_id", instructor_id)\
        .single()\
        .execute()

    if not fetch.data:
        from fastapi import HTTPException
        raise HTTPException(status_code=404, detail="Assignment not found.")

    assignment = fetch.data
    student_email = assignment["student_email"]

    # Generate fresh token
    new_token = create_confirmation_token(assignment_id, student_email)
    settings = get_settings()
    new_expiry = (
        datetime.now(timezone.utc) + timedelta(hours=settings.token_expire_hours)
    ).isoformat()

    updated = supabase.table("assignments").update({
        "status": AssignmentStatus.PENDING.value,
        "token": new_token,
        "token_expires_at": new_expiry,
        "confirmed_at": None,
    }).eq("id", assignment_id).execute()

    return updated.data[0]


# ── Get by Token (for student confirmation flow) ──────────────────────────────

def get_assignment_by_id(assignment_id: str) -> dict | None:
    """Fetch a single assignment row by ID."""
    supabase = get_supabase()
    result = supabase.table("assignments")\
        .select("*, exams(title), profiles!assignments_instructor_id_fkey(name, email)")\
        .eq("id", assignment_id)\
        .single()\
        .execute()
    return result.data if result.data else None


# ── Confirm ───────────────────────────────────────────────────────────────────

def confirm_assignment(assignment_id: str, student_data: dict | None = None) -> dict:
    """
    Marks assignment as Confirmed.
    Optionally upserts student profile into profiles table.
    Invalidates the token (set to None) so link can't be reused.

    student_data: {name, email, enrollment_id} from original CSV row (if available)
    """
    supabase = get_supabase()

    # Update assignment status
    result = supabase.table("assignments").update({
        "status": AssignmentStatus.CONFIRMED.value,
        "confirmed_at": _now_iso(),
        "token": None,                  # one-time use — invalidate
    }).eq("id", assignment_id).execute()

    # Upsert student profile if we have their data
    if student_data and student_data.get("email"):
        supabase.table("profiles").upsert({
            "email": student_data["email"].lower().strip(),
            "name": student_data.get("name", ""),
            "enrollment_id": student_data.get("enrollment_id"),
            "role": "student",
        }, on_conflict="email").execute()

    return result.data[0] if result.data else {}


# ── Decline ───────────────────────────────────────────────────────────────────

def decline_assignment(assignment_id: str) -> dict:
    """
    Marks assignment as Declined.
    Instructor can re-invite after this.
    Invalidates token.
    """
    supabase = get_supabase()

    result = supabase.table("assignments").update({
        "status": AssignmentStatus.DECLINED.value,
        "token": None,
    }).eq("id", assignment_id).execute()

    return result.data[0] if result.data else {}