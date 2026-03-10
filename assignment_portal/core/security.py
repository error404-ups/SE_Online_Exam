"""
core/security.py
----------------
JWT logic for confirmation tokens.

These tokens are NOT Supabase auth tokens.
They are short-lived signed tokens embedded in invite email links.

Payload structure:
    {
        "assignment_id": "uuid",
        "student_email": "student@example.com",
        "exp": <unix timestamp>          ← auto added by python-jose
    }

Usage:
    token = create_confirmation_token(assignment_id, student_email)
    payload = verify_confirmation_token(token)   # raises if invalid/expired
"""

from datetime import datetime, timezone, timedelta
from jose import jwt, JWTError, ExpiredSignatureError
from core.config import get_settings
from fastapi import HTTPException, status


def create_confirmation_token(assignment_id: str, student_email: str) -> str:
    """
    Generate a signed JWT for the student confirmation link.
    Expires in settings.token_expire_hours (default 24h).
    """
    settings = get_settings()

    payload = {
        "assignment_id": assignment_id,
        "student_email": student_email,
        "exp": datetime.now(timezone.utc) + timedelta(hours=settings.token_expire_hours),
        "iat": datetime.now(timezone.utc),
    }

    token = jwt.encode(
        payload,
        settings.jwt_secret,
        algorithm=settings.jwt_algorithm,
    )
    return token


def verify_confirmation_token(token: str) -> dict:
    """
    Decode and verify a confirmation token.

    Returns the payload dict on success.
    Raises HTTPException 400/401 on failure.
    """
    settings = get_settings()

    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
        )
        return payload

    except ExpiredSignatureError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Confirmation link has expired. Ask your instructor to re-send the invite.",
        )
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid confirmation link. It may have already been used or is malformed.",
        )