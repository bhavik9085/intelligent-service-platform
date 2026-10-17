"""
Unit tests for the request refinement workflow.

Run from the ai-engine directory:
    python test_workflow.py
"""

from __future__ import annotations

import asyncio
import os
import sys
import unittest
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("GROQ_API_KEY", "test-key-not-used")

from workflow.client_state import (
    extract_current_request,
    initial_workflow_stage,
    validate_previous_response,
    workflow_stage_from_previous,
)
from workflow.errors import ApprovalCycleExhausted, ClientStateError, ValidationRetryExhausted
from workflow.refinement_validator import (
    ResponseValidationError,
    validate_approval_payload,
    validate_json_structure,
    validate_success_content,
)
from workflow.schema_approval import process_approval_required
from workflow.snapshot import ParameterDef, SchemaSnapshot, TaxonomyNode

_RUNTIME_CONTEXT = {
    "timezone": "Europe/Budapest",
    "current_datetime": "2026-10-10T16:34:00Z",
}

_TIMING_SCHEMA = {
    "timezone": {
        "type": "string",
        "description": "IANA timezone identifier, such as Europe/Budapest.",
    },
    "timing_type": {
        "type": "string",
        "allowed_values": ["specific", "flexible"],
    },
    "end_datetime": {
        "type": "string",
        "format": "date-time",
        "nullable": True,
    },
    "start_datetime": {
        "type": "string",
        "format": "date-time",
        "nullable": True,
    },
}


def _success_response(**overrides: Any) -> dict[str, Any]:
    data = {
        "status": "success",
        "updated_request": {
            "parameters": {
                "service_type": {"value": "plumbing", "status": "collected"},
                "service_description": {
                    "value": "Fix a leaking pipe",
                    "status": "collected",
                },
            },
            "service_specific_details": {},
        },
        "field_assessment": {
            "missing_mandatory": ["delivery_type"],
            "missing_conditional": [],
            "missing_optional": [],
            "ambiguous_parameters": [],
            "missing_essential_information": [],
        },
        "next_question": {"question": "Should a plumber come on site?"},
        "ui_actions": {"show_location_picker": False},
        "redirect_to_skill_extractor": False,
        "refinement_status": "refinement_in_progress",
        "ready_for_customer_review": False,
    }
    data.update(overrides)
    return data


def _snapshot() -> SchemaSnapshot:
    snap = SchemaSnapshot()
    snap.parameters["service_type"] = ParameterDef(
        parameter_key="service_type",
        description="Service type",
        data_type="string",
        requirement_level="mandatory",
        allowed_values=None,
        related_terms=None,
        conditions=None,
        object_schema=None,
    )
    snap.parameters["service_description"] = ParameterDef(
        parameter_key="service_description",
        description="Description",
        data_type="string",
        requirement_level="mandatory",
        allowed_values=None,
        related_terms=None,
        conditions=None,
        object_schema=None,
    )
    snap.parameters["delivery_type"] = ParameterDef(
        parameter_key="delivery_type",
        description="Delivery",
        data_type="string",
        requirement_level="mandatory",
        allowed_values=["in_person", "remote", "hybrid"],
        related_terms=None,
        conditions=None,
        object_schema=None,
    )
    snap.parameters["device_details"] = ParameterDef(
        parameter_key="device_details",
        description="Device",
        data_type="object",
        requirement_level="conditional",
        allowed_values=None,
        related_terms=None,
        conditions=None,
        object_schema={
            "age": "string | null",
            "brand": "string | null",
            "model": "string | null",
        },
    )
    snap.parameters["budget"] = ParameterDef(
        parameter_key="budget",
        description="Budget",
        data_type="string",
        requirement_level="optional",
        allowed_values=["low", "medium", "high"],
        related_terms=None,
        conditions=None,
        object_schema=None,
    )
    snap.parameters["location"] = ParameterDef(
        parameter_key="location",
        description="Service location",
        data_type="object",
        requirement_level="conditional",
        allowed_values=None,
        related_terms=None,
        conditions=["Required when the service depends on a physical location"],
        object_schema={
            "latitude": {"type": "number"},
            "longitude": {"type": "number"},
            "address": {"type": "string"},
            "location_confirmed": {"type": "boolean"},
        },
    )
    snap.parameters["required_skills"] = ParameterDef(
        parameter_key="required_skills",
        description="Required skills",
        data_type="array",
        requirement_level="optional",
        allowed_values=None,
        related_terms=None,
        conditions=None,
        object_schema=None,
    )
    snap.parameters["preferred_skills"] = ParameterDef(
        parameter_key="preferred_skills",
        description="Preferred skills",
        data_type="array",
        requirement_level="optional",
        allowed_values=None,
        related_terms=None,
        conditions=None,
        object_schema=None,
    )
    plumbing = TaxonomyNode(
        id="1",
        parent_id="sub-1",
        name="Plumbing",
        slug="plumbing",
        description="Pipe repair",
        entry_type="service_type",
        related_terms=None,
        related_skills=["pipe_repair", "leak_detection"],
    )
    snap.taxonomy_by_id["1"] = plumbing
    snap.taxonomy_by_slug["plumbing"] = plumbing
    snap.taxonomy_by_name["plumbing"] = plumbing
    return snap


class InputFormatTests(unittest.TestCase):
    def test_refinement_input_appended_shape(self):
        from agents.input_format import (
            append_input_to_prompt,
            build_refinement_input,
        )
        from agents.prompts.refinement_prompt import REFINEMENT_SYSTEM_PROMPT

        block = build_refinement_input(
            {
                "workflow_stage": "intial_refinement_request",
                "customer_message": "My computer is acting strangely.",
                "current_request": {},
                "parameter_registry": "PARAMETER REGISTRY\n...",
                "service_taxonomy": "home-services",
                "approval_mappings": [],
            }
        )
        self.assertTrue(block.startswith("INPUT\n"))
        self.assertIn("- WORKFLOW_STAGE: intial_refinement_request", block)
        self.assertIn(
            "- CUSTOMER_MESSAGE: My computer is acting strangely.", block
        )
        self.assertIn("- CURRENT_REQUEST: empty", block)
        self.assertIn("- PARAMETER_REGISTRY:", block)
        self.assertIn("- SERVICE_TAXONOMY:", block)
        self.assertIn("- APPROVAL_MAPPINGS", block)
        self.assertNotIn("CURRENT_DATETIME", block)

        combined = append_input_to_prompt(REFINEMENT_SYSTEM_PROMPT, block)
        self.assertTrue(combined.startswith(REFINEMENT_SYSTEM_PROMPT[:40]))
        self.assertIn(block.strip(), combined)
        self.assertTrue(combined.rstrip().endswith(block.strip()))

    def test_subsequent_input_embeds_full_previous_response(self):
        from agents.input_format import build_refinement_input

        previous = _success_response()
        block = build_refinement_input(
            {
                "workflow_stage": "refinement_in_progress",
                "customer_message": "It is a laptop.",
                "current_request": previous,
                "parameter_registry": "x",
                "service_taxonomy": "y",
                "approval_mappings": [],
            }
        )
        self.assertIn("- WORKFLOW_STAGE: refinement_in_progress", block)
        self.assertIn('"status": "success"', block)
        self.assertIn("updated_request", block)

    def test_runtime_clock_is_included_without_replacing_service_timezone(self):
        from agents.input_format import build_refinement_input

        block = build_refinement_input(
            {
                "workflow_stage": "intial_refinement_request",
                "customer_message": "Paint the kitchen.",
                "current_request": {},
                "parameter_registry": "x",
                "service_taxonomy": "y",
                "approval_mappings": [],
                "current_datetime": "2026-10-10T16:34:00Z",
                "timezone": "Europe/Budapest",
            }
        )
        self.assertIn("- CURRENT_DATETIME: 2026-10-10T16:34:00Z", block)
        self.assertIn("- TIMEZONE: Europe/Budapest", block)
        self.assertIn("not automatically the service location timezone", block)


class ClientStateTests(unittest.TestCase):
    def test_first_request_uses_initial_prompt(self):
        self.assertEqual(initial_workflow_stage(), "intial_refinement_request")
        self.assertEqual(
            workflow_stage_from_previous(None), "intial_refinement_request"
        )
        self.assertEqual(extract_current_request(None), {})

    def test_rejects_approval_required_as_previous_state(self):
        with self.assertRaises(ClientStateError):
            validate_previous_response(
                {"status": "approval_required", "proposed_keys": []}
            )

    def test_accepts_valid_previous_response(self):
        previous = validate_previous_response(_success_response())
        self.assertEqual(
            workflow_stage_from_previous(previous), "refinement_in_progress"
        )
        self.assertEqual(extract_current_request(previous), previous)

    def test_rejects_non_object(self):
        with self.assertRaises(ClientStateError):
            validate_previous_response("not-json")


class LocationUiTests(unittest.TestCase):
    def test_gates_location_picker_when_required_and_missing(self):
        from workflow.location import apply_location_ui_signal

        response = _success_response()
        response["ui_actions"] = {"show_location_picker": True}
        response["updated_request"]["parameters"]["delivery_type"] = {
            "value": "in_person",
            "status": "collected",
        }
        response["field_assessment"]["missing_conditional"] = ["location"]
        gated = apply_location_ui_signal(response)
        self.assertTrue(gated["show_location_picker"])
        self.assertTrue(gated["ui_actions"]["show_location_picker"])

    def test_suppresses_location_picker_for_remote(self):
        from workflow.location import apply_location_ui_signal

        response = _success_response()
        response["ui_actions"] = {"show_location_picker": True}
        response["updated_request"]["parameters"]["delivery_type"] = {
            "value": "remote",
            "status": "collected",
        }
        response["updated_request"]["parameters"]["location"] = {
            "value": None,
            "status": "not_applicable",
        }
        gated = apply_location_ui_signal(response)
        self.assertFalse(gated["show_location_picker"])


class JsonStructureTests(unittest.TestCase):
    def test_success_shape(self):
        parsed = validate_json_structure(_success_response())
        self.assertEqual(parsed["status"], "success")

    def test_unknown_status(self):
        with self.assertRaises(ResponseValidationError):
            validate_json_structure({"status": "oops"})

    def test_approval_requires_arrays(self):
        parsed = validate_json_structure(
            {
                "status": "approval_required",
                "proposed_keys": [],
                "proposed_taxonomy_entries": [],
            }
        )
        self.assertEqual(parsed["status"], "approval_required")
        with self.assertRaises(ResponseValidationError):
            validate_json_structure({"status": "approval_required", "proposed_keys": []})


class ContentValidationTests(unittest.TestCase):
    def test_unregistered_parameter(self):
        response = _success_response()
        response["updated_request"]["parameters"]["device_brand"] = {
            "value": "Samsung",
            "status": "collected",
        }
        with self.assertRaises(ResponseValidationError) as ctx:
            validate_success_content(response, _snapshot())
        self.assertTrue(
            any("device_brand" in error for error in ctx.exception.errors)
        )

    def test_disallowed_value(self):
        response = _success_response()
        response["updated_request"]["parameters"]["budget"] = {
            "value": "unlimited",
            "status": "collected",
        }
        with self.assertRaises(ResponseValidationError):
            validate_success_content(response, _snapshot())

    def test_object_schema_rejects_unknown_field(self):
        response = _success_response()
        response["updated_request"]["parameters"]["device_details"] = {
            "status": "collected",
            "value": {"brand": "Apple", "serial_number": "123"},
        }
        with self.assertRaises(ResponseValidationError) as ctx:
            validate_success_content(response, _snapshot())
        self.assertTrue(
            any("serial_number" in error for error in ctx.exception.errors)
        )

    def test_unregistered_service_type(self):
        response = _success_response()
        response["updated_request"]["parameters"]["service_type"] = {
            "value": "moon-base-repair",
            "status": "collected",
        }
        with self.assertRaises(ResponseValidationError):
            validate_success_content(response, _snapshot())

    def test_valid_content_passes(self):
        validate_success_content(_success_response(), _snapshot())

    def test_approval_payload_requires_key(self):
        with self.assertRaises(ResponseValidationError):
            validate_approval_payload(
                {
                    "status": "approval_required",
                    "proposed_keys": [{}],
                    "proposed_taxonomy_entries": [],
                }
            )


class SchemaApprovalTests(unittest.TestCase):
    def test_exact_match_skips_review_agent(self):
        review = MagicMock()
        client = MagicMock()
        result = {
            "status": "approval_required",
            "proposed_keys": [
                {
                    "key": "service_type",
                    "description": "already exists",
                    "data_type": "string",
                }
            ],
            "proposed_taxonomy_entries": [
                {"entry_type": "service_type", "name": "Plumbing"}
            ],
        }
        mappings, changed = process_approval_required(
            client=client,
            snapshot=_snapshot(),
            approval_response=result,
            parameter_registry="registry",
            service_taxonomy="taxonomy",
            run_review=review,
        )
        review.assert_not_called()
        self.assertFalse(changed)
        actions = {item["action"] for item in mappings}
        self.assertEqual(actions, {"replace"})

    def test_replace_mapping_requires_existing_object_field(self):
        def run_review(_payload: dict[str, Any]) -> dict[str, Any]:
            return {
                "status": "review_completed",
                "key_reviews": [
                    {
                        "proposed_key": "device_brand",
                        "decision": "replace",
                        "approved_key": {"parameter_key": "device_details.brand"},
                        "maps_to_existing_key": True,
                        "reason": "Use object field.",
                    }
                ],
                "taxonomy_reviews": [],
            }

        mappings, changed = process_approval_required(
            client=MagicMock(),
            snapshot=_snapshot(),
            approval_response={
                "status": "approval_required",
                "proposed_keys": [{"key": "device_brand", "data_type": "string"}],
                "proposed_taxonomy_entries": [],
            },
            parameter_registry="registry",
            service_taxonomy="taxonomy",
            run_review=run_review,
        )
        self.assertFalse(changed)
        self.assertEqual(mappings[0]["maps_to"], "device_details.brand")

    def test_invalid_object_field_mapping_is_rejected(self):
        def run_review(_payload: dict[str, Any]) -> dict[str, Any]:
            return {
                "status": "review_completed",
                "key_reviews": [
                    {
                        "proposed_key": "device_serial",
                        "decision": "replace",
                        "approved_key": {
                            "parameter_key": "device_details.serial_number"
                        },
                        "reason": "bad field",
                    }
                ],
                "taxonomy_reviews": [],
            }

        mappings, _changed = process_approval_required(
            client=MagicMock(),
            snapshot=_snapshot(),
            approval_response={
                "status": "approval_required",
                "proposed_keys": [{"key": "device_serial"}],
                "proposed_taxonomy_entries": [],
            },
            parameter_registry="registry",
            service_taxonomy="taxonomy",
            run_review=run_review,
        )
        self.assertEqual(mappings[0]["action"], "reject")
        self.assertIn("object_schema", mappings[0]["reason"])

    def test_approve_reuses_row_when_insert_conflicts(self):
        client = MagicMock()
        insert_result = MagicMock()
        insert_result.execute.side_effect = Exception(
            "duplicate key value violates unique constraint"
        )
        select_result = MagicMock()
        select_result.execute.return_value = SimpleNamespace(
            data=[{"parameter_key": "preferred_contact_window"}]
        )
        table = MagicMock()
        table.insert.return_value = insert_result
        table.select.return_value.eq.return_value.limit.return_value = select_result
        client.table.return_value = table

        def run_review(_payload: dict[str, Any]) -> dict[str, Any]:
            return {
                "status": "review_completed",
                "key_reviews": [
                    {
                        "proposed_key": "preferred_contact_window",
                        "decision": "approve",
                        "approved_key": {
                            "parameter_key": "preferred_contact_window",
                            "description": "Preferred hours",
                            "data_type": "string",
                            "requirement_level": "optional",
                            "allowed_values": None,
                            "related_terms": [],
                            "conditions": None,
                            "object_schema": None,
                        },
                        "reason": "New useful parameter.",
                    }
                ],
                "taxonomy_reviews": [],
            }

        mappings, changed = process_approval_required(
            client=client,
            snapshot=_snapshot(),
            approval_response={
                "status": "approval_required",
                "proposed_keys": [
                    {
                        "key": "preferred_contact_window",
                        "data_type": "string",
                        "requirement_level": "optional",
                    }
                ],
                "proposed_taxonomy_entries": [],
            },
            parameter_registry="registry",
            service_taxonomy="taxonomy",
            run_review=run_review,
        )
        self.assertFalse(changed)
        self.assertEqual(mappings[0]["action"], "approve")
        self.assertEqual(mappings[0]["maps_to"], "preferred_contact_window")


class OrchestratorTests(unittest.TestCase):
    def _context(self) -> SimpleNamespace:
        return SimpleNamespace(
            parameter_registry="PARAMETER REGISTRY",
            service_taxonomy="SERVICE TAXONOMY",
            service_taxonomy_with_skills="SERVICE TAXONOMY (WITH RELATED SKILLS)",
            parameter_registry_version=1,
            service_taxonomy_version=1,
            service_taxonomy_with_skills_version=1,
        )

    def test_returns_validated_success(self):
        from workflow.orchestrator import handle_refinement_request

        async def run() -> dict[str, Any]:
            with patch(
                "workflow.orchestrator.get_context",
                new=AsyncMock(return_value=self._context()),
            ), patch(
                "workflow.orchestrator.load_snapshot",
                return_value=_snapshot(),
            ):
                return await handle_refinement_request(
                    MagicMock(),
                    customer_message="My kitchen sink is leaking.",
                    runtime_context=_RUNTIME_CONTEXT,
                    previous_response=None,
                    refine_fn=lambda _payload: _success_response(),
                    review_fn=lambda _payload: {
                        "status": "review_completed",
                        "key_reviews": [],
                        "taxonomy_reviews": [],
                    },
                )

        result = asyncio.run(run())
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["refinement_status"], "refinement_in_progress")
        self.assertFalse(result["show_location_picker"])

    def test_merges_confirmed_location_into_current_request(self):
        from workflow.orchestrator import handle_refinement_request

        captured: dict[str, Any] = {}

        def refine(payload: dict[str, Any]) -> dict[str, Any]:
            captured["current_request"] = payload["current_request"]
            return _success_response()

        async def run() -> dict[str, Any]:
            with patch(
                "workflow.orchestrator.get_context",
                new=AsyncMock(return_value=self._context()),
            ), patch(
                "workflow.orchestrator.load_snapshot",
                return_value=_snapshot(),
            ):
                return await handle_refinement_request(
                    MagicMock(),
                    customer_message="That location works.",
                    runtime_context=_RUNTIME_CONTEXT,
                    previous_response=_success_response(),
                    location={
                        "latitude": 48.8566,
                        "longitude": 2.3522,
                        "address": "Paris, France",
                        "location_confirmed": True,
                    },
                    refine_fn=refine,
                    review_fn=lambda _payload: {
                        "status": "review_completed",
                        "key_reviews": [],
                        "taxonomy_reviews": [],
                    },
                )

        asyncio.run(run())
        location = (
            captured["current_request"]["updated_request"]["parameters"]["location"]
        )
        self.assertEqual(location["status"], "collected")
        self.assertEqual(location["value"]["address"], "Paris, France")
        self.assertTrue(location["value"]["location_confirmed"])

    def test_retries_invalid_json_then_succeeds(self):
        from workflow.orchestrator import handle_refinement_request

        calls = {"n": 0}

        def refine(_payload: dict[str, Any]) -> dict[str, Any]:
            calls["n"] += 1
            if calls["n"] == 1:
                return {"status": "nope"}
            return _success_response()

        async def run() -> dict[str, Any]:
            with patch(
                "workflow.orchestrator.get_context",
                new=AsyncMock(return_value=self._context()),
            ), patch(
                "workflow.orchestrator.load_snapshot",
                return_value=_snapshot(),
            ):
                return await handle_refinement_request(
                    MagicMock(),
                    customer_message="Need a plumber",
                    runtime_context=_RUNTIME_CONTEXT,
                    refine_fn=refine,
                    review_fn=lambda _p: {
                        "status": "review_completed",
                        "key_reviews": [],
                        "taxonomy_reviews": [],
                    },
                )

        result = asyncio.run(run())
        self.assertEqual(result["status"], "success")
        self.assertGreaterEqual(calls["n"], 2)

    def test_retries_content_error_with_feedback(self):
        from workflow.orchestrator import handle_refinement_request

        seen_feedback = {"present": False}

        def refine(payload: dict[str, Any]) -> dict[str, Any]:
            if payload.get("validation_feedback"):
                seen_feedback["present"] = True
                return _success_response()
            bad = _success_response()
            bad["updated_request"]["parameters"]["device_brand"] = {
                "value": "Samsung",
                "status": "collected",
            }
            return bad

        async def run() -> dict[str, Any]:
            with patch(
                "workflow.orchestrator.get_context",
                new=AsyncMock(return_value=self._context()),
            ), patch(
                "workflow.orchestrator.load_snapshot",
                return_value=_snapshot(),
            ):
                return await handle_refinement_request(
                    MagicMock(),
                    customer_message="Phone repair",
                    runtime_context=_RUNTIME_CONTEXT,
                    refine_fn=refine,
                    review_fn=lambda _p: {
                        "status": "review_completed",
                        "key_reviews": [],
                        "taxonomy_reviews": [],
                    },
                )

        result = asyncio.run(run())
        self.assertEqual(result["status"], "success")
        self.assertTrue(seen_feedback["present"])

    def test_rejects_empty_message(self):
        from workflow.orchestrator import handle_refinement_request

        async def run() -> None:
            await handle_refinement_request(MagicMock(), customer_message="  ")

        with self.assertRaises(ClientStateError):
            asyncio.run(run())

    def test_detects_repeated_unresolved_proposals(self):
        from workflow.orchestrator import handle_refinement_request

        approval = {
            "status": "approval_required",
            "proposed_keys": [
                {
                    "key": "unique_never_registered_xyz",
                    "description": "x",
                    "data_type": "string",
                }
            ],
            "proposed_taxonomy_entries": [],
        }

        def refine(_payload: dict[str, Any]) -> dict[str, Any]:
            return approval

        def review(_payload: dict[str, Any]) -> dict[str, Any]:
            return {
                "status": "review_completed",
                "key_reviews": [
                    {
                        "proposed_key": "unique_never_registered_xyz",
                        "decision": "reject",
                        "approved_key": None,
                        "reason": "unnecessary",
                    }
                ],
                "taxonomy_reviews": [],
            }

        async def run() -> None:
            with patch(
                "workflow.orchestrator.get_context",
                new=AsyncMock(return_value=self._context()),
            ), patch(
                "workflow.orchestrator.load_snapshot",
                return_value=_snapshot(),
            ), patch(
                "workflow.orchestrator.refresh_context",
                new=AsyncMock(),
            ):
                await handle_refinement_request(
                    MagicMock(),
                    customer_message="Need something new",
                    runtime_context=_RUNTIME_CONTEXT,
                    refine_fn=refine,
                    review_fn=review,
                )

        with self.assertRaises(ApprovalCycleExhausted):
            asyncio.run(run())

    def test_exhausts_retries_instead_of_returning_invalid(self):
        from workflow.orchestrator import handle_refinement_request

        async def run() -> None:
            with patch(
                "workflow.orchestrator.get_context",
                new=AsyncMock(return_value=self._context()),
            ), patch(
                "workflow.orchestrator.load_snapshot",
                return_value=_snapshot(),
            ):
                await handle_refinement_request(
                    MagicMock(),
                    customer_message="hello",
                    runtime_context=_RUNTIME_CONTEXT,
                    refine_fn=lambda _p: {"status": "broken"},
                    review_fn=lambda _p: {
                        "status": "review_completed",
                        "key_reviews": [],
                        "taxonomy_reviews": [],
                    },
                )

        with self.assertRaises(ValidationRetryExhausted):
            asyncio.run(run())

    def test_subsequent_request_uses_previous_structured_state(self):
        from workflow.orchestrator import handle_refinement_request

        captured: dict[str, Any] = {}

        def refine(payload: dict[str, Any]) -> dict[str, Any]:
            captured.update(payload)
            return _success_response()

        previous = _success_response()

        async def run() -> dict[str, Any]:
            with patch(
                "workflow.orchestrator.get_context",
                new=AsyncMock(return_value=self._context()),
            ), patch(
                "workflow.orchestrator.load_snapshot",
                return_value=_snapshot(),
            ):
                return await handle_refinement_request(
                    MagicMock(),
                    customer_message="On site please",
                    runtime_context=_RUNTIME_CONTEXT,
                    previous_response=previous,
                    refine_fn=refine,
                    review_fn=lambda _p: {
                        "status": "review_completed",
                        "key_reviews": [],
                        "taxonomy_reviews": [],
                    },
                )

        asyncio.run(run())
        self.assertEqual(captured["workflow_stage"], "refinement_in_progress")
        self.assertEqual(captured["current_request"], previous)
        self.assertEqual(captured["timezone"], "Europe/Budapest")
        self.assertEqual(captured["current_datetime"], "2026-10-10T16:34:00Z")


def _timing_snapshot() -> SchemaSnapshot:
    snap = _snapshot()
    snap.parameters["timing"] = ParameterDef(
        parameter_key="timing",
        description="Timing",
        data_type="object",
        requirement_level="mandatory",
        allowed_values=None,
        related_terms=None,
        conditions=None,
        object_schema=_TIMING_SCHEMA,
    )
    return snap


def _with_timing(value: dict[str, Any], *, status: str = "ready_for_review") -> dict[str, Any]:
    response = _success_response()
    response["updated_request"]["parameters"]["timing"] = {
        "value": value,
        "status": "collected",
    }
    response["field_assessment"]["missing_mandatory"] = []
    response["refinement_status"] = status
    response["ready_for_customer_review"] = status == "ready_for_review"
    response["next_question"] = {"question": None}
    return response


class TimingValidationTests(unittest.TestCase):
    def test_flexible_without_dates_can_be_ready(self):
        response = _with_timing(
            {
                "timing_type": "flexible",
                "start_datetime": None,
                "end_datetime": None,
                "timezone": "America/Denver",
            }
        )
        validate_success_content(response, _timing_snapshot())

    def test_in_progress_may_omit_timing(self):
        validate_success_content(_success_response(), _timing_snapshot())

    def test_in_progress_allows_null_timing_type(self):
        response = _with_timing(
            {
                "timing_type": None,
                "start_datetime": None,
                "end_datetime": None,
                "timezone": "Europe/Budapest",
            },
            status="refinement_in_progress",
        )
        response["field_assessment"]["missing_mandatory"] = ["timing"]
        response["next_question"] = {
            "question": "When would you like the service?"
        }
        validate_success_content(response, _timing_snapshot())

    def test_field_assessment_rejects_nested_timing_path(self):
        response = _with_timing(
            {
                "timing_type": None,
                "start_datetime": None,
                "end_datetime": None,
                "timezone": "Europe/Budapest",
            },
            status="refinement_in_progress",
        )
        response["field_assessment"]["missing_mandatory"] = ["timing.timing_type"]
        with self.assertRaises(ResponseValidationError) as ctx:
            validate_success_content(response, _timing_snapshot())
        self.assertTrue(
            any("timing.timing_type" in error for error in ctx.exception.errors)
        )

    def test_ready_for_review_requires_timing_preference(self):
        response = _success_response(
            refinement_status="ready_for_review",
            ready_for_customer_review=True,
        )
        response["field_assessment"]["missing_mandatory"] = []
        response["next_question"] = {"question": None}
        with self.assertRaises(ResponseValidationError) as ctx:
            validate_success_content(response, _timing_snapshot())
        self.assertTrue(any("timing" in error for error in ctx.exception.errors))

    def test_specific_requires_a_datetime_boundary(self):
        response = _with_timing(
            {
                "timing_type": "specific",
                "start_datetime": None,
                "end_datetime": None,
                "timezone": "Europe/Budapest",
            }
        )
        with self.assertRaises(ResponseValidationError):
            validate_success_content(response, _timing_snapshot())

    def test_rejects_naive_datetime(self):
        naive = _with_timing(
            {
                "timing_type": "specific",
                "start_datetime": "2026-10-12T09:00:00",
                "end_datetime": None,
                "timezone": "Europe/Budapest",
            },
            status="refinement_in_progress",
        )
        with self.assertRaises(ResponseValidationError) as naive_ctx:
            validate_success_content(naive, _timing_snapshot())
        self.assertTrue(
            any("unambiguous" in error for error in naive_ctx.exception.errors)
        )

    def test_keeps_iana_timezone_when_datetime_is_utc(self):
        response = _with_timing(
            {
                "timing_type": "specific",
                "start_datetime": "2026-10-12T07:00:00Z",
                "end_datetime": "2026-10-12T09:00:00Z",
                "timezone": "America/Denver",
            }
        )
        validate_success_content(response, _timing_snapshot())

    def test_rejects_end_before_start_after_utc_normalization(self):
        response = _with_timing(
            {
                "timing_type": "specific",
                "start_datetime": "2026-10-12T12:00:00+02:00",
                "end_datetime": "2026-10-12T09:00:00+02:00",
                "timezone": "Europe/Budapest",
            },
            status="refinement_in_progress",
        )
        with self.assertRaises(ResponseValidationError) as ctx:
            validate_success_content(response, _timing_snapshot())
        self.assertTrue(any("UTC" in error for error in ctx.exception.errors))

    def test_accepts_specific_window_with_matching_offset(self):
        response = _with_timing(
            {
                "timing_type": "specific",
                "start_datetime": "2026-10-12T09:00:00+02:00",
                "end_datetime": "2026-10-12T11:00:00+02:00",
                "timezone": "Europe/Budapest",
            }
        )
        validate_success_content(response, _timing_snapshot())

    def test_runtime_context_rejects_ambiguous_clock(self):
        from workflow.errors import ClientStateError
        from workflow.timing import parse_runtime_context

        with self.assertRaises(ClientStateError):
            parse_runtime_context(
                {
                    "timezone": "Not/AZone",
                    "current_datetime": "2026-10-10T16:34:00",
                }
            )


class SkillWorkflowTests(unittest.TestCase):
    def _ready_response(self) -> dict[str, Any]:
        response = _success_response(
            refinement_status="ready_for_review",
            ready_for_customer_review=True,
            redirect_to_skill_extractor=True,
        )
        response["field_assessment"]["missing_mandatory"] = []
        response["next_question"] = {"question": None}
        response["updated_request"]["parameters"]["timing"] = {
            "value": {
                "timing_type": "flexible",
                "start_datetime": None,
                "end_datetime": None,
                "timezone": "Europe/Budapest",
            },
            "status": "collected",
        }
        return response

    def _context(self) -> SimpleNamespace:
        return SimpleNamespace(
            parameter_registry="PARAMETER REGISTRY",
            service_taxonomy="SERVICE TAXONOMY",
            service_taxonomy_with_skills="SERVICE TAXONOMY (WITH RELATED SKILLS)",
            parameter_registry_version=1,
            service_taxonomy_version=1,
            service_taxonomy_with_skills_version=1,
        )

    def _timing_enabled_snapshot(self) -> SchemaSnapshot:
        snap = _snapshot()
        snap.parameters["timing"] = ParameterDef(
            parameter_key="timing",
            description="Timing",
            data_type="object",
            requirement_level="mandatory",
            allowed_values=None,
            related_terms=None,
            conditions=None,
            object_schema=_TIMING_SCHEMA,
        )
        return snap

    def test_exact_match_skill_skips_approval_agent(self):
        from workflow.skill_approval import process_proposed_skills

        approval_calls = {"n": 0}

        def approve(_payload: dict[str, Any]) -> dict[str, Any]:
            approval_calls["n"] += 1
            return {"status": "success", "service_type": "plumbing", "decisions": []}

        decisions, changed = process_proposed_skills(
            client=MagicMock(),
            snapshot=_snapshot(),
            service_type="plumbing",
            proposed_skills=[
                {
                    "skill": "pipe_repair",
                    "requirement": "required",
                    "reason": "Needed for leak fix",
                }
            ],
            service_taxonomy_with_skills="tax",
            customer_request={},
            run_approval=approve,
        )
        self.assertEqual(approval_calls["n"], 0)
        self.assertFalse(changed)
        self.assertEqual(decisions[0]["decision"], "reuse_existing")
        self.assertEqual(decisions[0]["canonical_skill"], "pipe_repair")

    def test_orchestrator_runs_skill_extraction_when_redirected(self):
        from workflow.orchestrator import handle_refinement_request

        extract_calls = {"n": 0}

        def refine(_payload: dict[str, Any]) -> dict[str, Any]:
            return self._ready_response()

        def extract(_payload: dict[str, Any]) -> dict[str, Any]:
            extract_calls["n"] += 1
            self.assertIn("SERVICE TAXONOMY (WITH RELATED SKILLS)", _payload["service_taxonomy"])
            return {
                "status": "success",
                "service_type": "plumbing",
                "required_skills": ["pipe_repair"],
                "preferred_skills": ["leak_detection"],
                "proposed_skills": [],
            }

        async def run() -> dict[str, Any]:
            with patch(
                "workflow.orchestrator.get_context",
                new=AsyncMock(return_value=self._context()),
            ), patch(
                "workflow.orchestrator.load_snapshot",
                return_value=self._timing_enabled_snapshot(),
            ):
                return await handle_refinement_request(
                    MagicMock(),
                    customer_message="Looks good.",
                    runtime_context=_RUNTIME_CONTEXT,
                    refine_fn=refine,
                    skill_extract_fn=extract,
                    skill_approve_fn=lambda _p: {
                        "status": "success",
                        "service_type": "plumbing",
                        "decisions": [],
                    },
                )

        result = asyncio.run(run())
        self.assertEqual(extract_calls["n"], 1)
        self.assertFalse(result["redirect_to_skill_extractor"])
        params = result["updated_request"]["parameters"]
        self.assertEqual(params["required_skills"]["value"], ["pipe_repair"])
        self.assertEqual(params["preferred_skills"]["value"], ["leak_detection"])

    def test_skill_extraction_not_triggered_without_ready_status(self):
        from workflow.orchestrator import handle_refinement_request

        extract_calls = {"n": 0}

        def refine(_payload: dict[str, Any]) -> dict[str, Any]:
            return _success_response(redirect_to_skill_extractor=True)

        def extract(_payload: dict[str, Any]) -> dict[str, Any]:
            extract_calls["n"] += 1
            return {"status": "success", "service_type": "plumbing",
                    "required_skills": [], "preferred_skills": [],
                    "proposed_skills": []}

        async def run() -> dict[str, Any]:
            with patch(
                "workflow.orchestrator.get_context",
                new=AsyncMock(return_value=self._context()),
            ), patch(
                "workflow.orchestrator.load_snapshot",
                return_value=_snapshot(),
            ):
                return await handle_refinement_request(
                    MagicMock(),
                    customer_message="Still clarifying.",
                    runtime_context=_RUNTIME_CONTEXT,
                    refine_fn=refine,
                    skill_extract_fn=extract,
                )

        result = asyncio.run(run())
        self.assertEqual(extract_calls["n"], 0)
        self.assertTrue(result["redirect_to_skill_extractor"])


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromModule(sys.modules[__name__])
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    sys.exit(0 if result.wasSuccessful() else 1)
