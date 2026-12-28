"""Trace browser-created synthetic custom stacks through baseline and blueprint context."""

import json
import os
from contextlib import closing

from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session

target = make_url(os.environ["DATABASE_URL"])
assert (target.host, target.port, target.database) == ("127.0.0.1", 55468, "aiwse_p004_browser")
os.environ["GEMINI_API_KEY"] = ""

from app.core.database import engine
from app.main import app
from app.models import TechnicalProfileRevision, TechnologyStackCandidate, User
from app.services import baseline_generation
from app.services.baseline_handoff import Handoff
from app.services.internship_blueprint import build_context
from test_baseline_generation import Provider


def checked(response):
    assert response.status_code == 200, (response.status_code, response.json().get("detail"))
    return response.json()


with Session(engine) as db:
    emails = db.scalars(select(User.email).where(
        User.email.like("p004-browser-%"),
        User.student_id.in_(select(TechnicalProfileRevision.student_id).join(
            TechnologyStackCandidate, TechnologyStackCandidate.profile_revision_id == TechnicalProfileRevision.id
        ).where(TechnologyStackCandidate.source == "custom")),
    )).all()
assert len(emails) == 5

with closing(TestClient(app)) as client:
    for email in emails:
        logged = checked(client.post("/api/auth/login", json={"email": email, "password": "Disposable-fixture-password"}))
        headers = {"Authorization": "Bearer " + logged["access_token"]}
        profile = checked(client.get("/api/students/me/technical-profile-v2", headers=headers))["finalized"]
        assert profile and all(item["self_rating"] == 3 for item in profile["skills"])
        provider = Provider()
        baseline_generation.get_ai_service = lambda: provider
        root = "/api/baseline-v2"
        ready = checked(client.post(root + "/prepare", headers=headers))
        assert ready["status"] == "ready"
        url = root + "/" + ready["id"]
        active = checked(client.post(url + "/start", headers=headers))
        assert len(active["questions"]) == 24
        checked(client.post(url + "/submit", headers=headers))
        handoff = Handoff.model_validate(checked(client.get(root + "/handoff", headers=headers)))
        blueprint = build_context(handoff).input
        baseline = provider.calls[0]["context"]
        role = profile["revision"]["role_id"]
        assert blueprint["role"]["role_id"] == baseline["role_id"] == role
        assert blueprint["domain_id"] == baseline["domain_id"] == profile["revision"]["domain_id"]
        assert blueprint["technology_assignments"] == baseline["technology_assignments"] == handoff.confirmed_technologies
        ratings = {skill["id"]: skill["self_rating"] for skill in profile["skills"]}
        assert {skill["id"]: skill["self_rating"] for skill in blueprint["skills"]} == ratings
        assert {slot["skill"]["skill_id"]: slot["self_rating"]
                for slot in baseline["slots"] if slot["self_rating"] is not None} == ratings
        assert "career_goal" not in baseline and "career_goal" not in blueprint
        print(json.dumps({"role": role, "technologies": baseline["technology_assignments"], "ratings": ratings,
                          "blueprint_slots": sum(len(sprint["slots"]) for sprint in blueprint["role"]["sprints"])}))
