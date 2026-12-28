"""Phase 1 synthetic lifecycle. All progression is through application routes."""
from datetime import datetime, timedelta, timezone
import json
import logging
from uuid import UUID, uuid4

import httpx
from pytest import MonkeyPatch
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.core.passwords import hash_password, verify_password
from app.core.security import create_access_token
from app.models import (
    AssessmentAttempt, ConfirmedTechnologyStack, InternshipArtifact, InternshipArtifactVersion,
    InternshipBlueprint, InternshipDefence, InternshipEvaluation,
    InternshipFinal, InternshipSlot, InternshipSubmission, InternshipTaskSpec, InternshipWorkspace,
    TechnicalProfileRevision, User, WorkplaceEvent, WorkplaceEvidence, WorkplaceMessage,
)
from app.models.user import new_student_id
from app.services import baseline_generation, internship_blueprint, internship_evaluator, internship_task_generation, internship_workplace_ai
from lifecycle_pilot import install_clock
from demo_track_projects import PROJECTS
from phase8_demo import PROJECT_CHECKS, ProjectEvaluation, ProjectTasks, submit_artifact
from test_baseline_generation import Provider
from test_internship_blueprints import BlueprintProvider
from test_internship_submissions import zip_payload
from test_internship_workplace import WorkplaceProvider
from test_phase1_baseline_e2e import BASE, finalize_profile
from test_phase5_integrated_checkpoints import PASSAGES, PLANS, TerminalDefenceProvider, TerminalWorkplaceProvider, next_task, submit_written
from test_technical_onboarding import api


STAGES = {
    "accepted": "Project accepted",
    "revision": "Revision required",
    "defence": "Sprint 3 Defence pending",
    "final-ready": "Final assessment ready",
    "completed": "Internship completed",
    "fresh": "Fresh student",
    "admin": "Administrator",
}
BASE_PATH = "/api/internships-v2"


class DemoBlueprint(BlueprintProvider):
    def __init__(self, sessions, project):
        super().__init__(sessions)
        self.project = project

    async def generate_json(self, prompt, system_prompt):
        result = await super().generate_json(prompt, system_prompt)
        if result.get("title") == "Library reservations":
            result["title"] = "[Synthetic demo] " + (self.project.title if self.project else "Library reservations")
            if self.project:
                result["scenario"] = self.project.brief
                result["problem_statement"] = self.project.brief
        return result


class DemoTrackTasks(ProjectTasks):
    def __init__(self, sessions, project):
        super().__init__(sessions)
        self.project = project

    async def generate_json(self, prompt, system_prompt):
        result = await super().generate_json(prompt, system_prompt)
        request = json.loads(prompt)
        slot = request["context"].get("slot")
        if self.project and slot and "task" not in request:
            task = result.get("task", result)
            task["criteria"][0]["description"] = self.project.checks[slot["sequence"] - 1]
        return result


class DemoTrackWorkplace(TerminalWorkplaceProvider):
    def __init__(self, project):
        # Reuse the full schedule and evidence dimensions across demonstration tracks.
        super().__init__("full_stack_developer")
        self.project = project

    async def generate_json(self, prompt, system_prompt):
        request = json.loads(prompt)
        context = request["context"]
        kind = request["schema"]["title"]
        key = (context.get("opportunity_plan") or {}).get("opportunity_id")
        if kind == "OptionalEvent" and key == "s2:substantial":
            self.active_key = key
            options = context["change_options"]
            target = next((item for item in options if context["artifacts"][item]["category"] == "project_readme"),
                          next(iter(options)))
            option = options[target]
            result = await WorkplaceProvider.generate_json(self, prompt, system_prompt)
            event = result["event"]
            check = f"Document a reproducible comparison of available and occupied {self.project.record} fixtures."
            event.update(
                description=f"QA requests an explicit contrasting fixture check for {self.project.title}.",
                action=check,
                references=[next(iter(context["requirements"])), option["evidence_ref"]],
            )
            event["change"].update(
                target_version_id=target, format=option["formats"][0], revised_description=check,
                revised_deliverable="Updated accepted artifact with the contrasting fixture check.",
                requirements_delta=[{"operation": "add", "requirement_id": "fixture_comparison", "description": check}],
                criteria=[{"description": check, "requirement_id": "fixture_comparison"}],
            )
            return result
        result = await super().generate_json(prompt, system_prompt)
        if kind == "ChatReply":
            result["reply"] = f"Compare the available and occupied {self.project.record} fixtures against the current task criteria."
        return result


class DemoClock:
    def __init__(self):
        self.value = datetime.now(timezone.utc) - timedelta(hours=12)

    def now(self):
        return self.value

    def step(self, minutes=25):
        self.value += timedelta(minutes=minutes)


def json_response(response, expected=200):
    if response.status_code != expected:
        raise RuntimeError(f"{response.request.method} {response.request.url.path}: HTTP {response.status_code}; expected {expected}")
    return response.json()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def headers_for(student_id, role="student"):
    return {"Authorization": "Bearer " + create_access_token(student_id=student_id, role=role)}


def login(client, email, password):
    return json_response(client.post("/api/auth/login", json={"email": email, "password": password}))


def accept_project(client, headers, track):
    project = PROJECTS.get(track)
    json_response(client.put("/api/students/me", headers=headers, json={
        "career_goal": (f"{project.brief} I will work as a {track.replace('_', ' ')}." if project
                        else f"Build a local library reservation project as a {track.replace('_', ' ')}."),
        "domain": "Education",
    }))
    finalize_profile(client, headers, track, project.template if project else None)
    attempt = json_response(client.post(BASE + "/prepare", headers=headers))
    path = BASE + "/" + attempt["id"]
    started = json_response(client.post(path + "/start", headers=headers))
    limits = {"FOUNDATIONAL": 7, "APPLICATION": 4, "ANALYTICAL": 1}
    for question in started["questions"]:
        complexity = question["complexity"]
        if limits[complexity]:
            json_response(client.put(path + "/answers/" + question["id"], headers=headers,
                                     json={"option_id": "A", "expected_saved_at": None}))
            limits[complexity] -= 1
    result = json_response(client.post(path + "/submit", headers=headers))
    require(result["score"]["weighted_earned"] > 0, "Synthetic baseline unexpectedly received no marks.")
    blueprint = json_response(client.post(BASE_PATH + "/blueprints/prepare", headers=headers))
    workspace = json_response(client.post(BASE_PATH + "/blueprints/" + blueprint["id"] + "/confirm", headers=headers))
    return BASE_PATH + "/workspaces/" + workspace["id"]


def submit_task(client, headers, path, task, weak=False, project=None):
    task_path = path + "/task/" + task["task_id"]
    check = (project.checks if project else PROJECT_CHECKS)[task["sequence"] - 1]
    record = project.record if project else "room"
    if weak:
        content = f"# Synthetic demo submission\nThe {record} setup is documented without a verification procedure."
    else:
        example = " Available capacity: 12 - 8 = 4 places." if project is PROJECTS["data_analyst"] else ""
        content = (
            f"# {task['task']['title']}\nSynthetic demo evidence: local setup reproduced with troubleshooting.\n"
            f"Expected: {check}.\nObserved: {check} in the supplied synthetic fixture.{example}\n"
            f"Troubleshooting: compare the {record} identifiers and availability flags in both sample records."
        )
        if task["sequence"] % 3 == 0:
            content += f"\nBoundary: an empty fixture must identify no available {record}."
    fixture = {"project": project.title, "slot": task["sequence"], "record_type": record,
               "example": [{"id": "A", "available": True, "capacity": 12, "occupied": 8},
                           {"id": "B", "available": False, "capacity": 12, "occupied": 12}]} if project else None
    submission = submit_artifact(client, headers, task_path, task, content, fixture)
    evaluation = json_response(client.post(task_path + "/submissions/" + submission["id"] + "/evaluate", headers=headers))
    expected = "CHANGES_REQUESTED" if weak else "APPROVED"
    require(evaluation.get("outcome") == expected, f"Task {task['sequence']} expected {expected}, got {evaluation.get('outcome') or evaluation.get('failure_code')}.")
    return task_path


def defence(client, headers, path, sprint, provider):
    route = f"{path}/sprints/{sprint}/defence"
    provider.final_coverage = sprint == 4
    ready = json_response(client.post(route + "/prepare", headers=headers))
    require(ready["status"] == "ready", f"Sprint {sprint} Defence preparation: {ready.get('failure_code')}.")
    started = json_response(client.post(route + "/start", headers=headers))
    require(len(started["questions"]) == 5, "Expected five Defence questions.")
    revision = 0
    for question in started["questions"]:
        saved = json_response(client.put(route + "/answers/" + question["id"], headers=headers, json={
            "revision": revision,
            "answer": "I compared an occupied room and an empty room. Only the empty room should be listed, and duplicate identifiers must be rejected before aggregation.",
        }))
        revision = saved["answer_revision"]
    json_response(client.post(route + "/submit", headers=headers, json={"revision": revision}))
    reviewed = json_response(client.post(route + "/evaluate", headers=headers))
    require(reviewed["status"] == "reviewed", f"Sprint {sprint} review: {reviewed.get('failure_code')}.")
    if sprint == 4:
        coverage = reviewed["assessment"]["coverage"]
        require(all(coverage[key]["evidence_sufficient"] for key in (
            "communication", "collaboration", "professional_judgment", "adaptability", "time_management",
        )), "Terminal workplace evidence is insufficient.")


def submit_change(client, engine, events_url, headers, event, project):
    change = event["specification"]["change"]
    target_path = change["canonical"]["target_path"]
    with Session(engine) as db:
        db.execute(text("SET TRANSACTION READ ONLY"))
        original = db.get(InternshipArtifactVersion, UUID(change["target_version_id"]))
        source = db.get(InternshipSubmission, original.submission_id).evidence[target_path]
    revision = source + (
        f"\n\nValidation addendum for {project.title}: compare fixture A, which is available, "
        f"with fixture B, which is occupied. For a {project.record} with unknown status, "
        "retain the unknown label. Compare the output identifiers with the source records."
    )
    path = events_url + "/" + event["id"]
    json_response(client.post(path + "/acknowledge", headers=headers))
    if change["format"] == "zip":
        response = json_response(client.post(
            path + "/responses/zip", headers=headers | {"Content-Type": "application/zip"},
            params={"request_id": str(uuid4())}, content=zip_payload(target_path, revision),
        ))
    else:
        response = json_response(client.post(path + "/responses/text", headers=headers, json={
            "request_id": str(uuid4()), "text": revision,
        }))
    return json_response(client.post(path + "/responses/" + response["id"] + "/evaluate", headers=headers))


def advance(client, engine, sessions, headers, path, track, stage, clock, mocks):
    if stage == "accepted":
        return
    project = PROJECTS.get(track)
    record = project.record if project else "room"
    workplace = DemoTrackWorkplace(project) if project else TerminalWorkplaceProvider(track)
    reviewer = TerminalDefenceProvider(sessions)
    reviewer.keyed_competencies = True
    events_url = path + "/workplace/events"
    for sprint in range(1, 5):
        mocks.setattr(internship_workplace_ai, "get_ai_service", lambda: workplace)
        for number in range(1, 6):
            task = next_task(client, path, headers)
            if sprint == number == 1:
                chat = json_response(client.post(path + "/workplace/chat", headers=headers, json={
                    "request_id": str(uuid4()), "task_id": task["task_id"], "agent_id": "technical_lead",
                    "message": f"Which synthetic {record} records should I compare to verify my local setup?",
                }))
                require(chat["status"] == "completed", "Synthetic teammate chat did not complete.")
            clock.step()
            submit_task(client, headers, path, task, weak=sprint == number == 1, project=project)
            if sprint == number == 1:
                if stage == "revision":
                    return
                clock.step()
                submit_task(client, headers, path, task, project=project)
            category = {1: "light", 2: "substantial"}.get(number)
            if category not in PLANS[sprint]:
                continue
            event = json_response(client.post(events_url + "/prepare", headers=headers))
            require(event["status"] == "delivered", f"Sprint {sprint} workplace delivery: {event.get('failure_code')}.")
            if stage == "defence" and sprint == 3 and category == "substantial":
                continue
            if project and sprint == 2 and category == "substantial":
                response = submit_change(client, engine, events_url, headers, event, project)
            else:
                passage = PASSAGES[f"s{sprint}:{category}"].replace("room", record)
                response = submit_written(client, events_url, headers, event, passage)
            require(response["evaluation"]["verdict"] == "ACCEPTED", "Workplace response was not accepted.")
        mocks.setattr(internship_workplace_ai, "get_ai_service", lambda: reviewer)
        if stage == "defence" and sprint == 3:
            state = json_response(client.get(path, headers=headers))
            require(state["sprints"][2]["accepted_tasks"] == 5 and state["sprints"][2]["outstanding_workplace_actions"],
                    "Sprint 3 must remain gated by a delivered workplace action.")
            require(client.post(path + "/sprints/3/defence/prepare", headers=headers).status_code == 409,
                    "Pending workplace duty must block Defence.")
            return
        defence(client, headers, path, sprint, reviewer)
    ready = json_response(client.get(path + "/final", headers=headers))
    require(ready["status"] == "ready", f"Final synthesis gate: {ready.get('blockers')}.")
    if stage == "completed":
        report = json_response(client.post(path + "/final", headers=headers))
        require(report["status"] == "completed", f"Final report: {report.get('failure_code')}.")


def verify(db, user, stage, track="full_stack_developer"):
    from sqlalchemy import func
    from app.services.internship_workplace_behaviour import meaningful

    workspaces = db.scalars(select(InternshipWorkspace).where(InternshipWorkspace.student_id == user.student_id)).all()
    if stage in {"fresh", "admin"}:
        require(not workspaces, "Fresh or administrator account unexpectedly has a workspace.")
        require(not db.scalar(select(func.count()).select_from(AssessmentAttempt).where(
            AssessmentAttempt.student_id == user.student_id)), "Fresh or administrator account has assessment attempts.")
        return "account verified"
    require(len(workspaces) == 1, "Expected exactly one seeded workspace; an incomplete run needs operator inspection.")
    ws = workspaces[0]
    blueprint = db.get(InternshipBlueprint, ws.blueprint_id)
    project = PROJECTS.get(track)
    title = project.title if project else "Library reservations"
    require(blueprint.content["title"] == "[Synthetic demo] " + title, "Workspace is not the marked demo project.")
    profile = db.get(TechnicalProfileRevision, blueprint.profile_revision_id)
    require(profile.role_id == track, "Technical profile differs from the requested role.")
    if project:
        stack = db.get(ConfirmedTechnologyStack, blueprint.confirmed_stack_id)
        require(stack.candidate.template_id == project.template, "Confirmed stack differs from the demo project template.")
    baseline = db.get(AssessmentAttempt, ws.baseline_attempt_id)
    require(user.created_at <= baseline.started_at <= ws.started_at, "Account, baseline and internship timestamps are out of order.")
    require(baseline.student_id == user.student_id and baseline.status == "finalized" and baseline.weighted_percentage > 0,
            "A finalized matching baseline is required.")
    slots = db.scalars(select(InternshipSlot).where(InternshipSlot.workspace_id == ws.id).order_by(InternshipSlot.sequence)).all()
    accepted = sum(slot.status == "accepted" for slot in slots)
    outcomes = db.scalars(select(InternshipEvaluation.outcome).join(InternshipSubmission).join(InternshipTaskSpec).join(
        InternshipSlot, InternshipTaskSpec.slot_id == InternshipSlot.id,
    ).where(InternshipSlot.workspace_id == ws.id)).all()
    reviews = db.scalars(select(InternshipDefence).where(InternshipDefence.workspace_id == ws.id)).all()
    events = db.scalars(select(WorkplaceEvent).where(WorkplaceEvent.workspace_id == ws.id)).all()
    facts = db.scalars(select(WorkplaceEvidence).where(WorkplaceEvidence.workspace_id == ws.id)).all()
    artifacts = db.scalar(select(func.count()).select_from(InternshipArtifact).where(InternshipArtifact.workspace_id == ws.id))
    chat = db.scalar(select(func.count()).select_from(WorkplaceMessage).where(WorkplaceMessage.workspace_id == ws.id))
    final = db.scalar(select(InternshipFinal).where(InternshipFinal.workspace_id == ws.id))
    expected = {"accepted": (0, 0, "active"), "revision": (0, 0, "active"), "defence": (15, 2, "active"),
                "final-ready": (20, 4, "sprint_review"), "completed": (20, 4, "completed")}[stage]
    require((accepted, len(reviews), ws.status) == expected and len(slots) == 20, "Workspace is not at the requested checkpoint.")
    if stage in {"accepted", "revision"}:
        first_status = "available" if stage == "accepted" else "revision_required"
        require(slots[0].status == first_status and all(slot.status == "locked" for slot in slots[1:]),
                "The first task must be at the requested checkpoint with later tasks locked.")
    require(len(events) == 6 and all(review.status == "reviewed" and len(review.answers) == 5 for review in reviews),
            "Unexpected workplace schedule or Defence state.")
    require(outcomes.count("CHANGES_REQUESTED") == (stage != "accepted") and outcomes.count("APPROVED") == accepted,
            "Submission history does not match the checkpoint.")
    require(len(outcomes) == accepted + (stage != "accepted"), "Unexpected additional submission evaluations.")
    require((artifacts > 0) == (accepted > 0) and (chat > 0) == (stage != "accepted"),
            "Expected accepted artifacts and workplace chat are missing.")
    if stage == "defence":
        require(any(event.sprint_number == 3 and event.status == "delivered" for event in events),
                "Sprint 3 requires a pending delivered workplace event.")
    if project and accepted >= 15:
        require(any(event.mode == "technical_change" and event.status == "resolved" for event in events),
                "A reviewed requirement change must be resolved.")
        require(db.scalar(select(func.count()).select_from(InternshipArtifactVersion).where(
            InternshipArtifactVersion.workspace_id == ws.id, InternshipArtifactVersion.workplace_response_id.is_not(None),
        )), "The revised artifact version was not persisted.")
    if stage in {"completed", "final-ready"}:
        from app.services.internship_final_evidence import final_evidence
        require(len([event for event in events if event.status == "resolved"]) == 6, "Not all workplace duties are resolved.")
        require(len({fact.dimension for fact in facts if meaningful(fact.behaviour)}) == 5, "Missing source-backed workplace coverage.")
        if stage == "final-ready":
            blockers, evidence = final_evidence(db, ws)
            require(not blockers and evidence and final is None, "Final-ready evidence does not satisfy the real eligibility gate.")
        else:
            require(final and final.status == "completed" and final.pdf and final.pdf.startswith(b"%PDF-")
                    and final.report_data and final.synthesis, "Canonical final assessment and PDF were not persisted.")
    return f"{accepted}/20 accepted, {len(reviews)}/4 reviews, {artifacts} artifact records, {len(facts)} workplace observations" + (
        f", PDF {len(final.pdf):,} bytes" if stage == "completed" else "")


def seed(engine, track, student_password, admin_password, verify_only=False):
    stages = STAGES if track == "full_stack_developer" else tuple(STAGES)[:5]
    staged_emails = {stage: f"demo-{track.replace('_', '-')}-{stage}@example.invalid" for stage in stages}
    project = PROJECTS.get(track)
    fixture = api.__wrapped__(engine)
    client, sessions = next(fixture)
    try:
        with MonkeyPatch.context() as mocks:
            def refuse_network(*args, **kwargs):
                raise RuntimeError("External HTTP is disabled for demo seeding.")

            mocks.setattr(logging.getLogger("httpx"), "level", logging.WARNING)
            mocks.setattr(httpx.HTTPTransport, "handle_request", refuse_network)
            mocks.setattr(httpx.AsyncHTTPTransport, "handle_async_request", refuse_network)
            mocks.setattr(baseline_generation, "get_ai_service", Provider)
            mocks.setattr(internship_blueprint, "get_ai_service", lambda: DemoBlueprint(sessions, project))
            mocks.setattr(internship_task_generation, "get_ai_service", lambda: DemoTrackTasks(sessions, project))
            mocks.setattr(internship_evaluator, "get_ai_service", ProjectEvaluation)
            for stage, email in staged_emails.items():
                name = f"[Synthetic demo] {STAGES[stage]} · {track.replace('_', ' ').title()}"
                role = "administrator" if stage == "admin" else "student"
                password = admin_password if role == "administrator" else student_password
                with Session(engine) as db:
                    db.execute(text("SET TRANSACTION READ ONLY"))
                    user = db.scalar(select(User).where(User.email == email))
                    if user:
                        require((user.full_name, user.role) == (name, role), "Reserved demo identifier belongs to an unexpected account.")
                        if not verify_only:
                            require(verify_password(password, user.password_hash), "Existing demo password differs; credentials were not reset.")
                        summary = verify(db, user, stage, track)
                        print(f"{stage}: {email} — preserved; {summary}", flush=True)
                        continue
                require(not verify_only, f"Missing demo account: {email}")
                if role == "administrator":
                    with Session(engine) as db, db.begin():
                        db.add(User(email=email, full_name=name, password_hash=hash_password(password), student_id=new_student_id(), role=role))
                    account = login(client, email, password)
                    require(account["role"] == role and client.get("/api/admin/dashboard", headers=headers_for(account["student_id"], role)).status_code == 200,
                            "Administrator login or access verification failed.")
                else:
                    clock = DemoClock()
                    patches = install_clock(clock) if stage != "fresh" else []
                    try:
                        json_response(client.post("/api/auth/register", json={"email": email, "password": password, "full_name": name}), 201)
                        account = login(client, email, password)
                        headers = headers_for(account["student_id"])
                        require(account["role"] == "student" and client.get("/api/admin/dashboard", headers=headers).status_code == 403,
                                "Student login or role separation failed.")
                        if stage != "fresh":
                            path = accept_project(client, headers, track)
                            advance(client, engine, sessions, headers, path, track, stage, clock, mocks)
                            if stage == "completed":
                                pdf = client.get(path + "/final/pdf", headers=headers)
                                require(pdf.status_code == 200 and pdf.content.startswith(b"%PDF-"), "Authenticated PDF download failed.")
                    finally:
                        for patch in reversed(patches):
                            patch.stop()
                with Session(engine) as db:
                    db.execute(text("SET TRANSACTION READ ONLY"))
                    user = db.scalar(select(User).where(User.email == email))
                    print(f"{stage}: {email} — created; {verify(db, user, stage, track)}", flush=True)
    finally:
        fixture.close()
