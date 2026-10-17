"""
Smoke tests for TASK 1 and TASK 2.

Run from the ai-engine directory:
    python test_smoke.py

Tests performed:
  1. Groq client initialises (reads API key from .env).
  2. Prompt files load successfully.
  3. Supabase client connects.
  4. Context generator produces non-empty output from live database.
  5. Context store: upsert and fetch round-trip.
  6. Context manager: startup load, get_context, version-check logic.
  7. Refinement Agent: end-to-end call with live Groq API.
  8. Schema Review Agent: end-to-end call with live Groq API.
"""

import asyncio
import json
import sys
import pathlib

# Make backend importable for the supabase client.
sys.path.insert(0, str(pathlib.Path(__file__).parent.parent / "backend"))

from dotenv import load_dotenv
load_dotenv(pathlib.Path(__file__).parent.parent / "backend" / ".env")

PASS = "\033[92m[PASS]\033[0m"
FAIL = "\033[91m[FAIL]\033[0m"
INFO = "\033[94m[INFO]\033[0m"

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    status = PASS if ok else FAIL
    print(f"{status} {name}" + (f" — {detail}" if detail else ""))
    results.append((name, ok, detail))


# ---------------------------------------------------------------------------
# 1. LLM client (Groq or Gemini via MODEL_IN_USE)
# ---------------------------------------------------------------------------
print(f"\n{INFO} Test 1: LLM client initialisation")
try:
    from agents.llm_client import get_model_in_use
    provider = get_model_in_use()
    check("MODEL_IN_USE resolved", provider in ("groq", "gemini"), provider)
    # Smoke: ensure the selected provider can be initialised (no network call).
    if provider == "groq":
        from agents.groq_client import get_groq_client
        client = get_groq_client()
        check("Groq client initialises", True, type(client).__name__)
    else:
        # Touch the Gemini path by importing the SDK; full call is in agent tests.
        from google import genai  # noqa: F401
        check("Gemini SDK importable", True, "google.genai")
except Exception as exc:
    check("LLM client initialises", False, str(exc))

# ---------------------------------------------------------------------------
# 2. Prompt files
# ---------------------------------------------------------------------------
print(f"\n{INFO} Test 2: Prompt file loading")
try:
    from agents.prompts.refinement_prompt import REFINEMENT_SYSTEM_PROMPT
    check(
        "Refinement prompt loads",
        len(REFINEMENT_SYSTEM_PROMPT) > 100,
        f"{len(REFINEMENT_SYSTEM_PROMPT)} chars",
    )
except Exception as exc:
    check("Refinement prompt loads", False, str(exc))

try:
    from agents.prompts.schema_review_prompt import SCHEMA_REVIEW_SYSTEM_PROMPT
    check(
        "Schema review prompt loads",
        len(SCHEMA_REVIEW_SYSTEM_PROMPT) > 100,
        f"{len(SCHEMA_REVIEW_SYSTEM_PROMPT)} chars",
    )
except Exception as exc:
    check("Schema review prompt loads", False, str(exc))

try:
    from agents.prompts.skill_extraction_prompt import SKILL_EXTRACTION_SYSTEM_PROMPT
    check(
        "Skill extraction prompt loads",
        len(SKILL_EXTRACTION_SYSTEM_PROMPT) > 100,
        f"{len(SKILL_EXTRACTION_SYSTEM_PROMPT)} chars",
    )
except Exception as exc:
    check("Skill extraction prompt loads", False, str(exc))

try:
    from agents.prompts.skill_approval_prompt import SKILL_APPROVAL_SYSTEM_PROMPT
    check(
        "Skill approval prompt loads",
        len(SKILL_APPROVAL_SYSTEM_PROMPT) > 100,
        f"{len(SKILL_APPROVAL_SYSTEM_PROMPT)} chars",
    )
except Exception as exc:
    check("Skill approval prompt loads", False, str(exc))

# ---------------------------------------------------------------------------
# 3. Supabase client
# ---------------------------------------------------------------------------
print(f"\n{INFO} Test 3: Supabase client")
try:
    from database import supabase
    check("Supabase client created", supabase is not None, "")
    # Verify connectivity with a simple query.
    resp = supabase.table("parameter_keys").select("parameter_key").limit(1).execute()
    check("Supabase query executes", True, f"row count: {len(resp.data)}")
except Exception as exc:
    check("Supabase client", False, str(exc))
    supabase = None

# ---------------------------------------------------------------------------
# 4. Context Generator
# ---------------------------------------------------------------------------
print(f"\n{INFO} Test 4: Context generator")
if supabase:
    try:
        from context.generator import (
            generate_parameter_registry,
            generate_service_taxonomy,
            generate_service_taxonomy_with_skills,
        )
        param_text = generate_parameter_registry(supabase)
        check(
            "Parameter registry generated",
            "PARAMETER REGISTRY" in param_text,
            f"{len(param_text)} chars",
        )
        tax_text = generate_service_taxonomy(supabase)
        check(
            "Service taxonomy generated",
            len(tax_text) > 10,
            f"{len(tax_text)} chars",
        )
        check(
            "Refinement taxonomy omits related_skills",
            "Related Skills:" not in tax_text,
            "",
        )
        skills_tax = generate_service_taxonomy_with_skills(supabase)
        check(
            "Skills taxonomy generated",
            "Related Skills:" in skills_tax,
            f"{len(skills_tax)} chars",
        )
    except Exception as exc:
        check("Context generator", False, str(exc))
else:
    check("Context generator (skipped — no DB)", False, "no supabase client")

# ---------------------------------------------------------------------------
# 5. Context Store
# ---------------------------------------------------------------------------
print(f"\n{INFO} Test 5: Context store round-trip")
if supabase:
    try:
        from context.store import upsert_document, fetch_document, compute_hash

        test_id = "_test_context_smoke"
        test_content = "Test content for smoke test."

        updated, doc = upsert_document(supabase, test_id, test_content, force=True)
        check("Upsert writes document", updated, f"version={doc.version}")

        fetched = fetch_document(supabase, test_id)
        check("Fetch returns document", fetched is not None and fetched.content == test_content, "")

        # Upsert same content — should detect no change.
        updated2, doc2 = upsert_document(supabase, test_id, test_content)
        check("Upsert skips unchanged content", not updated2, "")

        # Cleanup test row.
        supabase.table("agent_context").delete().eq("context_id", test_id).execute()
        check("Test row cleaned up", True, "")

    except Exception as exc:
        check("Context store", False, str(exc))
else:
    check("Context store (skipped)", False, "no supabase client")

# ---------------------------------------------------------------------------
# 6. Context Manager
# ---------------------------------------------------------------------------
print(f"\n{INFO} Test 6: Context manager")
if supabase:
    async def test_context_manager():
        try:
            from context.manager import load_on_startup, get_context, refresh_context

            # Force a refresh to ensure documents exist.
            await refresh_context(supabase)
            check("refresh_context completes", True, "")

            ctx = await get_context(supabase)
            check(
                "get_context returns ContextDocuments",
                ctx is not None and len(ctx.parameter_registry) > 10,
                f"param_v={ctx.parameter_registry_version} "
                f"tax_v={ctx.service_taxonomy_version} "
                f"skills_v={ctx.service_taxonomy_with_skills_version}",
            )
            check(
                "skills taxonomy present in context",
                "Related Skills:" in ctx.service_taxonomy_with_skills,
                f"{len(ctx.service_taxonomy_with_skills)} chars",
            )
        except Exception as exc:
            check("Context manager", False, str(exc))

    asyncio.run(test_context_manager())
else:
    check("Context manager (skipped)", False, "no supabase client")

# ---------------------------------------------------------------------------
# 7. Refinement Agent (live Groq call)
# ---------------------------------------------------------------------------
print(f"\n{INFO} Test 7: Refinement Agent (live Groq API call)")
if supabase:
    try:
        from context.generator import generate_parameter_registry, generate_service_taxonomy
        from agents.refinement_agent import run_refinement_agent

        param_text = generate_parameter_registry(supabase)
        tax_text = generate_service_taxonomy(supabase)

        payload = {
            "workflow_stage": "initial_refinement_request",
            "customer_message": "I need someone to fix a leaking pipe under my kitchen sink.",
            "current_request": {},
            "parameter_registry": param_text,
            "service_taxonomy": tax_text,
            "approval_mappings": [],
        }

        result = run_refinement_agent(payload)
        status_ok = result.get("status") in ("success", "approval_required")
        check("Refinement Agent returns valid status", status_ok, result.get("status"))

        if result.get("status") == "success":
            has_request = "updated_request" in result
            has_assessment = "field_assessment" in result
            check("Refinement Agent normal response keys", has_request and has_assessment, "")
        else:
            has_keys = "proposed_keys" in result
            check("Refinement Agent approval response keys", has_keys, "")

    except Exception as exc:
        check("Refinement Agent", False, str(exc))
else:
    check("Refinement Agent (skipped)", False, "no supabase client")

# ---------------------------------------------------------------------------
# 8. Schema Review Agent (live Groq call)
# ---------------------------------------------------------------------------
print(f"\n{INFO} Test 8: Schema Review Agent (live Groq API call)")
if supabase:
    try:
        from agents.schema_review_agent import run_schema_review_agent

        proposed_key = {
            "key": "installation_location",
            "description": "The specific location where the item should be installed.",
            "data_type": "string",
            "requirement_level": "conditional",
            "allowed_values": None,
            "conditions": "Applicable when an installation service is requested.",
            "reason": "Needed to capture where a new appliance should be installed.",
        }
        proposed_taxonomy_entry = {
            "entry_type": "service_type",
            "name": "Dishwasher Installation",
            "parent": "home-services > installation",
            "reason": "Customer requested dishwasher installation, which is not in the taxonomy.",
        }

        payload = {
            "parameter_registry": param_text,
            "service_taxonomy": tax_text,
            "proposed_keys": [proposed_key],
            "proposed_taxonomy_entries": [proposed_taxonomy_entry],
        }

        result = run_schema_review_agent(payload)
        check(
            "Schema Review Agent returns review_completed",
            result.get("status") == "review_completed",
            result.get("status"),
        )
        check(
            "Schema Review Agent key_reviews present",
            isinstance(result.get("key_reviews"), list),
            f"{len(result.get('key_reviews', []))} items",
        )
        check(
            "Schema Review Agent taxonomy_reviews present",
            isinstance(result.get("taxonomy_reviews"), list),
            f"{len(result.get('taxonomy_reviews', []))} items",
        )

    except Exception as exc:
        check("Schema Review Agent", False, str(exc))
else:
    check("Schema Review Agent (skipped)", False, "no supabase client")

# ---------------------------------------------------------------------------
# Summary
# ---------------------------------------------------------------------------
print("\n" + "=" * 60)
passed = sum(1 for _, ok, _ in results if ok)
total = len(results)
print(f"Results: {passed}/{total} tests passed.")
if passed < total:
    print("Failed tests:")
    for name, ok, detail in results:
        if not ok:
            print(f"  {FAIL} {name}: {detail}")
print("=" * 60)
