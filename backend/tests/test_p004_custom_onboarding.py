import json

import pytest

from app.services import baseline_generation, stack_first_review
from test_baseline_generation import Provider as BaselineProvider
from test_technical_onboarding import (
    CONFIG, PROFILE, account, api, bound_token, checked, confirm_and_rate, postgres, select_domain,
)


CUSTOM_SCOPES = [
    ("frontend_developer", "web_development", "angular_frontend"),
    ("backend_developer", "web_development", "javascript_backend"),
    ("full_stack_developer", "web_development", "angular_java"),
    ("data_analyst", "data_analytics", "r_analytics"),
    ("mobile_app_developer", "mobile_app_development", "react_native_mobile"),
]


def finalize_custom_profile(client, headers, monkeypatch, role, domain, template):
    from test_stack_first_onboarding import ReviewProvider

    scoped = next(item for item in stack_first_review.popular_scope(domain) if item["id"] == template)
    technologies = scoped["technologies"]
    labels = {item["technology_id"]: item["technology_label"] for item in technologies}
    description = ", ".join(labels.values())

    class ScopedReview(ReviewProvider):
        async def generate_json(self, prompt, instructions):
            data = json.loads(prompt)["untrusted_data"]
            if "description" in data and "proposed_scope" not in data:
                self.calls.append(data)
                assert data["description"] == description
                return {
                    "status": "accepted", "role_id": role, "feedback": "Supported static scope.",
                    "technologies": [{"name": item["technology_label"], "purposes": item["purposes"]} for item in technologies],
                    "skills": [{key: skill[key] for key in (
                        "name", "description", "importance", "evidence", "artifact_extension",
                    )} | {"technology": labels[skill["technology_id"]]} for skill in scoped["skills"]],
                }
            return await super().generate_json(prompt, instructions)

    review = ScopedReview()
    monkeypatch.setattr(stack_first_review, "get_ai_service", lambda: review)
    checked(client.post(PROFILE + "/career-goal/validate", headers=headers))
    draft = select_domain(client, headers, domain)
    invalid = "Flutter, Dart" if role != "mobile_app_developer" else "HTML, CSS, Vue.js"
    rejected = checked(client.post(CONFIG + "/stack", headers=headers, json={
        "expected_version": draft["expected_version"], "description": invalid,
    }))
    assert rejected["status"] == "rejected" and len(review.calls) == 1
    assert checked(client.get(CONFIG, headers=headers))["next_action"] == "select_stack"

    custom = checked(client.post(CONFIG + "/stack", headers=headers, json={
        "expected_version": draft["expected_version"], "description": description,
    }))
    assert custom["status"] == "accepted" and custom["role_id"] == role
    assert len(review.calls) == 3
    rated = confirm_and_rate(client, headers, custom)
    final = checked(client.post(CONFIG + "/finalize", headers=headers, json=bound_token(rated)))
    assert checked(client.get(PROFILE, headers=headers))["finalized"] == final
    assert set(rated["ratings"]) == {skill["id"] for skill in final["skills"]}
    assert checked(client.get(CONFIG, headers=headers))["next_action"] == "prepare_baseline"
    return final, labels, rated["ratings"]


@pytest.mark.parametrize(("role", "domain", "template"), CUSTOM_SCOPES)
def test_custom_onboarding_publishes_the_rated_stack_to_baseline(api, monkeypatch, role, domain, template):
    client, _ = api
    headers, _ = account(client)
    _, labels, ratings = finalize_custom_profile(client, headers, monkeypatch, role, domain, template)
    baseline = BaselineProvider()
    monkeypatch.setattr(baseline_generation, "get_ai_service", lambda: baseline)
    assert checked(client.post("/api/baseline-v2/prepare", headers=headers))["status"] == "ready"
    context = baseline.calls[0]["context"]
    assert context["role_id"] == role and context["domain_id"] == domain
    assert {item["technology_id"]: item["technology_label"] for item in context["technology_assignments"]} == labels
    skills = {slot["skill"]["skill_id"] for slot in context["slots"] if slot.get("self_rating") is not None}
    assert skills == set(ratings)
    assert all(slot["self_rating"] == 1 for slot in context["slots"] if slot.get("self_rating") is not None)
