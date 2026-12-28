"""Approved architecture, canonicalisation, prerequisites and correction paths."""

import json

import pytest

from app.services import stack_first_review as review
from test_stack_first_onboarding import CONFIG, GOAL, ReviewProvider, choose_domain, custom_stack, token
from test_technical_onboarding import account, api, checked, postgres


def technology(name, *purposes, responsibility=None):
    return {"name": name, "purposes": purposes, "responsibility": responsibility}


def skill(name, technology_name, extension="py", evidence="source"):
    return {"name": name, "description": f"Implement and explain {name.lower()}.", "technology": technology_name,
            "importance": "CRITICAL", "evidence": evidence, "artifact_extension": extension}


DJANGO = technology("Django", "server_api", "server_persistence")
PG = technology("PostgreSQL", "server_persistence", "relational_query", responsibility="Transactional account records")
MONGO = technology("MongoDB", "server_persistence", responsibility="Document records accessed by a dedicated driver")
API_SKILL = skill("Django request handling", "Django")
PG_SKILL = skill("Relational schemas", "PostgreSQL", "sql", "schema")
MONGO_SKILL = skill("Document data adapter", "MongoDB")
MERN_TEXT = "MERN stack\nMongoDB, Express.js, React, Node.js"


def approved(technologies, skills, role="backend_developer"):
    return {"status": "accepted", "feedback": "The scope supports static implementation evidence.",
            "role_id": role, "technologies": technologies, "skills": skills}


def mern(technologies=()):
    return approved(
        [MONGO, technology("Express", "server_api"), technology("ReactJS", "web_ui"),
         technology("NodeJS", "server_runtime", "server_language"), *technologies],
        [MONGO_SKILL, skill("API routing", "Express", "js"), skill("Components", "ReactJS", "jsx")],
        "full_stack_developer",
    )


class Provider:
    def __init__(self, proposal):
        self.proposal = proposal
        self.calls = []

    async def generate_json(self, prompt, instructions):
        data = json.loads(prompt)["untrusted_data"]
        self.calls.append(data)
        if "proposed_scope" in data:
            return {"status": "approved", "feedback": "Static evidence supports the normalized responsibilities."}
        return self.proposal(data) if callable(self.proposal) else self.proposal


@pytest.mark.parametrize(("description", "expected"), [
    ("Node.js\tExpress.js\n• PostgreSQL，React；TypeScript",
     {"node_js", "express_js", "postgresql", "react", "typescript"}),
    ("HTML, CSS, TypeScript, Vue.js. Vue components for a client-side app; no backend.",
     {"html", "css", "typescript", "vue"}),
    ("HTML, CSS, React, JavaScript, Node.js, Express.js, PostgreSQL. React UI, Express API and relational storage.",
     {"html", "css", "react", "javascript", "node_js", "express_js", "postgresql"}),
])
def test_technology_inventory_keeps_names_and_ignores_prose_fragments(description, expected):
    requested, corrections, unresolved = review._selected_names(description)
    assert set(requested) == expected
    assert not corrections and not unresolved
    assert review._selected_names("Koa, MongoDB")[2] == {"koa": "Koa"}


@pytest.mark.asyncio
@pytest.mark.parametrize("domain,description,proposal,expected,language", [
    ("web_development", "Django, PostgreSQL",
     approved([technology("Python", "server_runtime"), DJANGO, PG], [API_SKILL, PG_SKILL]),
     {"django", "postgresql", "python"}, "Python proficiency"),
    ("web_development", "Python, Django, PostgreSQL",
     approved([technology("Python", "server_language", "server_runtime"), DJANGO, PG],
              [API_SKILL, PG_SKILL, skill("Python proficiency", "Python")]),
     {"django", "postgresql", "python"}, "Python proficiency"),
    ("web_development", "Django, MongoDB",
     approved([DJANGO, MONGO], [API_SKILL, MONGO_SKILL]),
     {"django", "mongodb", "python"}, "Python proficiency"),
    ("web_development", "MongoDB, Django, PostgreSQL",
     approved([DJANGO, MONGO, PG], [API_SKILL, MONGO_SKILL, PG_SKILL]),
     {"django", "postgresql", "mongodb", "python"}, "Python proficiency"),
    ("web_development", "FastAPI, PostgreSQL, MongoDB",
     approved([technology("FastAPI", "server_api"), PG, MONGO],
              [skill("API routing", "FastAPI"), PG_SKILL, MONGO_SKILL]),
     {"fastapi", "postgresql", "mongodb", "python"}, "Python proficiency"),
    ("web_development", "Express.js, MongoDB",
     approved([technology("Express.js", "server_api"), MONGO],
              [skill("Express routing", "Express.js", "js"), MONGO_SKILL]),
     {"express_js", "node_js", "mongodb", "javascript"}, "JavaScript proficiency"),
    ("mobile_app_development", "Flutter",
     approved([technology("Flutter", "mobile_ui")], [skill("Widget composition", "Flutter", "dart")], "mobile_app_developer"),
     {"flutter", "dart"}, "Dart proficiency"),
    ("web_development", "Koa, MongoDB",
     approved([technology("Koa", "server_api"), MONGO], [skill("Middleware composition", "Koa", "js"), MONGO_SKILL]),
     {"mongodb", review.custom_identifier("Koa")}, None),
])
async def test_valid_architectures_are_independently_reviewed(monkeypatch, domain, description, proposal, expected, language):
    fixture = Provider(proposal)
    monkeypatch.setattr(review, "get_ai_service", lambda: fixture)
    result, choices, skills = await review.custom_review(domain, description)
    assert result.status == "accepted"
    assert {item["technology_id"] for item in choices} == expected
    if language:
        assert language in {item["name"] for item in skills}
    assert not any("server_runtime" in item["purposes"] for item in choices if item["technology_id"] == "python")
    assert fixture.calls[-1]["proposed_scope"]["technologies"] == [
        item.model_dump(mode="json", exclude={"purposes"}) for item in result.technologies
    ]


@pytest.mark.asyncio
async def test_ambiguity_is_regenerated_and_persistent_bad_metadata_is_retryable(monkeypatch):
    good = approved([DJANGO, PG], [API_SKILL, PG_SKILL])
    bad = good | {"technologies": [DJANGO]}
    fixture = Provider(lambda data: good if "proposal_correction" in data else bad)
    monkeypatch.setattr(review, "get_ai_service", lambda: fixture)
    assert (await review.custom_review("web_development", "Django, PostgreSQL"))[0].status == "accepted"
    assert "PostgreSQL" in fixture.calls[1]["proposal_correction"]
    monkeypatch.setattr(review, "get_ai_service", lambda: Provider(bad))
    with pytest.raises(review.ReviewUnavailable, match="INVALID_AI_RESPONSE"):
        await review.custom_review("web_development", "Django, PostgreSQL")


@pytest.mark.asyncio
@pytest.mark.parametrize("proposal_languages,submitted_language", [
    ((), ""),
    ((technology("JS", "browser_language", "server_language"),), ""),
    ((technology("JavaScript", "server_language"),), ", JavaScript"),
    ((technology("TypeScript", "server_language"),), ", TypeScript"),
])
async def test_full_stack_merges_prerequisite_purposes(monkeypatch, proposal_languages, submitted_language):
    fixture = Provider(mern(proposal_languages))
    monkeypatch.setattr(review, "get_ai_service", lambda: fixture)
    result, choices, skills = await review.custom_review("web_development", MERN_TEXT + submitted_language)
    language = "typescript" if submitted_language == ", TypeScript" else "javascript"
    assert result.status == "accepted"
    assert len(fixture.calls) == 2 and "proposed_scope" in fixture.calls[1]
    assert {item["technology_id"] for item in choices} == {"express_js", "node_js", "react", "mongodb", language}
    entry = next(item for item in choices if item["technology_id"] == language)
    assert set(entry["purposes"]) == {"browser_language", "server_language"}
    assert sum(item["technology_id"] == language for item in skills) == 1


@pytest.mark.asyncio
@pytest.mark.parametrize("description,proposal,expected,notice", [
    ("Django, PostgrSQL", approved([DJANGO, PG], [API_SKILL, PG_SKILL]),
     {"django", "postgresql", "python"}, "PostgrSQL → PostgreSQL"),
    ("Pyhton, Django, PostgrSQL", approved([technology("Pyhton", "server_language"), DJANGO, PG],
     [skill("Python source", "Pyhton"), API_SKILL, PG_SKILL]),
     {"django", "postgresql", "python"}, "Pyhton → Python, PostgrSQL → PostgreSQL"),
    ("DJANGO ; Postgres", approved([DJANGO, PG], [API_SKILL, PG_SKILL]),
     {"django", "postgresql", "python"}, None),
    ("django, postgresql", approved([DJANGO, PG], [API_SKILL, PG_SKILL]),
     {"django", "postgresql", "python"}, None),
    ("Mongo DB, Expres.js, ReactJS, NodeJS", mern(), {"mongodb", "express_js", "react", "node_js", "javascript"},
     "Expres.js → Express.js"),
    ("Koa.js, Mongo DB", approved([technology("Koa.js", "server_api"), MONGO],
     [skill("Middleware composition", "Koa.js", "js"), MONGO_SKILL]),
     {review.custom_identifier("Koa.js"), "mongodb"}, None),
])
async def test_name_normalisation_preserves_explicit_and_custom_choices(monkeypatch, description, proposal, expected, notice):
    fixture = Provider(proposal)
    monkeypatch.setattr(review, "get_ai_service", lambda: fixture)
    result, choices, _ = await review.custom_review("web_development", description)
    assert result.status == "accepted"
    assert {item["technology_id"] for item in choices} == expected
    assert "proposed_scope" in fixture.calls[-1]
    assert ("Technology name corrected:" in result.feedback) == bool(notice)
    if notice:
        assert notice in result.feedback


@pytest.mark.asyncio
@pytest.mark.parametrize("description,fragment", [
    ("Django, PostgreSQL or MySQL", "Choose one"),
    ("Django, QzxvTool", "QzxvTool"),
])
async def test_unclear_name_cannot_be_silently_replaced(monkeypatch, description, fragment):
    fixture = Provider(approved([DJANGO, PG], [API_SKILL, PG_SKILL]))
    monkeypatch.setattr(review, "get_ai_service", lambda: fixture)
    result, choices, skills = await review.custom_review("web_development", description)
    assert result.status == "requires_revision" and fragment in result.feedback
    assert not choices and not skills
    assert not any("proposed_scope" in call for call in fixture.calls)


@pytest.mark.asyncio
async def test_schema_retry_reports_field_without_logging_value(monkeypatch, caplog):
    good = mern()
    bad = good | {"skills": [good["skills"][0] | {"importance": "private invalid value"}]}
    fixture = Provider(lambda data: good if "response_correction" in data else bad)
    original = fixture.generate_json
    corrections = []

    async def generate(prompt, instructions):
        payload = json.loads(prompt)
        corrections.append(payload.get("response_correction"))
        if corrections[-1]:
            return good
        return await original(prompt, instructions)

    monkeypatch.setattr(fixture, "generate_json", generate)
    monkeypatch.setattr(review, "get_ai_service", lambda: fixture)
    assert (await review.custom_review("web_development", MERN_TEXT))[0].status == "accepted"
    assert corrections == [None, {"stage": "schema", "errors": [{"field": "skills.0.importance", "rule": "enum"}]}, None]
    assert "stage=schema" in caplog.text and "skills.0.importance" in caplog.text
    assert "private invalid value" not in caplog.text


@pytest.mark.asyncio
async def test_provisional_multi_store_concern_is_resolved_and_rechecked(monkeypatch):
    incomplete = approved([DJANGO, PG, MONGO], [API_SKILL, PG_SKILL]) | {
        "status": "requires_revision", "revision_cause": "prerequisite_or_shared_purpose",
        "feedback": "The stores need separate responsibilities.",
    }
    complete = approved([DJANGO, PG, MONGO], [API_SKILL, PG_SKILL, MONGO_SKILL])
    fixture = Provider(lambda data: complete if data.get("proposal_correction") else incomplete)
    monkeypatch.setattr(review, "get_ai_service", lambda: fixture)
    result, _, skills = await review.custom_review("web_development", "Django, PostgreSQL, MongoDB")
    assert result.status == "accepted"
    assert {item["technology_id"] for item in skills} >= {"postgresql", "mongodb"}
    assert "distinct implementation responsibility" in fixture.calls[1]["proposal_correction"]
    assert set(fixture.calls[2]["proposed_scope"]) == {"role_id", "technologies", "skills"}


@pytest.mark.asyncio
@pytest.mark.parametrize("valid", [True, False])
async def test_only_independently_validated_suggestions_are_returned(monkeypatch, valid):
    suggested = {"status": "requires_revision", "feedback": "Remove Docker runtime.",
                 "suggested_stack": ["Django", "PostgreSQL"]}
    fixture = Provider(lambda data: suggested if "Docker" in data["description"] else (
        approved([DJANGO, PG], [API_SKILL, PG_SKILL]) if valid else approved([DJANGO], [API_SKILL])
    ))
    monkeypatch.setattr(review, "get_ai_service", lambda: fixture)
    result, choices, skills = await review.custom_review("web_development", "Django, PostgreSQL, Docker")
    assert result.status == "requires_revision" and not choices and not skills
    assert result.suggested_stack == (["Django", "PostgreSQL"] if valid else [])
    if not valid:
        assert result.suggested_corrections


@pytest.mark.asyncio
async def test_real_scope_failures_remain_actionable(monkeypatch):
    angular = approved([technology("Angular", "web_ui"), technology("JavaScript", "browser_language")],
                       [skill("Components", "Angular", "ts")], "frontend_developer")
    fixture = Provider(angular)
    monkeypatch.setattr(review, "get_ai_service", lambda: fixture)
    mismatch, _, _ = await review.custom_review("data_analytics", "Django, MongoDB")
    assert mismatch.status == "rejected" and "Django" in mismatch.feedback
    incompatible, _, _ = await review.custom_review("web_development", "Angular, JavaScript")
    assert incompatible.status == "requires_revision" and "Angular needs TypeScript" in incompatible.feedback
    overloaded = approved([DJANGO, PG], [skill(f"Skill {i}", "Django") for i in range(13)])
    monkeypatch.setattr(review, "get_ai_service", lambda: Provider(overloaded))
    capacity, _, _ = await review.custom_review("web_development", "Django, PostgreSQL")
    assert capacity.status == "requires_revision" and "twelve" in capacity.feedback
    operational, choices, skills = await review.custom_review("web_development", "Django, PostgreSQL, Docker")
    assert operational.status == "requires_revision" and not choices and not skills


@pytest.mark.asyncio
async def test_executed_tests_cannot_enter_the_approved_scope(monkeypatch):
    bad = skill("Backend testing", "Django", "py", "tests_as_source") | {
        "description": "Write and execute unit and integration tests."
    }
    good = skill("Backend testing", "Django", "py", "tests_as_source")
    fixture = Provider(lambda data: approved([DJANGO, PG], [API_SKILL, PG_SKILL, good if data.get("proposal_correction") else bad]))
    monkeypatch.setattr(review, "get_ai_service", lambda: fixture)
    result, _, approved_skills = await review.custom_review("web_development", "Django, PostgreSQL")
    assert result.status == "accepted"
    assert "operational skills" in fixture.calls[1]["proposal_correction"]
    assert all("execute" not in item["description"] for item in approved_skills)


@pytest.mark.parametrize("description,proposal,technologies", [
    ("MongoDB, Django, PostgreSQL", approved([DJANGO, PG, MONGO], [API_SKILL, PG_SKILL, MONGO_SKILL]),
     {"django", "postgresql", "mongodb", "python"}),
    (MERN_TEXT, mern(), {"mongodb", "express_js", "react", "node_js", "javascript"}),
    ("Django, PostgrSQL", approved([DJANGO, PG], [API_SKILL, PG_SKILL]), {"django", "postgresql", "python"}),
])
def test_custom_stack_can_be_confirmed_and_rated(api, monkeypatch, description, proposal, technologies):
    client, _ = api
    headers, _ = account(client)
    monkeypatch.setattr(review, "get_ai_service", ReviewProvider)
    checked(client.post(GOAL, headers=headers))
    domain = choose_domain(client, headers)
    fixture = Provider(proposal)
    monkeypatch.setattr(review, "get_ai_service", lambda: fixture)
    chosen = checked(custom_stack(client, headers, domain, description))
    assert {item["technology_id"] for item in chosen["technologies"]} == technologies
    if description == "Django, PostgrSQL":
        resumed = checked(client.get(CONFIG, headers=headers))["draft"]
        assert "Technology name corrected: PostgrSQL → PostgreSQL." in chosen["feedback"] == resumed["feedback"]
    ratings = [{"skill_id": item["id"], "rating": 3} for item in chosen["skills"]]
    checked(client.put(CONFIG + "/ratings", headers=headers, json=token(chosen) | {"ratings": ratings}), 409)
    checked(client.post(CONFIG + "/stack/confirm", headers=headers, json=token(chosen)))
    rated = checked(client.put(CONFIG + "/ratings", headers=headers, json=token(chosen) | {"ratings": ratings}))
    assert len(rated["ratings"]) == len(ratings) and all(value == 3 for value in rated["ratings"].values())
