"""
services/csv_service.py
-----------------------
Handles everything to do with the uploaded CSV file.

Responsibilities:
  1. Parse the uploaded file bytes into rows
  2. Validate each row (required fields, email format, duplicates)
  3. Return a CSVParseResult with valid students + any errors

Does NOT touch the DB — that's assignment_service.py's job.

Usage:
    result = parse_student_csv(file_bytes)
    if result.valid_rows > 0:
        # pass result.students to assignment_service.bulk_assign(...)
"""

import io
import pandas as pd
from pydantic import ValidationError
from models.student import StudentCSVRow, CSVParseResult


# Columns we expect in the CSV (case-insensitive, we normalise below)
REQUIRED_COLUMNS = {"name", "email"}
OPTIONAL_COLUMNS = {"enrollment_id"}
ALL_EXPECTED = REQUIRED_COLUMNS | OPTIONAL_COLUMNS


def parse_student_csv(file_bytes: bytes) -> CSVParseResult:
    """
    Parse a CSV file uploaded by the teacher.

    Args:
        file_bytes: raw bytes from the uploaded file (from FastAPI UploadFile.read())

    Returns:
        CSVParseResult with valid StudentCSVRow objects and any row-level errors.
    """
    errors: list[str] = []
    valid_students: list[StudentCSVRow] = []

    # ── 1. Load into DataFrame ────────────────────────────────────────────────
    try:
        df = pd.read_csv(io.BytesIO(file_bytes))
    except Exception as e:
        return CSVParseResult(
            total_rows=0, valid_rows=0, invalid_rows=0,
            errors=[f"Could not read CSV file: {str(e)}"],
        )

    # ── 2. Normalise column names (lowercase, strip spaces) ───────────────────
    df.columns = [col.strip().lower() for col in df.columns]

    # ── 3. Check required columns exist ──────────────────────────────────────
    missing = REQUIRED_COLUMNS - set(df.columns)
    if missing:
        return CSVParseResult(
            total_rows=0, valid_rows=0, invalid_rows=0,
            errors=[f"CSV is missing required columns: {', '.join(missing)}. "
                    f"Expected columns: name, email, enrollment_id (optional)"],
        )

    # Drop any columns we don't care about
    keep_cols = [c for c in df.columns if c in ALL_EXPECTED]
    df = df[keep_cols].copy()

    # ── 4. Drop completely empty rows ─────────────────────────────────────────
    df.dropna(how="all", inplace=True)
    total_rows = len(df)

    # ── 5. Track duplicate emails within the CSV itself ───────────────────────
    seen_emails: set[str] = set()

    # ── 6. Validate row by row ────────────────────────────────────────────────
    for idx, row in df.iterrows():
        row_num = idx + 2   # +2 because: 1-indexed + header row
        row_data = row.to_dict()

        # Fill missing optional columns with None
        row_data.setdefault("enrollment_id", None)

        # Empty required fields
        if pd.isna(row_data.get("name")) or str(row_data.get("name", "")).strip() == "":
            errors.append(f"Row {row_num}: 'name' is empty — skipped.")
            continue
        if pd.isna(row_data.get("email")) or str(row_data.get("email", "")).strip() == "":
            errors.append(f"Row {row_num}: 'email' is empty — skipped.")
            continue

        # Clean up
        row_data["name"] = str(row_data["name"]).strip()
        row_data["email"] = str(row_data["email"]).strip().lower()
        if pd.isna(row_data.get("enrollment_id")):
            row_data["enrollment_id"] = None
        else:
            row_data["enrollment_id"] = str(row_data["enrollment_id"]).strip()

        # Duplicate check within CSV
        if row_data["email"] in seen_emails:
            errors.append(f"Row {row_num}: duplicate email '{row_data['email']}' — skipped.")
            continue
        seen_emails.add(row_data["email"])

        # Pydantic validation (catches bad email formats etc.)
        try:
            student = StudentCSVRow(**row_data)
            valid_students.append(student)
        except ValidationError as e:
            for err in e.errors():
                errors.append(f"Row {row_num}: {err['loc'][0]} — {err['msg']}")

    return CSVParseResult(
        total_rows=total_rows,
        valid_rows=len(valid_students),
        invalid_rows=total_rows - len(valid_students),
        errors=errors,
        students=valid_students,
    )