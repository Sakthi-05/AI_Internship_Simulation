"""Disposable API checkpoint preparation. All preparation traffic is offline."""

import json
from contextlib import contextmanager
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import MetaData, select, text
from sqlalchemy.orm import Session

from app.models import InternshipFinal, InternshipWorkspace, InternshipArtifactVersion, InternshipEvaluation, InternshipTaskSpec, InternshipSubmission, WorkplaceEvidence, WorkplaceEvent
from app.services import baseline_generation, internship_blueprint, internship_evaluator
from app.services import internship_task_generation, internship_workplace_ai
from app.services.internship_workplace_events import PLANS
from phase5_integrated_runner import StopVerification, VerificationBudget, production_dispatch, verify_database
from app.services.ai.ai_service import GeminiAIService
from test_baseline_generation import Provider
from test_internship_blueprints import BlueprintProvider
from test_internship_defence import DefenceProvider
from test_internship_submissions import AdaptiveProvider, EvaluationProvider, bootstrap, zip_payload
from test_internship_workplace import WorkplaceProvider
from test_technical_onboarding import account, api, checked, postgres


def deny_http(*args, **kwargs):
    raise StopVerification("external transport is disabled in offline checkpoint preparation")


class ScheduledLightProvider(WorkplaceProvider):
    mode = "written"

    def __init__(self):
        super().__init__()
        self.mode = "written"

    async def generate_json(self, prompt, system_prompt):
        result = await super().generate_json(prompt, system_prompt)
        request = json.loads(prompt)
        if request["schema"]["title"] == "OptionalEvent":
            plan = request["context"]["opportunity_plan"]
            if plan["opportunity_id"] == "s2:light":
                result["event"].update(
                    event_type="manager_progress_enquiry",
                    description="The local release checklist needs an API setup status.",
                    action="Identify the validation already completed, the next check and its blocker.",
                )
        return result


def submit_written(client, events_url, headers, event, passage):
    event_path = events_url + "/" + event["id"]
    checked(client.post(event_path + "/acknowledge", headers=headers))
    response = checked(client.post(event_path + "/responses/text", headers=headers, json={
        "request_id": str(uuid4()), "text": passage,
    }))
    return checked(client.post(event_path + "/responses/" + response["id"] + "/evaluate", headers=headers))


def start_workspace(api, monkeypatch, role):
    client, sessions = api
    monkeypatch.setattr(httpx.AsyncClient, "send", deny_http)
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    monkeypatch.setattr(internship_blueprint, "get_ai_service", lambda: BlueprintProvider(sessions))
    adaptive = AdaptiveProvider(sessions)
    monkeypatch.setattr(internship_task_generation, "get_ai_service", lambda: adaptive)
    monkeypatch.setattr(internship_evaluator, "get_ai_service", EvaluationProvider)
    headers, student = account(client)
    path, _, task = bootstrap(client, headers, role)
    return client, sessions, headers, student, path, task


def accept_core(client, headers, path, task):
    url = path + "/task/" + task["task_id"]
    sequence = task["sequence"]
    content = (f"Task {sequence} setup reproduced with troubleshooting. "
               "Compare the test fixture with the requirements before running local validation.")
    if task["task"]["submission_format"] == "zip":
        submission = checked(client.post(
            url + "/submissions/zip", headers=headers | {"Content-Type": "application/zip"},
            params={"request_id": str(uuid4())}, content=zip_payload("README.md", content),
        ))
    else:
        draft = checked(client.put(url + "/draft", headers=headers, json={"revision": 0, "document": content}))
        submission = checked(client.post(url + "/submissions/document", headers=headers, json={
            "request_id": str(uuid4()), "revision": draft["revision"],
        }))
    result = checked(client.post(url + "/submissions/" + submission["id"] + "/evaluate", headers=headers))
    assert result["outcome"] == "APPROVED"


def next_task(client, path, headers):
    task = checked(client.post(path + "/task/prepare", headers=headers))
    checked(client.post(path + "/task/" + task["task_id"] + "/start", headers=headers))
    return task


class TerminalDefenceProvider(DefenceProvider):
    async def generate_json(self, prompt, system_prompt):
        request = json.loads(prompt)
        if request["schema"]["title"] != "CompetencyJudgments" or not self.final_coverage:
            return await super().generate_json(prompt, system_prompt)
        rows = []
        for key, job in request["context"]["jobs"].items():
            if not job.get("fact_contract"):
                rows.append({"job_id": key, "strength": "Adequate", "score": 65,
                             "justification": "The recorded evidence was reviewed.", "strengths": [],
                             "gaps": [], "recommendations": [], "evidence_refs": job["evidence_refs"][:2]})
                continue
            facts = [fact_id for fact_id, fact in job["facts"].items() if fact["assessment_eligible"]]
            band = next((band for band in job["eligible_bands"] if band["band"] == "Developing"), None)
            rows.append({"job_id": key, "band_choice": band["choice"] if band else None,
                         "position": 5 if band else None, "fact_ids": facts if band else [],
                         "indicators": [{"fact_id": fact_id, "indicator": job["fact_indicator_options"][fact_id][0]}
                                        for fact_id in facts] if band else []})
        return {"judgments": rows}


def review_sprint(client, path, headers, sessions, monkeypatch, number, terminal=False, budget=None):
    provider = TerminalDefenceProvider(sessions)
    provider.keyed_competencies = True
    monkeypatch.setattr(internship_workplace_ai, "get_ai_service", lambda: provider)
    provider.final_coverage = terminal
    path += f"/sprints/{number}/defence"
    assert checked(client.post(path + "/prepare", headers=headers))["status"] == "ready"
    started = checked(client.post(path + "/start", headers=headers))
    revision = 0
    for item in started["questions"]:
        answer = (
            "I compared an occupied room and an empty room. The expected output lists "
            "only the empty room; duplicate identifiers must be rejected before aggregation."
        )
        saved = checked(client.put(path + "/answers/" + item["id"], headers=headers,
                                   json={"revision": revision, "answer": answer}))
        revision = saved["answer_revision"]
    checked(client.post(path + "/submit", headers=headers, json={"revision": revision}))
    if terminal:
        with production_stage(budget, monkeypatch, provider, "B3.competencies", "B3.satisfaction", "B3.defence"):
            reviewed = checked(client.post(path + "/evaluate", headers=headers))
        budget.publication("B3.defence", reviewed["status"], reviewed["id"])
    else:
        reviewed = checked(client.post(path + "/evaluate", headers=headers))
    assert reviewed["status"] == "reviewed", reviewed.get("failure_code")
    return reviewed


@contextmanager
def production_stage(budget, monkeypatch, fixture, *stages):
    async def respond(request):
        data = json.loads(request.content)
        prompt = data["contents"][-1]["parts"][0]["text"]
        system = data.get("systemInstruction", {}).get("parts", [{}])[0].get("text")
        if system is None:
            system = data["contents"][0]["parts"][0]["text"]
        result = await fixture.generate_json(prompt, system)
        return httpx.Response(200, request=request, json={
            "candidates": [{"content": {"parts": [{"text": json.dumps(result)}]}}],
        })

    provider = GeminiAIService("offline-placeholder", "gemini-3.5-flash-lite")
    with monkeypatch.context() as isolated:
        isolated.setattr(internship_workplace_ai, "get_ai_service", lambda: provider)
        with production_dispatch(budget, isolated, respond) as operation, operation(*stages):
            yield


def existing_rows(engine):
    from hashlib import sha256

    metadata = MetaData()
    metadata.reflect(bind=engine)
    with engine.connect() as conn:
        return {
            table.name: {
                tuple(row._mapping[key] for key in table.primary_key.columns):
                sha256(repr(tuple(row)).encode()).hexdigest()
                for row in conn.execute(select(table))
            }
            for table in metadata.tables.values() if table.primary_key.columns
        }


def test_integrated_checkpoints(api, postgres, monkeypatch, tmp_path):
    before = existing_rows(postgres)
    journal = tmp_path / "integrated-verification.json"
    budget = VerificationBudget(journal=journal)
    backend_path = scheduled_boundary(api, postgres, monkeypatch, "backend_developer", budget)
    before_analyst = existing_rows(postgres)
    scheduled_boundary(api, postgres, monkeypatch, "data_analyst", budget, foreign_path=backend_path)
    assert budget.next_stage() is None
    assert len(budget.calls) == budget.attempts() == 13
    assert sum(call["repair"] for call in budget.calls) == 1
    assert json.loads(journal.read_text())["calls"] == budget.calls
    assert {"A1.review", "A2.evaluate", "A3.review", "A4.evaluate", "B1.review",
            "B2.evaluate", "B3.defence", "B4.synthesis"} <= {item["stage"] for item in budget.outcomes}
    after = existing_rows(postgres)
    workspace_table = InternshipWorkspace.__tablename__
    assert len(after[workspace_table].keys() - before[workspace_table].keys()) == 2
    for checkpoint in (before, before_analyst):
        for table, rows in checkpoint.items():
            assert {key: after[table].get(key) for key in rows} == rows, table


def scheduled_boundary(api, postgres, monkeypatch, role, budget, foreign_path=None, change_faults=()):
    with postgres.connect() as conn:
        database = conn.execute(text("select current_database(), current_user, inet_server_port()")).one()
        verify_database(postgres.url, tuple(database))
    client, sessions, headers, _, path, task = start_workspace(api, monkeypatch, role)
    if foreign_path:
        assert client.post(foreign_path + "/workplace/events/prepare", headers=headers).status_code == 404
        assert client.post(foreign_path + "/final", headers=headers).status_code == 404
    events_url = path + "/workplace/events"
    before = checked(client.get(events_url, headers=headers))
    assert {row["opportunity_plan"]["opportunity_id"] for row in before["events"]} == {
        f"s{sprint}:{category}" for sprint, categories in PLANS.items() for category in categories
    }
    assert [len(PLANS[sprint]) for sprint in range(1, 5)] == [1, 2, 2, 1]
    accept_core(client, headers, path, task)
    workplace = WorkplaceProvider()
    monkeypatch.setattr(internship_workplace_ai, "get_ai_service", lambda: workplace)
    assert checked(client.get(events_url, headers=headers))["eligible"]
    if role == "data_analyst":
        assert not workplace.calls
        provider = ScheduledLightProvider()
        monkeypatch.setattr(internship_workplace_ai, "get_ai_service", lambda: provider)
        with production_stage(budget, monkeypatch, provider, "B1.generate"):
            event = checked(client.post(events_url + "/prepare", headers=headers))
        assert event["status"] == "delivered"
        budget.local_verification("B1.review", "APPROVED")
        budget.publication("B1.generate", event["status"], event["id"])
        passage = ("The local setup notes cover input validation. I will verify that rows with blank "
                   "room identifiers are rejected before sharing the cleaned availability summary.")
        if hasattr(budget, "review_input"):
            passage = budget.review_input("B2", event)
        with production_stage(budget, monkeypatch, provider, "B2.evaluate"):
            accepted = submit_written(client, events_url, headers, event, passage)
        assert accepted["evaluation"]["verdict"] == "ACCEPTED"
        budget.publication("B2.evaluate", "ACCEPTED", accepted["id"])
        with Session(postgres) as db:
            observation = db.scalar(select(WorkplaceEvidence).where(
                WorkplaceEvidence.source_id == UUID(accepted["id"]),
            ))
            assert observation.dimension == "communication"
            assert observation.behaviour["excerpt"] in passage and observation.behaviour["excerpt"]
        if not hasattr(budget, "review_input"):
            assert [call["schema"]["title"] for call in provider.calls] == ["OptionalEvent", "ResponseEvaluation"]
        finish_terminal(client, sessions, headers, path, monkeypatch, budget, postgres)
        return

    workplace = TerminalWorkplaceProvider("backend_developer")
    monkeypatch.setattr(internship_workplace_ai, "get_ai_service", lambda: workplace)
    light = checked(client.post(events_url + "/prepare", headers=headers))
    assert submit_written(client, events_url, headers, light, PASSAGES["s1:light"])["evaluation"]["verdict"] == "ACCEPTED"
    for _ in range(4):
        accept_core(client, headers, path, next_task(client, path, headers))
    review_sprint(client, path, headers, sessions, monkeypatch, 1)
    assert checked(client.get(path, headers=headers))["sprints"][1]["status"] == "active"
    monkeypatch.setattr(internship_workplace_ai, "get_ai_service", lambda: workplace)
    accept_core(client, headers, path, next_task(client, path, headers))
    workplace = TerminalWorkplaceProvider("backend_developer")
    monkeypatch.setattr(internship_workplace_ai, "get_ai_service", lambda: workplace)
    light = checked(client.post(events_url + "/prepare", headers=headers))
    assert light["status"] == "delivered", light.get("failure_code")
    assert submit_written(
        client, events_url, headers, light,
        PASSAGES["s2:light"],
    )["evaluation"]["verdict"] == "ACCEPTED"
    accept_core(client, headers, path, next_task(client, path, headers))
    workspace_id = UUID(path.rsplit("/", 1)[1])
    with Session(postgres) as db:
        reserved = db.scalar(select(WorkplaceEvent).where(
            WorkplaceEvent.workspace_id == workspace_id, WorkplaceEvent.schedule_key == "s2:substantial",
        ))
        assert reserved.status == "reserved" and reserved.delivered_at is None
        assert db.scalars(select(InternshipArtifactVersion).where(
            InternshipArtifactVersion.workspace_id == workspace_id,
        )).first()
    assert checked(client.get(events_url, headers=headers))["eligible"]

    workplace.change_faults = iter(change_faults)
    with production_stage(budget, monkeypatch, workplace, "A1.generate", "A1.review"):
        change = checked(client.post(events_url + "/prepare", headers=headers))
    if change_faults:
        generated = [call for call in workplace.calls if call["context"].get("opportunity_plan", {}).get("opportunity_id")
                     == "s2:substantial" and call["schema"]["title"] == "OptionalEvent"]
        assert len(generated) == 2
        first_context = generated[0]["context"]
        target = next(iter(first_context["change_options"]))
        assert first_context["change_options"][target]["formats"] == ["zip"]
        correction = generated[1]["context"]["correction"]
        assert correction == {
            "code": "event_change_target_invalid", "reason": "incompatible_submission_format",
            "field": "change.format", "constraint": "Use a permitted format for the selected artifact path.",
            "permitted": ["zip"],
        }
        if len(change_faults) == 2:
            assert change["status"] == "failed" and change["failure_code"] == "event_change_target_invalid"
            assert change["specification"] is None and change["delivered_at"] is None
            assert [call["stage"] for call in budget.calls] == ["A1.generate", "A1.generate"]
            with Session(postgres) as db:
                persisted = db.get(WorkplaceEvent, UUID(change["id"]))
                assert [item["validation"]["field"] for item in persisted.operations[-1]["attempts"]] == [
                    "change.format", "change.target_version_id",
                ]
                assert persisted.operations[-1]["attempts"][1]["validation"]["permitted"] == [target]
            return path
        assert [call["stage"] for call in budget.calls] == ["A1.generate", "A1.generate", "A1.review"]
    assert change["status"] == "delivered", (change.get("failure_code"), [call["schema"]["title"] for call in workplace.calls])
    assert change["specification"]["mode"] == "technical_change", "A1 did not produce a requirement change"
    budget.publication("A1.review", change["status"], change["id"])
    spec = change["specification"]["change"]
    target_id = UUID(spec["target_version_id"])
    target_path = spec["canonical"]["target_path"]
    if not hasattr(budget, "review_input"):
        assert target_path == "README.md", target_path
    with Session(postgres) as db:
        original = db.get(InternshipArtifactVersion, target_id)
        original_source = db.get(InternshipSubmission, original.submission_id).evidence[target_path]
        initial = (
            original.id, original.version, original.content_hash, original.specification_id,
            db.get(InternshipTaskSpec, original.specification_id).content,
            original.evaluation_id, db.get(InternshipEvaluation, original.evaluation_id).result,
        )
    event_path = events_url + "/" + change["id"]
    checked(client.post(event_path + "/acknowledge", headers=headers))
    revised_source = original_source + (
        "\n\nTo verify availability locally, add one occupied room and one empty room, then "
        "request availability and check that only the empty room is listed. Use both records in the same fixture "
        "rather than checking only an empty room, which would miss a regression that includes occupied rooms."
    )
    if hasattr(budget, "review_input"):
        revised_source = budget.review_input("A2", change, original_source=original_source)
    response = checked(client.post(
        event_path + "/responses/zip", headers=headers | {"Content-Type": "application/zip"},
        params={"request_id": str(uuid4())}, content=zip_payload(target_path, revised_source),
    ))
    with production_stage(budget, monkeypatch, workplace, "A2.evaluate"):
        evaluation = checked(client.post(event_path + "/responses/" + response["id"] + "/evaluate", headers=headers))
    assert evaluation["evaluation"]["verdict"] == "ACCEPTED", evaluation
    budget.publication("A2.evaluate", "ACCEPTED", response["id"])
    if not hasattr(budget, "review_input"):
        assert any(call["schema"]["title"] == "BlueprintReview" for call in workplace.calls)
    with Session(postgres) as db:
        original = db.get(InternshipArtifactVersion, target_id)
        assert (original.id, original.version, original.content_hash, original.specification_id,
                db.get(InternshipTaskSpec, original.specification_id).content,
                original.evaluation_id, db.get(InternshipEvaluation, original.evaluation_id).result) == initial
        revised = db.scalar(select(InternshipArtifactVersion).where(
            InternshipArtifactVersion.workplace_response_id == UUID(response["id"]),
        ))
        assert revised.version == original.version + 1 and revised.content_hash != original.content_hash
        observation = db.scalar(select(WorkplaceEvidence).where(
            WorkplaceEvidence.source_id == UUID(response["id"]), WorkplaceEvidence.dimension == "adaptability",
        ))
        assert observation.behaviour["opportunity_id"] and observation.behaviour["excerpt"]

    finish_terminal(client, sessions, headers, path, monkeypatch, budget, postgres, backend=True)
    with Session(postgres) as db:
        retained = db.get(InternshipArtifactVersion, revised.id)
        assert retained.content_hash == revised.content_hash
        assert db.get(WorkplaceEvidence, observation.id).behaviour == observation.behaviour
    return path


PASSAGES = {
    "s1:light": "The room summary excludes occupied rooms. QA can compare it with the local fixture containing one empty room.",
    "s2:light": "I will reject blank room IDs before recalculating totals. I scheduled the fixture check first and will report any data blocker before the handoff.",
    "s2:substantial": "I adapted the validation plan to isolate blank IDs. I chose rejection over replacement because filling them can merge unrelated room records.",
    "s3:light": "QA: please verify the blank-ID rejection against fixture row three. I own the cleanup and need your comparison before publishing totals.",
    "s3:substantial": "Peer: use the revised room-ID fixture and compare the empty-room count. I own the validation change and moved the count check after deduplication.",
    "s4:substantial": "I will validate room IDs before report totals. The QA handoff comes first; I chose rejection over inferred IDs because the merge risk affects the final count.",
}
OBSERVATIONS = {
    "s1:light": ["communication"],
    "s2:light": ["communication", "time_management"],
    "s2:substantial": ["adaptability", "professional_judgment"],
    "s3:light": ["collaboration", "communication"],
    "s3:substantial": ["collaboration", "adaptability"],
    "s4:substantial": ["professional_judgment", "time_management"],
}


class TerminalWorkplaceProvider(ScheduledLightProvider):
    def __init__(self, role):
        super().__init__()
        self.role = role
        self.active_key = None
        self.change_faults = iter(())

    async def generate_json(self, prompt, system_prompt):
        request = json.loads(prompt)
        context = request["context"]
        title = request["schema"]["title"]
        key = (context.get("opportunity_plan") or {}).get("opportunity_id")
        if title == "OptionalEvent" and context.get("recovery_target") == "collaboration":
            self.active_key = "s3:light"
            self.calls.append(request)
            return {"event": {
                "event_type": "team_dependency_update", "agent_id": "technical_lead", "mode": "written",
                "description": "QA needs a specific handoff for the room ID validation fixture.",
                "justification": "The published total depends on the agreed room identifier checks.",
                "action": "Coordinate the fixture comparison with QA and state the ownership boundary.",
                "references": [next(iter(context["requirements"]))], "effort_hours": 0.25,
                "acknowledgement_hours": 24, "resolution_policy": "before_sprint_review", "change": None,
            }}
        if title == "OptionalEvent" and key in OBSERVATIONS:
            self.active_key = key
            if key == "s3:light" and self.role == "backend_developer":
                self.calls.append(request)
                return {"event": None}
            if key in {"s2:substantial", "s3:substantial", "s4:substantial"} and not (
                key == "s2:substantial" and self.role == "backend_developer"
            ):
                self.calls.append(request)
                return {"event": {
                    "event_type": "team_dependency_update" if key == "s3:substantial" else "technical_decision_request",
                    "agent_id": "technical_lead",
                    "mode": "written" if key == "s3:substantial" else "decision",
                    "description": "The room-availability report needs a validation handoff before publication.",
                    "justification": "Blank room identifiers may corrupt the availability summary.",
                    "action": "Explain the validation sequence and how QA can reproduce the agreed check.",
                    "references": [next(iter(context["requirements"]))],
                    "effort_hours": 0.25, "acknowledgement_hours": 24,
                    "resolution_policy": "before_sprint_review", "change": None,
                }}
        result = await super().generate_json(prompt, system_prompt)
        if title == "OptionalEvent" and key == "s2:substantial" and self.role == "backend_developer":
            change = result["event"]["change"]
            fault = next(self.change_faults, None)
            if fault == "format":
                change["format"] = "document"
            elif fault == "target":
                change["target_version_id"] = str(UUID(int=999))
            else:
                for criterion in change["criteria"]:
                    criterion.pop("id")
                result["event"]["references"] = [ref for ref in result["event"]["references"] if not ref.startswith("artifact:")]
        if title == "OptionalEvent" and key == "s3:light":
            result["event"]["event_type"] = "team_dependency_update"
        if title == "ResponseEvaluation" and self.active_key in OBSERVATIONS:
            template = result["observations"][0]
            result["observations"] = [
                template | {"dimension": dimension} for dimension in ([context["recovery_target"]] if context.get("recovery_target") else OBSERVATIONS[self.active_key])
            ]
        return result


def finish_terminal(client, sessions, headers, path, monkeypatch, budget, postgres, backend=False):
    provider = TerminalWorkplaceProvider("backend_developer" if backend else "data_analyst")
    events_url = path + "/workplace/events"
    for sprint in range(2 if backend else 1, 5):
        start = 3 if backend and sprint == 2 else 2 if sprint == 1 else 1
        monkeypatch.setattr(internship_workplace_ai, "get_ai_service", lambda: provider)
        for number in range(start, 6):
            task = next_task(client, path, headers)
            accept_core(client, headers, path, task)
            category = "light" if number == 1 else "substantial"
            if number not in (1, 2) or category not in PLANS[sprint]:
                continue
            key = f"s{sprint}:{category}"
            event = checked(client.post(events_url + "/prepare", headers=headers))
            assert event["status"] in {"delivered", "skipped"}, (key, event.get("failure_code"))
            if event["status"] == "delivered":
                assert submit_written(client, events_url, headers, event, PASSAGES[key])["evaluation"]["verdict"] == "ACCEPTED"
        if sprint == 4 and backend:
            recovery = checked(client.get(events_url, headers=headers))["recovery"]
            assert recovery["eligible"] and recovery["missing"] == ["collaboration"], recovery
            assert recovery["next_key"] == "recovery:collaboration:1"
            with production_stage(budget, monkeypatch, provider, "A3.generate", "A3.review"):
                event = checked(client.post(events_url + "/prepare", headers=headers))
            assert event["status"] == "delivered" and event["recovery_target"] == "collaboration"
            budget.publication("A3.review", event["status"], event["id"])
            passage = budget.review_input("A4", event) if hasattr(budget, "review_input") else PASSAGES["s3:light"]
            with production_stage(budget, monkeypatch, provider, "A4.evaluate"):
                accepted = submit_written(client, events_url, headers, event, passage)
            assert accepted["evaluation"]["verdict"] == "ACCEPTED"
            budget.publication("A4.evaluate", "ACCEPTED", accepted["id"])
            assert checked(client.get(path, headers=headers))["status"] == "sprint_review"
            return
        reviewed = review_sprint(client, path, headers, sessions, monkeypatch, sprint, terminal=sprint == 4, budget=budget)
    assert all(reviewed["assessment"]["coverage"][key]["evidence_sufficient"]
               for key in ("communication", "collaboration", "professional_judgment", "adaptability", "time_management"))
    if hasattr(budget, "review_input"):
        budget.capture("B3.defence", reviewed["assessment"])
    else:
        assert reviewed["assessment"]["satisfaction"]["category"] == "Neutral"
    assert len(reviewed["answers"]) == 5 and reviewed["answer_revision"] == 5
    from app.services.internship_workplace_behaviour import meaningful
    from app.models import WorkplaceResponse

    with Session(postgres) as db:
        rows = db.scalars(select(WorkplaceEvidence).where(
            WorkplaceEvidence.workspace_id == UUID(path.rsplit("/", 1)[1]),
        ))
        independent = {}
        for observation in rows:
            behaviour = observation.behaviour
            if not meaningful(behaviour):
                continue
            response = db.get(WorkplaceResponse, observation.source_id)
            assert behaviour["excerpt"] in response.evidence[behaviour["path"]]
            assert behaviour["opportunity_id"] == str(response.event_id)
            independent.setdefault(observation.dimension, set()).add(response.event_id)
        assert len(independent) == 5 and all(len(identities) >= 2 for identities in independent.values())
    assert checked(client.get(path + "/final", headers=headers))["status"] == "ready"
    final_provider = TerminalDefenceProvider(sessions)
    from datetime import timedelta
    from app.services import internship_final

    if hasattr(budget, "review_input"):
        with production_stage(budget, monkeypatch, final_provider, "B4.synthesis"):
            result = checked(client.post(path + "/final", headers=headers))
    else:
        original_view = internship_final._view

        def interrupt_publication(db, row=None, **kwargs):
            if row and row.status == "completed":
                db.flush()
                raise RuntimeError("offline publication interruption")
            return original_view(db, row, **kwargs)

        with monkeypatch.context() as interrupted:
            interrupted.setattr(internship_final, "_view", interrupt_publication)
            with production_stage(budget, interrupted, final_provider, "B4.synthesis"):
                with pytest.raises(RuntimeError, match="offline publication interruption"):
                    client.post(path + "/final", headers=headers)
        with Session(postgres) as db:
            pending = db.scalar(select(InternshipFinal).where(
                InternshipFinal.workspace_id == UUID(path.rsplit("/", 1)[1]),
            ))
            assert pending.status == "pending" and pending.synthesis and not pending.pdf
            assert pending.report_data is None and pending.completed_at is None
            pending_id, expiry = str(pending.id), pending.lease_until
        with production_stage(budget, monkeypatch, final_provider):
            assert checked(client.post(path + "/final", headers=headers))["status"] == "pending"
            with monkeypatch.context() as clock:
                clock.setattr(internship_workplace_ai, "now", lambda: expiry + timedelta(seconds=1))
                result = checked(client.post(path + "/final", headers=headers))
        assert result["id"] == pending_id
    budget.publication("B4.synthesis", result["status"], result["id"])
    assert result["status"] == "completed", result.get("failure_code")
    assert checked(client.get(path, headers=headers))["status"] == "completed"
    with production_stage(budget, monkeypatch, final_provider):
        assert checked(client.post(path + "/final", headers=headers))["id"] == result["id"]
    pdf = client.get(path + "/final/pdf", headers=headers)
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
    from datetime import datetime
    from app.services.internship_final import render_pdf
    with Session(postgres) as db:
        rows = list(db.scalars(select(InternshipFinal).where(
            InternshipFinal.workspace_id == UUID(path.rsplit("/", 1)[1]),
        )))
        assert len(rows) == 1
        assert rows[0].report_data == result["data"] and rows[0].synthesis == result["synthesis"]
        assert rows[0].pdf == pdf.content
    assert pdf.content == render_pdf(result["id"], result["version"], datetime.fromisoformat(result["generated_at"]),
                                     result["data"], result["synthesis"])


@pytest.mark.parametrize("faults", [("format",), ("format", "target")], ids=["repair_succeeds", "repair_stops"])
def test_a1_targeted_change_repair(api, postgres, monkeypatch, tmp_path, faults):
    budget = VerificationBudget(journal=tmp_path / "a1-repair.json")
    scheduled_boundary(api, postgres, monkeypatch, "backend_developer", budget, change_faults=faults)
