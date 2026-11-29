"""Isolated tests for the canonical catalogue and staged legacy contract."""

from dataclasses import FrozenInstanceError
from itertools import product

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes.students import router
from app.core.database import get_db
from app.core.security import create_access_token
from app.services.ai import ai_service
from app.services.technical_domain_catalog import (
    CATALOGUE_VERSION,
    DomainRoleValidationError,
    get_domain,
    get_role,
    get_technical_domain,
    is_valid_domain_role_pair,
    list_active_domains,
    list_active_roles,
    list_roles_for_domain,
    list_technical_domains,
    resolve_historical_domain,
    resolve_historical_role,
    validate_domain_role_pair,
)


DOMAIN_NAMES = {
    "web_development": "Web Development",
    "data_analytics": "Data Analytics",
    "mobile_app_development": "Mobile Application Development",
}
ROLES = {
    "frontend_developer": ("web_development", "Frontend Developer"),
    "backend_developer": ("web_development", "Backend Developer"),
    "full_stack_developer": ("web_development", "Full Stack Developer"),
    "data_analyst": ("data_analytics", "Data Analyst"),
    "mobile_app_developer": ("mobile_app_development", "Mobile Application Developer"),
}
HISTORICAL_DOMAINS = {
    "software_development": "Software Development",
    "debugging_code_review": "Debugging and Code Review",
    "devops_cloud_operations": "DevOps / Cloud Operations",
    "cybersecurity_incident_response": "Cybersecurity Incident Response",
    "data_analysis_qa_testing": "Data Analysis / QA Testing",
}


def test_canonical_catalogue_integrity():
    domains = list_active_domains()
    roles = list_active_roles()
    assert CATALOGUE_VERSION == "1.0.0"
    assert [(domain.id, domain.name) for domain in domains] == list(DOMAIN_NAMES.items())
    assert [(role.id, (role.domain_id, role.name)) for role in roles] == list(ROLES.items())
    assert [domain.display_order for domain in domains] == [1, 2, 3]
    assert [role.display_order for role in roles] == [1, 2, 3, 4, 5]
    for domain in domains:
        assert get_domain(domain.id) is domain
        assert tuple(role.id for role in list_roles_for_domain(domain.id)) == tuple(
            role_id for role_id, (parent_id, _) in ROLES.items() if parent_id == domain.id
        )
        assert list_roles_for_domain(domain.id)
    for role in roles:
        assert get_role(role.id) is role
        assert get_domain(role.domain_id).active
    for entry in (*domains, *roles):
        assert entry.active and entry.description.strip()
        with pytest.raises(FrozenInstanceError):
            entry.name = "Changed"


@pytest.mark.parametrize("domain_id,role_id", list(product(DOMAIN_NAMES, ROLES)))
def test_all_canonical_domain_role_combinations(domain_id, role_id):
    expected = ROLES[role_id][0] == domain_id
    assert is_valid_domain_role_pair(domain_id, role_id) is expected
    if expected:
        validate_domain_role_pair(domain_id, role_id)
    else:
        with pytest.raises(DomainRoleValidationError, match="does not belong"):
            validate_domain_role_pair(domain_id, role_id)


@pytest.mark.parametrize("domain_id", [
    "", "unknown", "Web_Development", "web development", "web_development ", "healthcare",
    *HISTORICAL_DOMAINS,
])
def test_invalid_domain_ids_are_not_coerced(domain_id):
    assert get_domain(domain_id) is None
    assert list_roles_for_domain(domain_id) == ()
    assert not is_valid_domain_role_pair(domain_id, "frontend_developer")
    with pytest.raises(DomainRoleValidationError, match="active technical domain ID"):
        validate_domain_role_pair(domain_id, "frontend_developer")


@pytest.mark.parametrize("role_id", [
    "", "unknown", "Frontend_Developer", "frontend-developer", "frontend_developer ",
    "AI Engineer", "ai_engineer", "Frontend Developer",
])
def test_invalid_role_ids_are_not_coerced(role_id):
    assert get_role(role_id) is None
    assert not is_valid_domain_role_pair("web_development", role_id)
    with pytest.raises(DomainRoleValidationError, match="active internship role ID"):
        validate_domain_role_pair("web_development", role_id)


def test_historical_domains_retain_original_metadata_without_role_assignment():
    for domain_id, name in HISTORICAL_DOMAINS.items():
        domain = resolve_historical_domain(domain_id)
        assert domain is get_technical_domain(domain_id)
        assert (domain.id, domain.name, domain.active) == (domain_id, name, False)
        assert domain.technologies
        assert list_roles_for_domain(domain_id) == ()
    assert resolve_historical_domain("unknown") is None
    assert resolve_historical_domain("web_development") is None


@pytest.mark.parametrize("label,role_id", [
    ("Frontend Developer", "frontend_developer"),
    ("Backend Developer", "backend_developer"),
    ("Full Stack Developer", "full_stack_developer"),
    ("Data Analyst", "data_analyst"),
    ("Mobile Developer", "mobile_app_developer"),
    (" mobile developer ", "mobile_app_developer"),
    ("Mobile Application Developer", "mobile_app_developer"),
    ("AI Engineer", None),
    ("Data Engineer", None),
    ("Cybersecurity", None),
    ("DevOps Engineer", None),
])
def test_historical_roles_preserve_labels_and_resolve_only_equivalents(label, role_id):
    result = resolve_historical_role(label)
    assert result.label == label
    assert result.role_id == role_id


def test_bearer_policy_and_stable_catalogue_api_without_db_or_ai(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("Catalogue requests must not acquire a database session or an AI provider")

    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_db] = forbidden
    monkeypatch.setattr(ai_service, "get_ai_service", forbidden)
    with TestClient(app) as client:
        for path in ("/api/technical-catalogue", "/api/technical-domains"):
            assert client.get(path).status_code == 401
        payloads = []
        for student_id in ("catalogue-student-a", "catalogue-student-b"):
            token = create_access_token(student_id=student_id, role="student")
            headers = {"Authorization": f"Bearer {token}"}
            response = client.get("/api/technical-catalogue", headers=headers)
            assert response.status_code == 200
            payloads.append(response.json())
            legacy = client.get("/api/technical-domains", headers=headers)
            assert legacy.status_code == 200
            assert legacy.json() == list_technical_domains()
            assert set(legacy.json()) == {"domains"}
            assert [(item["id"], item["name"]) for item in legacy.json()["domains"]] == list(HISTORICAL_DOMAINS.items())
            assert all(set(item) == {"id", "name", "technologies"} for item in legacy.json()["domains"])

    assert payloads[0] == payloads[1]
    result = payloads[0]
    assert set(result) == {"catalogue_version", "domains", "roles"}
    assert result["catalogue_version"] == "1.0.0"
    assert [(d["id"], d["name"]) for d in result["domains"]] == list(DOMAIN_NAMES.items())
    assert [(r["id"], (r["domain_id"], r["name"])) for r in result["roles"]] == list(ROLES.items())
    for order, domain in enumerate(result["domains"], start=1):
        assert set(domain) == {"id", "name", "description", "active", "display_order", "role_ids"}
        assert domain["active"] is True and domain["display_order"] == order and domain["description"]
        assert domain["role_ids"] == [role["id"] for role in result["roles"] if role["domain_id"] == domain["id"]]
    for order, role in enumerate(result["roles"], start=1):
        assert set(role) == {"id", "name", "description", "active", "display_order", "domain_id"}
        assert role["active"] is True and role["display_order"] == order and role["description"]
