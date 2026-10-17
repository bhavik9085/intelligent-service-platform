import os
from supabase import create_client, Client
from dotenv import load_dotenv

load_dotenv()

SUPABASE_URL: str = os.getenv("SUPABASE_URL", "")
SUPABASE_KEY: str = os.getenv("SUPABASE_KEY", "")

def get_supabase_client() -> Client:
    if not SUPABASE_URL or not SUPABASE_KEY:
        raise ValueError("Supabase credentials not found. Please set SUPABASE_URL and SUPABASE_KEY in your .env file.")
    return create_client(SUPABASE_URL, SUPABASE_KEY)

# Initialize the client (will fail on import if env vars are missing, 
# so we handle it gracefully if we want to allow mocking)
try:
    supabase = get_supabase_client()
except ValueError as e:
    print(f"Warning: {e}")
    supabase = None
