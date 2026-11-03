import os
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv()

SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY: str = os.getenv("SUPABASE_KEY", "")


def get_supabase_client() -> Client:
    if not SUPABASE_URL or not SUPABASE_KEY:
        raise ValueError(
            "Supabase credentials not found. "
            "Please set SUPABASE_URL and SUPABASE_KEY in your .env file."
        )
    return create_client(SUPABASE_URL, SUPABASE_KEY)


def create_auth_client() -> Client:
    """
    Short-lived client for sign-up / sign-in only.

    Never reuse the shared service client for password auth: supabase-py
    attaches the user session to that client, and later PostgREST calls
    then run as the end-user (subject to RLS) instead of the service role.
    """
    return get_supabase_client()


# Shared client for privileged DB work. Do not call auth.sign_in_* on it.
try:
    supabase = get_supabase_client()
except ValueError as e:
    print(f"Warning: {e}")
    supabase = None
