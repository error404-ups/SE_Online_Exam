-- =============================================================================
-- schema.sql
-- Run this ONCE in your Supabase SQL Editor (Dashboard → SQL Editor → New query)
-- =============================================================================
-- This adds the assignments table and the necessary columns to profiles.
-- It assumes your existing PRD schema already has:
--   profiles (id, role, photo_url, organization)
--   exams (id, title, instructor_id, duration, ...)
-- =============================================================================


-- ── 1. Add missing columns to existing profiles table ──────────────────────
-- (Safe to run — uses IF NOT EXISTS pattern via DO block)

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name='profiles' AND column_name='name'
    ) THEN
        ALTER TABLE profiles ADD COLUMN name TEXT;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name='profiles' AND column_name='email'
    ) THEN
        ALTER TABLE profiles ADD COLUMN email TEXT UNIQUE;
    END IF;

    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_name='profiles' AND column_name='enrollment_id'
    ) THEN
        ALTER TABLE profiles ADD COLUMN enrollment_id TEXT;
    END IF;
END $$;


-- ── 2. Assignment status ENUM ─────────────────────────────────────────────

DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_type WHERE typname = 'assignment_status') THEN
        CREATE TYPE assignment_status AS ENUM (
            'pending',
            'confirmed',
            'declined',
            'revoked',
            'expired'
        );
    END IF;
END $$;


-- ── 3. assignments table ──────────────────────────────────────────────────

CREATE TABLE IF NOT EXISTS assignments (
    id                  UUID PRIMARY KEY DEFAULT gen_random_uuid(),

    -- Foreign keys (match your existing PRD tables)
    instructor_id       UUID NOT NULL REFERENCES profiles(id) ON DELETE CASCADE,
    exam_id             UUID NOT NULL REFERENCES exams(id) ON DELETE CASCADE,

    -- Student identity (stored as email since student may not have a profile yet)
    student_email       TEXT NOT NULL,

    -- Status tracking
    status              assignment_status NOT NULL DEFAULT 'pending',

    -- Confirmation token (JWT string, nulled out after use)
    token               TEXT,
    token_expires_at    TIMESTAMPTZ,

    -- Timestamps
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    confirmed_at        TIMESTAMPTZ,

    -- Prevent duplicate active assignments for same student+exam
    CONSTRAINT unique_active_assignment
        UNIQUE (exam_id, student_email)
);


-- ── 4. Indexes for common queries ────────────────────────────────────────

CREATE INDEX IF NOT EXISTS idx_assignments_exam_id
    ON assignments(exam_id);

CREATE INDEX IF NOT EXISTS idx_assignments_instructor_id
    ON assignments(instructor_id);

CREATE INDEX IF NOT EXISTS idx_assignments_student_email
    ON assignments(student_email);

CREATE INDEX IF NOT EXISTS idx_assignments_status
    ON assignments(status);


-- ── 5. Row Level Security (RLS) ───────────────────────────────────────────

ALTER TABLE assignments ENABLE ROW LEVEL SECURITY;

-- Instructors can see and manage their own assignments
CREATE POLICY "Instructor manages own assignments"
    ON assignments
    FOR ALL
    USING (instructor_id = auth.uid());

-- Students can see assignments for their email
CREATE POLICY "Student sees own assignments"
    ON assignments
    FOR SELECT
    USING (student_email = auth.email());

-- Service role bypasses RLS (used by Python backend)
-- No policy needed — service key bypasses automatically


-- ── 6. Auto-expire function + cron (runs every hour) ─────────────────────
-- Marks pending assignments as expired if their token_expires_at has passed.
-- Requires pg_cron extension (enable in Supabase Dashboard → Extensions).

CREATE OR REPLACE FUNCTION expire_old_assignments()
RETURNS void AS $$
BEGIN
    UPDATE assignments
    SET status = 'expired'
    WHERE status = 'pending'
      AND token_expires_at < NOW();
END;
$$ LANGUAGE plpgsql;

-- Schedule: run every hour (requires pg_cron extension enabled in Supabase)
-- SELECT cron.schedule('expire-assignments', '0 * * * *', 'SELECT expire_old_assignments()');
-- Uncomment the line above after enabling pg_cron in your Supabase project.


-- ── 7. Helpful view for teacher dashboard ────────────────────────────────

CREATE OR REPLACE VIEW assignment_dashboard AS
SELECT
    a.id,
    a.exam_id,
    e.title                         AS exam_name,
    a.instructor_id,
    a.student_email,
    p.name                          AS student_name,
    p.enrollment_id                 AS student_enrollment_id,
    a.status,
    a.created_at,
    a.confirmed_at,
    a.token_expires_at
FROM assignments a
LEFT JOIN exams e     ON e.id = a.exam_id
LEFT JOIN profiles p  ON p.email = a.student_email;

-- =============================================================================
-- Done! Tables created:
--   assignments  — core assignment tracking table
-- Modified:
--   profiles     — added name, email, enrollment_id columns
-- Created:
--   assignment_dashboard view — use this in teacher status board queries
-- =============================================================================