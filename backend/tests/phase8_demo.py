"""Build a reproducible controlled internship on a dedicated test database."""

import argparse
import io
import json
import logging
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from functools import partial
from pathlib import Path
from uuid import UUID, uuid4
from zipfile import ZipFile

from pytest import MonkeyPatch
from sqlalchemy import create_engine, event, update
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import decode_token
from app.main import scheduler
from app.models import InternshipClockEvent, InternshipWorkspace
from app.models.internship_submission import InternshipSubmission
from app.services import internship_final, internship_submissions, internship_timing, internship_workplace_ai
from app.services.baseline_lifecycle import now as real_now
from test_internship_submissions import AdaptiveProvider, EvaluationProvider, zip_payload
from test_technical_onboarding import api, checked
from test_internship_workplace import WorkplaceProvider
import test_internship_defence as journey


PROJECT_CHECKS = (
    "The local entry point loads an application shell with the reservations heading",
    "The reservation list is inside main with a labelled filter control",
    "The room card accepts a room label and availability flag with no shared mutable state",
    "Room cards occupy one column at narrow widths and two columns at wider widths",
    "The landing route links to the room list and preserves the reservations heading",
    "Changing the availability filter updates the displayed list without changing the fixture",
    "The reservation form rejects a missing room identifier and keeps the entered date",
    "The summary client reads the count field from the local reservations interface",
    "The room cards display the availability value from each fixture row",
    "Submitting the form updates the visible reservation summary once",
    "A pending request shows loading and a rejected request shows retry",
    "The filter is reachable by keyboard and the error is linked to its input",
    "An occupied room no longer appears in the available-only filter",
    "The documented test covers both an available and occupied room",
    "The derived availability list is recalculated only when its inputs change",
    "The filters, summary and room cards consume the same reservation state",
    "Returning to the list restores the selected availability filter",
    "A missing availability field uses an unknown state instead of available",
    "The confirmation view reports which room and date were selected",
    "The handoff describes local fixtures, verification steps and remaining limitations",
)


class DemoClock:
    def __init__(self):
        self.current = real_now() + timedelta(minutes=1)

    def now(self):
        return self.current

    def advance(self, **delta):
        self.current += timedelta(**delta)


clock = DemoClock()


class ProjectTasks(AdaptiveProvider):
    async def generate_json(self, prompt, system_prompt):
        result = await super().generate_json(prompt, system_prompt)
        request = json.loads(prompt)
        context = request["context"]
        if "slot" in context and "task" not in request:
            task = result.get("task", result)
            objective = context["slot"]["objective"]
            check = PROJECT_CHECKS[context["slot"]["sequence"] - 1]
            task["title"] = objective
            task["deliverable"] = f"Submit local {task['submission_format']} evidence for {objective.lower()}."
            task["criteria"][0]["description"] = check
            task["criteria"][0]["expected_evidence"] = "Document the expected behaviour and a matching observation."
            task["criteria"][1]["description"] = "Provide a task-specific troubleshooting step for a failing check."
        return result


class ProjectEvaluation(EvaluationProvider):
    async def generate_json(self, prompt, system_prompt):
        result = await super().generate_json(prompt, system_prompt)
        context = json.loads(prompt)["context"]
        evidence = context["evidence"]
        excerpt = next(iter(evidence.values()))
        if result["score"] is not None:
            result["score"] = 39 if "Expected:" not in excerpt else 91 if "Boundary:" in excerpt else 82
        if "Expected:" in excerpt:
            lines = excerpt.splitlines()
            result["findings"][0]["evidence"][0]["excerpt"] = next(line for line in lines if line.startswith("Observed:"))
            result["findings"][0]["explanation"] = context["task"]["criteria"][0]["description"]
            result["findings"][1]["evidence"][0]["excerpt"] = next(line for line in lines if line.startswith("Troubleshooting:"))
            result["findings"][1]["explanation"] = "The artifact describes a concrete diagnostic step for this check."
            result["feedback"] = ["Add a boundary case for " + context["task"]["title"].lower()] if "Boundary:" not in excerpt else [
                "Retain both the primary observation and the contrasting empty-input check in the handoff."]
        else:
            result["feedback"] = ["Document the expected shell heading and include a matching observation."]
        return result


class ProjectDefence(journey.DefenceProvider):
    async def generate_json(self, prompt, system_prompt):
        result = await super().generate_json(prompt, system_prompt)
        request = json.loads(prompt)
        context = request["context"]
        if request["schema"]["title"] == "SprintAssessment":
            actual = [ref for ref in context["eligible_satisfaction_refs"]
                      if "acknowledged" in context["workplace_observations"][ref].lower()]
            if actual:
                result["satisfaction"] = {
                    "category": "Satisfied", "reasons": ["Explicitly acknowledged the requested responsibility."],
                    "strengths": ["Acknowledged the handoff."], "expectations": ["Keep future handoffs reproducible."],
                    "timing_available": context["timing_available"], "evidence_refs": actual[:2],
                }
            if not actual:
                result["satisfaction"]["timing_available"] = context["timing_available"]
            if context["sprint"] == 1:
                for finding in result["findings"]:
                    if finding["question_id"] == "task:2":
                        finding.update(status="partial", feedback="Explain how you would verify keyboard access.")
                    if finding["question_id"] == "task:3":
                        finding.update(status="limited", feedback="Explain the component boundaries and give a concrete example.")
                    if finding["question_id"] == "task:4":
                        finding.update(status="limited", feedback="Specify a viewport and the expected column count.")
            result["review_performance"] = (61, 76, 81, 84)[context["sprint"] - 1]
            observations = context["prior_workplace_observations"] | context["workplace_observations"]
            tasks = {item["ref"]: item for item in context["tasks"]}
            for field in ("sprint_competencies", "cumulative_competencies"):
                for item in result[field]:
                    samples = [observations[ref] for ref in item["evidence_refs"] if ref in observations]
                    practical = [tasks[ref] for ref in item["evidence_refs"] if ref in tasks]
                    if samples:
                        strongest = next((sample for sample in samples if sample.startswith("Identified")), samples[0])
                        item.update(score=75 if strongest.startswith("Identified") else 68,
                                    justification=f"{strongest} The record supports the response itself without confirming follow-through.",
                                    recommendations=["Record the outcome of the next handoff or check."])
                    elif practical:
                        task = practical[0]
                        boundary = any("Boundary:" in sample for sample in task.get("evidence_samples", {}).values())
                        item.update(score=76 if boundary else 69,
                                    justification=f"{task['specification']['title']} documents a specific check"
                                    + (" and a contrasting boundary." if boundary else " without a contrasting boundary."),
                                    recommendations=["Preserve the matching fixture and expected result for this check."])
                    else:
                        prior = next((ref for ref in item["evidence_refs"] if ref.startswith("s") and ":task:" in ref), None)
                        if prior:
                            sprint, task_no = prior.split(":")[0], prior.split(":")[-1]
                            seq = (int(sprint[1:]) - 1) * 5 + int(task_no)
                            item.update(justification=f"Earlier evidence records that {PROJECT_CHECKS[seq - 1].lower()}. "
                                        "This is a documented static check, not runtime verification; the adequate score reflects that limit.")
            result["learning"] = [{
                "dimension": "feedback_incorporation",
                "state": ("identified", "improving", "resolved", "resolved")[context["sprint"] - 1],
                "observation": ("The initial setup evidence lacked a verification procedure.",
                                "The revision includes a positive and negative check.",
                                "The latest evidence records expected availability and a mismatch procedure.",
                                "The handoff keeps the verification procedure available.")[context["sprint"] - 1],
                "evidence_refs": ["task:1"],
            }]
        elif request["schema"]["title"] == "Synthesis":
            result["implementation"] = {
                "text": "The accepted handoff documents local fixtures, verification steps and remaining limitations.",
                "evidence_refs": ["technical:4:5"], "basis": "documentation",
            }
            result["understanding"] = {
                "text": "The answer identifies the selected availability filter as the state that must survive returning to the list.",
                "evidence_refs": ["defence:4:2"], "basis": "explanation",
            }
            result["critical_thinking"] = {
                "text": "The answer distinguishes a missing availability field from a room marked available.",
                "evidence_refs": ["defence:4:3"], "basis": "explanation",
            }
            result["feedback_incorporation"] = {
                "text": "The record moves from a missing verification procedure to an expected result and a mismatch procedure.",
                "evidence_refs": ["learning:1:1", "learning:3:1"], "basis": "documented_progress",
            }
            result["observable_independence"] = None
            result["learning"] = {
                "text": "The record progresses from a missing verification procedure to documented expected availability and a mismatch procedure.",
                "evidence_refs": ["learning:1:1", "learning:3:1"], "basis": "documented_progress",
            }
            result["technical_competencies"] = result["implementation"]
            result["strengths"] = [result["implementation"]]
            result["workplace_competencies"] = {
                "text": "The student explicitly acknowledged the first requested responsibility.",
                "evidence_refs": ["workplace:1:1"], "basis": "acknowledgement",
            }
            result["concerns"] = [{
                "state": "resolved",
                "text": "The initial evidence lacked a verification procedure. The later evidence documents expected availability and a mismatch procedure.",
                "evidence_refs": ["learning:1:1", "learning:3:1"], "scope": "cross_sprint", "sprints": [1, 3],
            }]
        return result


def project_answer(sprint, question_id):
    examples = {"task:2": "I used semantic elements but did not check keyboard access.",
                "task:3": "The room cards share a changing availability flag because each card writes it globally.",
                "task:4": "I tested edge cases."}
    if sprint == 1 and question_id in examples:
        return examples[question_id]
    check = PROJECT_CHECKS[(sprint - 1) * 5 + int(question_id.split(":")[-1]) - 1]
    return f"My static check was: {check.lower()}. I recorded the expected behaviour beside the corresponding fixture row."


WORKPLACE_EVIDENCE = (
    ("communication", "I isolated the availability mismatch to the fixture import.",
     "Identified a concrete blocker in the handoff."),
    ("collaboration", "I will send the two fixture rows to the reviewer and ask them to check the expected flags.",
     "Proposed a specific reviewer handoff."),
    ("adaptability", "If the import still fails, I will reproduce the mismatch using a local two-row file.",
     "Provided a feasible alternative when integration is blocked."),
    ("professional_judgment", "I will keep the change local until both availability cases agree with the fixture.",
     "Defined a verification condition before broader delivery."),
    ("time_management", "I will check the import first and report any remaining blocker before the review.",
     "Prioritized a check and stated its reporting boundary."),
)


class ProjectWorkplace(WorkplaceProvider):
    async def generate_json(self, prompt, system_prompt):
        result = await super().generate_json(prompt, system_prompt)
        payload = json.loads(prompt)
        if payload["schema"]["title"] == "ResponseEvaluation" and not payload["context"]["event"]["change"]:
            path, text = next(iter(payload["context"]["evidence"].items()))
            result["observations"] = [{"dimension": dimension, "path": path, "excerpt": excerpt,
                                       "explanation": explanation}
                                      for dimension, excerpt, explanation in WORKPLACE_EVIDENCE if excerpt in text]
        return result


def submit_artifact(client, headers, task_path, task, text, fixture=None):
    request_id = str(uuid4())
    if task["task"]["submission_format"] == "zip":
        package = io.BytesIO()
        with ZipFile(package, "w") as archive:
            archive.writestr("README.md", text)
            if fixture is None:
                fixture = {"project": "Library reservations", "slot": task["sequence"],
                           "example": [{"room": "A", "available": True}, {"room": "B", "available": False}]}
            archive.writestr("fixtures/reservations.json", json.dumps(fixture))
        return checked(client.post(task_path + "/submissions/zip", headers=headers | {"Content-Type": "application/zip"},
                                   params={"request_id": request_id}, content=package.getvalue()))
    history = checked(client.get(task_path + "/submissions", headers=headers))
    draft = checked(client.put(task_path + "/draft", headers=headers, json={
        "revision": history["draft"]["revision"], "document": text,
    }))
    return checked(client.post(task_path + "/submissions/document", headers=headers,
                               json={"request_id": request_id, "revision": draft["revision"]}))


def accept_project_task(client, headers, path, task, *, engine):
    task_path = f"{path}/task/{task['task_id']}"
    title = task["task"]["title"]
    def evaluate(item):
        return checked(client.post(task_path + "/submissions/" + item["id"] + "/evaluate", headers=headers))
    if task["sequence"] == 1:
        clock.advance(days=8)
        timing = path + "/timing"
        checked(client.post(timing, headers=headers, json={"action": "pause"}))
        clock.advance(hours=1)
        checked(client.post(timing, headers=headers, json={"action": "resume"}))
        checked(client.post(timing, headers=headers, json={
            "action": "extension", "request_id": str(uuid4()),
            "reason": "Finish the local validation evidence and resolve the technical handoff before review.",
        }))
        weak = submit_artifact(client, headers, task_path, task, f"# {title}\nNo verification procedure was supplied.")
        assert evaluate(weak)["outcome"] == "CHANGES_REQUESTED"
        clock.advance(minutes=2)
    else:
        clock.advance(hours=2)
    check = PROJECT_CHECKS[task["sequence"] - 1]
    text = (f"# {title}\nSetup reproduced with troubleshooting for this project milestone.\n"
            f"Expected: {check}.\nObserved: {check} in the supplied fixture description.\n"
            f"Troubleshooting: If the check for {title.lower()} differs, record the room, expected result and "
            "corresponding fixture row before changing the implementation.\n"
            "Static synthetic fixture documentation.")
    if task["sequence"] % 3 == 0:
        text += "\nBoundary: An empty fixture must show no selectable room and keep the current filter."
    item = submit_artifact(client, headers, task_path, task, text)
    accepted = evaluate(item)
    assert accepted["outcome"] == "APPROVED"
    if task["sequence"] in {1, 6, 7, 11, 12, 17}:
        events = path + "/workplace/events"
        provider = ProjectWorkplace()
        provider.mode = "written"
        with MonkeyPatch.context() as workplace:
            workplace.setattr(internship_workplace_ai, "get_ai_service", lambda: provider)
            event = checked(client.post(events + "/prepare", headers=headers))
            event_path = events + "/" + event["id"]
            acknowledged = checked(client.post(event_path + "/acknowledge", headers=headers))
            if event["specification"]["mode"] != "technical_change":
                response = checked(client.post(event_path + "/responses/text", headers=headers, json={
                    "request_id": str(uuid4()),
                    "text": " ".join(item[1] for item in WORKPLACE_EVIDENCE),
                }))
                evaluated = checked(client.post(event_path + "/responses/" + response["id"] + "/evaluate", headers=headers))
                assert evaluated["evaluation"]["verdict"] == "ACCEPTED"
            else:
                assert event["specification"]["mode"] == "technical_change"
                change = checked(client.post(event_path + "/responses/zip",
                    headers=headers | {"Content-Type": "application/zip"}, params={"request_id": str(uuid4())},
                    content=zip_payload("README.md", f"Compare available and unavailable rooms with fixture data for {title}.")))
                evaluated = checked(client.post(event_path + "/responses/" + change["id"] + "/evaluate", headers=headers))
                assert evaluated["evaluation"]["verdict"] == "ACCEPTED"
    return task_path, accepted


def load_measurements(client, path, headers):
    result = []
    def timed(_):
        begin = time.perf_counter()
        response = client.get(path, headers=headers)
        assert response.status_code == 200
        return round(1000 * (time.perf_counter() - begin), 3)
    for clients in (1, 5, 10):
        with ThreadPoolExecutor(max_workers=clients) as pool:
            samples = list(pool.map(timed, range(20)))
        result.append({"clients": clients, "samples_ms": samples, "median_ms": statistics.median(samples),
                       "p95_ms": sorted(samples)[18]})
    return result


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--pdf", required=True, type=Path)
    cli.add_argument("--measurements", required=True, type=Path)
    cli.add_argument("--browser-session", type=Path, help="Optional temporary synthetic bearer token file")
    args = cli.parse_args()
    target = make_url(settings.DATABASE_URL)
    assert target.host == "127.0.0.1" and target.username == "phase16"
    assert target.database == "aiwse_phase16_test" and target.port not in (None, 5432)
    assert not scheduler.running
    logging.getLogger("httpx").setLevel(logging.WARNING)
    engine = create_engine(target)
    fixture = api.__wrapped__(engine)
    client, sessions = next(fixture)
    rendering = []
    original = internship_final.render_pdf
    def timed_pdf(*values):
        start = time.perf_counter()
        pdf = original(*values)
        rendering.append(round(1000 * (time.perf_counter() - start), 3))
        return pdf
    try:
        def stamp_submission(_mapper, _connection, submission):
            submission.created_at = clock.now()

        event.listen(InternshipSubmission, "before_insert", stamp_submission)
        with MonkeyPatch.context() as mp:
            for module in list(sys.modules.values()):
                if module and getattr(module, "__name__", "").startswith(("app.", "test_internship_")):
                    if getattr(module, "now", None) is real_now:
                        mp.setattr(module, "now", clock.now)
            mp.setattr(journey, "AdaptiveProvider", ProjectTasks)
            mp.setattr(journey, "EvaluationProvider", ProjectEvaluation)
            mp.setattr(journey, "DefenceProvider", ProjectDefence)
            mp.setattr(journey, "accept_core", partial(accept_project_task, engine=engine))
            mp.setattr(internship_final, "render_pdf", timed_pdf)
            path, headers, _, _, review = journey.defence_journey((client, sessions), engine, mp,
                "frontend_developer", final=True, answer_for=project_answer, review_scores=(61, 76, 81, 84),
                seed_workplace=False)
            final = checked(client.post(path + "/final", headers=headers))
        assert final["status"] == "completed"
        data = final["data"]
        assert data["final_competencies"] == review["assessment"]["cumulative_competencies"]
        assert len({task["title"] for task in data["tasks"]}) == 20
        assert data["tasks"][0]["initial_correctness"] == 39
        assert data["tasks"][0]["revisions"] == 1
        assert sum(len(row["events"]) for row in data["reviews"]) == 6
        assert data["timing"]["pause_count"] == 1 and len(data["timing"]["sprints"][0]["extensions"]) == 1
        pdf = client.get(path + "/final/pdf", headers=headers)
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF-")
        args.pdf.write_bytes(pdf.content)
        metrics = {"mode": "controlled", "route": "GET workspace, in-process ASGI, disposable PostgreSQL",
                   "workspace_latency": load_measurements(client, path, headers), "pdf_render_ms": rendering,
                   "tasks": len(data["tasks"]), "reviews": len(data["reviews"]),
                   "questions": sum(len(row["defence"]) for row in data["reviews"]),
                   "first_task_initial": data["tasks"][0]["initial_correctness"],
                   "first_task_final": data["tasks"][0]["accepted_correctness"]}
        args.measurements.write_text(json.dumps(metrics, indent=2), encoding="utf8")
        if args.browser_session:
            token = headers["Authorization"].split()[-1]
            args.browser_session.write_text(json.dumps({"workspace": path.rsplit("/", 1)[-1], "token": token,
                                                       "studentId": decode_token(token)["sub"], "role": "student"}),
                                            encoding="utf8")
        print(f"Controlled internship completed. {args.pdf}")
    finally:
        event.remove(InternshipSubmission, "before_insert", stamp_submission)
        fixture.close()
        engine.dispose()


if __name__ == "__main__":
    main()
