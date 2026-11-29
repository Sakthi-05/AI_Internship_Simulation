"""Canonical internship domains and roles, alongside legacy technology ratings.

The internship catalogue is separate from company industries and competencies.
The legacy catalogue still supplies domain technologies to technical profiles.
Both catalogues are application configuration.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from app.services.assessment_service import SKILL_CATALOG


@dataclass(frozen=True)
class Technology:
    id: str
    name: str
    description: str
    catalog_skill_name: str | None = None


@dataclass(frozen=True)
class TechnicalDomain:
    id: str
    name: str
    technologies: tuple[Technology, ...]
    active: bool = False


@dataclass(frozen=True, slots=True)
class InternshipDomain:
    id: str
    name: str
    description: str
    display_order: int
    active: bool = True


@dataclass(frozen=True, slots=True)
class InternshipRole:
    id: str
    domain_id: str
    name: str
    description: str
    display_order: int
    active: bool = True


@dataclass(frozen=True, slots=True)
class HistoricalRoleResolution:
    label: str
    role_id: str | None


CATALOGUE_VERSION = "1.0.0"

_INTERNSHIP_DOMAINS = (
    InternshipDomain(
        "web_development", "Web Development",
        "Design and development of web-based applications, including user interfaces, server-side services, databases and integrated full-stack solutions.",
        1,
    ),
    InternshipDomain(
        "data_analytics", "Data Analytics",
        "Collection, preparation, transformation, exploration, analysis and visualization of data to derive meaningful findings and support decisions.",
        2,
    ),
    InternshipDomain(
        "mobile_app_development", "Mobile Application Development",
        "Design and development of mobile applications, including user interfaces, navigation, application state, data persistence and API integration.",
        3,
    ),
)

_INTERNSHIP_ROLES = (
    InternshipRole(
        "frontend_developer", "web_development", "Frontend Developer",
        "Develops responsive and interactive web interfaces, reusable UI components, client-side application logic and API integrations.",
        1,
    ),
    InternshipRole(
        "backend_developer", "web_development", "Backend Developer",
        "Develops server-side application logic, APIs, database interactions, authentication, authorization and reliable backend services.",
        2,
    ),
    InternshipRole(
        "full_stack_developer", "web_development", "Full Stack Developer",
        "Develops integrated web applications by connecting frontend interfaces, backend services and persistent databases.",
        3,
    ),
    InternshipRole(
        "data_analyst", "data_analytics", "Data Analyst",
        "Prepares, analyzes and visualizes datasets, identifies patterns and communicates evidence-based findings.",
        4,
    ),
    InternshipRole(
        "mobile_app_developer", "mobile_app_development", "Mobile Application Developer",
        "Develops mobile application interfaces, navigation, state management, data persistence and integrated application features.",
        5,
    ),
)

_INTERNSHIP_DOMAINS_BY_ID = {domain.id: domain for domain in _INTERNSHIP_DOMAINS}
_INTERNSHIP_ROLES_BY_ID = {role.id: role for role in _INTERNSHIP_ROLES}
_HISTORICAL_ROLE_IDS_BY_LABEL = {role.name.casefold(): role.id for role in _INTERNSHIP_ROLES}
_HISTORICAL_ROLE_IDS_BY_LABEL["mobile developer"] = "mobile_app_developer"


class DomainRoleValidationError(ValueError):
    """The requested IDs do not identify an active domain and one of its roles."""


def list_active_domains() -> tuple[InternshipDomain, ...]:
    return tuple(sorted(
        (domain for domain in _INTERNSHIP_DOMAINS if domain.active),
        key=lambda domain: domain.display_order,
    ))


def list_active_roles() -> tuple[InternshipRole, ...]:
    return tuple(sorted(
        (role for role in _INTERNSHIP_ROLES if role.active),
        key=lambda role: role.display_order,
    ))


def get_domain(domain_id: str) -> InternshipDomain | None:
    return _INTERNSHIP_DOMAINS_BY_ID.get(domain_id)


def get_role(role_id: str) -> InternshipRole | None:
    return _INTERNSHIP_ROLES_BY_ID.get(role_id)


def list_roles_for_domain(domain_id: str) -> tuple[InternshipRole, ...]:
    domain = get_domain(domain_id)
    if domain is None or not domain.active:
        return ()
    return tuple(role for role in list_active_roles() if role.domain_id == domain.id)


def validate_domain_role_pair(domain_id: str, role_id: str) -> None:
    domain = get_domain(domain_id)
    if domain is None or not domain.active:
        raise DomainRoleValidationError("Expected an active technical domain ID")
    role = get_role(role_id)
    if role is None or not role.active:
        raise DomainRoleValidationError("Expected an active internship role ID")
    if role.domain_id != domain.id:
        raise DomainRoleValidationError("The internship role does not belong to the selected technical domain")


def is_valid_domain_role_pair(domain_id: str, role_id: str) -> bool:
    try:
        validate_domain_role_pair(domain_id, role_id)
    except DomainRoleValidationError:
        return False
    return True


def resolve_historical_role(role_label: str) -> HistoricalRoleResolution:
    """Preserve the original role label and resolve only known equivalents."""
    return HistoricalRoleResolution(
        label=role_label,
        role_id=_HISTORICAL_ROLE_IDS_BY_LABEL.get(role_label.strip().casefold()),
    )


def _slug(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")


_SKILL_DETAILS = {
    name.casefold(): {"category": category, "description": description}
    for name, category, description in SKILL_CATALOG
}


def _technology(name: str, description: str, *, skill_name: str | None = None) -> Technology:
    return Technology(id=_slug(name), name=name, description=description, catalog_skill_name=skill_name)


TECHNICAL_DOMAINS: tuple[TechnicalDomain, ...] = (
    TechnicalDomain(
        id="software_development",
        name="Software Development",
        technologies=(
            _technology("Java", "Java programming language."),
            _technology("Python", "General-purpose language used across backend and data work.", skill_name="Python"),
            _technology("JavaScript", "Language used by browser and full-stack applications.", skill_name="JavaScript"),
            _technology("React", "Component UI library.", skill_name="React"),
            _technology("Node.js", "JavaScript runtime for server-side applications."),
            _technology("FastAPI", "Python API framework.", skill_name="FastAPI"),
            _technology("SQL", "Querying and shaping relational data.", skill_name="SQL"),
            _technology("MongoDB", "Document-oriented NoSQL database."),
        ),
    ),
    TechnicalDomain(
        id="debugging_code_review",
        name="Debugging and Code Review",
        technologies=(
            _technology("Java", "Java programming language."),
            _technology("Python", "General-purpose language used across backend and data work.", skill_name="Python"),
            _technology("JavaScript", "Language used by browser and full-stack applications.", skill_name="JavaScript"),
            _technology("Git", "Version control and collaborative change history.", skill_name="Git"),
            _technology("GitHub", "Hosted source control and code review workflows."),
            _technology("IDE debugging tools", "Debugger features such as breakpoints, stepping, and variable inspection."),
            _technology("Testing", "Proving behavior with automated checks.", skill_name="Testing"),
            _technology("Debugging", "Finding and isolating defects from evidence.", skill_name="Debugging"),
        ),
    ),
    TechnicalDomain(
        id="devops_cloud_operations",
        name="DevOps / Cloud Operations",
        technologies=(
            _technology("Linux", "Operating system and command-line administration."),
            _technology("Docker", "Packaging and running services consistently.", skill_name="Docker"),
            _technology("Kubernetes", "Container orchestration platform."),
            _technology("AWS", "Amazon Web Services cloud platform."),
            _technology("CI/CD", "Continuous integration and delivery pipelines."),
            _technology("Git", "Version control and collaborative change history.", skill_name="Git"),
            _technology("Terraform", "Infrastructure as code tooling."),
        ),
    ),
    TechnicalDomain(
        id="cybersecurity_incident_response",
        name="Cybersecurity Incident Response",
        technologies=(
            _technology("Linux", "Operating system and command-line administration."),
            _technology("Networking", "Network protocols, traffic, and connectivity fundamentals."),
            _technology("Wireshark", "Network protocol analysis tool."),
            _technology("Nmap", "Network discovery and security auditing tool."),
            _technology("SIEM tools", "Security information and event management platforms."),
            _technology("Python", "General-purpose language used across backend and data work.", skill_name="Python"),
            _technology("Security fundamentals", "Core security concepts including vulnerabilities, controls, and incident handling."),
        ),
    ),
    TechnicalDomain(
        id="data_analysis_qa_testing",
        name="Data Analysis / QA Testing",
        technologies=(
            _technology("Python", "General-purpose language used across backend and data work.", skill_name="Python"),
            _technology("SQL", "Querying and shaping relational data.", skill_name="SQL"),
            _technology("Pandas", "Python library for data analysis and tabular data."),
            _technology("NumPy", "Python library for numerical computing."),
            _technology("Power BI", "Business intelligence and data visualization platform."),
            _technology("Excel", "Spreadsheet tool for analysis and reporting."),
            _technology("Selenium", "Browser automation framework for testing."),
            _technology("PyTest", "Python testing framework."),
            _technology("Testing", "Proving behavior with automated checks.", skill_name="Testing"),
        ),
    ),
)

_DOMAINS_BY_ID = {domain.id: domain for domain in TECHNICAL_DOMAINS}


def list_technical_domains() -> dict[str, list[dict[str, Any]]]:
    """Serialize the approved domain catalog without database access or writes."""
    domains = []
    for domain in TECHNICAL_DOMAINS:
        technologies = []
        for technology in domain.technologies:
            existing = _SKILL_DETAILS.get(technology.catalog_skill_name.casefold()) if technology.catalog_skill_name else None
            technologies.append({
                "id": technology.id,
                "name": technology.name,
                "category": existing["category"] if existing else "technical",
                "description": existing["description"] if existing else technology.description,
                "in_skill_catalog": existing is not None,
            })
        domains.append({"id": domain.id, "name": domain.name, "technologies": technologies})
    return {"domains": domains}


def get_technical_domain(domain_id: str) -> TechnicalDomain | None:
    """Look up a legacy domain for the existing technical-profile workflow."""
    return _DOMAINS_BY_ID.get(domain_id)


def resolve_historical_domain(domain_id: str) -> TechnicalDomain | None:
    """Resolve a retired ID to its original metadata without remapping it."""
    return get_technical_domain(domain_id)
