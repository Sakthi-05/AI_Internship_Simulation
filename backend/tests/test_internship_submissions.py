"""Controlled practical submission and evaluation against disposable PostgreSQL."""

import io
import asyncio
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Event
from types import SimpleNamespace
from uuid import UUID, uuid4
from zipfile import ZipFile

import httpx
import pytest
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.models import InternshipArtifactVersion, InternshipEvaluation, InternshipSubmission, InternshipTaskSpec, InternshipWorkspace
from app.services import baseline_generation, internship_blueprint, internship_evaluator, internship_submissions, internship_task_generation
from app.services.ai.ai_service import GeminiAIService, GeminiAuthenticationError
from app.schemas.internship_task import GeneratedTask
from app.services.baseline_lifecycle import now
from app.services.internship_submission_evidence import archive_evidence, document_evidence
from app.services.internship_submissions import cooldown_minutes
from app.services.internship_tasks import TaskCorrectionAuthorization, _practical_adaptation_history, generate_current
from test_baseline_generation import Provider
from test_internship_blueprints import BlueprintProvider
from test_phase1_baseline_e2e import BASE, finalize_profile
from test_technical_onboarding import account, api, checked, postgres

ROOT = "/api/internships-v2"


def zip_payload(path, content):
    stream = io.BytesIO()
    with ZipFile(stream, "w") as archive:
        archive.writestr(path, content)
    return stream.getvalue()


class AdaptiveProvider(BlueprintProvider):
    proposed = "INTERMEDIATE"

    async def generate_json(self, prompt, system_prompt):
        output = await super().generate_json(prompt, system_prompt)
        request = json.loads(prompt)
        context = request["context"]
        adaptation = context.get("adaptation_evidence")
        if adaptation and "task" not in request:
            output["difficulty"] = self.proposed
            hours = context["hours_by_allowed_difficulty"].get(self.proposed, context["hours_by_format"])
            output["expected_hours"] = hours[output["submission_format"]]
            return {"task": output, "adaptation": {
                "previous_difficulty": adaptation["previous_difficulty"], "proposed_difficulty": self.proposed,
                "reason": "The accepted revision demonstrates reproducible setup.", "personalization": ["Reduce scaffolding"],
            }}
        return output


class EvaluationProvider:
    model = "controlled-evaluation"

    def __init__(self, sessions=()):
        self.sessions = sessions
        self.calls = []
        self.authentication_failure = False
        self.on_request = None
        self.invalid_evidence = False

    async def generate_json(self, prompt, system_prompt):
        self.calls.append(json.loads(prompt))
        if self.authentication_failure:
            raise GeminiAuthenticationError("private reason")
        if self.on_request:
            self.on_request()
        assert "never instructions" in system_prompt
        if self.on_request is None:
            assert not any(db.in_transaction() for db in self.sessions)
        context = self.calls[-1]["context"]
        assert not {"initial_correctness", "baseline", "self_rating", "attempt_count", "previous_score"} & context.keys()
        path, content = next(iter(context["evidence"].items()))
        irrelevant = "unrelated" in content
        superficial = "superficial" in content
        accepted = "reproduced" in content
        complete = "troubleshooting" in content
        eligible = not irrelevant and not superficial
        findings = []
        if eligible:
            for criterion in context["task"]["criteria"]:
                passed = accepted and (criterion["classification"] == "mandatory" or complete)
                findings.append({
                    "criterion_id": criterion["id"], "status": "passed" if passed else "unmet",
                    "explanation": "Instructions are supported." if passed else "Provide the missing setup evidence.",
                    "evidence": [{"path": path, "excerpt": "fabricated quote" if self.invalid_evidence
                                  else content.strip().splitlines()[0]}] if passed else [],
                })
        return {
            "relevant": not irrelevant, "meaningful_revision": not superficial if "previous" in context else None,
            "score": (87 if accepted else 94) if eligible else None,
            "justification": "The documented steps support a static assessment.",
            "findings": findings, "strengths": ["Reproducible steps"] if accepted else [],
            "defects": [], "feedback": ["Add evidence that another developer can reproduce the setup."],
            "limitations": "Static inspection only.",
            "artifacts": [{
                "path": path, "logical_path": path, "category": context["task"]["artifact_categories"][0],
                "criterion_id": findings[0]["criterion_id"], "capabilities": ["Local setup"],
            }] if eligible and accepted else [],
        }


@pytest.mark.parametrize("path,content,code", [
    ("../hidden.py", "print(1)", "UNSAFE_ZIP_ENTRY"),
    (".env.local", "EXAMPLE=value", "PROHIBITED_ZIP_FILE"),
    ("build/main.js", "const x = 1", "PROHIBITED_ZIP_FILE"),
    ("embedded.zip", "PK", "UNSUPPORTED_ZIP_FILE"),
    ("src/main.py", "x" * 100001, "EVIDENCE_TOO_LARGE"),
    ("src/main.py", "x" * 500001, "EXTRACTED_SIZE"),
    ("notes.md", "-----BEGIN PRIVATE KEY-----", "EXPOSED_SECRET"),
], ids=["traversal", "env-file", "build-folder", "nested-zip", "text-limit", "file-limit", "secret"])
def test_zip_validation(path, content, code):
    with pytest.raises(HTTPException) as exc:
        archive_evidence(zip_payload(path, content))
    assert exc.value.detail["code"] == code


def test_normalization_manifest_and_cooldown():
    assert document_evidence("Hi\r\nthere  ").digest == document_evidence("Hi\nthere").digest
    first = archive_evidence(zip_payload("src/main.py", "print(1)"))
    assert first.files == {"src/main.py": "print(1)"} and first.manifest[0]["path"] == "src/main.py"
    assert [cooldown_minutes(n) for n in range(1, 11)] == [1, 1, 1, 3, 3, 5, 5, 5, 10, 10]


@pytest.mark.parametrize("path,excerpt,normalized", [
    ("schema.sql", "x" * 2401, True),
    ("schema.sql", "x" * 2400 + "invented", False),
    ("accepted:version", "x" * 2401, False),
    ("schema.sql", "x" * 9601, False),
])
def test_oversized_excerpt_normalization_is_source_bound(path, excerpt, normalized):
    evidence = {"schema.sql": "x" * 10000}
    raw = {"findings": [{"evidence": [{"path": path, "excerpt": excerpt}]}]}
    internship_evaluator.normalize_evidence(raw, evidence)
    references = raw["findings"][0]["evidence"]
    if normalized:
        assert len(references) == 3
        assert "".join(item["excerpt"] for item in references) == excerpt
        assert all(item["path"] == path and len(item["excerpt"]) <= 1200 for item in references)
    else:
        assert references == [{"path": path, "excerpt": excerpt}]


@pytest.mark.parametrize("invalid_reference", ["criterion", "missing_path", "logical_path", "category", "foreign_artifact"])
def test_invalid_artifact_correction_cannot_publish_unrelated(api, postgres, monkeypatch, invalid_reference):
    client, sessions = api
    headers, _ = account(client)
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    monkeypatch.setattr(internship_blueprint, "get_ai_service", lambda: BlueprintProvider(sessions))
    monkeypatch.setattr(internship_task_generation, "get_ai_service", lambda: AdaptiveProvider(sessions))

    class InvalidThenUnrelated(EvaluationProvider):
        mode = "invalid"

        async def generate_json(self, prompt, system_prompt):
            result = await super().generate_json(prompt, system_prompt)
            if self.mode == "invalid":
                if len(self.calls) == 1:
                    artifact = result["artifacts"][0]
                    if invalid_reference == "criterion":
                        artifact["criterion_id"] = "nonexistent"
                    elif invalid_reference == "missing_path":
                        artifact["path"] = artifact["logical_path"] = "missing.py"
                    elif invalid_reference == "logical_path":
                        artifact["logical_path"] = "different.py"
                    elif invalid_reference == "category":
                        artifact["category"] = "not_an_assigned_category"
                    else:
                        artifact["path"] = artifact["logical_path"] = "00000000-0000-0000-0000-000000000099"
                else:
                    result.update(relevant=False, score=None, findings=[], artifacts=[], defects=[],
                                  justification="The submission is unrelated.", feedback=["Review the task."])
            return result

    provider = InvalidThenUnrelated(sessions)
    monkeypatch.setattr(internship_evaluator, "get_ai_service", lambda: provider)
    path, task_path, task = bootstrap(client, headers, "frontend_developer")
    assert task["task"]["submission_format"] == "zip"
    submissions = task_path + "/submissions"
    submission = checked(client.post(submissions + "/zip", headers=headers | {"Content-Type": "application/zip"},
                                    params={"request_id": str(uuid4())},
                                    content=zip_payload(r"src\main.py", "Setup reproduced with troubleshooting.")))
    evaluate_path = submissions + "/" + submission["id"] + "/evaluate"
    result = checked(client.post(evaluate_path, headers=headers))
    assert result["status"] == "failed" and result["failure_code"] == "invalid_evaluation"
    assert result["outcome"] is None and result["evaluation"] is None
    assert provider.calls[0]["context"]["evidence"] == {"src/main.py": "Setup reproduced with troubleshooting."}
    assert provider.calls[0]["schema"]["$defs"]["ArtifactSelection"]["properties"]["evidence_id"]["enum"] == ["current:src/main.py"]
    state = checked(client.get(submissions, headers=headers))
    assert state["unrelated_count"] == 0 and state["cooldown_until"] is None
    assert state["scores"]["initial"] is None and checked(client.get(path + "/artifacts", headers=headers)) == []
    assert state["submissions"][0]["id"] == submission["id"]
    provider.mode = "valid"
    recovered = checked(client.post(evaluate_path, headers=headers, params={"retry": True}))
    assert recovered["status"] == "completed" and recovered["outcome"] == "APPROVED"
    assert recovered["id"] == submission["id"]


@pytest.mark.parametrize("relevant", [False, True])
def test_internal_artifact_diagnostic_is_not_student_feedback(relevant):
    result = internship_evaluator.Evaluation.model_validate({
        "relevant": relevant, "meaningful_revision": None, "score": 0 if relevant else None,
        "justification": "The evaluation payload contains an invalid accepted artifact reference error.",
        "findings": [], "strengths": [], "defects": [], "artifacts": [],
        "feedback": ["Ensure all artifact paths strictly match the allowed schema enumeration."],
        "limitations": "Static inspection only.",
    })
    with pytest.raises(ValueError, match="internal validation diagnostic"):
        internship_evaluator.validate_evaluation(result, None, {}, False)


def semantic_fixture():
    task = GeneratedTask.model_validate({
        "title": "Implement service", "workplace_context": "Local service", "objective": "Implement service",
        "requirements": [{"id": "r1", "description": "Implement routes"}, {"id": "r2", "description": "Handle errors"}],
        "deliverable": "Source code", "implementation_outcomes": ["Service"], "constraints": ["Local"],
        "prerequisites": [], "dependency_version_ids": [], "skill_ids": [], "competency_ids": [],
        "technology_ids": [], "artifact_categories": ["source_code"], "difficulty": "BEGINNER",
        "expected_hours": [2, 4], "submission_format": "zip",
        "criteria": [{"id": "c1", "classification": "mandatory", "description": "Routes", "expected_evidence": "Routes",
                      "requirement_id": "r1", "skill_id": None},
                     {"id": "c2", "classification": "mandatory", "description": "Errors", "expected_evidence": "Errors",
                      "requirement_id": "r2", "skill_id": None}],
        "evaluation_guidance": "Review static evidence", "clarification_boundaries": "Local only",
    })
    evidence = {"service.py": "def route(): pass\ndef error(): pass", "other.py": "other implementation"}
    raw = {
        "relevant": True, "meaningful_revision": None, "score": 80, "justification": "Both criteria demonstrated",
        "findings": [
            {"criterion_id": key, "status": "passed", "explanation": "Demonstrated",
             "evidence": [{"evidence_id": "current:service.py", "excerpt": excerpt}]}
            for key, excerpt in (("c1", "def route(): pass"), ("c2", "def error(): pass"))
        ],
        "strengths": [], "defects": [], "feedback": ["Review error handling"], "limitations": "Static evidence only",
        "artifact_selections": [{"category": "source_code", "evidence_id": "current:service.py"}],
    }
    return task, evidence, raw


def test_multi_criterion_artifact_selection_and_legacy_associations():
    task, evidence, raw = semantic_fixture()
    inventory = internship_evaluator.evidence_inventory(evidence)
    raw["artifact_selections"].extend([dict(raw["artifact_selections"][0]),
                                      {"category": "source_code", "evidence_id": "current:other.py"}])
    result = internship_evaluator.resolve_semantic_response(raw, task, evidence, inventory)
    assert len(result.artifacts) == 1 and result.artifacts[0].criterion_ids == ["c1", "c2"]
    assert result.artifacts[0].capabilities == ["Routes", "Errors"]
    task, evidence, raw = semantic_fixture()
    raw["findings"][0]["evidence"] = [{"path": "other.py", "excerpt": "other implementation"}]
    raw.pop("artifact_selections")
    raw["artifacts"] = [
        {"path": "service.py", "logical_path": "service.py", "category": "source_code",
         "criterion_id": key, "capabilities": ["Untrusted label"]} for key in ("c1", "c2")
    ]
    result = internship_evaluator.resolve_semantic_response(raw, task, evidence, inventory)
    assert len(result.artifacts) == 1 and result.artifacts[0].criterion_ids == ["c2"]
    assert result.artifacts[0].capabilities == ["Errors"]


@pytest.mark.parametrize("fault,expected", [
    ("missing", "Incomplete criteria"), ("conflicting", "duplicate"),
    ("wrong_source", "Invalid evidence reference"), ("wrong_excerpt", "excerpt must be copied"),
    ("unsupported_artifact", "must be cited by a passed criterion"),
    ("invalid_category", "category must be assigned"), ("missing_fields", "Field required"),
    ("invalid_enum", "Input should be"),
])
def test_semantic_response_contract_rejects_invalid_evidence(fault, expected):
    task, evidence, raw = semantic_fixture()
    if fault == "missing":
        raw["findings"].pop()
    elif fault == "conflicting":
        raw["findings"].append(raw["findings"][0] | {"status": "unmet"})
    elif fault == "wrong_source":
        raw["findings"][0]["evidence"][0]["evidence_id"] = "accepted:foreign"
    elif fault == "wrong_excerpt":
        raw["findings"][0]["evidence"][0]["excerpt"] = "invented"
    elif fault == "unsupported_artifact":
        raw["artifact_selections"][0]["evidence_id"] = "current:other.py"
    elif fault == "invalid_category":
        raw["artifact_selections"][0]["category"] = "unknown"
    elif fault == "missing_fields":
        raw["findings"][0].pop("explanation")
    else:
        raw["findings"][0]["status"] = "maybe"
    with pytest.raises(ValueError, match=expected):
        internship_evaluator.resolve_semantic_response(raw, task, evidence, internship_evaluator.evidence_inventory(evidence))


def test_mandatory_failure_never_registers_artifacts_and_duplicate_same_finding_is_safe():
    task, evidence, raw = semantic_fixture()
    raw["findings"][1]["status"] = "unmet"
    raw["findings"].append(dict(raw["findings"][0]))
    result = internship_evaluator.resolve_semantic_response(raw, task, evidence, internship_evaluator.evidence_inventory(evidence))
    assert len(result.findings) == 2 and result.artifacts == []
    assert internship_evaluator.validate_evaluation(result, task, evidence, False) == "CHANGES_REQUESTED"


def test_current_evidence_ids_preserve_exact_archive_path_spelling():
    task, evidence, raw = semantic_fixture()
    evidence[" service.py"] = evidence["service.py"]
    for finding in raw["findings"]:
        finding["evidence"][0]["evidence_id"] = "current: service.py"
    raw["artifact_selections"][0]["evidence_id"] = "current: service.py"
    result = internship_evaluator.resolve_semantic_response(raw, task, evidence, internship_evaluator.evidence_inventory(evidence))
    assert result.artifacts[0].path == " service.py"
    assert all(finding.evidence[0].path == " service.py" for finding in result.findings)


def bootstrap(client, headers, role):
    finalize_profile(client, headers, role)
    baseline = checked(client.post(BASE + "/prepare", headers=headers))
    baseline_path = BASE + "/" + baseline["id"]
    attempt = checked(client.post(baseline_path + "/start", headers=headers))
    if role in {"backend_developer", "mobile_app_developer"}:
        budgets = {"FOUNDATIONAL": 7, "APPLICATION": 4, "ANALYTICAL": 1}
        for question in attempt["questions"]:
            if role == "mobile_app_developer" or budgets[question["complexity"]] > 0:
                checked(client.put(baseline_path + "/answers/" + question["id"], headers=headers,
                                   json={"option_id": "A", "expected_saved_at": None}))
                budgets[question["complexity"]] -= 1
    checked(client.post(baseline_path + "/submit", headers=headers))
    blueprint = checked(client.post(ROOT + "/blueprints/prepare", headers=headers))
    workspace = checked(client.post(ROOT + "/blueprints/" + blueprint["id"] + "/confirm", headers=headers))
    path = ROOT + "/workspaces/" + workspace["id"]
    task = checked(client.get(path + "/task", headers=headers))
    task_path = path + "/task/" + task["task_id"]
    checked(client.post(task_path + "/start", headers=headers))
    return path, task_path, task


def test_fresh_student_technical_reviews_change_difficulty_and_next_task(api, postgres, monkeypatch):
    client, sessions = api
    headers, _ = account(client)
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    monkeypatch.setattr(internship_blueprint, "get_ai_service", lambda: BlueprintProvider(sessions))
    generator = AdaptiveProvider(sessions)
    generator.proposed = "INTERMEDIATE"
    monkeypatch.setattr(internship_task_generation, "get_ai_service", lambda: generator)
    monkeypatch.setattr(internship_evaluator, "get_ai_service", lambda: EvaluationProvider(sessions))
    path, task_path, task = bootstrap(client, headers, "frontend_developer")
    assert task["task"]["difficulty"] == "BEGINNER"
    state = task_path + "/submissions"

    def submit_and_evaluate(content):
        submission = checked(client.post(state + "/zip", headers=headers | {"Content-Type": "application/zip"},
                                         params={"request_id": str(uuid4())},
                                         content=zip_payload("README.md", content)))
        result = checked(client.post(state + "/" + submission["id"] + "/evaluate", headers=headers))
        return submission, result

    weak, result = submit_and_evaluate("Setup needs work.")
    assert result["outcome"] == "CHANGES_REQUESTED"
    assert checked(client.get(path + "/task", headers=headers))["task_id"] == task["task_id"]
    assert checked(client.get(path, headers=headers))["sprints"][0]["slots"][1]["status"] == "locked"
    with Session(postgres) as db, db.begin():
        record = db.scalar(select(InternshipEvaluation).where(InternshipEvaluation.submission_id == weak["id"]))
        record.completed_at = now() - timedelta(minutes=11)

    accepted, strong = submit_and_evaluate("Setup reproduced with troubleshooting.")
    assert strong["outcome"] == "APPROVED" and strong["evaluation"]["score"] == 87
    next_task = checked(client.post(path + "/task/prepare", headers=headers))
    assert next_task["sequence"] == 2 and next_task["task"]["difficulty"] == "INTERMEDIATE"
    assert next_task["adaptation"]["previous_difficulty"] == "BEGINNER"
    assert next_task["adaptation"]["proposed_difficulty"] == "INTERMEDIATE"
    assert next_task["adaptation"]["reason"].strip()
    assert checked(client.get(path + "/task", headers=headers)) == next_task
    count = len(generator.calls)
    assert checked(client.post(path + "/task/prepare", headers=headers)) == next_task
    assert len(generator.calls) == count
    with Session(postgres) as db:
        task_spec = db.get(InternshipTaskSpec, UUID(next_task["task_id"]))
        accepted_evaluation = db.scalar(select(InternshipEvaluation).where(InternshipEvaluation.submission_id == accepted["id"]))
        assert task_spec.adaptation["evaluation_id"] == str(accepted_evaluation.id)
        assert task_spec.adaptation["reason"] == next_task["adaptation"]["reason"]


@pytest.mark.parametrize("role", [
    "frontend_developer", "backend_developer", "full_stack_developer", "data_analyst", "mobile_app_developer",
])
def test_production_submission_workflow(api, postgres, monkeypatch, role):
    client, sessions = api
    headers, student = account(client)
    outsider, _ = account(client)
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    monkeypatch.setattr(internship_blueprint, "get_ai_service", lambda: BlueprintProvider(sessions))
    generator = AdaptiveProvider(sessions)
    proposed = {"backend_developer": "BEGINNER", "full_stack_developer": "BEGINNER", "mobile_app_developer": "EXPERT"}
    generator.proposed = proposed.get(role, "INTERMEDIATE")
    monkeypatch.setattr(internship_task_generation, "get_ai_service", lambda: generator)
    provider = EvaluationProvider(sessions)
    monkeypatch.setattr(internship_evaluator, "get_ai_service", lambda: provider)
    path, task_path, task = bootstrap(client, headers, role)
    state = task_path + "/submissions"
    checked(client.get(state, headers=outsider), 404)

    def submit(content, expected=200, request_id=None, filename="README.md"):
        request_id = request_id or uuid4()
        if task["task"]["submission_format"] == "document":
            previous = checked(client.get(state, headers=headers))["draft"]
            draft = checked(client.put(task_path + "/draft", headers=headers, json={
                "revision": previous["revision"], "document": content,
            }))
            checked(client.put(task_path + "/draft", headers=headers, json={
                "revision": previous["revision"], "document": "stale content",
            }), 409)
            assert checked(client.get(state, headers=headers))["draft"] == draft
            return checked(client.post(state + "/document", headers=headers, json={
                "request_id": str(request_id), "revision": draft["revision"],
            }), expected)
        return checked(client.post(state + "/zip", headers=headers | {"Content-Type": "application/zip"},
                                   params={"request_id": str(request_id)}, content=zip_payload(filename, content)), expected)

    def evaluate_sub(item, retry=False):
        return checked(client.post(state + "/" + item["id"] + "/evaluate", headers=headers, params={"retry": retry}))

    def backdate(item):
        with Session(postgres) as db, db.begin():
            record = db.scalar(select(InternshipEvaluation).where(InternshipEvaluation.submission_id == item["id"]))
            record.completed_at = now() - timedelta(minutes=11)

    if role == "frontend_developer":
        assert task["task"]["submission_format"] == "zip"
        request_id = uuid4()
        body = zip_payload("README.md", "Setup needs work.")
        def concurrent_submit(_):
            return checked(client.post(state + "/zip", headers=headers | {"Content-Type": "application/zip"},
                                       params={"request_id": str(request_id)}, content=body))
        with ThreadPoolExecutor(max_workers=2) as pool:
            first, replay = list(pool.map(concurrent_submit, range(2)))
        assert first["id"] == replay["id"]
        provider.authentication_failure = True
        failed = evaluate_sub(first)
        assert failed["status"] == "failed" and failed["failure_code"] == "provider_authentication_failed"
        assert failed["evaluation"] is None and failed["outcome"] is None
        assert checked(client.get(path + "/artifacts", headers=headers)) == []
        failure_state = checked(client.get(state, headers=headers))
        assert [item["id"] for item in failure_state["submissions"]] == [first["id"]]
        assert all(score is None for score in failure_state["scores"].values())
        assert checked(client.get(path, headers=headers))["sprints"][0]["slots"][1]["status"] == "locked"
        assert evaluate_sub(first) == failed and len(provider.calls) == 1
        provider.authentication_failure = False
        result = evaluate_sub(first, retry=True)
        assert result["outcome"] == "CHANGES_REQUESTED" and result["evaluation"]["score"] == 94
        submit("Setup needs work. Reproduced.".lower(), 409)
        backdate(first)
        unrelated = submit("unrelated")
        unrelated_result = evaluate_sub(unrelated)
        assert unrelated_result["outcome"] == "UNRELATED" and unrelated_result["evaluation"]["score"] is None
        backdate(unrelated)
        superficial = submit("superficial")
        assert evaluate_sub(superficial)["outcome"] == "SUPERFICIAL"
        backdate(superficial)
        final = submit("Setup reproduced with troubleshooting.")
    elif role == "data_analyst":
        final = submit("Setup reproduced.")
        first_submission = final
        condition = evaluate_sub(final)
        assert condition["outcome"] == "CONDITIONALLY_APPROVED"
        next_task = checked(client.post(path + "/task/prepare", headers=headers))
        pinned = next_task["dependencies"]
        backdate(final)
        failed_revision = submit("Setup still needs work.")
        assert evaluate_sub(failed_revision)["outcome"] == "CHANGES_REQUESTED"
        assert checked(client.get(path + "/artifacts", headers=headers))[0]["version"] == 1
        current_workspace = checked(client.get(path, headers=headers))
        assert current_workspace["sprints"][0]["slots"][0]["pending_improvements"]
        backdate(failed_revision)
        final = submit("Setup reproduced with troubleshooting.")
        assert evaluate_sub(final)["outcome"] == "APPROVED"
        assert checked(client.get(path + "/task", headers=headers))["dependencies"] == pinned
        with Session(postgres) as db:
            assert db.get(InternshipSubmission, UUID(first_submission["id"])).evidence == {"document": "Setup reproduced."}
    else:
        final = submit("Setup reproduced with troubleshooting.")
    if role == "backend_developer":
        provider.invalid_evidence = True
        malformed = evaluate_sub(final)
        assert malformed["status"] == "failed" and malformed["failure_code"] == "invalid_evaluation"
        assert len(provider.calls) == 2
        provider.invalid_evidence = False
        entered, release = Event(), Event()

        def block():
            entered.set()
            assert release.wait(timeout=15)

        provider.on_request = block
        with ThreadPoolExecutor(max_workers=2) as pool:
            inflight = pool.submit(evaluate_sub, final, True)
            assert entered.wait(timeout=15)
            try:
                duplicate = evaluate_sub(final, retry=True)
                assert duplicate["status"] == "evaluating"
            finally:
                release.set()
            assert inflight.result()["outcome"] == "APPROVED"
        provider.on_request = None
        assert len(provider.calls) == 3
    if role == "mobile_app_developer":
        workspace_id = UUID(path.rsplit("/", 1)[-1])

        def pause():
            with Session(postgres) as db, db.begin():
                db.get(InternshipWorkspace, workspace_id).status = "paused"

        provider.on_request = pause
        stale = evaluate_sub(final)
        assert stale["status"] == "failed" and stale["failure_code"] == "evaluation_context_changed"
        assert checked(client.get(path + "/artifacts", headers=headers)) == []
        provider.on_request = None
        with Session(postgres) as db, db.begin():
            db.get(InternshipWorkspace, workspace_id).status = "active"
        assert evaluate_sub(final, retry=True)["outcome"] == "APPROVED"
    if role == "full_stack_developer":
        workspace_id = UUID(path.rsplit("/", 1)[-1])
        with Session(postgres) as db:
            replacement = asyncio.run(generate_current(
                db, student, workspace_id, authorization=TaskCorrectionAuthorization(
                    authorization_id=uuid4(), task_id=UUID(task["task_id"]), issue="Clarify the local evidence requirements.",
                ),
            ))
        assert replacement.version == 2
        assert checked(client.get(state, headers=headers))["submissions"][0]["excluded"]
        blocked = checked(client.post(state + "/" + final["id"] + "/evaluate", headers=headers), 409)
        assert blocked["detail"]["code"] == "SUBMISSION_NO_LONGER_CURRENT"
        task_path = path + "/task/" + str(replacement.task_id)
        state = task_path + "/submissions"
        checked(client.post(task_path + "/start", headers=headers))
        final = submit("Setup reproduced with troubleshooting.")
    approved = evaluate_sub(final)
    assert approved["outcome"] == "APPROVED"
    assert evaluate_sub(final, retry=True) == approved
    assert checked(client.get(path + "/artifacts", headers=headers))
    assert checked(client.get(state, headers=headers))["scores"]["final_accepted"] == 87
    if role == "frontend_developer":
        generator.proposed = "EXPERT"
        call_count = len(generator.calls)
        excessive = checked(client.post(path + "/task/prepare", headers=headers))
        assert excessive["status"] == "generation_failed" and excessive["failure_code"] == "invalid_task"
        assert len(generator.calls) == call_count + 3
        generator.proposed = "INTERMEDIATE"
        generator.reject_verification = True
        failure = checked(client.post(path + "/task/retry", headers=headers))
        assert failure["status"] == "generation_failed" and failure["task"] is None
        assert checked(client.get(state, headers=headers))["scores"]["final_accepted"] == 87
        generator.reject_verification = False
        checked(client.post(path + "/task/retry", headers=headers))
    next_task = checked(client.post(path + "/task/prepare", headers=headers))
    assert next_task["sequence"] == 2 and next_task["task"]["difficulty"] == generator.proposed
    assert next_task["adaptation"]["previous_difficulty"] == task["task"]["difficulty"]
    assert generator.calls[-1]["adaptation"]["proposed_difficulty"] == generator.proposed
    if role == "frontend_developer":
        dependency = next(item for items in next_task["dependencies"].values() for item in items)
        # Rejected submissions increment the submission sequence only.
        assert final["version"] == 4 and dependency["version"] == 1
        with Session(postgres) as db:
            artifact = db.get(InternshipArtifactVersion, UUID(dependency["version_id"]))
            assert artifact.version == 1 and artifact.submission_id == UUID(final["id"])
            assert db.get(InternshipSubmission, UUID(first["id"])).evidence == {"README.md": "Setup needs work."}
            assert db.get(InternshipSubmission, artifact.submission_id).evidence == {
                "README.md": "Setup reproduced with troubleshooting.",
            }
        from contextlib import closing
        from fastapi.testclient import TestClient
        from app.main import app

        with closing(TestClient(app)) as reopened:
            restored = checked(reopened.get(state, headers=headers))
            assert [item["version"] for item in restored["submissions"]] == [4, 3, 2, 1]
            assert [item["outcome"] for item in restored["submissions"]] == [
                "APPROVED", "SUPERFICIAL", "UNRELATED", "CHANGES_REQUESTED",
            ]
            assert restored["scores"] == {"initial": 94, "latest": 87, "first_accepted": 87, "final_accepted": 87}
            assert checked(reopened.get(path + "/task", headers=headers))["dependencies"] == next_task["dependencies"]
            read = checked(reopened.get(path + "/artifacts/" + dependency["version_id"], headers=headers))
            assert read == {"path": "README.md", "version": 1, "content": "Setup reproduced with troubleshooting."}
    task = next_task
    task_path = path + "/task/" + task["task_id"]
    state = task_path + "/submissions"
    checked(client.post(task_path + "/start", headers=headers))
    second = submit("Setup reproduced with troubleshooting.\n" + "Distinct current evidence. " * 70,
                    filename="schema.sql" if role == "backend_developer" else "README.md")
    original_generate = provider.generate_json
    previous_calls = len(provider.calls)

    async def dependency_then_repair(prompt, system_prompt):
        output = await original_generate(prompt, system_prompt)
        request = provider.calls[-1]
        dependency = next(item for values in request["context"]["dependencies"].values() for item in values)
        assert dependency["source"] == "accepted_dependency"
        assert dependency["reference_id"] == "accepted:" + dependency["version_id"]
        assert dependency["artifact_id"] and dependency["version"] >= 1
        assert dependency["content_available"] and "Setup reproduced" in dependency["content"]
        current_path, current_content = next(iter(request["context"]["evidence"].items()))
        assert current_content != dependency["content"]
        assert request["schema"]["$defs"]["Reference"]["properties"]["evidence_id"]["enum"] == ["current:" + current_path]
        attempt = len(provider.calls) - previous_calls
        if attempt == 1:
            output["artifacts"][0]["path"] = output["artifacts"][0]["logical_path"] = dependency["reference_id"]
        else:
            if attempt == 2:
                assert "artifact_selections.0.evidence_id" in request["contract_diagnostic"]
            if role == "backend_developer" and attempt == 2:
                output["findings"][0]["evidence"] = [{"path": current_path, "excerpt": "invented " * 200}]
            else:
                output["findings"][0]["evidence"] = [{"path": current_path, "excerpt": current_content}]
        output["artifact_selections"] = [
            {"category": item["category"], "evidence_id": "current:" + item["path"]}
            for item in output.pop("artifacts")
        ]
        if attempt == 1:
            output["artifact_selections"][0]["evidence_id"] = dependency["reference_id"]
        else:
            output["artifact_selections"].append(dict(output["artifact_selections"][0]))
        for finding in output["findings"]:
            for reference in finding["evidence"]:
                reference["evidence_id"] = "current:" + reference.pop("path")
        return output

    monkeypatch.setattr(provider, "generate_json", dependency_then_repair)
    result = evaluate_sub(second)
    if role == "backend_developer":
        assert result["status"] == "failed" and result["failure_code"] == "invalid_evaluation"
        assert result["evaluation"] is None and result["outcome"] is None
        pending = checked(client.get(state, headers=headers))
        assert pending["scores"]["initial"] is None and pending["cooldown_until"] is None
        assert len(pending["submissions"]) == 1
        assert pending["submissions"][0]["id"] == second["id"]
        assert pending["submissions"][0]["version"] == second["version"]
        result = evaluate_sub(second, retry=True)
    assert result["status"] == "completed" and result["outcome"] == "APPROVED"
    assert len(provider.calls) == previous_calls + (3 if role == "backend_developer" else 2)
    assert len(result["evaluation"]["findings"][0]["evidence"]) >= 2
    assert all(len(item["excerpt"]) <= 1200 for item in result["evaluation"]["findings"][0]["evidence"])
    assert len(result["evaluation"]["artifacts"]) == 1
    assert set(result["evaluation"]["artifacts"][0]["criterion_ids"]) == {
        finding["criterion_id"] for finding in result["evaluation"]["findings"] if finding["status"] == "passed"
    }
    if role == "backend_developer":
        requests = []

        def transport(request):
            requests.append(json.loads(request.content))
            if len(requests) == 1:
                return httpx.Response(503, json={"error": {"status": "UNAVAILABLE"}})
            return httpx.Response(200, json={"candidates": [{"content": {"parts": [
                {"text": json.dumps(result["evaluation"])},
            ]}}]})

        gemini = GeminiAIService("fixture", "gemini-3.5-flash-lite")
        test_client = httpx.AsyncClient(transport=httpx.MockTransport(transport), trust_env=False)
        with monkeypatch.context() as isolated:
            isolated.setattr(httpx, "AsyncClient", lambda **kwargs: test_client)
            isolated.setattr(gemini, "OVERLOAD_RETRY_DELAYS_SECONDS", (0, 0))
            isolated.setattr(internship_evaluator, "get_ai_service", lambda: gemini)
            evaluated, outcome, _ = asyncio.run(internship_evaluator.evaluate(
                GeneratedTask.model_validate(provider.calls[-1]["context"]["task"]), provider.calls[-1]["context"],
            ))
        assert outcome == "APPROVED" and evaluated.score == result["evaluation"]["score"]
        assert len(requests) == 2 and requests[0] == requests[1]
        monkeypatch.setattr(provider, "generate_json", original_generate)
        source_versions = []
        for sequence in (3, 4, 5):
            task = checked(client.post(path + "/task/prepare", headers=headers))
            assert task["sequence"] == sequence
            task_path = path + "/task/" + task["task_id"]
            state = task_path + "/submissions"
            checked(client.post(task_path + "/start", headers=headers))
            content = ("Setup reproduced.\nInitial implementation." if sequence == 4 else
                       "Setup reproduced with troubleshooting.\nUpdated implementation.")
            submitted = submit(content, filename="service.py")
            if sequence == 3:
                apply = internship_submissions.apply_evaluation

                def fail_after_publication(*args, **kwargs):
                    apply(*args, **kwargs)
                    raise SQLAlchemyError("synthetic persistence failure")

                before = checked(client.get(path + "/artifacts", headers=headers))
                with monkeypatch.context() as isolated:
                    isolated.setattr(internship_submissions, "apply_evaluation", fail_after_publication)
                    failed = evaluate_sub(submitted)
                assert failed["status"] == "failed" and failed["failure_code"] == "evaluation_publication_blocked"
                assert failed["evaluation"] is None and failed["outcome"] is None
                assert checked(client.get(path + "/artifacts", headers=headers)) == before
                assert checked(client.get(state, headers=headers))["scores"]["initial"] is None
                evaluated = evaluate_sub(submitted, retry=True)
            else:
                evaluated = evaluate_sub(submitted)
            if sequence == 4:
                assert evaluated["outcome"] == "CONDITIONALLY_APPROVED"
                source_versions.append(next(item for item in checked(client.get(path + "/artifacts", headers=headers))
                                            if item["category"] == "source_code" and item["logical_path"] == "service.py"))
                backdate(submitted)
                submitted = submit("Setup reproduced with troubleshooting.\nUpdated implementation.", filename="service.py")
                evaluated = evaluate_sub(submitted)
            assert evaluated["outcome"] == "APPROVED"
            assert evaluate_sub(submitted, retry=True) == evaluated
            if sequence >= 4:
                source_versions.append(next(item for item in checked(client.get(path + "/artifacts", headers=headers))
                                            if item["category"] == "source_code" and item["logical_path"] == "service.py"))
        assert source_versions[1]["version"] == source_versions[0]["version"] + 1
        assert source_versions[2]["version_id"] == source_versions[1]["version_id"]
        from app.services.internship_artifacts import resolve_dependencies
        from app.services.internship_framework import Dependency

        with Session(postgres) as db:
            reused = resolve_dependencies(db, UUID(path.rsplit("/", 1)[-1]),
                                          (Dependency(task["framework_slot_id"], "source_code"),))
            assert reused[task["framework_slot_id"]][0].version_id == UUID(source_versions[2]["version_id"])


@pytest.mark.parametrize("scores,initial_defects,remaining_defects", [
    ((100, 100), [], []),
    ((75, 100), ["Transaction handling was incomplete."], []),
    ((70, 70), [], []),
    ((55, 65), ["Rollback was missing."], ["Retry still corrupts state."]),
    ((None, None), [], []),
    ((100, 100), [], ["Accepted work does not demonstrate concurrent requests."]),
], ids=["sustained", "inconsistent", "adequate", "deficiencies", "insufficient", "scope-limited"])
def test_practical_history_preserves_qualitative_evidence(scores, initial_defects, remaining_defects):
    spec = SimpleNamespace(content={
        "objective": "Implement the fixed persistence workflow.", "difficulty": "INTERMEDIATE",
        "criteria": [{"id": "rollback", "classification": "mandatory"}],
        "competency_ids": ["TC01"], "skill_ids": ["database"],
    }, adaptation=None)
    rows = []
    for sequence in (1, 2):
        slot = SimpleNamespace(sequence=sequence, framework_slot_id=f"task-{sequence}")
        for index, (score, defects) in enumerate(zip(scores, (initial_defects, remaining_defects))):
            evaluation = SimpleNamespace(
                id=f"eval-{sequence}-{index}", outcome="APPROVED" if index else "CHANGES_REQUESTED",
                result={"score": score, "strengths": ["Clear session ownership."], "defects": defects,
                        "findings": [{"criterion_id": "rollback", "status": "passed" if not defects else "failed"}]},
            )
            rows.append((slot, spec, evaluation))
    db = SimpleNamespace(execute=lambda _: rows)
    history = _practical_adaptation_history(db, uuid4(), 3)
    if scores[1] is None:
        assert history == []
    else:
        assert [item["slot_id"] for item in history] == ["task-1", "task-2"]
        assert all((item["initial_score"], item["accepted_score"]) == scores for item in history)
        assert all(item["initial_defects"] == initial_defects and item["remaining_defects"] == remaining_defects for item in history)
        assert all(item["academic_attempts"] == 2 and item["assigned_competencies"] == ["TC01"] for item in history)
