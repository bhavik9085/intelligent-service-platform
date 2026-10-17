"""
Context Manager.

Provides a shared, in-memory cache of agent context documents.
Handles:
  - Startup loading (raises RuntimeError if no valid context exists).
  - Version-checking against Supabase on each agent invocation (lightweight
    single-row SELECT — not a full document fetch).
  - Full refresh (regeneration from source tables + upsert).
  - Async lock to prevent concurrent refreshes from corrupting state.
  - Multi-instance safety: each Render instance version-checks independently;
    the version number in Supabase is the single source of truth.

Usage
-----
Call load_on_startup() once inside FastAPI's lifespan event.
Call get_context() from agent routes to obtain the current documents.
Call refresh_context() to force a regeneration (used by the nightly job and
the /admin/context/refresh endpoint).
"""

import asyncio
import logging
from dataclasses import dataclass
from typing import Optional

from supabase import Client

from context.generator import (
    PARAMETER_KEYS_CONTEXT_ID,
    SERVICE_TAXONOMY_CONTEXT_ID,
    SERVICE_TAXONOMY_WITH_SKILLS_CONTEXT_ID,
    generate_parameter_registry,
    generate_service_taxonomy,
    generate_service_taxonomy_with_skills,
)
from context.store import ContextDocument, fetch_document, fetch_version, upsert_document

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Data types
# ---------------------------------------------------------------------------


@dataclass
class ContextDocuments:
    """In-memory representation of agent context documents."""

    parameter_registry: str
    service_taxonomy: str
    service_taxonomy_with_skills: str
    parameter_registry_version: int
    service_taxonomy_version: int
    service_taxonomy_with_skills_version: int


# ---------------------------------------------------------------------------
# Module-level cache state
# ---------------------------------------------------------------------------

_cache: Optional[ContextDocuments] = None
_cache_lock = asyncio.Lock()

# ---------------------------------------------------------------------------
# Public interface
# ---------------------------------------------------------------------------


async def load_on_startup(client: Client) -> None:
    """
    Load context documents from Supabase on application startup.

    Raises RuntimeError if no valid context exists for either document.
    This causes the application to fail fast rather than serve requests
    with missing context.

    If valid documents exist, they are loaded into the in-memory cache.
    If they do not exist, an initial generation is performed automatically.
    """
    logger.info("Loading agent context on startup...")

    param_doc = fetch_document(client, PARAMETER_KEYS_CONTEXT_ID)
    tax_doc = fetch_document(client, SERVICE_TAXONOMY_CONTEXT_ID)
    skills_doc = fetch_document(client, SERVICE_TAXONOMY_WITH_SKILLS_CONTEXT_ID)

    if param_doc is None or tax_doc is None or skills_doc is None:
        logger.info(
            "One or more context documents are missing. "
            "Performing initial generation..."
        )
        await refresh_context(client)
        return

    _set_cache(param_doc, tax_doc, skills_doc)
    logger.info(
        "Agent context loaded. "
        "parameter_registry v%d, service_taxonomy v%d, "
        "service_taxonomy_with_skills v%d.",
        param_doc.version,
        tax_doc.version,
        skills_doc.version,
    )


async def get_context(client: Client) -> ContextDocuments:
    """
    Return the cached context documents, refreshing if the Supabase version
    has advanced beyond the cached version.

    This performs a lightweight version check (single-row SELECT of version
    column only) before deciding whether a full document reload is needed.
    The goal is to avoid querying large text content on every request while
    still picking up updates made on any Render instance or via the dashboard.

    Raises RuntimeError if no valid context is available.
    """
    global _cache

    if _cache is None:
        logger.warning("Context cache is empty. Attempting to load from Supabase.")
        await load_on_startup(client)
        if _cache is None:
            raise RuntimeError(
                "Agent context is not available. "
                "Ensure parameter_keys and service_taxonomy tables are populated "
                "and that the context has been generated."
            )

    # Lightweight version check.
    param_version = fetch_version(client, PARAMETER_KEYS_CONTEXT_ID)
    tax_version = fetch_version(client, SERVICE_TAXONOMY_CONTEXT_ID)
    skills_version = fetch_version(client, SERVICE_TAXONOMY_WITH_SKILLS_CONTEXT_ID)

    needs_reload = (
        param_version is None
        or tax_version is None
        or skills_version is None
        or param_version > _cache.parameter_registry_version
        or tax_version > _cache.service_taxonomy_version
        or skills_version > _cache.service_taxonomy_with_skills_version
    )

    if needs_reload:
        logger.info(
            "Context version advanced "
            "(stored: param=%s tax=%s skills=%s, "
            "cached: param=%d tax=%d skills=%d). Reloading from Supabase.",
            param_version,
            tax_version,
            skills_version,
            _cache.parameter_registry_version,
            _cache.service_taxonomy_version,
            _cache.service_taxonomy_with_skills_version,
        )
        async with _cache_lock:
            # Re-check under lock to avoid redundant reloads.
            if (
                param_version is None
                or (_cache is None)
                or param_version > _cache.parameter_registry_version
                or (
                    tax_version is not None
                    and tax_version > _cache.service_taxonomy_version
                )
                or (
                    skills_version is not None
                    and skills_version > _cache.service_taxonomy_with_skills_version
                )
            ):
                param_doc = fetch_document(client, PARAMETER_KEYS_CONTEXT_ID)
                tax_doc = fetch_document(client, SERVICE_TAXONOMY_CONTEXT_ID)
                skills_doc = fetch_document(
                    client, SERVICE_TAXONOMY_WITH_SKILLS_CONTEXT_ID
                )
                if param_doc and tax_doc and skills_doc:
                    _set_cache(param_doc, tax_doc, skills_doc)
                elif param_doc is None or tax_doc is None or skills_doc is None:
                    # Missing skills doc (or others) — regenerate.
                    await _refresh_unlocked(client)

    return _cache  # type: ignore[return-value]


async def refresh_context(client: Client) -> None:
    """
    Regenerate all context documents from the latest database records
    and upsert them if their content has changed.

    This is the central refresh function used by:
    - Startup (initial generation).
    - Nightly scheduled job.
    - Manual /admin/context/refresh endpoint.
    - Post-approval schema / related_skills updates.

    Thread/async safety: protected by _cache_lock so that concurrent
    refresh calls do not corrupt the stored or cached content.
    """
    async with _cache_lock:
        await _refresh_unlocked(client)


async def refresh_skills_context(client: Client) -> None:
    """
    Regenerate only the skills-aware taxonomy document.

    Used after related_skills updates so the Refinement Agent's taxonomy
    document is left untouched.
    """
    async with _cache_lock:
        logger.info("Refreshing skills taxonomy context...")
        try:
            new_skills_content = generate_service_taxonomy_with_skills(client)
        except Exception as exc:
            logger.error("Failed to generate skills taxonomy: %s", exc)
            raise

        try:
            skills_updated, skills_doc = upsert_document(
                client,
                SERVICE_TAXONOMY_WITH_SKILLS_CONTEXT_ID,
                new_skills_content,
            )
        except Exception as exc:
            logger.error("Failed to upsert skills taxonomy document: %s", exc)
            raise

        # Keep other cached docs; replace only the skills document.
        global _cache
        if _cache is None:
            param_doc = fetch_document(client, PARAMETER_KEYS_CONTEXT_ID)
            tax_doc = fetch_document(client, SERVICE_TAXONOMY_CONTEXT_ID)
            if param_doc and tax_doc:
                _set_cache(param_doc, tax_doc, skills_doc)
            else:
                raise RuntimeError(
                    "Cannot refresh skills context: base context documents missing."
                )
        else:
            _cache = ContextDocuments(
                parameter_registry=_cache.parameter_registry,
                service_taxonomy=_cache.service_taxonomy,
                service_taxonomy_with_skills=skills_doc.content,
                parameter_registry_version=_cache.parameter_registry_version,
                service_taxonomy_version=_cache.service_taxonomy_version,
                service_taxonomy_with_skills_version=skills_doc.version,
            )

        logger.info(
            "Skills taxonomy context %s (v%d).",
            "updated" if skills_updated else "unchanged",
            skills_doc.version,
        )


# ---------------------------------------------------------------------------
# Internal helpers
# ---------------------------------------------------------------------------


async def _refresh_unlocked(client: Client) -> None:
    logger.info("Refreshing agent context...")

    # Generate new content BEFORE any write attempt.
    # If generation raises, nothing is overwritten.
    try:
        new_param_content = generate_parameter_registry(client)
    except Exception as exc:
        logger.error("Failed to generate parameter registry: %s", exc)
        raise

    try:
        new_tax_content = generate_service_taxonomy(client)
    except Exception as exc:
        logger.error("Failed to generate service taxonomy: %s", exc)
        raise

    try:
        new_skills_content = generate_service_taxonomy_with_skills(client)
    except Exception as exc:
        logger.error("Failed to generate skills taxonomy: %s", exc)
        raise

    # Atomic upserts — only write if content changed.
    try:
        param_updated, param_doc = upsert_document(
            client, PARAMETER_KEYS_CONTEXT_ID, new_param_content
        )
        tax_updated, tax_doc = upsert_document(
            client, SERVICE_TAXONOMY_CONTEXT_ID, new_tax_content
        )
        skills_updated, skills_doc = upsert_document(
            client,
            SERVICE_TAXONOMY_WITH_SKILLS_CONTEXT_ID,
            new_skills_content,
        )
    except Exception as exc:
        logger.error("Failed to upsert context documents: %s", exc)
        raise

    _set_cache(param_doc, tax_doc, skills_doc)

    logger.info(
        "Context refresh complete. "
        "parameter_registry %s (v%d), service_taxonomy %s (v%d), "
        "service_taxonomy_with_skills %s (v%d).",
        "updated" if param_updated else "unchanged",
        param_doc.version,
        "updated" if tax_updated else "unchanged",
        tax_doc.version,
        "updated" if skills_updated else "unchanged",
        skills_doc.version,
    )


def _set_cache(
    param_doc: ContextDocument,
    tax_doc: ContextDocument,
    skills_doc: ContextDocument,
) -> None:
    global _cache
    _cache = ContextDocuments(
        parameter_registry=param_doc.content,
        service_taxonomy=tax_doc.content,
        service_taxonomy_with_skills=skills_doc.content,
        parameter_registry_version=param_doc.version,
        service_taxonomy_version=tax_doc.version,
        service_taxonomy_with_skills_version=skills_doc.version,
    )
