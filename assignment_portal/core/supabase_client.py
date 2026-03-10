"""
core/supabase_client.py
-----------------------
Supabase client singleton.
Always uses the SERVICE ROLE KEY on the backend so we can
bypass RLS for admin operations (inserting assignments, upserting profiles).

Import: from core.supabase_client import get_supabase
"""

from supabase import create_client, Client
from core.config import get_settings
from functools import lru_cache


@lru_cache()
def get_supabase() -> Client:
    """
    Returns a cached Supabase client using the service role key.
    Call this in any service file — it won't reconnect every time.
    """
    settings = get_settings()
    return create_client(
        supabase_url=settings.supabase_url,
        supabase_key=settings.supabase_service_key,
    )