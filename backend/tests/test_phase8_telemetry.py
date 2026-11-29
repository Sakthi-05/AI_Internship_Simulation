"""Validate pre-workspace correlation and publication using simulated transport."""

from types import SimpleNamespace
from datetime import datetime, timezone

from jose import jwt

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token
from app.models import InternshipAIRequest, InternshipWorkspace
from app.services import baseline_generation, internship_blueprint, internship_task_generation
from app.services.baseline_lifecycle import now
from app.services.internship_telemetry import transport_result
from test_baseline_generation import Provider
from test_internship_blueprints import BlueprintProvider
from test_internship_submissions import AdaptiveProvider, bootstrap
from test_technical_onboarding import account, api, postgres


def observed(provider):
    original = provider.generate_json

    async def request(*args):
        started = now()
        result = await original(*args)
        transport_result("controlled-transport", started, SimpleNamespace(status_code=200),
                         {"usageMetadata": {"totalTokenCount": 10}}, "provider_success")
        return result

    provider.generate_json = request
    return provider


def test_pre_workspace_operators_publish_correlated_requests(api, postgres, monkeypatch):
    client, sessions = api
    headers, student = account(client)
    monkeypatch.setattr(baseline_generation, "get_ai_service", lambda: observed(Provider()))
    monkeypatch.setattr(internship_blueprint, "get_ai_service", lambda: observed(BlueprintProvider(sessions)))
    monkeypatch.setattr(internship_task_generation, "get_ai_service", lambda: AdaptiveProvider(sessions))
    bootstrap(client, headers, "frontend_developer")
    with Session(postgres) as db:
        workspace = db.scalar(select(InternshipWorkspace).where(InternshipWorkspace.student_id == student))
        for operation, reference in (("baseline_generation", workspace.baseline_attempt_id),
                                     ("blueprint_generation", workspace.blueprint_id)):
            rows = db.scalars(select(InternshipAIRequest).where(InternshipAIRequest.reference_id == reference)
                              .order_by(InternshipAIRequest.attempt)).all()
            assert [row.attempt for row in rows] == [1, 2]
            assert len({row.operation_id for row in rows}) == 1
            assert all(row.operation == operation and row.workspace_id is None and row.published_at
                       and row.outcome == "validated" and row.http_status == 200 for row in rows)


def test_protected_routes_reject_invalid_expired_and_wrong_role_tokens(api):
    client, _ = api
    _, student = account(client)
    token = create_access_token(student_id=student, role="student")
    first, payload, signature = token.split(".")
    wrong_signature = ("B" if signature[0] == "A" else "A") + signature[1:]
    expired = jwt.encode({"sub": student, "role": "student",
                          "exp": int(datetime.now(timezone.utc).timestamp()) - 60},
                         settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)
    for invalid in ("malformed", expired, ".".join((first, payload, wrong_signature))):
        assert client.get("/api/internships-v2/history",
                          headers={"Authorization": "Bearer " + invalid}).status_code == 401
    inconsistent = create_access_token(student_id=student, role="administrator")
    assert client.get("/api/admin/internships-v2",
                      headers={"Authorization": "Bearer " + inconsistent}).status_code == 403
