"""
core/config.py
--------------
Central config — all env vars live here.
Uses pydantic-settings so values are validated on startup.
"""

from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # Supabase
    supabase_url: str
    supabase_service_key: str          # service role key (bypasses RLS for backend ops)

    # JWT (for confirmation tokens — separate from Supabase auth JWTs)
    jwt_secret: str                    # min 32 chars, keep secret
    jwt_algorithm: str = "HS256"
    token_expire_hours: int = 24       # confirmation link validity

    # Resend (email)
    resend_api_key: str
    email_from: str = "exams@yourdomain.com"
    email_from_name: str = "Exam Platform"

    # Frontend (used to build confirmation links in emails)
    frontend_url: str = "http://localhost:3000"

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    """
    Cached settings instance — call get_settings() anywhere,
    it only reads .env once.
    """
    return Settings()