"""Exercise the unpublished checkpoint and the independent review contract."""

from datetime import datetime, timedelta, timezone

import pytest

from app.schemas.internship_blueprint import BlueprintReview
from app.services.ai.ai_service import MalformedAIJSONError, parse_unique_json_object
from app.services.internship_verification import checkpoint, recover, review_structure


@pytest.mark.parametrize("changed_field", ["student", "workspace", "slot", "framework", "schema",
                                            "dependency", "difficulty", "adaptation", "review_contract"])
def test_checkpoint_is_bound_to_authoritative_context(changed_field):
    now = datetime.now(timezone.utc)
    binding = {changed_field: "original"}
    payload = {"proposal": {"title": "A synthetic unpublished assignment"}, "feedback": None}
    saved = checkpoint(payload, binding, "operation", now, now + timedelta(minutes=3))
    assert recover(saved, binding, "operation", now) == (payload, "eligible")
    assert recover(saved, {changed_field: "new"}, "operation", now) == (None, "context_changed")
    assert recover(saved, binding, "other", now) == (None, "operation_mismatch")
    assert recover(saved, binding, "operation", now + timedelta(minutes=3)) == (None, "expired")
    assert recover(saved | {"proposal": {}}, binding, "operation", now) == (None, "integrity_mismatch")


def test_keyed_review_json_rejects_duplicate_keys_and_truncation():
    for raw in ('{"findings":{"scope":{},"scope":{}}}', '{"findings":{"scope":{}'):
        with pytest.raises(MalformedAIJSONError):
            parse_unique_json_object(raw)


def test_approved_review_with_adverse_finding_is_structurally_invalid():
    review = BlueprintReview.model_validate({
        "verdict": "APPROVED", "feasibility": "FEASIBLE", "findings": [
            {"criterion": "scope", "verdict": "REJECTED", "severity": "major",
             "reference": "Deliverable", "issue": "Requires a live service", "correction": "Use local evidence"},
        ],
    })
    diagnostics, adverse = review_structure(review, ["scope"])
    assert diagnostics["inconsistent_verdict"]
    assert adverse[0].issue == "Requires a live service"


def test_inconclusive_review_with_only_approvals_and_feasible_is_structurally_invalid():
    review = BlueprintReview.model_validate({
        "verdict": "INCONCLUSIVE", "feasibility": "FEASIBLE", "findings": [
            {"criterion": "scope", "verdict": "APPROVED", "severity": "none",
             "reference": "Deliverable", "issue": "No issue", "correction": "No correction"},
        ],
    })
    diagnostics, _ = review_structure(review, ["scope"])
    assert diagnostics["inconsistent_verdict"]
