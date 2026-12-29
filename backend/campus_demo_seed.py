"""Offline, single-student campus equipment demonstration. Run from backend/."""

import io
import json
import logging
import os
from getpass import getpass
from pathlib import Path
import re
import sys
from uuid import UUID, uuid4
from zipfile import ZipFile

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

EMAIL = "demo_completed@gmail.com"
DISPLAY_NAME = "Demo Completed"
TRACK = "full_stack_developer"


def rehearsal_url():
    url = make_url(os.environ["CAMPUS_DEMO_DATABASE_URL"])
    if (url.drivername != "postgresql+psycopg" or url.host not in {"127.0.0.1", "::1"}
            or url.query or not re.fullmatch(r"ai_internship_campus_rehearsal_[a-z0-9]{8,24}", url.database or "")):
        raise SystemExit("Use a dedicated, explicitly named loopback campus rehearsal database.")
    return url


def run(password, output_path, *, workplace_checkpoint=False):
    email = "demo_workplace@gmail.com" if workplace_checkpoint else EMAIL
    display_name = "Demo Workplace" if workplace_checkpoint else DISPLAY_NAME
    url = rehearsal_url()
    os.environ.update(DATABASE_URL=url.render_as_string(hide_password=False),
                      GEMINI_API_KEY="", LIVE_INTERNSHIP_GEMINI="0")
    sys.path.insert(0, str(Path(__file__).with_name("tests")))
    from alembic.config import Config
    from alembic.script import ScriptDirectory
    import httpx
    from pytest import MonkeyPatch
    from sqlalchemy import select
    from sqlalchemy.orm import Session

    from app.core.config import settings
    from app.models import (InternshipArtifactVersion, InternshipDefence, InternshipEvaluation, InternshipFinal,
                            InternshipSlot, InternshipSubmission, InternshipTaskSpec, InternshipWorkspace,
                            User, WorkplaceEvent)
    from app.services import baseline_generation, internship_blueprint, internship_evaluator
    from app.services import internship_task_generation, internship_workplace_ai
    from campus_equipment_fixture import DEFECTS, FOCUS, LEVELS, PROJECT, snapshot
    from campus_workplace_materials import EVENT_ACTION, EVENT_DESCRIPTION, write_materials
    from demo_seed_lifecycle import (
        DemoBlueprint, DemoClock, DemoTrackTasks, DemoTrackWorkplace, Provider,
        accept_project, api, install_clock, json_response, login, next_task,
        require, submit_change, submit_written, PLANS,
        TerminalDefenceProvider, ProjectEvaluation, headers_for, PASSAGES,
    )

    if settings.GEMINI_API_KEY or make_url(settings.DATABASE_URL) != url:
        raise SystemExit("Expected the isolated database and an empty provider key.")

    class CampusBlueprint(DemoBlueprint):
        async def generate_json(self, prompt, system_prompt):
            result = await super().generate_json(prompt, system_prompt)
            if result.get("title"):
                result.update(
                    business_domain="Campus equipment lending",
                    entities=["Equipment with maintenance state", "Reservation with borrower and time window",
                              "Loan with checkout and return condition"],
                    stakeholders=["Student borrowers", "Lending desk staff", "Lab managers"],
                    business_rules=["Reject overlapping active reservations for the same equipment.",
                                    "Only desk staff may record checkout or return.",
                                    "Keep condition notes with the original booking."],
                )
            return result

    class CampusTasks(DemoTrackTasks):
        async def generate_json(self, prompt, system_prompt):
            request = json.loads(prompt)
            context = request["context"]
            generating = "slot" in context and "task" not in request
            if generating:
                sequence = context["slot"]["sequence"]
                self.proposed = LEVELS[sequence - 1]
            result = await super().generate_json(prompt, system_prompt)
            if not generating:
                return result
            task = result.get("task", result)
            task["title"] = f"Campus equipment · {FOCUS[sequence - 1].capitalize()}"
            task["criteria"][1]["description"] = f"Document a troubleshooting step for {FOCUS[sequence - 1]}."
            if workplace_checkpoint and sequence == 13:
                task["title"] = "Campus equipment · Fix reservation retry conflicts"
                task["requirements"][0]["description"] = (
                    "Diagnose same-reference reservation retry conflicts across the React form, Express API and stored booking."
                )
                task["criteria"][0].update(
                    description="Show exact retry reuse and a changed-payload conflict without modifying the original booking.",
                    expected_evidence="Inspect the guarded reservation route, replay decision and representative test source.",
                )
                task["criteria"][1].update(
                    description="Document how QA can reproduce both outcomes and diagnose a duplicate booking.",
                    expected_evidence="Document expected statuses, unchanged booking count and a diagnostic step.",
                )
                task["deliverable"] = "Submit a ZIP containing the reservation fix, test source and a reproducible QA handoff."
            if sequence == 4:
                history = context["adaptation_evidence"]["practical_history"]
                require(all(row["academic_attempts"] == 2 and row["initial_defects"] for row in history),
                        "Beginner proposal requires the three observed revision cases.")
                result["adaptation"].update(
                    reason="Three first submissions missed setup or input validation checks before revision. "
                           "Use Beginner scaffolding for catalogue errors, with explicit missing-item and held-item examples. "
                           "Intermediate assumes the validation distinctions already work on the first pass.",
                    personalization=["Walk through known, missing and maintenance-held equipment records."],
                )
            elif "adaptation" in result:
                result["adaptation"]["reason"] = (
                    f"The accepted work supports {FOCUS[sequence - 1]}. Keep "
                    f"{self.proposed.title()} difficulty while checking this task's specific evidence and dependencies."
                )
            return result

    class CampusEvaluation(ProjectEvaluation):
        async def generate_json(self, prompt, system_prompt):
            result = await super().generate_json(prompt, system_prompt)
            ctx = json.loads(prompt)["context"]
            first = next(iter(ctx["evidence"].values()))
            label = first.splitlines()[0]
            number = int(label.split(" ")[2])
            if "Expected:" not in first:
                result.update(
                    score={1: 57, 2: 62, 3: 60}[number],
                    defects=[{"criterion_id": result["findings"][0]["criterion_id"], "severity": "blocking",
                              "description": DEFECTS[number]}],
                    feedback=[DEFECTS[number] + " Correct the gap and document the boundary case."],
                )
            else:
                result["score"] = 89 + number % 9
            return result

    class CampusDefence(TerminalDefenceProvider):
        async def generate_json(self, prompt, system_prompt):
            request = json.loads(prompt)
            ctx = request["context"]
            result = await super().generate_json(prompt, system_prompt)
            if request["schema"]["title"] == "SatisfactionFacts":
                positive = [key for key, fact in ctx["conduct"].items()
                            if fact["recorded_polarity"] == "positive"
                            and (fact["assessment_eligible"] or fact["basis"] == "acknowledgement")]
                return {"category": "Satisfied" if positive else "Neutral", "fact_ids": positive[:2]}
            if request["schema"]["title"] == "CompetencyJudgments":
                for row in result["judgments"]:
                    if row.get("band_choice") is None:
                        continue
                    job = ctx["jobs"][row["job_id"]]
                    selected = [job["facts"][key] for key in row["fact_ids"]]
                    opportunities = {fact["opportunity_id"] for fact in selected}
                    corroborated = sum(bool(fact["corroborated"]) for fact in selected)
                    band = next(item for item in job["eligible_bands"] if item["choice"] == row["band_choice"])
                    row["position"] = min(band["upper"] - band["lower"], 2 + len(opportunities) + corroborated)
            plan = result.get("adaptation")
            if plan:
                plan["difficulty"] = LEVELS[ctx["sprint"] * 5]
                if ctx["sprint"] == 1:
                    plan["rationale"] = (
                        "The initial setup and inventory attempts needed revisions, but the catalogue checks and "
                        "handoff were approved on first submission. Return to Intermediate for reservation windows "
                        "with explicit boundary checks instead of keeping the introductory checklist."
                    )
                elif ctx["sprint"] == 2:
                    plan["rationale"] = (
                        "Reservation validation, overlap, persistence, conflict handling and their checks were completed "
                        "on first submission. The next ownership and state-transition tasks can add Advanced edge cases."
                    )
                else:
                    plan["rationale"] = (
                        "Keep Advanced complexity for end-to-end integration. The next tasks combine ownership, "
                        "idempotency and returns, so higher scope would exceed the fixture's local evidence."
                    )
            return result

    class CampusCheckpointWorkplace(DemoTrackWorkplace):
        async def generate_json(self, prompt, system_prompt):
            request = json.loads(prompt)
            context = request["context"]
            result = await super().generate_json(prompt, system_prompt)
            kind = request["schema"]["title"]
            if kind == "OptionalEvent" and (context.get("opportunity_plan") or {}).get("opportunity_id") == "s3:substantial":
                result["event"].update(
                    description=EVENT_DESCRIPTION, action=EVENT_ACTION,
                    justification="A retry after an uncertain response must preserve one booking and its original dates.",
                )
            if kind == "ChatReply" and result["relevant"]:
                result["reply"] = (
                    "For this equipment reservation handoff, trace the same booking reference from the form "
                    "to the API and stored record. Compare exact replay with a changed return time, and tell QA "
                    "which expected status or booking count should block release."
                )
            return result

    def disabled(*args, **kwargs):
        raise RuntimeError("External HTTP is disabled for this rehearsal.")

    def submit(client, headers, path, task, revised):
        number = task["sequence"]
        weak = number in DEFECTS and not revised
        note = f"# Task {number} · campus equipment\n"
        if weak:
            note += DEFECTS[number]
        else:
            note += (
                f"Static troubleshooting steps for how the check can be reproduced for {FOCUS[number - 1]}; no runtime execution is claimed.\n"
                f"Expected: {PROJECT.checks[number - 1]}.\n"
                f"Observed: {FOCUS[number - 1]} is documented in this synthetic evidence package.\n"
                f"Troubleshooting: compare a known equipment ID with an absent ID at the {FOCUS[number - 1]} boundary.\n"
                "Boundary: adjacent reservations do not overlap; a maintenance hold disables new reservations.\n"
            )
        route = f"{path}/task/{task['task_id']}"
        if task["task"]["submission_format"] == "zip":
            files = {"README.md": note, **snapshot(number, revised)}
            archive = io.BytesIO()
            with ZipFile(archive, "w") as bundle:
                for filename, contents in files.items():
                    bundle.writestr(filename, contents)
            submission = json_response(client.post(route + "/submissions/zip", headers={
                **headers, "Content-Type": "application/zip",
            }, params={"request_id": str(uuid4())}, content=archive.getvalue()))
        else:
            history = json_response(client.get(route + "/submissions", headers=headers))
            draft = json_response(client.put(route + "/draft", headers=headers, json={
                "revision": history["draft"]["revision"], "document": note,
            }))
            submission = json_response(client.post(route + "/submissions/document", headers=headers, json={
                "request_id": str(uuid4()), "revision": draft["revision"],
            }))
        result = json_response(client.post(route + "/submissions/" + submission["id"] + "/evaluate", headers=headers))
        require(result.get("outcome") == ("CHANGES_REQUESTED" if weak else "APPROVED"),
                f"Task {number}: {result.get('outcome') or result.get('failure_code')}")

    engine = create_engine(url, connect_args={"connect_timeout": 5})
    with engine.connect() as guard:
        identity = guard.scalar(text("select current_database()"))
        require(identity == url.database, "Rehearsal database identity mismatch.")
        require(guard.scalar(text("select pg_try_advisory_lock(7420261202)")), "Rehearsal is already running.")
        config = Config(str(Path(__file__).with_name("alembic.ini")))
        config.set_main_option("script_location", str(Path(__file__).with_name("alembic")))
        require(guard.execute(text("select version_num from alembic_version")).scalars().all()
                == [ScriptDirectory.from_config(config).get_current_head()], "Migrate this rehearsal database first.")
        require(guard.scalar(text("select count(*) from users")) == 0,
                "Use a fresh rehearsal database; existing rows will not be overwritten.")
        guard.commit()
        fixture = api.__wrapped__(engine)
        client, sessions = next(fixture)
        clock = DemoClock()
        patches = install_clock(clock)
        try:
            with MonkeyPatch.context() as mocks:
                mocks.setattr(logging.getLogger("httpx"), "level", logging.WARNING)
                mocks.setattr(httpx.HTTPTransport, "handle_request", disabled)
                mocks.setattr(httpx.AsyncHTTPTransport, "handle_async_request", disabled)
                mocks.setattr(baseline_generation, "get_ai_service", Provider)
                mocks.setattr(internship_blueprint, "get_ai_service", lambda: CampusBlueprint(sessions, PROJECT))
                mocks.setattr(internship_task_generation, "get_ai_service", lambda: CampusTasks(sessions, PROJECT))
                mocks.setattr(internship_evaluator, "get_ai_service", CampusEvaluation)
                from demo_seed_lifecycle import PROJECTS
                mocks.setitem(PROJECTS, TRACK, PROJECT)
                json_response(client.post("/api/auth/register", json={
                    "email": email, "password": password, "full_name": display_name,
                }), 201)
                account = login(client, email, password)
                headers = headers_for(account["student_id"])
                path = accept_project(client, headers, TRACK)
                events_url = path + "/workplace/events"
                workplace = (CampusCheckpointWorkplace if workplace_checkpoint else DemoTrackWorkplace)(PROJECT)
                reviewer = CampusDefence(sessions)
                reviewer.keyed_competencies = True
                pending_event = None
                for sprint in range(1, 4 if workplace_checkpoint else 5):
                    mocks.setattr(internship_workplace_ai, "get_ai_service", lambda: workplace)
                    for number in range(1, 6):
                        task = next_task(client, path, headers)
                        seq = task["sequence"]
                        require(task["task"]["difficulty"] == LEVELS[seq - 1], f"Unexpected difficulty for task {seq}.")
                        if workplace_checkpoint and seq == 13:
                            require(pending_event is not None, "Sprint 3 pending event was not delivered.")
                            break
                        if number == 1 or (workplace_checkpoint and seq in {2, 3, 7, 10, 12}):
                            agent = ("manager", "technical_lead", "quality_reviewer", "peer")[sprint - 1]
                            if workplace_checkpoint:
                                agent = {2: "quality_reviewer", 3: "peer", 7: "technical_lead", 10: "manager", 12: "peer"}.get(seq, agent)
                            chat = json_response(client.post(path + "/workplace/chat", headers=headers, json={
                                "request_id": str(uuid4()), "task_id": task["task_id"], "agent_id": agent,
                                "message": f"What should I document for the {FOCUS[seq - 1]} handoff?",
                            }))
                            require(chat["status"] == "completed", "Chat response did not complete.")
                        clock.step()
                        submit(client, headers, path, task, False)
                        if seq in DEFECTS:
                            clock.step()
                            submit(client, headers, path, task, True)
                        category = {1: "light", 2: "substantial"}.get(number)
                        if category in PLANS[sprint]:
                            event = json_response(client.post(events_url + "/prepare", headers=headers))
                            require(event["status"] == "delivered", f"Workplace delivery failed in sprint {sprint}.")
                            if workplace_checkpoint and sprint == 3 and category == "substantial":
                                pending_event = event
                                continue
                            if category == "substantial" and sprint == 2:
                                response = submit_change(client, engine, events_url, headers, event, PROJECT)
                            else:
                                passage = PASSAGES[f"s{sprint}:{category}"].replace("room", "equipment")
                                response = submit_written(client, events_url, headers, event, passage)
                            require(response["evaluation"]["verdict"] == "ACCEPTED", "Workplace response did not pass.")
                        print(f"Task {seq}: {task['task']['difficulty']} approved", flush=True)
                    if workplace_checkpoint and sprint == 3:
                        chat = json_response(client.post(path + "/workplace/chat", headers=headers, json={
                            "request_id": str(uuid4()), "task_id": task["task_id"], "agent_id": "technical_lead",
                            "message": "How should QA compare exact replay with a changed return time after a lost reply?",
                        }))
                        require(chat["status"] == "completed", "Task 13 guidance was not persisted.")
                        chat = json_response(client.get(path + "/workplace/chat", headers=headers))
                        require(chat["can_send"] and chat["remaining"] == 9 and chat["task_sequence"] == 13,
                                "Task 13 chat is not open with nine messages remaining.")
                        notice = json_response(client.get(path + "/workplace/notifications", headers=headers))
                        if isinstance(notice, dict):
                            notice = notice["items"]
                        require(len(notice) == 1 and notice[0]["id"] == pending_event["id"] and not notice[0]["acknowledged"],
                                "Expected one unacknowledged Sprint 3 notification.")
                        require(json_response(client.get(path + "/final", headers=headers))["status"] == "blocked",
                                "Final assessment is unlocked.")
                        with Session(engine) as db:
                            db.execute(text("set transaction read only"))
                            spec = db.get(InternshipTaskSpec, task["task_id"])
                            slot = db.get(InternshipSlot, spec.slot_id)
                            require(slot.status == "started" and db.scalar(select(InternshipSubmission.id).where(
                                InternshipSubmission.task_id == spec.id)) is None, "Task 13 must be started and unsubmitted.")
                            plans = [item for items in spec.dependency_snapshot.values() for item in items]
                            dependencies = []
                            for item in plans:
                                version = db.get(InternshipArtifactVersion, UUID(item["version_id"]))
                                origin = db.get(InternshipSlot, version.slot_id)
                                require(version.workspace_id == slot.workspace_id, "Dependency belongs to another account.")
                                dependencies.append(item | {"sequence": origin.sequence, "version": version.version})
                        write_materials(output_path, task, pending_event, dependencies)
                        print({"task": task["task"]["title"], "event": pending_event["id"], "chat_remaining": chat["remaining"]}, flush=True)
                        return
                    mocks.setattr(internship_workplace_ai, "get_ai_service", lambda: reviewer)
                    reviewer.final_coverage = sprint == 4
                    route = f"{path}/sprints/{sprint}/defence"
                    prepared = json_response(client.post(route + "/prepare", headers=headers))
                    require(prepared["status"] == "ready", f"Defence preparation failed in sprint {sprint}.")
                    started = json_response(client.post(route + "/start", headers=headers))
                    require(len(started["questions"]) == 5, "Expected five Defence questions.")
                    revision = 0
                    for i, question in enumerate(started["questions"]):
                        focus = FOCUS[(sprint - 1) * 5 + i]
                        saved = json_response(client.put(route + "/answers/" + question["id"], headers=headers, json={
                            "revision": revision,
                            "answer": f"For {focus}, I use stable equipment IDs to connect the UI, inventory and bookings. "
                                      "An active maintenance hold blocks new reservations. I would compare a known and "
                                      "missing ID and verify adjacent reservation windows do not conflict. These are "
                                      "static fixture examples, so they do not prove the database ran.",
                        }))
                        revision = saved["answer_revision"]
                    json_response(client.post(route + "/submit", headers=headers, json={"revision": revision}))
                    reviewed = json_response(client.post(route + "/evaluate", headers=headers))
                    require(reviewed["status"] == "reviewed", f"Sprint {sprint}: {reviewed.get('failure_code')}")
                report = json_response(client.post(path + "/final", headers=headers))
                require(report["status"] == "completed", f"Final assessment: {report.get('failure_code')}")
                pdf = client.get(path + "/final/pdf", headers=headers)
                require(pdf.status_code == 200 and pdf.content.startswith(b"%PDF-"), "Final PDF unavailable.")
                require(len(re.findall(rb'/Type\s*/Page\b', pdf.content)) == 5, "Expected the compact five-page PDF.")
                require(pdf.content == client.get(path + "/final/pdf", headers=headers).content,
                        "Repeated download changed PDF bytes.")
                require(client.get("/api/admin/dashboard", headers=headers).status_code == 403,
                        "Student reached the administrator dashboard.")
                with Session(engine) as db:
                    user = db.scalar(select(User).where(User.email == email))
                    ws = db.scalar(select(InternshipWorkspace).where(InternshipWorkspace.student_id == user.student_id))
                    slots = db.scalars(select(InternshipSlot).where(InternshipSlot.workspace_id == ws.id)
                                       .order_by(InternshipSlot.sequence)).all()
                    require(ws.status == "completed" and all(row.status == "accepted" for row in slots)
                            and tuple(row.assigned_difficulty for row in slots) == LEVELS,
                            "The persisted worksheet does not match the twenty-slot trajectory.")
                    reviews = db.scalars(select(InternshipDefence).where(InternshipDefence.workspace_id == ws.id)
                                         .order_by(InternshipDefence.sprint_number)).all()
                    require(len(reviews) == 4 and all(row.status == "reviewed" and len(row.answers) == 5 for row in reviews),
                            "Four published Defences are required.")
                    events = db.scalars(select(WorkplaceEvent).where(WorkplaceEvent.workspace_id == ws.id)).all()
                    require(len(events) == 6 and all(row.status == "resolved" for row in events),
                            "All six scheduled workplace events must resolve.")
                    require(db.scalar(select(InternshipArtifactVersion.id).where(
                        InternshipArtifactVersion.workspace_id == ws.id,
                        InternshipArtifactVersion.workplace_response_id.is_not(None)).limit(1)),
                        "The accepted change must produce an artifact version.")
                    score_rows = db.execute(select(InternshipSlot.sequence, InternshipSubmission.version,
                                                   InternshipEvaluation.outcome, InternshipEvaluation.result)
                                            .select_from(InternshipSlot).join(InternshipTaskSpec)
                                            .join(InternshipSubmission).join(InternshipEvaluation)
                                            .where(InternshipSlot.workspace_id == ws.id)
                                            .order_by(InternshipSlot.sequence, InternshipSubmission.version)).all()
                    require(len(score_rows) == 23 and sum(row.outcome == "CHANGES_REQUESTED" for row in score_rows) == 3,
                            "Expected three substantive revisions and twenty approvals.")
                    final = db.scalar(select(InternshipFinal).where(InternshipFinal.workspace_id == ws.id))
                    require(final.status == "completed" and final.report_data and final.synthesis,
                            "Canonical final assessment was not persisted.")
                    coverage = reviews[-1].assessment["coverage"]
                    require(all(coverage[key]["evidence_sufficient"] for key in (
                        "communication", "collaboration", "professional_judgment", "adaptability", "time_management",
                    )), "Terminal workplace evidence is insufficient.")
                    summary = {
                        "workspace": str(ws.id),
                        "attempts": [(n, version, outcome, result["score"]) for n, version, outcome, result in score_rows],
                        "defence_scores": [review.assessment["review_performance"] for review in reviews],
                        "workplace_coverage": coverage,
                    }
                with output_path.open("xb") as file:
                    file.write(pdf.content)
                print(summary, flush=True)
        finally:
            for patch in reversed(patches):
                patch.stop()
            fixture.close()
    engine.dispose()


if __name__ == "__main__":
    from argparse import ArgumentParser

    parser = ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workplace", action="store_true")
    args = parser.parse_args()
    run(getpass("Synthetic student's password: "), args.output, workplace_checkpoint=args.workplace)
