"""Opt-in synthetic P0-04 checks. The shared fixture uses disposable PostgreSQL."""

import json
import os
import time
from pathlib import Path

import httpx
import pytest

from app.core.config import settings
from app.services.ai.ai_service import generation_provider_failure
from test_technical_onboarding import (
    CONFIG, PROFILE, ROOT, account, api, bound_token, checked, confirm_and_rate,
    postgres, select_domain, select_popular,
)


CASES = (
    ("frontend_developer", "web_development", "Build accessible interfaces as a frontend developer",
     "HTML, CSS, TypeScript, Vue.js. Vue components for a client-side app; no backend.", "Flutter, Dart"),
    ("backend_developer", "web_development", "Develop web APIs and data services as a backend developer",
     "Python, Django, PostgreSQL. Django REST-style API endpoints and relational persistence.", "Flutter, Dart"),
    ("full_stack_developer", "web_development", "Build accessible end-to-end applications as a full-stack developer",
     "HTML, CSS, React, JavaScript, Node.js, Express.js, PostgreSQL. React UI, Express API and relational storage.",
     "Flutter, Dart"),
    ("data_analyst", "data_analytics", "Become a data analyst who explains trends in public datasets",
     "Python, pandas, Matplotlib, SQLite, SQL. Clean CSVs, query SQLite and plot summaries.", "Flutter, Dart"),
    ("mobile_app_developer", "mobile_app_development", "Develop accessible mobile applications",
     "Flutter, Dart, SQLite. Flutter UI and Dart app logic with local SQLite persistence.", "HTML, CSS, Vue.js"),
)


@pytest.mark.skipif(os.getenv("P004_LIVE_APPROVED") != "1", reason="Explicit live verification only")
def test_p004_live(api, monkeypatch):
    assert settings.GEMINI_MODEL == "gemini-3.5-flash-lite" and settings.GEMINI_API_KEY
    output = Path(os.environ["P004_LIVE_OUTPUT"])
    client, _ = api
    total = 0
    in_flight = False
    unavailable = 0
    finished_roles = set()
    stage = "setup"
    role = ""
    deadline = time.monotonic() + 2400
    send = httpx.AsyncClient.send

    def record(**item):
        with output.open("a", encoding="utf-8") as log:
            log.write(json.dumps({"role": role, "stage": stage, **item}) + "\n")

    async def guard(instance, request, **kwargs):
        nonlocal total, in_flight, unavailable
        assert request.method == "POST" and str(request.url) == (
            "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"
        )
        if (total >= 40 or in_flight or unavailable >= 3 or time.monotonic() >= deadline
                or stage not in {"goal", "valid_custom", "invalid_custom"}):
            pytest.fail("Provider request outside authorized P0-04 budget or scope")
        total += 1
        record(request=total, dispatch=True)
        in_flight = True
        started = time.monotonic()
        result = {"request": total}
        try:
            response = await send(instance, request, **kwargs)
            result["http_status"] = response.status_code
            unavailable = unavailable + 1 if response.status_code in {408, 429, 500, 502, 503, 504} else 0
            try:
                body = response.json()
                result["provider_status"] = body.get("error", {}).get("status")
                result["usage"] = {k: v for k, v in body.get("usageMetadata", {}).items() if type(v) is int}
            except (ValueError, AttributeError):
                result["invalid_envelope"] = True
            if response.status_code in {401, 403, 404}:
                pytest.fail("Provider credentials or model require intervention")
            if response.status_code == 429:
                try:
                    response.raise_for_status()
                except httpx.HTTPStatusError as exc:
                    if generation_provider_failure(exc) == "provider_quota_exhausted":
                        pytest.fail("Provider quota exhausted")
            return response
        finally:
            in_flight = False
            record(**result, seconds=round(time.monotonic() - started, 3))

    def submit_review(target, **options):
        before = total
        response = client.post(target, **options)
        body = response.json()
        detail = body.get("detail")
        record(api_status=response.status_code, result=body.get("status"), requests=total - before,
               failure=detail.get("code") if isinstance(detail, dict) else None)
        return body

    monkeypatch.setattr(httpx.AsyncClient, "send", guard)
    for role, domain, goal, valid, invalid in CASES:
        stage = "setup"
        headers, _ = account(client)
        checked(client.put(ROOT, headers=headers, json={"career_goal": goal, "domain": "Education"}))
        stage = "goal"
        goal_result = submit_review(PROFILE + "/career-goal/validate", headers=headers)
        if goal_result.get("status") != "approved":
            continue
        count = total
        assert checked(client.post(PROFILE + "/career-goal/validate", headers=headers)) == goal_result
        assert total == count
        stage = "setup"
        popular = select_popular(client, headers, role)
        assert popular["role_id"] == role and total == count
        draft = select_domain(client, headers, domain, popular["expected_version"])
        stage = "invalid_custom"
        invalid_result = submit_review(CONFIG + "/stack", headers=headers, json={
            "expected_version": draft["expected_version"], "description": invalid,
        })
        if invalid_result.get("status") == "accepted":
            record(incompatible_stack_accepted=True)
            continue
        draft = checked(client.get(CONFIG, headers=headers))["draft"]
        stage = "valid_custom"
        custom = submit_review(CONFIG + "/stack", headers=headers, json={
            "expected_version": draft["expected_version"], "description": valid,
        })
        if custom.get("status") != "accepted" or custom.get("role_id") != role:
            continue
        stage = "setup"
        rated = confirm_and_rate(client, headers, custom)
        finished = checked(client.post(CONFIG + "/finalize", headers=headers, json=bound_token(rated)))
        assert checked(client.get(PROFILE, headers=headers))["finalized"] == finished
        assert checked(client.get(CONFIG, headers=headers))["next_action"] == "prepare_baseline"
        assert set(rated["ratings"]) == {skill["id"] for skill in finished["skills"]}
        record(finalized=True, technologies=custom["technologies"], skills=custom["skills"])
        if invalid_result.get("status") in {"rejected", "requires_revision"}:
            finished_roles.add(role)
    assert finished_roles == {case[0] for case in CASES}
