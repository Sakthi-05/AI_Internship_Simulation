"""Change selection contract coverage independent of provider behavior."""

from copy import deepcopy
from uuid import UUID

import pytest

from app.schemas.internship_workplace import EventProposal, OptionalEvent
from app.services.internship_workplace_changes import (
    ChangeProposalFailure, change_target_options, configure_event_schema, resolve_event_selection,
)
from app.services.internship_workplace_events import validate_proposal

TARGET = str(UUID(int=1))
OTHER = str(UUID(int=2))
UNKNOWN = str(UUID(int=3))


def proposal_context(category="source_code", path="src/app.py", response_format="zip"):
    original = {
        "objective": "Integrate the accepted input checks.", "deliverable": "Validated implementation.",
        "requirements": [{"id": "r1", "description": "Reject empty identifiers."}],
        "criteria": [{"id": "c1", "requirement_id": "r1", "classification": "mandatory"}],
    }
    context = {
        "category": "substantial", "remaining_slots": 3,
        "requirements": {"blueprint:r1": "Validate input."},
        "eligible_references": ["blueprint:r1", f"artifact:{TARGET}", f"artifact:{OTHER}"],
        "artifacts": {
            TARGET: {"version": 2, "category": category},
            OTHER: {"version": 1, "category": "documentation"},
        },
        "change_targets": {TARGET: {
            "task_id": "task-a", "sprint": 2, "submission_id": "submission-a", "path": path,
            "specification": original, "dependencies": {},
        }},
    }
    context["change_options"] = change_target_options(context)
    raw = {
        "event_type": "requirement_change", "agent_id": "technical_lead", "mode": "technical_change",
        "description": "Handle duplicate identifiers.", "justification": "Preserve stable identity.",
        "references": ["blueprint:r1", f"artifact:{TARGET}"],
        "action": "Update the existing validation.", "effort_hours": 1, "acknowledgement_hours": 24,
        "resolution_policy": "before_sprint_review",
        "change": {
            "target_version_id": TARGET, "format": response_format, "revised_description": "Validate identifiers.",
            "revised_deliverable": "Updated validation with duplicate rejection.",
            "requirements_delta": [{"operation": "add", "requirement_id": "new", "description": "Reject duplicate IDs."}],
            "criteria": [{"id": "new", "description": "Duplicate IDs are rejected.", "requirement_id": "new"}],
        },
    }
    return raw, context


@pytest.mark.parametrize("role,category,path,format", [
    ("backend_developer", "source_code", "src/app.py", "zip"),
    ("frontend_developer", "ui_component", "src/form.jsx", "zip"),
    ("full_stack_developer", "database_schema", "schema.sql", "zip"),
    ("data_analyst", "data_preparation_script", "prepare.py", "zip"),
    ("mobile_app_developer", "documentation", "document", "document"),
])
def test_wire_resolves_citation_and_criterion_identity_for_role(role, category, path, format):
    raw, context = proposal_context(category, path, format)
    context["role_id"] = role
    raw["references"].pop()
    raw["change"]["criteria"][0].pop("id")
    schema = configure_event_schema(OptionalEvent.model_json_schema(), context)
    assert "id" not in schema["$defs"]["ChangeCriterion"]["properties"]
    option = context["change_options"][TARGET]
    assert option == {
        "version": 2, "evidence_ref": f"artifact:{TARGET}", "formats": [format],
        "operations": ["add", "modify", "remove"], "requirement_ids": ["r1"], "criterion_ids": ["c1"],
    }
    result = EventProposal.model_validate(resolve_event_selection(raw, context))
    assert result.references == ["blueprint:r1", f"artifact:{TARGET}"]
    assert result.change.criteria[0].id == "proposal_criterion_1"
    validate_proposal(result, context)
    assert "id" not in raw["change"]["criteria"][0]


@pytest.mark.parametrize("fault,reason,field,permitted", [
    ("unknown", "unknown_or_stale_artifact_target", "change.target_version_id", [TARGET]),
    ("stale", "ineligible_artifact_target", "change.target_version_id", [TARGET]),
    ("missing", "missing_artifact_citation", "references", [f"artifact:{TARGET}"]),
    ("mismatch", "mismatched_artifact_citation", "references", [f"artifact:{TARGET}"]),
    ("duplicate", "duplicate_criterion_id", "change.criteria.1.id", None),
    ("format", "incompatible_submission_format", "change.format", ["zip"]),
])
def test_change_failure_diagnostics_are_specific_and_sanitized(fault, reason, field, permitted):
    raw, context = proposal_context()
    if fault in {"unknown", "stale"}:
        raw["change"]["target_version_id"] = UNKNOWN if fault == "unknown" else OTHER
    elif fault in {"missing", "mismatch"}:
        raw["references"] = ["blueprint:r1"] if fault == "missing" else [f"artifact:{OTHER}"]
    elif fault == "duplicate":
        raw["change"]["criteria"].append(deepcopy(raw["change"]["criteria"][0]))
    else:
        raw["change"]["format"] = "document"
    # The canonical validator remains strict even when a caller skips ingestion.
    with pytest.raises(ChangeProposalFailure, match="event_change_target_invalid") as caught:
        validate_proposal(EventProposal.model_validate(raw), context)
    details = caught.value.details
    assert (details["reason"], details["field"], details.get("permitted")) == (reason, field, permitted)
    assert UNKNOWN not in str(details) and "Reject duplicate" not in str(details)
    if fault == "mismatch":
        assert resolve_event_selection(raw, context)["references"] == raw["references"]


def test_pinned_consumers_limit_operations_without_changing_requirements():
    raw, context = proposal_context()
    target = context["change_targets"][TARGET]
    target["consumers"] = [{"task_id": "consumer"}]
    context["change_options"] = change_target_options(context)
    assert context["change_options"][TARGET]["operations"] == ["add"]
    raw["change"]["requirements_delta"][0].update(
        operation="modify", requirement_id="r1", description="Reject duplicate identifiers too.",
    )
    with pytest.raises(ChangeProposalFailure, match="change_existing_consumer_conflict") as caught:
        validate_proposal(EventProposal.model_validate(raw), context)
    assert caught.value.details["permitted"] == ["add"]
