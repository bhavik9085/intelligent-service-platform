"""
Supabase client for the AI Engine.

Reads credentials from environment variables.  Designed to work both when
the ai-engine is run standalone and when it is imported alongside the backend
in a monorepo setup.

Environment variables:
  SUPABASE_URL — Supabase project URL
  SUPABASE_KEY — Supabase service-role or anon key
"""

import os
from supabase import create_client, Client
from dotenv import load_dotenv

# Load .env from ai-engine directory first, then fall back to project root.
import pathlib

_here = pathlib.Path(__file__).parent
load_dotenv(_here / ".env")
load_dotenv(_here.parent / "backend" / ".env")  # fallback to backend/.env

SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY: str = os.getenv("SUPABASE_KEY", "")


def get_supabase_client() -> Client:
    if not SUPABASE_URL or not SUPABASE_KEY:
        raise ValueError(
            "Supabase credentials not found. "
            "Set SUPABASE_URL and SUPABASE_KEY in your environment or .env file."
        )
    return create_client(SUPABASE_URL, SUPABASE_KEY)


try:
    supabase = get_supabase_client()
except ValueError as e:
    print(f"Warning: {e}")
    supabase = None
