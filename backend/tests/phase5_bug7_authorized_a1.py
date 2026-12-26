"""Explicitly authorized replay of the existing disposable Bug #7 A1 event."""

import json
import os
from hashlib import sha256
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import InternshipAIRequest, InternshipArtifact, InternshipArtifactVersion
from app.models import InternshipEvaluation, InternshipSubmission, InternshipTaskSpec, InternshipWorkspace, User, WorkplaceEvent
from app.services import internship_workplace_events as events
from app.services import internship_workplace_ai
from app.services.ai.ai_service import GeminiAIService, get_ai_service
from phase5_integrated_runner import StopVerification, VerificationBudget, production_dispatch
from test_phase5_integrated_runner import test_closed_phase5b_evidence_remains_frozen as verify_frozen
from test_phase5_integrated_checkpoints import existing_rows
from test_technical_onboarding import api, checked, postgres

WORKSPACE = UUID("42bb3b3f-bddf-4ce7-a70a-794ae4c94b1e")
TARGET = UUID("c13ebac7-939c-474a-a7fe-faaf922c0227")
REFERENCE = f"artifact:{TARGET}"
OLD_HASHES = {
    "journal.json": "3d4f1d677463f3c112efa9e296ada97260df2753a37d1f1f28ef174765eddf3e",
    "run-result.json": "fd787b85f91a5c453f0aa06aab5fdcc455404c9108f43ff4085f61ea39895c57",
}


def check_prior_evidence(root):
    verify_frozen()
    for name, expected in OLD_HASHES.items():
        path = root / "phase5-integrated-live-run" / name
        assert sha256(path.read_bytes()).hexdigest() == expected, name


def test_authorized_bug7_a1(api, postgres, monkeypatch):
    directory = os.environ.get("PHASE5_BUG7_A1_DIRECTORY")
    if not directory:
        pytest.skip("Explicit authorization and an unused A1 journal directory are required")
    root = Path.cwd().resolve()
    output = Path(directory).resolve()
    assert output == root / "phase5-bug7-a1-live-run" and output.is_dir()
    budget = VerificationBudget(journal=output / "journal.json")
    result = {"outcome": "blocked"}
    before = None
    event_id = None
    try:
        check_prior_evidence(root)
        provider = get_ai_service()
        assert isinstance(provider, GeminiAIService) and provider.model == "gemini-3.5-flash-lite"
        result["model"] = provider.model
        with Session(postgres) as db:
            workspace = db.get(InternshipWorkspace, WORKSPACE)
            assert workspace is not None and workspace.status == "active"
            user = db.scalars(select(User).where(User.student_id == workspace.student_id)).one()
            assert user.email.startswith("phase16-") and user.email.endswith("@example.invalid")
            event = db.scalars(select(WorkplaceEvent).where(
                WorkplaceEvent.workspace_id == WORKSPACE, WorkplaceEvent.schedule_key == "s2:substantial",
            )).one()
            event_id = event.id
            assert event.status == "failed" and event.failure_code == "event_change_target_invalid"
            assert event.delivered_at is None and event.specification is None
            prior_event_operations = event.operations
            sprint = events.active_sprint(db, WORKSPACE)
            assert sprint.number == 2
            accepted = events._accepted_count(db, WORKSPACE, 2)
            assert accepted == 2
            context = events._context(db, workspace, 2, "substantial", accepted)
            assert context["role_id"] == "backend_developer"
            option = context["change_options"][str(TARGET)]
            assert set(context["change_options"]) == {str(TARGET)}
            assert option == {"version": 4, "evidence_ref": REFERENCE, "formats": ["zip"],
                              "operations": ["add", "modify", "remove"],
                              "requirement_ids": ["r1"], "criterion_ids": ["c1", "c2"]}
            assert context["artifacts"][str(TARGET)]["category"] == "source_code"
            version = db.get(InternshipArtifactVersion, TARGET)
            artifact = db.get(InternshipArtifact, version.artifact_id)
            original = db.get(InternshipSubmission, version.submission_id)
            evaluation = db.get(InternshipEvaluation, version.evaluation_id)
            specification = db.get(InternshipTaskSpec, version.specification_id)
            assert version.workspace_id == WORKSPACE and version.version == artifact.latest_accepted_version == 4
            assert artifact.logical_path == "README.md" and evaluation.outcome == "APPROVED"
            assert original.format == "zip" and specification.id == version.specification_id
            assert any(item["path"] == "README.md" and item["sha256"] == version.content_hash for item in original.manifest)
            email, student_id = user.email, user.student_id
            result["target"] = {"id": str(TARGET), "path": artifact.logical_path, "sha256": version.content_hash, **option}
        client, _ = api
        login = checked(client.post("/api/auth/login", json={"email": email, "password": "Disposable-test-password"}))
        assert login["student_id"] == student_id
        headers = {"Authorization": f"Bearer {login['access_token']}"}
        before = existing_rows(postgres)
        with monkeypatch.context() as isolated:
            isolated.setattr(internship_workplace_ai, "get_ai_service", lambda: provider)
            with production_dispatch(budget, isolated, live_target=postgres) as operation, operation("A1.generate", "A1.review"):
                response = checked(client.post(
                    f"/api/internships-v2/workspaces/{WORKSPACE}/workplace/events/{event_id}/retry", headers=headers,
                ))
        result["response"] = response
        with Session(postgres) as db:
            persisted = db.get(WorkplaceEvent, event_id)
            assert persisted.operations[:len(prior_event_operations)] == prior_event_operations
            result["event_attempt"] = persisted.operations[-1]
            result["verification"] = persisted.verification
            result["specification"] = persisted.specification
        budget.publication("A1", response["status"], response["id"])
        if response["status"] != "delivered":
            budget.stop(response.get("failure_code") or "no delivered requirement change")
        assert response["id"] == str(event_id)
        assert persisted.delivered_at is not None
        spec = persisted.specification
        assert spec["event_type"] == "requirement_change" and spec["mode"] == "technical_change"
        change = spec["change"]
        assert change["target_version_id"] == str(TARGET) and change["format"] == "zip"
        assert spec["references"].count(REFERENCE) == 1
        assert set(spec["references"]) <= set(context["eligible_references"])
        criteria = change["canonical"]["evaluation_criteria"]
        assert len({criterion["id"] for criterion in criteria}) == len(criteria)
        generated = [criterion for criterion in criteria if criterion["id"].startswith("change_criterion_")]
        assert len(generated) == len(change["criteria"])
        assert change["canonical"]["target_path"] == "README.md"
        review = persisted.verification
        assert review["verdict"] == "APPROVED" and review["feasibility"] == "FEASIBLE"
        assert {item["criterion"] for item in review["findings"]} == set(events.VERIFY_CRITERIA)
        assert all(item["verdict"] == "APPROVED" for item in review["findings"])
        result["outcome"] = "passed"
    except (AssertionError, StopVerification) as error:
        result["stop"] = str(error)[:700] or "preflight or acceptance check failed"
    finally:
        try:
            check_prior_evidence(root)
            result["checksums"] = "all ten frozen files and both prior-run files matched"
            if before is not None:
                after = existing_rows(postgres)
                for table, rows in before.items():
                    actual = after[table]
                    permitted = {key for key in rows if table == WorkplaceEvent.__tablename__ and key == (event_id,)}
                    assert {key: actual.get(key) for key in rows if key not in permitted} == {
                        key: value for key, value in rows.items() if key not in permitted
                    }, table
                    if table != InternshipAIRequest.__tablename__:
                        assert actual.keys() == rows.keys(), table
                with Session(postgres) as db:
                    telemetry_ids = before[InternshipAIRequest.__tablename__]
                    telemetry = db.scalars(select(InternshipAIRequest).where(
                        InternshipAIRequest.id.not_in([key[0] for key in telemetry_ids]),
                    )).all()
                    assert all(row.workspace_id == WORKSPACE and row.operation == "workplace_event" for row in telemetry)
                    result["telemetry"] = [{"status": row.http_status, "outcome": row.outcome, "usage": row.usage}
                                           for row in sorted(telemetry, key=lambda row: row.attempt)]
                result["isolation"] = "Only the pinned event and new, scoped telemetry may differ"
        finally:
            assert len(budget.calls) <= 4 and budget.attempts() <= 8
            assert {call["stage"] for call in budget.calls} <= {"A1.generate", "A1.review"}
            budget.record()
            with (output / "result.json").open("x", encoding="utf-8") as stream:
                json.dump(result, stream, indent=2, default=str)
    assert result["outcome"] == "passed", result.get("stop")
