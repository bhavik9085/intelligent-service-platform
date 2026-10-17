-- Migration 001: Create agent_context table
-- Run this script once against your Supabase database.
-- You can run it via:
--   psql $DATABASE_URL -f migrations/001_agent_context.sql
-- or by pasting it into the Supabase SQL editor.

CREATE TABLE IF NOT EXISTS agent_context (
    id            UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),

    -- Logical document name; acts as the stable primary lookup key.
    -- Values: 'initial_parameter_keys.txt', 'initial_service_taxonomy.txt'
    context_id    TEXT        UNIQUE NOT NULL,

    -- Full generated text content (the document body).
    content       TEXT        NOT NULL,

    -- Monotonically increasing version counter. Each upsert increments this.
    -- Used by Render instances for lightweight version checks without
    -- fetching the full content text.
    version       INTEGER     NOT NULL DEFAULT 1,

    -- SHA-256 hex digest of content. Used for change detection: if the
    -- regenerated hash matches the stored hash, the row is not overwritten.
    content_hash  TEXT        NOT NULL,

    -- When the content was first generated (set on INSERT only).
    generated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),

    -- When the row was last updated (set on every upsert).
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Index for the version-check query (SELECT version WHERE context_id = ?)
CREATE INDEX IF NOT EXISTS idx_agent_context_context_id
    ON agent_context (context_id);

-- Optional: restrict write access to the service role only.
-- If you use Supabase RLS, enable it and add a policy such as:
--
-- ALTER TABLE agent_context ENABLE ROW LEVEL SECURITY;
--
-- CREATE POLICY "Service role full access"
--   ON agent_context
--   FOR ALL
--   USING (auth.role() = 'service_role');
--
-- CREATE POLICY "Anon read-only"
--   ON agent_context
--   FOR SELECT
--   USING (true);
