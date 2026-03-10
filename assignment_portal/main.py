"""
main.py
-------
Assignment Portal — FastAPI app entry point.

TO PLUG INTO YOUR EXISTING APP:
────────────────────────────────
Option A — Standalone (run this directly):
    uvicorn assignment_portal.main:app --reload --port 8001

Option B — Mount into your existing FastAPI app:
    # In YOUR existing main.py:
    from assignment_portal.main import assignment_router
    app.include_router(assignment_router, prefix="/api")

All routes will be available at:
    /api/teacher/...
    /api/student/...
"""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from api.teacher_routes import router as teacher_router
from api.student_routes import router as student_router

# ── App setup ─────────────────────────────────────────────────────────────────

app = FastAPI(
    title="Assignment Portal",
    description="Teacher-Student Assignment submodule for Online Exam & Proctoring Platform",
    version="1.0.0",
)

# CORS — adjust origins to match your frontend URL
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000", "https://yourdomain.com"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Mount routers ─────────────────────────────────────────────────────────────

app.include_router(teacher_router)
app.include_router(student_router)

# ── This router is what you import into your existing app ─────────────────────
# from fastapi import APIRouter
# assignment_router = APIRouter()
# assignment_router.include_router(teacher_router)
# assignment_router.include_router(student_router)

from fastapi import APIRouter
assignment_router = APIRouter()
assignment_router.include_router(teacher_router)
assignment_router.include_router(student_router)


# ── Health check ──────────────────────────────────────────────────────────────

@app.get("/health", tags=["Meta"])
async def health():
    return {"status": "ok", "module": "assignment_portal"}


# ── Run directly ──────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8001, reload=True)