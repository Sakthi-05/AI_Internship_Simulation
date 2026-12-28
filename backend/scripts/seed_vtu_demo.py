"""Create and seed the isolated VTU demonstration database.

The script never connects to the development records for writes. It derives
connection settings from backend/.env, replaces only the database name with
``ai_internship_demo``, and runs all work against that exact database.

Examples (PowerShell, from the repository root):
    .\\backend\\venv\\Scripts\\python.exe .\\backend\\scripts\\seed_vtu_demo.py --setup
    .\\backend\\venv\\Scripts\\python.exe .\\backend\\scripts\\seed_vtu_demo.py
    .\\backend\\venv\\Scripts\\python.exe .\\backend\\scripts\\seed_vtu_demo.py --reset

No password is accepted on the command line. ``--reset`` is the only
destructive mode and drops only the public schema of ``ai_internship_demo``.
"""
from __future__ import annotations

import argparse
import getpass
import io
import json
import os
import sys
from pathlib import Path
from zipfile import ZipFile

from dotenv import dotenv_values
from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

BACKEND = Path(__file__).resolve().parents[1]
ROOT = BACKEND.parent
DEMO_DATABASE = "ai_internship_demo"
SAFE_HOSTS = {"127.0.0.1", "localhost", "::1"}
STUDENT_ROLE = "frontend_developer"

ACCOUNTS = {
    "onboarding": {
        "email": "demo.onboarding@example.com",
        "name": "VTU Synthetic Demo - Onboarding",
        "description": "Fresh account awaiting onboarding",
        "screen": "Onboarding wizard (profile and career goal step)",
    },
    "baseline": {
        "email": "demo.baseline@example.com",
        "name": "VTU Synthetic Demo - Baseline Ready",
        "description": "Completed baseline, eligible for project generation",
        "screen": "Internships page for project brief preparation",
    },
    "submission": {
        "email": "demo.submission@example.com",
        "name": "VTU Synthetic Demo - Submission Revision",
        "description": "Active task with an incomplete evaluated submission awaiting revision",
        "screen": "Internship Overview, then Tasks section for the revision",
    },
    "workplace": {
        "email": "demo.workplace@example.com",
        "name": "VTU Synthetic Demo - Workplace Action",
        "description": "Active later-sprint workspace with pending technical change and eligible chat",
        "screen": "Internship Overview, then Virtual workplace section",
    },
    "defence": {
        "email": "demo.defence@example.com",
        "name": "VTU Synthetic Demo - Defence Ready",
        "description": "Five accepted sprint tasks and Defence prepared, timer not started",
        "screen": "Internship Overview, then Sprint reviews section",
    },
    "final": {
        "email": "demo.final@example.com",
        "name": "VTU Synthetic Demo - Final Ready",
        "description": "All tasks, reviews, Defences and workplace actions complete; final report not generated",
        "screen": "Internship Overview, then Sprint reviews section for final synthesis",
    },
    "completed": {
        "email": "demo.completed@example.com",
        "name": "VTU Synthetic Demo - Completed",
        "description": "Completed internship with persisted synthetic final assessment and PDF",
        "screen": "Internship Overview, then Sprint reviews section to download the PDF",
    },
    "admin": {
        "email": "demo.admin@example.com",
        "name": "VTU Synthetic Demo - Administrator",
        "description": "Administrator with access to Mission Control",
        "screen": "Administration landing page, then Open administration (Mission Control)",
    },
}
STUDENT_KEYS = tuple(key for key in ACCOUNTS if key != "admin")


def _source_url():
    raw = os.environ.get("VTU_DEMO_SOURCE_DATABASE_URL") or os.environ.get("DATABASE_URL")
    if not raw:
        values = dotenv_values(BACKEND / ".env")
        raw = values.get("DATABASE_URL")
    if not raw:
        raise RuntimeError("DATABASE_URL is missing from backend/.env and the environment")
    return make_url(raw)


def resolve_demo_targets():
    """Return the maintenance URL and the strictly checked demo target URL."""
    source = _source_url()
    if source.get_backend_name() != "postgresql":
        raise RuntimeError("Only PostgreSQL is supported for the isolated demo database")
    if (source.host or "") not in SAFE_HOSTS:
        raise RuntimeError("Refusing a non-local PostgreSQL host for the demo database")
    target = source.set(database=DEMO_DATABASE)
    assert_demo_target(target)
    return source, target


def assert_demo_target(url):
    if url.get_backend_name() != "postgresql":
        raise RuntimeError("Only PostgreSQL is supported for the isolated demo database")
    if (url.host or "") not in SAFE_HOSTS:
        raise RuntimeError("Refusing a non-local host; the demo script only uses loopback PostgreSQL")
    if url.database != DEMO_DATABASE:
        raise RuntimeError(
            f"Refusing to touch database {url.database!r}; this script only targets {DEMO_DATABASE!r}"
        )
    return url


def _set_app_environment(target):
    os.environ["DATABASE_URL"] = target.render_as_string(hide_password=False)
    # Offline guarantee: clear any configured provider key before app modules load.
    os.environ["GEMINI_API_KEY"] = ""
    os.environ["ENVIRONMENT"] = "development"


def _ensure_database_exists(source, target):
    maintenance = source.set(database="postgres")
    engine = create_engine(maintenance, isolation_level="AUTOCOMMIT")
    try:
        with engine.connect() as connection:
            assert_demo_target(target)
            exists = connection.execute(
                text("SELECT 1 FROM pg_database WHERE datname = :name"), {"name": DEMO_DATABASE}
            ).scalar()
            if not exists:
                connection.execute(text(f'CREATE DATABASE "{DEMO_DATABASE}"'))
    finally:
        engine.dispose()


def _alembic_config():
    from alembic.config import Config

    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    return config


def _expected_head():
    from alembic.script import ScriptDirectory

    return ScriptDirectory.from_config(_alembic_config()).get_current_head()


def _verify_migrated(target):
    engine = create_engine(target)
    try:
        with engine.connect() as connection:
            if connection.execute(text("SELECT current_database()")).scalar() != DEMO_DATABASE:
                raise RuntimeError("Refusing migration outside ai_internship_demo")
            try:
                current = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
            except Exception as exc:
                raise RuntimeError(
                    "The demo database has no Alembic migration state. Run the script with --setup first."
                ) from exc
            head = _expected_head()
            if current != head:
                raise RuntimeError(
                    f"Demo database migration {current!r} does not match the current head {head!r}. "
                    "Run the script with --setup (or --reset) to apply all migrations."
                )
    finally:
        engine.dispose()


def setup_database(*, reset=False):
    """Create the demo database when missing and apply Alembic migrations to it only."""
    source, target = resolve_demo_targets()
    _ensure_database_exists(source, target)
    _set_app_environment(target)
    if reset:
        # Dispose any cached application connections before replacing the demo schema.
        if "app.core.database" in sys.modules:
            sys.modules["app.core.database"].engine.dispose()
        engine = create_engine(target)
        try:
            with engine.begin() as connection:
                assert_demo_target(target)
                if connection.execute(text("SELECT current_database()")).scalar() != DEMO_DATABASE:
                    raise RuntimeError("Refusing reset outside ai_internship_demo")
                connection.execute(text("DROP SCHEMA IF EXISTS public CASCADE"))
                connection.execute(text("CREATE SCHEMA public"))
        finally:
            engine.dispose()
    from alembic import command

    command.upgrade(_alembic_config(), "head")
    _verify_migrated(target)
    return target


def _check_password(label, value, other=None):
    if not 16 <= len(value.encode("utf-8")) <= 72:
        raise ValueError(f"{label} must be 16 to 72 UTF-8 bytes")
    if other is not None and value == other:
        raise ValueError("The administrator password must differ from the student password")
    return value


def prompt_passwords():
    """Read private student and administrator passwords interactively."""
    print("Enter two separate demo passwords. Nothing is stored in source or logs.")
    student = getpass.getpass("Student password for all 7 demo student accounts: ")
    _check_password("Student password", student)
    if student != getpass.getpass("Confirm student password: "):
        raise ValueError("Student passwords differ")
    admin = getpass.getpass("Administrator password (must differ): ")
    _check_password("Administrator password", admin, student)
    if admin != getpass.getpass("Confirm administrator password: "):
        raise ValueError("Administrator passwords differ")
    return student, admin


def _demo_seed_status():
    """Return 'fresh', 'partial' or 'complete' using only persisted demo state."""
    from sqlalchemy import func, select

    from app.core.database import SessionLocal
    from app.models import (
        AssessmentAttempt, InternshipDefence, InternshipFinal, InternshipSlot, InternshipSprint,
        InternshipWorkspace, TechnicalProfileRevision, User, WorkplaceEvent,
    )

    with SessionLocal() as db:
        users = {user.email: user for user in db.scalars(
            select(User).where(User.email.in_([item["email"] for item in ACCOUNTS.values()]))
        )}
        if not users:
            return "fresh"
        if set(users) != {item["email"] for item in ACCOUNTS.values()}:
            return "partial"

        def sid(key):
            user = users[ACCOUNTS[key]["email"]]
            if key != "admin" and user.role != "student":
                return None
            return user.student_id

        def workspace(key):
            return db.scalar(select(InternshipWorkspace).where(
                InternshipWorkspace.student_id == sid(key)
            ).order_by(InternshipWorkspace.created_at.desc()).limit(1))

        if users[ACCOUNTS["admin"]["email"]].role != "administrator":
            return "partial"
        if any(sid(key) is None for key in STUDENT_KEYS):
            return "partial"
        if db.scalar(select(func.count()).select_from(TechnicalProfileRevision).where(
                TechnicalProfileRevision.student_id == sid("onboarding"))) != 0:
            return "partial"
        if db.scalar(select(func.count()).select_from(AssessmentAttempt).where(
                AssessmentAttempt.student_id == sid("baseline"),
                AssessmentAttempt.status == "finalized")) < 1:
            return "partial"
        if db.scalar(select(func.count()).select_from(InternshipWorkspace).where(
                InternshipWorkspace.student_id == sid("baseline"))) != 0:
            return "partial"

        def slots(ws):
            return list(db.scalars(select(InternshipSlot).where(InternshipSlot.workspace_id == ws.id))) if ws else []

        sub = workspace("submission")
        if not sub or sub.status != "active" or not any(row.status == "revision_required" for row in slots(sub)):
            return "partial"
        work = workspace("workplace")
        if not work or work.status != "active" or db.scalar(select(func.count()).select_from(WorkplaceEvent).where(
                WorkplaceEvent.workspace_id == work.id, WorkplaceEvent.status == "pending",
                WorkplaceEvent.mode == "technical_change")) < 1:
            return "partial"
        if sum(row.status == "accepted" for row in slots(work)) < 7:
            return "partial"
        defence = workspace("defence")
        defence_row = db.scalar(select(InternshipDefence).where(
            InternshipDefence.workspace_id == defence.id, InternshipDefence.sprint_number == 1
        )) if defence else None
        if (not defence or defence.status != "sprint_review" or sum(row.status == "accepted" for row in slots(defence)) != 5
                or not defence_row or defence_row.status != "ready" or defence_row.started_at is not None):
            return "partial"
        final = workspace("final")
        if (not final or final.status != "sprint_review" or sum(row.status == "accepted" for row in slots(final)) != 20
                or db.scalar(select(func.count()).select_from(InternshipSprint).where(
                    InternshipSprint.workspace_id == final.id, InternshipSprint.status == "completed")) != 4
                or db.scalar(select(func.count()).select_from(InternshipDefence).where(
                    InternshipDefence.workspace_id == final.id, InternshipDefence.status == "reviewed")) != 4):
            return "partial"
        if db.scalar(select(func.count()).select_from(InternshipFinal).where(
                InternshipFinal.workspace_id == final.id, InternshipFinal.status == "completed")) != 0:
            return "partial"
        completed = workspace("completed")
        completed_final = db.scalar(select(InternshipFinal).where(
            InternshipFinal.workspace_id == completed.id)) if completed else None
        if (not completed or completed.status != "completed" or not completed_final
                or completed_final.status != "completed" or completed_final.pdf is None):
            return "partial"
    return "complete"


def _json(response, expected=200):
    if response.status_code != expected:
        request = getattr(response, "request", None)
        where = f"{getattr(request, 'method', '')} {getattr(request, 'url', '')}".strip()
        raise RuntimeError(f"HTTP {response.status_code} for {where}: {response.text[:1500]}")
    return response.json()


class DemoBlueprintProvider:
    """Existing BlueprintProvider with a clear synthetic project title."""

    def __init__(self):
        from test_internship_blueprints import BlueprintProvider

        self._inner = BlueprintProvider([])

    async def generate_json(self, prompt, system_prompt):
        result = await self._inner.generate_json(prompt, system_prompt)
        if isinstance(result, dict) and isinstance(result.get("title"), str):
            result["title"] = "Synthetic Demo - " + result["title"]
        return result


class DemoWorkplaceProvider:
    """Controlled workplace fixture; no live provider call is possible.

    It emits observations for every dimension assigned to the event. This makes
    the completed demonstration workspace satisfy the real coverage rules.
    """

    model = "controlled-demo-fixture"

    def __init__(self):
        from test_internship_workplace import WorkplaceProvider

        self._inner = WorkplaceProvider()
        self._inner.mode = "written"

    async def generate_json(self, prompt, system_prompt):
        data = json.loads(prompt)
        name = data["schema"].get("title", "")
        if name != "OptionalEvent" and name != "ResponseEvaluation":
            # ChatReply, BlueprintReview and other simple fixture responses.
            return await self._inner.generate_json(prompt, system_prompt)
        context = data["context"]
        if name == "OptionalEvent":
            category = context["category"]
            plan = context.get("opportunity_plan") or {}
            dimensions = plan.get("assigned_dimensions") or ["communication"]
            allowed_types = plan.get("allowed_event_types") or []
            substantial = category == "substantial"
            if "collaboration" in dimensions:
                event_type = "team_dependency_update"
            elif "time_management" in dimensions:
                event_type = "priority_change"
            elif substantial:
                event_type = "requirement_change"
            else:
                event_type = "requirement_clarification"
            if allowed_types and event_type not in allowed_types:
                event_type = allowed_types[0]
            refs = [next(iter(context["requirements"]))]
            change = None
            mode = "technical_change" if substantial else "written"
            effort = 2.0 if substantial else 0.25
            if substantial:
                options = context.get("change_options") or {}
                targets = list(context.get("change_targets") or {})
                preferred = [
                    key for key in targets
                    if "zip" in (options.get(key) or {}).get("formats", [])
                ]
                target = (preferred or targets)[0]
                refs.append("artifact:" + target)
                change = {
                    "target_version_id": target, "format": "zip",
                    "revised_description": "Add a reproducible validation step to the accepted setup.",
                    "revised_deliverable": "Updated setup artifact with reproducible validation.",
                    "requirements_delta": [{
                        "operation": "add", "requirement_id": "new_validation",
                        "description": "Document a reproducible validation step.",
                    }],
                    "criteria": [{
                        "id": "e1", "description": "Document a reproducible validation step.",
                        "requirement_id": "new_validation",
                    }],
                }
            return {"event": {
                "event_type": event_type, "agent_id": "technical_lead",
                "mode": mode, "description": "Clarify the local setup steps in the current project.",
                "justification": "The project uses locally reproducible synthetic evidence.",
                "references": refs, "action": "Confirm and explain the local validation steps.",
                "effort_hours": effort, "acknowledgement_hours": 24,
                "resolution_policy": "before_sprint_review" if substantial else "within_24_active_hours",
                "change": change,
            }}
        inventory = context.get("evidence_inventory") or {}
        evidence_id = next(iter(inventory))
        path = inventory[evidence_id]["path"]
        text = inventory[evidence_id]["excerpt"]
        accepted = "missing" not in text.casefold()
        allowed = context.get("allowed_dimensions") or ["communication"]
        change = context["event"].get("change")
        criteria = ((context.get("effective_change") or {}).get("evaluation_criteria")
                    or (change or {}).get("criteria") or [])
        return {
            "verdict": "ACCEPTED" if accepted else "REVISION_REQUIRED",
            "meaningful_revision": True if "previous_evidence" in context else None,
            "findings": [
                {"criterion_id": item["id"], "passed": accepted, "evidence_id": evidence_id}
                for item in criteria
            ],
            "observations": [
                {
                    "dimension": dimension, "evidence_id": evidence_id,
                    "basis": "demonstrated", "quality": "substantive",
                    "polarity": "positive" if accepted else "negative",
                    "impact": "none" if accepted else "material",
                }
                for dimension in allowed
            ],
            "artifact_path": path if accepted and change else None,
        }


def _dispatch(defence, workplace):
    class Dispatch:
        def __init__(self):
            self.model = "controlled-demo-fixture"

        async def generate_json(self, prompt, system_prompt):
            data = json.loads(prompt)
            name = data["schema"].get("title", "")
            if name in {"Synthesis", "QuestionSet", "SprintAssessment", "Satisfaction",
                        "SatisfactionFacts", "Adaptation", "CompetencyJudgments"}:
                return await defence.generate_json(prompt, system_prompt)
            return await workplace.generate_json(prompt, system_prompt)

    return Dispatch()


def _register(client, key, password):
    spec = ACCOUNTS[key]
    _json(client.post("/api/auth/register", json={
        "email": spec["email"], "password": password, "full_name": spec["name"],
    }), 201)
    login = _json(client.post("/api/auth/login", json={"email": spec["email"], "password": password}))
    if login.get("role") != "student" or login.get("student_id") is None:
        raise RuntimeError(f"Unexpected login role for {spec['email']}")
    return {"Authorization": "Bearer " + login["access_token"]}, login["student_id"]


def _profile_and_baseline(client, headers):
    from test_phase1_baseline_e2e import finalize_profile

    _json(client.put("/api/students/me", headers=headers, json={
        "career_goal": "Synthetic VTU demonstration account. This is not a real student.",
        "domain": "Education",
    }))
    finalize_profile(client, headers, STUDENT_ROLE)
    ready = _json(client.post("/api/baseline-v2/prepare", headers=headers))
    if ready.get("status") != "ready":
        raise RuntimeError(f"Baseline preparation failed: {ready.get('failure_code')}")
    path = f"/api/baseline-v2/{ready['id']}"
    attempt = _json(client.post(path + "/start", headers=headers))
    # A small number of correct answers yields a realistic completed attempt
    # while keeping the proven BEGINNER starting path.
    for question in attempt["questions"][:4]:
        _json(client.put(f"{path}/answers/{question['question_id']}", headers=headers, json={
            "option_id": "A", "expected_saved_at": None,
        }))
    result = _json(client.post(path + "/submit", headers=headers))
    if result.get("status") != "finalized" and "score" not in result:
        raise RuntimeError("Baseline did not finalize")
    return result


def _create_workspace(client, headers):
    candidate = _json(client.post("/api/internships-v2/blueprints/prepare", headers=headers))
    if candidate.get("status") not in {"ready", "verified", "generated"}:
        raise RuntimeError(f"Blueprint preparation failed: {candidate.get('failure_code')}")
    workspace = _json(client.post(
        f"/api/internships-v2/blueprints/{candidate['id']}/confirm", headers=headers
    ))
    return workspace["id"]


def _task_base(workspace_id):
    return f"/api/internships-v2/workspaces/{workspace_id}"


def _ensure_task(client, headers, workspace_id, expected_sequence=None):
    base = _task_base(workspace_id)
    current = _json(client.get(base + "/task", headers=headers))
    if current and current.get("status") == "generation_failed":
        current = _json(client.post(base + "/task/retry", headers=headers))
    if not current or not current.get("task") or current.get("status") == "eligible":
        current = _json(client.post(base + "/task/prepare", headers=headers))
    if not current or not current.get("task"):
        raise RuntimeError(f"Task generation did not produce a task for {workspace_id}")
    if expected_sequence is not None and current["sequence"] != expected_sequence:
        raise RuntimeError(f"Expected task sequence {expected_sequence}, got {current['sequence']}")
    if current.get("status") in {"available", "eligible"}:
        current = _json(client.post(f"{base}/task/{current['task_id']}/start", headers=headers))
    return current


def _artifact_text(task):
    title = task["task"]["title"]
    criteria = task["task"].get("criteria") or []
    expected = " ".join(item["description"].rstrip(".") + "." for item in criteria)
    return (
        f"# {title}\n\n"
        "Setup reproduced with troubleshooting for this synthetic demonstration milestone.\n"
        f"Expected: {expected or 'The documented local behaviour matches the accepted criteria.'}\n"
        "Observed: The synthetic fixture records the expected behaviour for this check.\n"
        "Troubleshooting: Compare the expected result with the fixture row, record any difference, "
        "and correct it before resubmission.\n"
        "Boundary: An empty synthetic fixture must show no selectable item and keep the current filter.\n\n"
        "Static synthetic demonstration evidence. This is not a live provider result.\n"
    )


def _submit_and_evaluate(client, headers, workspace_id, task, content, expect_outcome="APPROVED"):
    from phase8_demo import submit_artifact

    base = _task_base(workspace_id)
    task_path = f"{base}/task/{task['task_id']}"
    submission = submit_artifact(client, headers, task_path, task, content)
    result = _json(client.post(f"{task_path}/submissions/{submission['id']}/evaluate", headers=headers))
    if result.get("status") != "completed":
        raise RuntimeError(f"Evaluation did not complete: {result.get('failure_code')}")
    if result.get("outcome") != expect_outcome:
        raise RuntimeError(f"Expected {expect_outcome}, got {result.get('outcome')}")
    return submission, result


def _prepare_and_resolve_event(client, headers, workspace_id, *, resolve=True, leave_pending=False):
    base = _task_base(workspace_id) + "/workplace"
    event = _json(client.post(base + "/events/prepare", headers=headers))
    if not event:
        return None
    if leave_pending:
        if event.get("specification", {}).get("mode") != "technical_change":
            raise RuntimeError(f"Expected a pending technical-change event, got {event.get('specification', {}).get('mode')}")
        return event
    event_path = f"{base}/events/{event['id']}"
    _json(client.post(event_path + "/acknowledge", headers=headers))
    specification = event["specification"]
    mode = specification["mode"]
    if mode == "acknowledgement" or mode == "informational":
        return event
    if mode == "technical_change":
        response = _json(client.post(
            event_path + "/responses/zip", headers=headers | {"Content-Type": "application/zip"},
            params={"request_id": _uuid()},
            content=_zip_bytes("README.md", _change_response_text("README.md")),
        ))
    else:
        from phase8_demo import WORKPLACE_EVIDENCE

        response = _json(client.post(event_path + "/responses/text", headers=headers, json={
            "request_id": _uuid(), "text": " ".join(item[1] for item in WORKPLACE_EVIDENCE),
        }))
    evaluated = _json(client.post(f"{event_path}/responses/{response['id']}/evaluate", headers=headers))
    if evaluated.get("evaluation", {}).get("verdict") != "ACCEPTED":
        raise RuntimeError(f"Workplace response not accepted: {evaluated.get('evaluation', {}).get('verdict')}")
    return event


def _complete_defence(client, headers, workspace_id, sprint, *, prepare_only=False):
    base = _task_base(workspace_id) + f"/sprints/{sprint}/defence"
    ready = _json(client.get(base, headers=headers))
    if not ready or ready.get("status") in {"generation_failed", None}:
        ready = _json(client.post(base + "/prepare", headers=headers))
    if ready.get("status") == "generation_failed":
        ready = _json(client.post(base + "/prepare", headers=headers))
    if isinstance(ready, dict) and "detail" in ready:
        raise RuntimeError(f"Defence preparation failed: {ready}")
    if ready.get("status") != "ready":
        raise RuntimeError(f"Defence not ready: {ready.get('status')} {ready.get('failure_code')}")
    if prepare_only:
        return ready
    started = _json(client.post(base + "/start", headers=headers))
    from phase8_demo import project_answer

    revision = started.get("answer_revision", 0)
    for question in started["questions"]:
        saved = _json(client.put(
            base + "/answers/" + question["id"], headers=headers,
            json={"revision": revision, "answer": project_answer(sprint, question["id"])},
        ))
        revision = saved["answer_revision"]
    _json(client.post(base + "/submit", headers=headers, json={"revision": revision}))
    reviewed = _json(client.post(base + "/evaluate", headers=headers))
    if reviewed.get("status") != "reviewed":
        raise RuntimeError(f"Defence review failed: {reviewed.get('failure_code')}")
    return reviewed


def _uuid():
    from uuid import uuid4

    return str(uuid4())


def _zip_bytes(filename, content):
    stream = io.BytesIO()
    with ZipFile(stream, "w") as archive:
        archive.writestr(filename, content)
    return stream.getvalue()


def _change_response_text(path="README.md"):
    return (
        "# Synthetic VTU demo workplace change response\n\n"
        "Updated reproducible validation steps for the accepted local setup artifact.\n"
        "Compare available and unavailable rooms with fixture data.\n"
        "Expected: An available room appears in the available-only filter and an occupied room does not.\n"
        "Observed: The synthetic fixture lists one available and one occupied room, and the filter keeps only the available room.\n"
        "Troubleshooting: If the filter differs, compare the displayed rows with the fixture rows before changing the implementation.\n\n"
        "Static synthetic demonstration evidence. This is not a live provider result.\n"
    )


def _write_sample_artifacts(task1, workplace_event):
    folder = ROOT / "examples" / "vtu_demo"
    task_dir = folder / "task1_revision"
    task_dir.mkdir(parents=True, exist_ok=True)
    content = _artifact_text(task1)
    (task_dir / "README.md").write_text(content, encoding="utf-8")
    (folder / "task1_revision.zip").write_bytes(_zip_bytes("README.md", content))

    change_dir = folder / "workplace_change"
    change_dir.mkdir(parents=True, exist_ok=True)
    target_path = "README.md"
    specification = workplace_event.get("specification") if workplace_event else None
    change = (specification or {}).get("change") or {}
    if change.get("format") == "zip" and change.get("canonical", {}).get("target_path"):
        target_path = change["canonical"]["target_path"]
    change_text = _change_response_text(target_path)
    (change_dir / (Path(target_path).name or "README.md")).write_text(change_text, encoding="utf-8")
    (folder / "workplace_change.zip").write_bytes(_zip_bytes(target_path, change_text))
    return {
        "task1_revision": str((folder / "task1_revision.zip").as_posix()),
        "task1_revision_readme": str((task_dir / "README.md").as_posix()),
        "workplace_change": str((folder / "workplace_change.zip").as_posix()),
        "workplace_change_readme": str((change_dir / (Path(target_path).name or "README.md")).as_posix()),
        "workplace_change_target": target_path,
    }


def seed_demo_database(student_password, admin_password):
    """Seed the seven synthetic students and one administrator idempotently."""
    _check_password("Student password", student_password)
    _check_password("Administrator password", admin_password, student_password)
    source, target = resolve_demo_targets()
    assert_demo_target(target)
    _set_app_environment(target)

    status = _demo_seed_status()
    if status == "complete":
        return {"already_seeded": True, "database": DEMO_DATABASE, "accounts": ACCOUNTS}
    if status == "partial":
        raise RuntimeError(
            "The demo database contains partial seed records. Run the script with --reset "
            "to recreate only ai_internship_demo."
        )
    _verify_migrated(target)

    import httpx
    from unittest.mock import patch

    from fastapi.testclient import TestClient
    from app.core.database import SessionLocal
    from app.core.passwords import hash_password
    from app.main import app
    from app.models.user import User, new_student_id
    from app.services import (
        baseline_generation, internship_blueprint, internship_evaluator, internship_task_generation,
        internship_workplace_ai,
    )
    from test_internship_defence import DefenceProvider
    from test_internship_submissions import AdaptiveProvider, EvaluationProvider

    async def deny_network(*args, **kwargs):
        raise RuntimeError("Network access is forbidden while seeding the offline demonstration")

    summary = {"database": DEMO_DATABASE, "accounts": {}, "task1": None, "workplace_event": None}
    sessions = []
    defence = DefenceProvider(sessions)
    defence.keyed_competencies = True
    workplace = DemoWorkplaceProvider()
    dispatch = _dispatch(defence, workplace)
    final_defence = DefenceProvider(sessions)
    final_defence.keyed_competencies = True
    final_defence.final_coverage = True
    final_dispatch = _dispatch(final_defence, workplace)

    with patch.object(baseline_generation, "get_ai_service", lambda: _baseline_provider()), \
         patch.object(internship_blueprint, "get_ai_service", lambda: DemoBlueprintProvider()), \
         patch.object(internship_task_generation, "get_ai_service", lambda: AdaptiveProvider([])), \
         patch.object(internship_evaluator, "get_ai_service", lambda: EvaluationProvider([])), \
         patch.object(internship_workplace_ai, "get_ai_service", lambda: dispatch), \
         patch.object(httpx.AsyncClient, "post", deny_network):
        client = TestClient(app)
        try:
            # 1. Fresh account awaiting onboarding.
            onboarding_headers, onboarding_id = _register(client, "onboarding", student_password)
            summary["accounts"]["onboarding"] = onboarding_id

            # Shared setup for the remaining students.
            student_headers = {}
            for key in STUDENT_KEYS[1:]:
                headers, student_id = _register(client, key, student_password)
                student_headers[key] = headers
                summary["accounts"][key] = student_id
                _profile_and_baseline(client, headers)

            # 2. Completed baseline, no workspace.
            summary["accounts"]["baseline_ready"] = summary["accounts"]["baseline"]

            # 3. Active task with an incomplete evaluated submission awaiting revision.
            sub_headers = student_headers["submission"]
            sub_ws = _create_workspace(client, sub_headers)
            task1 = _ensure_task(client, sub_headers, sub_ws, 1)
            summary["task1"] = task1
            task1_path = f"{_task_base(sub_ws)}/task/{task1['task_id']}"
            weak = _submit_and_evaluate(
                client, sub_headers, sub_ws, task1,
                f"# {task1['task']['title']}\nNo verification procedure was supplied.",
                expect_outcome="CHANGES_REQUESTED",
            )
            _ = weak
            summary["accounts"]["submission_workspace"] = sub_ws

            # 4. Later-sprint workspace: sprint 1 reviewed, sprint 2 tasks 6-7
            # accepted with completed light action, pending technical change,
            # task 8 started for eligible chat, accepted artifacts available.
            ws_headers = student_headers["workplace"]
            ws_id = _create_workspace(client, ws_headers)
            for sequence in range(1, 6):
                task = _ensure_task(client, ws_headers, ws_id, sequence)
                _submit_and_evaluate(client, ws_headers, ws_id, task, _artifact_text(task))
                if sequence == 1:
                    _prepare_and_resolve_event(client, ws_headers, ws_id, resolve=True)
            _complete_defence(client, ws_headers, ws_id, 1)
            task6 = _ensure_task(client, ws_headers, ws_id, 6)
            _submit_and_evaluate(client, ws_headers, ws_id, task6, _artifact_text(task6))
            _prepare_and_resolve_event(client, ws_headers, ws_id, resolve=True)
            task7 = _ensure_task(client, ws_headers, ws_id, 7)
            _submit_and_evaluate(client, ws_headers, ws_id, task7, _artifact_text(task7))
            pending = _prepare_and_resolve_event(client, ws_headers, ws_id, leave_pending=True)
            if not pending:
                raise RuntimeError("The later-sprint technical-change event was not created")
            _ensure_task(client, ws_headers, ws_id, 8)
            summary["accounts"]["workplace_workspace"] = ws_id
            summary["workplace_event"] = pending

            # 5. Five accepted tasks, workplace prerequisites complete, Defence
            # prepared as ready but timer not started.
            defence_headers = student_headers["defence"]
            defence_ws = _create_workspace(client, defence_headers)
            for sequence in range(1, 6):
                task = _ensure_task(client, defence_headers, defence_ws, sequence)
                _submit_and_evaluate(client, defence_headers, defence_ws, task, _artifact_text(task))
                if sequence == 1:
                    _prepare_and_resolve_event(client, defence_headers, defence_ws, resolve=True)
            _complete_defence(client, defence_headers, defence_ws, 1, prepare_only=True)
            summary["accounts"]["defence_workspace"] = defence_ws

            # 6/7. Full 20 tasks, four canonical reviews, completed workplace
            # actions. Account 7 also persists the final assessment and PDF.
            full_headers = student_headers["final"]
            full_ws = None
            for key in ("final", "completed"):
                headers = student_headers[key]
                wid = _create_workspace(client, headers)
                if key == "completed":
                    # Use the final-coverage fixture for this workspace only.
                    with patch.object(internship_workplace_ai, "get_ai_service", lambda: final_dispatch):
                        _run_full_lifecycle(client, headers, wid)
                        completed_result = _json(client.post(
                            f"{_task_base(wid)}/final", headers=headers
                        ))
                        if completed_result.get("status") != "completed":
                            raise RuntimeError(
                                f"Final report failed: {completed_result.get('failure_code') or completed_result.get('blockers')}"
                            )
                        pdf = client.get(f"{_task_base(wid)}/final/pdf", headers=headers)
                        if pdf.status_code != 200 or not pdf.content.startswith(b"%PDF-"):
                            raise RuntimeError("Final PDF was not generated")
                        summary["accounts"]["completed_workspace"] = wid
                        summary["accounts"]["completed_pdf_bytes"] = len(pdf.content)
                else:
                    _run_full_lifecycle(client, headers, wid)
                    final_state = _json(client.get(f"{_task_base(wid)}/final", headers=headers))
                    if final_state.get("status") != "ready":
                        raise RuntimeError(f"Final account is not ready for synthesis: {final_state}")
                    full_ws = wid
            summary["accounts"]["final_workspace"] = full_ws

            # 8. Administrator with normal password hashing and a separate password.
            with SessionLocal() as db:
                admin = User(
                    email=ACCOUNTS["admin"]["email"], full_name=ACCOUNTS["admin"]["name"],
                    password_hash=hash_password(admin_password), student_id=new_student_id(),
                    role="administrator",
                )
                db.add(admin)
                db.commit()
                summary["accounts"]["admin"] = admin.student_id
            admin_login = _json(client.post("/api/auth/login", json={
                "email": ACCOUNTS["admin"]["email"], "password": admin_password,
            }))
            if admin_login.get("role") != "administrator":
                raise RuntimeError("Administrator login did not return the administrator role")
            _json(client.get("/api/admin/dashboard", headers={"Authorization": "Bearer " + admin_login["access_token"]}))

            summary["samples"] = _write_sample_artifacts(summary["task1"], summary["workplace_event"])
            summary.pop("task1", None)
            summary.pop("workplace_event", None)
            summary["status"] = "seeded"
            return summary
        finally:
            client.close()


def _baseline_provider():
    from test_baseline_generation import Provider

    return Provider()


def _run_full_lifecycle(client, headers, workspace_id):
    for sprint in range(1, 5):
        for number in range(1, 6):
            sequence = (sprint - 1) * 5 + number
            task = _ensure_task(client, headers, workspace_id, sequence)
            _submit_and_evaluate(client, headers, workspace_id, task, _artifact_text(task))
            if sequence in {1, 6, 7, 11, 12, 17}:
                _prepare_and_resolve_event(client, headers, workspace_id, resolve=True)
        workspace = _json(client.get(_task_base(workspace_id), headers=headers))
        if workspace.get("status") != "sprint_review":
            raise RuntimeError(f"Sprint {sprint} did not reach sprint_review: {workspace.get('status')}")
        _complete_defence(client, headers, workspace_id, sprint)
        if sprint < 4:
            workspace = _json(client.get(_task_base(workspace_id), headers=headers))
            if workspace.get("status") != "active":
                raise RuntimeError(f"Sprint {sprint} review did not unlock the next sprint")


def _main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--setup", action="store_true", help="Create the demo database and apply current migrations only")
    mode.add_argument("--reset", action="store_true", help="Explicitly drop and rebuild only ai_internship_demo, then seed")
    args = parser.parse_args()

    if args.setup:
        setup_database(reset=False)
        print(f"Created and migrated {DEMO_DATABASE}. The development database was not changed.")
        return

    if args.reset:
        student_password, admin_password = prompt_passwords()
        setup_database(reset=True)
        summary = seed_demo_database(student_password, admin_password)
        _print_summary(summary)
        return

    source, target = resolve_demo_targets()
    _set_app_environment(target)
    _verify_migrated(target)
    status = _demo_seed_status()
    if status == "complete":
        print(f"{DEMO_DATABASE} already contains the complete synthetic demonstration seed. No records changed.")
        return
    if status == "partial":
        raise RuntimeError(
            "The demo database contains partial seed records. Run the script with --reset "
            "to recreate only ai_internship_demo."
        )
    student_password, admin_password = prompt_passwords()
    summary = seed_demo_database(student_password, admin_password)
    _print_summary(summary)


def _print_summary(summary):
    if summary.get("already_seeded"):
        print(f"{DEMO_DATABASE} already contains the complete synthetic demonstration seed. No records changed.")
        return
    print(f"Seeded {DEMO_DATABASE} with synthetic demonstration data.")
    print("No live Gemini request was made. All evaluations use controlled offline fixtures.")
    for key, spec in ACCOUNTS.items():
        print(f"  {spec['email']}  —  {spec['description']}")
    print("Passwords are private and were not printed or stored in source files.")
    samples = summary.get("samples") or {}
    if samples:
        print("Sample artifacts:")
        for label in ("task1_revision", "workplace_change"):
            if samples.get(label):
                print(f"  {samples[label]}")


if __name__ == "__main__":
    try:
        _main()
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        sys.exit(1)
