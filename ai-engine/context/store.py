"""
Context Store.

Handles atomic reads and writes to the `agent_context` Supabase table.

Each document is stored as a single row identified by `context_id`
(e.g. "initial_parameter_keys.txt").

Safety rules:
- A failed generation never overwrites valid content: the caller must supply
  `new_content` which is written only if generation succeeded completely.
- Updates are atomic at the row level (upsert on the unique context_id).
- Content hashes are SHA-256 digests used for change detection.
"""

import hashlib
import logging
from datetime import datetime, timezone
from typing import Optional

from supabase import Client

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data class
# ---------------------------------------------------------------------------


class ContextDocument:
    """Represents one stored context document."""

    __slots__ = ("context_id", "content", "version", "content_hash", "updated_at")

    def __init__(
        self,
        context_id: str,
        content: str,
        version: int,
        content_hash: str,
        updated_at: datetime,
    ) -> None:
        self.context_id = context_id
        self.content = content
        self.version = version
        self.content_hash = content_hash
        self.updated_at = updated_at


# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------


def compute_hash(content: str) -> str:
    """Return a SHA-256 hex digest of the given text content."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def fetch_document(client: Client, context_id: str) -> Optional[ContextDocument]:
    """
    Retrieve a stored context document by its context_id.

    Returns None if the document does not yet exist.
    """
    try:
        response = (
            client.table("agent_context")
            .select("context_id, content, version, content_hash, updated_at")
            .eq("context_id", context_id)
            .limit(1)
            .execute()
        )
        if not response.data:
            return None

        row = response.data[0]
        return _row_to_document(row)

    except Exception as exc:
        logger.error("Error fetching context document '%s': %s", context_id, exc)
        raise


def fetch_version(client: Client, context_id: str) -> Optional[int]:
    """
    Fetch only the version number for a given context_id.

    Used by the cache manager to perform lightweight version checks.
    Returns None if the document does not yet exist.
    """
    try:
        response = (
            client.table("agent_context")
            .select("version")
            .eq("context_id", context_id)
            .limit(1)
            .execute()
        )
        if not response.data:
            return None
        return response.data[0]["version"]
    except Exception as exc:
        logger.error(
            "Error fetching version for context document '%s': %s", context_id, exc
        )
        raise


def upsert_document(
    client: Client,
    context_id: str,
    new_content: str,
    *,
    force: bool = False,
) -> tuple[bool, ContextDocument]:
    """
    Write a new context document if its content has changed.

    Parameters
    ----------
    client      : Supabase client
    context_id  : Document identifier
    new_content : Fully generated text content
    force       : If True, upsert even when the hash is unchanged

    Returns
    -------
    (updated: bool, document: ContextDocument)
        updated  — True if the document was written, False if unchanged.
        document — The current (possibly unchanged) document in the store.

    Raises on Supabase errors.
    """
    new_hash = compute_hash(new_content)
    now = datetime.now(timezone.utc)

    # Fetch existing document to check whether an update is needed.
    existing = fetch_document(client, context_id)

    if existing and existing.content_hash == new_hash and not force:
        logger.info(
            "Context '%s' unchanged (hash match). Skipping write.", context_id
        )
        return False, existing

    # Determine the new version.
    new_version = (existing.version + 1) if existing else 1

    upsert_data = {
        "context_id": context_id,
        "content": new_content,
        "version": new_version,
        "content_hash": new_hash,
        "generated_at": now.isoformat(),
        "updated_at": now.isoformat(),
    }

    try:
        response = (
            client.table("agent_context")
            .upsert(upsert_data, on_conflict="context_id")
            .execute()
        )
    except Exception as exc:
        logger.error("Error upserting context document '%s': %s", context_id, exc)
        raise

    if not response.data:
        raise RuntimeError(
            f"Upsert of context '{context_id}' returned no data. "
            "Check Supabase RLS policies."
        )

    written_row = response.data[0]
    document = _row_to_document(written_row)
    logger.info(
        "Context '%s' updated to version %d.", context_id, document.version
    )
    return True, document


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


def _row_to_document(row: dict) -> ContextDocument:
    updated_at_raw = row.get("updated_at")
    if isinstance(updated_at_raw, str):
        updated_at = datetime.fromisoformat(updated_at_raw)
    elif isinstance(updated_at_raw, datetime):
        updated_at = updated_at_raw
    else:
        updated_at = datetime.now(timezone.utc)

    return ContextDocument(
        context_id=row["context_id"],
        content=row["content"],
        version=int(row["version"]),
        content_hash=row["content_hash"],
        updated_at=updated_at,
    )
