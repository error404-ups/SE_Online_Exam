"""
services/email_service.py
--------------------------
All outgoing emails go through this file.
Uses Resend (resend.com) — matches your PRD's stack.

Functions:
  send_invite_email()         → student invite with confirmation link
  send_reinvite_email()       → fresh link after token expired/declined
  send_confirmed_to_instructor()  → instructor notified when student confirms
  send_declined_to_instructor()   → instructor notified when student declines

Usage:
    from services.email_service import send_invite_email
    await send_invite_email(student_email, student_name, instructor_name, exam_name, token)
"""

import resend
from core.config import get_settings


def _get_resend():
    """Lazily init Resend with API key."""
    settings = get_settings()
    resend.api_key = settings.resend_api_key
    return resend


def _confirmation_link(token: str) -> str:
    settings = get_settings()
    return f"{settings.frontend_url}/confirm?token={token}"


# ── Invite Email (sent to Student) ────────────────────────────────────────────

def send_invite_email(
    student_email: str,
    student_name: str,
    instructor_name: str,
    exam_name: str,
    token: str,
) -> bool:
    """
    Sends the initial assignment invite to a student.
    Contains the unique confirmation link.
    Returns True on success, False on failure.
    """
    settings = get_settings()
    r = _get_resend()
    link = _confirmation_link(token)

    html_body = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
        <h2 style="color: #1a1a2e;">📋 You've been assigned an exam</h2>
        <p>Hi <strong>{student_name}</strong>,</p>
        <p>
            <strong>{instructor_name}</strong> has assigned you to the following exam:
        </p>
        <div style="background: #f0f4ff; border-left: 4px solid #4361ee;
                    padding: 16px; border-radius: 4px; margin: 20px 0;">
            <h3 style="margin: 0; color: #1a1a2e;">{exam_name}</h3>
        </div>
        <p>Please confirm or decline your participation by clicking the button below.</p>
        <p style="color: #888; font-size: 13px;">
            ⚠️ This link expires in <strong>24 hours</strong>.
        </p>
        <a href="{link}"
           style="display: inline-block; background: #4361ee; color: white;
                  padding: 12px 28px; border-radius: 8px; text-decoration: none;
                  font-weight: bold; margin: 10px 0;">
            Confirm / Decline Assignment
        </a>
        <p style="color: #aaa; font-size: 12px; margin-top: 24px;">
            If the button doesn't work, copy this link:<br/>
            <a href="{link}" style="color: #4361ee;">{link}</a>
        </p>
    </div>
    """

    try:
        r.Emails.send({
            "from": f"{settings.email_from_name} <{settings.email_from}>",
            "to": [student_email],
            "subject": f"📋 Exam Assignment: {exam_name}",
            "html": html_body,
        })
        return True
    except Exception as e:
        print(f"[email_service] Failed to send invite to {student_email}: {e}")
        return False


# ── Re-invite Email (sent to Student) ─────────────────────────────────────────

def send_reinvite_email(
    student_email: str,
    student_name: str,
    instructor_name: str,
    exam_name: str,
    token: str,
) -> bool:
    """
    Sends a fresh invite link after the original expired or student declined.
    """
    settings = get_settings()
    r = _get_resend()
    link = _confirmation_link(token)

    html_body = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
        <h2 style="color: #1a1a2e;">🔄 New Invitation Link</h2>
        <p>Hi <strong>{student_name}</strong>,</p>
        <p>
            <strong>{instructor_name}</strong> has sent you a new invitation link
            for the exam: <strong>{exam_name}</strong>.
        </p>
        <p style="color: #888; font-size: 13px;">
            ⚠️ This new link expires in <strong>24 hours</strong>.
        </p>
        <a href="{link}"
           style="display: inline-block; background: #2a9d8f; color: white;
                  padding: 12px 28px; border-radius: 8px; text-decoration: none;
                  font-weight: bold; margin: 10px 0;">
            Open New Invitation
        </a>
    </div>
    """

    try:
        r.Emails.send({
            "from": f"{settings.email_from_name} <{settings.email_from}>",
            "to": [student_email],
            "subject": f"🔄 New Invite Link: {exam_name}",
            "html": html_body,
        })
        return True
    except Exception as e:
        print(f"[email_service] Failed to send re-invite to {student_email}: {e}")
        return False


# ── Confirmation Alert (sent to Instructor) ───────────────────────────────────

def send_confirmed_to_instructor(
    instructor_email: str,
    instructor_name: str,
    student_name: str,
    student_email: str,
    exam_name: str,
) -> bool:
    """Notifies instructor that a student confirmed."""
    settings = get_settings()
    r = _get_resend()

    html_body = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
        <h2 style="color: #2a9d8f;">✅ Student Confirmed</h2>
        <p>Hi <strong>{instructor_name}</strong>,</p>
        <p>
            <strong>{student_name}</strong> ({student_email}) has
            <span style="color: #2a9d8f; font-weight: bold;">confirmed</span>
            their assignment for: <strong>{exam_name}</strong>.
        </p>
        <p>You can view the updated status on your dashboard.</p>
    </div>
    """

    try:
        r.Emails.send({
            "from": f"{settings.email_from_name} <{settings.email_from}>",
            "to": [instructor_email],
            "subject": f"✅ {student_name} confirmed — {exam_name}",
            "html": html_body,
        })
        return True
    except Exception as e:
        print(f"[email_service] Failed to notify instructor {instructor_email}: {e}")
        return False


# ── Decline Alert (sent to Instructor) ───────────────────────────────────────

def send_declined_to_instructor(
    instructor_email: str,
    instructor_name: str,
    student_name: str,
    student_email: str,
    exam_name: str,
) -> bool:
    """Notifies instructor that a student declined."""
    settings = get_settings()
    r = _get_resend()

    html_body = f"""
    <div style="font-family: Arial, sans-serif; max-width: 600px; margin: 0 auto;">
        <h2 style="color: #e63946;">❌ Student Declined</h2>
        <p>Hi <strong>{instructor_name}</strong>,</p>
        <p>
            <strong>{student_name}</strong> ({student_email}) has
            <span style="color: #e63946; font-weight: bold;">declined</span>
            the assignment for: <strong>{exam_name}</strong>.
        </p>
        <p>
            You can re-send the invite from your dashboard if needed.
        </p>
    </div>
    """

    try:
        r.Emails.send({
            "from": f"{settings.email_from_name} <{settings.email_from}>",
            "to": [instructor_email],
            "subject": f"❌ {student_name} declined — {exam_name}",
            "html": html_body,
        })
        return True
    except Exception as e:
        print(f"[email_service] Failed to notify instructor {instructor_email}: {e}")
        return False