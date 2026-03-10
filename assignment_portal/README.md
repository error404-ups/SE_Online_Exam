# Assignment Portal — Python Backend
## Drop-in module for Online Exam & Proctoring Platform

### Stack
- **FastAPI** — API routes
- **Supabase Python SDK** — DB + Auth
- **python-jose** — JWT token generation & validation
- **resend** — Email delivery
- **pandas** — CSV parsing

### Folder Structure
```
assignment_portal/
├── core/
│   ├── config.py          ← All env vars / settings in one place
│   ├── supabase_client.py ← Supabase client singleton
│   └── security.py        ← JWT generate + verify logic
│
├── models/
│   ├── assignment.py      ← Pydantic models for Assignment
│   └── student.py         ← Pydantic models for Student/Profile
│
├── services/
│   ├── assignment_service.py ← All DB logic (assign, revoke, re-invite)
│   ├── csv_service.py        ← CSV parse, validate, bulk assign
│   └── email_service.py      ← All Resend email calls
│
├── api/
│   ├── teacher_routes.py  ← All /teacher/* endpoints
│   └── student_routes.py  ← All /student/* endpoints
│
├── sql/
│   └── schema.sql         ← Run once in Supabase SQL editor
│
├── main.py                ← FastAPI app entry point (mount here)
└── requirements.txt
```

### How to plug into your existing app
In your existing `main.py`:
```python
from assignment_portal.main import assignment_router
app.include_router(assignment_router, prefix="/api")
```

That's it. All routes, services, models are self-contained.

### ENV vars needed (.env)
```
SUPABASE_URL=https://your-project.supabase.co
SUPABASE_SERVICE_KEY=your-service-role-key
JWT_SECRET=your-super-secret-string-min-32-chars
RESEND_API_KEY=re_xxxxxxxxxxxx
FRONTEND_URL=http://localhost:3000
```