import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.environ.get("DATABASE_URL")

SQL_SCRIPT = """
CREATE TABLE IF NOT EXISTS parameter_keys (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    parameter_key TEXT UNIQUE NOT NULL,
    description TEXT,
    data_type TEXT,
    requirement_level TEXT,
    allowed_values JSONB,
    related_terms JSONB,
    conditions JSONB,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS service_taxonomy (
    id UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    parent_id UUID REFERENCES service_taxonomy(id) ON DELETE SET NULL,
    name TEXT NOT NULL,
    slug TEXT UNIQUE NOT NULL,
    description TEXT,
    entry_type TEXT,
    related_terms JSONB,
    is_active BOOLEAN DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
"""

def create_tables():
    if not DATABASE_URL:
        print("DATABASE_URL is not set.")
        return

    print("Connecting to database...")
    try:
        conn = psycopg2.connect(DATABASE_URL)
        conn.autocommit = True
        cur = conn.cursor()
        
        print("Executing table creation script...")
        cur.execute(SQL_SCRIPT)
        print("Tables created successfully.")
        
        cur.close()
        conn.close()
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    create_tables()
