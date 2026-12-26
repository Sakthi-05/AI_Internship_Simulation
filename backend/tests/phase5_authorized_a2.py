"""One explicit continuation from the approved synthetic A1 event to A2."""

import json
import os
from hashlib import sha256
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import InternshipAIRequest, InternshipArtifact, InternshipArtifactVersion
from app.models import InternshipEvaluation, InternshipSubmission, InternshipWorkspace, User, WorkplaceEvent
from app.models import WorkplaceEvidence, WorkplaceResponse
from app.services import internship_workplace_ai, internship_workplace_events as events
from app.services.ai.ai_service import GeminiAIService, get_ai_service
from app.services.internship_submission_evidence import archive_evidence
from phase5_bug7_authorized_a1 import TARGET, WORKSPACE, check_prior_evidence
from phase5_integrated_runner import StopVerification, VerificationBudget, production_dispatch
from test_internship_submissions import zip_payload
from test_phase5_integrated_checkpoints import existing_rows
from test_technical_onboarding import api, checked, postgres

EVENT = UUID("e51589e7-7798-4a38-a9c3-5d70900fec6a")
A1_HASHES = {
    "journal.json": "0eaa853ae33214adc147475172df1dbaa8f0a7da4027fd20b3606238ea0fed5e",
    "result.json": "7bd15b99d9a0517d7e75636171df2092d1b6673dc8d22c6d54f27ea34e99f9fe",
}


class A2Budget(VerificationBudget):
    def next_stage(self):
        return None if self.calls else "A2.evaluate"

    def begin_call(self, stage):
        if stage != "A2.evaluate" or len(self.calls) >= 2:
            self.stop("A2 logical budget exhausted or operation out of scope")
        super().begin_call(stage)


def check_earlier_runs(root):
    check_prior_evidence(root)
    for name, expected in A1_HASHES.items():
        path = root / "phase5-bug7-a1-live-run" / name
        assert sha256(path.read_bytes()).hexdigest() == expected, name


def test_authorized_a2(api, postgres, monkeypatch):
    directory = os.environ.get("PHASE5_AUTHORIZED_A2_DIRECTORY")
    if not directory:
        pytest.skip("A2 live verification requires a separately authorized journal directory")
    root = Path.cwd().resolve()
    output = Path(directory).resolve()
    assert output == root / "phase5-a2-live-run" and output.is_dir()
    budget = A2Budget(journal=output / "journal.json")
    result = {"outcome": "blocked"}
    before = None
    artifact_id = response_id = None
    try:
        check_earlier_runs(root)
        provider = get_ai_service()
        assert isinstance(provider, GeminiAIService) and provider.model == "gemini-3.5-flash-lite"
        result["model"] = provider.model
        approved = json.loads((root / "phase5-bug7-a1-live-run" / "result.json").read_text(encoding="utf-8"))
        with Session(postgres) as db:
            workspace = db.get(InternshipWorkspace, WORKSPACE)
            event = db.get(WorkplaceEvent, EVENT)
            original = db.get(InternshipArtifactVersion, TARGET)
            assert workspace.status == "active" and events.active_sprint(db, WORKSPACE).number == 2
            assert event.workspace_id == WORKSPACE and event.status == "delivered" and event.delivered_at
            assert event.specification == approved["specification"] and event.verification == approved["verification"]
            assert event.verification["verdict"] == "APPROVED"
            assert event.specification["change"]["target_version_id"] == str(TARGET)
            assert event.specification["change"]["format"] == "zip"
            assert original.workspace_id == WORKSPACE and original.version == 4
            persisted_original = db.get(InternshipSubmission, original.submission_id)
            assert original.content_hash == persisted_original.manifest[0]["sha256"]
            assert set(persisted_original.evidence) == {"README.md"}
            artifact_id = original.artifact_id
            artifact = db.get(InternshipArtifact, artifact_id)
            assert artifact.logical_path == "README.md" and artifact.latest_accepted_version == 4
            original_evaluation = db.get(InternshipEvaluation, original.evaluation_id).result
            core_counts = [events._accepted_count(db, WORKSPACE, number) for number in range(1, 5)]
            assert db.scalar(select(WorkplaceResponse.id).where(WorkplaceResponse.event_id == EVENT)) is None
            student = db.scalars(select(User).where(User.student_id == workspace.student_id)).one()
            assert student.email.startswith("phase16-") and student.email.endswith("@example.invalid")
            email, student_id = student.email, student.student_id
            revised_readme = (output / "README.md").read_text(encoding="utf-8")
            assert revised_readme.startswith(persisted_original.evidence["README.md"])
            zip_bytes = zip_payload("README.md", revised_readme)
            evidence = archive_evidence(zip_bytes)
            assert set(evidence.files) == {"README.md"} and evidence.manifest[0]["sha256"] != original.content_hash
            result.update(original_score=original_evaluation.get("score"), original_version=4,
                          original_sha256=original.content_hash, revised_manifest=evidence.manifest,
                          core_tasks_before=core_counts)
        with (output / "revised-capacity-readme.zip").open("xb") as stream:
            stream.write(zip_bytes)
        client, _ = api
        login = checked(client.post("/api/auth/login", json={"email": email, "password": "Disposable-test-password"}))
        assert login["student_id"] == student_id
        headers = {"Authorization": f"Bearer {login['access_token']}"}
        before = existing_rows(postgres)
        base = f"/api/internships-v2/workspaces/{WORKSPACE}/workplace/events/{EVENT}"
        upload_headers = headers | {"Content-Type": "application/zip"}
        params = {"request_id": str(uuid4())}
        with monkeypatch.context() as isolated:
            isolated.setattr(internship_workplace_ai, "get_ai_service", lambda: provider)
            with production_dispatch(budget, isolated, live_target=postgres) as operation:
                with operation():
                    checked(client.post(base + "/acknowledge", headers=headers))
                    submitted = checked(client.post(base + "/responses/zip", headers=upload_headers,
                                                    params=params, content=zip_bytes))
                    response_id = UUID(submitted["id"])
                    assert submitted["event_id"] == str(EVENT)
                    assert checked(client.post(base + "/responses/zip", headers=upload_headers,
                                               params=params, content=zip_bytes))["id"] == submitted["id"]
                url = base + "/responses/" + submitted["id"] + "/evaluate"
                with operation("A2.evaluate"):
                    evaluated = checked(client.post(url, headers=headers))
                result["response"] = evaluated
                if (evaluated.get("evaluation") or {}).get("verdict") == "ACCEPTED":
                    with operation():
                        same = checked(client.post(url, headers=headers))
                        assert same["id"] == submitted["id"] and same["evaluation"] == evaluated["evaluation"]
        with Session(postgres) as db:
            row = db.get(WorkplaceResponse, response_id)
            event = db.get(WorkplaceEvent, EVENT)
            assert row.event_id == EVENT
            assert event.specification == approved["specification"] and event.verification == approved["verification"]
            result.update(event_status=event.status, evaluation_attempt=row.operations[-1])
            result["observation_records"] = [item.behaviour for item in db.scalars(select(WorkplaceEvidence).where(
                WorkplaceEvidence.source_id == response_id, WorkplaceEvidence.workspace_id == WORKSPACE,
            ))]
            versions = list(db.scalars(select(InternshipArtifactVersion).where(
                InternshipArtifactVersion.workplace_event_id == EVENT,
            )))
            result["workplace_artifact_versions"] = [
                {"id": str(version.id), "version": version.version, "content_hash": version.content_hash}
                for version in versions
            ]
            assert result["core_tasks_before"] == [events._accepted_count(db, WORKSPACE, index) for index in range(1, 5)]
            assert db.get(InternshipEvaluation, original.evaluation_id).result == original_evaluation
            assert len(list(db.scalars(select(WorkplaceResponse).where(WorkplaceResponse.event_id == EVENT)))) == 1
            result["original_assessment_preserved"] = True
            budget.publication("A2.evaluate", event.status, str(response_id))
            evaluation = row.evaluation or {}
            if evaluation.get("verdict") != "ACCEPTED":
                assert not versions
                budget.stop(row.failure_code or evaluation.get("verdict") or row.status)
            assert event.status == "resolved" and event.resolved_at
            assert len(versions) == 1 and versions[0].version == 5 and versions[0].workplace_response_id == response_id
            assert versions[0].content_hash == evidence.manifest[0]["sha256"]
            findings = evaluation["findings"]
            approved_ids = {item["id"] for item in event.specification["change"]["canonical"]["evaluation_criteria"]}
            assert {finding["criterion_id"] for finding in findings} == approved_ids
            assert all(finding["passed"] and finding["excerpt"] in row.evidence[finding["path"]] for finding in findings)
            recorded = result["observation_records"]
            assert len({item["dimension"] for item in recorded}) == len(recorded)
            adaptability = [item for item in recorded if item["dimension"] == "adaptability"]
            assert len(adaptability) == 1 and adaptability[0]["opportunity_id"] == str(EVENT)
            assert adaptability[0]["source_id"] == str(response_id)
            assert adaptability[0]["excerpt"] in row.evidence[adaptability[0]["path"]]
            result["outcome"] = "passed"
    except (AssertionError, StopVerification) as error:
        result["stop"] = str(error)[:700] or "A2 preflight or acceptance check failed"
    finally:
        try:
            check_earlier_runs(root)
            result["checksums"] = "all ten frozen files and both live-run journal/result pairs matched"
            if before is not None:
                after = existing_rows(postgres)
                allowed_changes = {WorkplaceEvent.__tablename__: {(EVENT,)}, InternshipArtifact.__tablename__: {(artifact_id,)}}
                allowed_inserts = {WorkplaceResponse.__tablename__, WorkplaceEvidence.__tablename__,
                                   InternshipArtifactVersion.__tablename__, InternshipAIRequest.__tablename__}
                for table, rows in before.items():
                    excluded = allowed_changes.get(table, set())
                    assert all(after[table].get(key) == value for key, value in rows.items() if key not in excluded), table
                    if table not in allowed_inserts:
                        assert before[table].keys() == after[table].keys(), table
                result["isolation"] = "No existing rows changed outside the pinned event and artifact version pointer"
        finally:
            budget.record()
            assert len(budget.calls) <= 2 and budget.attempts() <= 4
            with (output / "result.json").open("x", encoding="utf-8") as stream:
                json.dump(result, stream, indent=2, default=str)
    assert result["outcome"] == "passed", result.get("stop")
