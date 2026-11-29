"""Immutable predefined role skills and validation for future applicable catalogues."""

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from app.services.technical_domain_catalog import get_role


SKILL_CATALOGUE_VERSION = "1.0.0"


class SkillSource(StrEnum):
    ROLE_SPECIFIC = "ROLE_SPECIFIC"
    STACK_SPECIFIC = "STACK_SPECIFIC"
    ADDITIONAL = "ADDITIONAL"


class SkillImportance(StrEnum):
    CRITICAL = "CRITICAL"
    INTERMEDIATE = "INTERMEDIATE"
    OPTIONAL = "OPTIONAL"


def resolve_assessment_weight(importance: SkillImportance) -> int:
    return _IMPORTANCE_WEIGHTS[SkillImportance(importance)]


_IMPORTANCE_WEIGHTS = {
    SkillImportance.CRITICAL: 3,
    SkillImportance.INTERMEDIATE: 2,
    SkillImportance.OPTIONAL: 1,
}


@dataclass(frozen=True, slots=True)
class SkillDefinition:
    id: str
    role_id: str
    name: str
    description: str
    source: SkillSource
    importance: SkillImportance
    display_order: int
    active: bool = True

    @property
    def assessment_weight(self) -> int:
        return resolve_assessment_weight(self.importance)


class SkillCatalogueValidationError(ValueError):
    """The requested skill, role, self-rating or applicable catalogue is invalid."""


class SkillRatingNotice(StrEnum):
    MANDATORY_PREFERENCE_CONFLICT = "MANDATORY_PREFERENCE_CONFLICT"
    CRITICAL_KNOWLEDGE_GAP = "CRITICAL_KNOWLEDGE_GAP"


SELF_RATING_SCALE = (
    (0, "Student does not want to work with the skill or technology."),
    (1, "Student wants to work with it but has no prior knowledge."),
    (2, "Basic theoretical knowledge."),
    (3, "Basic implementation ability."),
    (4, "Independent working ability."),
    (5, "High confidence and proficiency."),
)


def _role_definitions(
    role_id: str,
    entries: tuple[tuple[str, str, str, SkillImportance], ...],
) -> tuple[SkillDefinition, ...]:
    return tuple(
        SkillDefinition(skill_id, role_id, name, description, SkillSource.ROLE_SPECIFIC, importance, order)
        for order, (skill_id, name, description, importance) in enumerate(entries, start=1)
    )


_ROLE_SKILLS = (
    *_role_definitions(
        "frontend_developer",
        (
            ("frontend_component_architecture", "Component architecture",
             "Organize reusable UI components with clear responsibilities and interfaces.", SkillImportance.CRITICAL),
            ("frontend_ui_implementation", "UI implementation",
             "Build browser interfaces from designs using semantic markup and styling.", SkillImportance.CRITICAL),
            ("frontend_state_management", "State management",
             "Model and update client state consistently across interacting components.", SkillImportance.CRITICAL),
            ("frontend_api_integration", "API integration",
             "Connect browser features to APIs and handle loading, success and failure states.", SkillImportance.CRITICAL),
            ("frontend_responsive_design", "Responsive design",
             "Adapt web layouts and controls to different viewport sizes.", SkillImportance.INTERMEDIATE),
            ("frontend_form_handling", "Form handling",
             "Capture, validate and submit user input with clear feedback.", SkillImportance.INTERMEDIATE),
            ("frontend_client_side_routing", "Client-side routing",
             "Map browser URLs to views and handle navigation in the client.", SkillImportance.INTERMEDIATE),
            ("frontend_browser_storage", "Browser storage",
             "Persist appropriate client data using browser storage and manage its lifetime.", SkillImportance.INTERMEDIATE),
            ("frontend_web_accessibility", "Web accessibility",
             "Build interfaces usable with keyboards, screen readers and other assistive tools.", SkillImportance.INTERMEDIATE),
        ),
    ),
    *_role_definitions(
        "backend_developer",
        (
            ("backend_api_development", "API development",
             "Implement service endpoints with predictable contracts, status codes and errors.", SkillImportance.CRITICAL),
            ("backend_database_design", "Database design",
             "Model entities and relationships with appropriate database constraints.", SkillImportance.CRITICAL),
            ("backend_business_logic", "Business logic",
             "Translate application rules into consistent server-side behavior.", SkillImportance.CRITICAL),
            ("backend_authentication", "Authentication",
             "Verify user identity and handle credentials and sessions securely.", SkillImportance.CRITICAL),
            ("backend_authorization", "Authorization",
             "Enforce ownership and permissions when accessing protected resources.", SkillImportance.CRITICAL),
            ("backend_data_validation", "Data validation",
             "Check incoming data against schemas and application invariants.", SkillImportance.INTERMEDIATE),
            ("backend_database_transactions", "Database transactions",
             "Group related writes so they commit or roll back together.", SkillImportance.INTERMEDIATE),
            ("backend_data_access", "Data access",
             "Retrieve and update persisted records using appropriate queries and mappings.", SkillImportance.INTERMEDIATE),
            ("backend_api_documentation", "API documentation",
             "Describe endpoint inputs, responses, errors and authentication requirements.", SkillImportance.INTERMEDIATE),
        ),
    ),
    *_role_definitions(
        "full_stack_developer",
        (
            ("full_stack_ui_implementation", "UI implementation",
             "Build web views that present service data and support user workflows.", SkillImportance.CRITICAL),
            ("full_stack_component_architecture", "Component architecture",
             "Structure reusable interface components around application responsibilities.", SkillImportance.CRITICAL),
            ("full_stack_state_management", "State management",
             "Coordinate client state with server responses and user interactions.", SkillImportance.CRITICAL),
            ("full_stack_api_development", "API development",
             "Design and implement service contracts used by the web application.", SkillImportance.CRITICAL),
            ("full_stack_database_design", "Database design",
             "Design persistent models that support end-to-end application workflows.", SkillImportance.CRITICAL),
            ("full_stack_client_server_integration", "Client-server integration",
             "Connect views, APIs and persistence into complete application workflows.", SkillImportance.CRITICAL),
            ("full_stack_authentication_and_authorization", "Authentication and authorization",
             "Integrate identity checks and permissions across client and server boundaries.", SkillImportance.CRITICAL),
            ("full_stack_business_logic", "Business logic",
             "Implement domain rules consistently across application layers.", SkillImportance.CRITICAL),
            ("full_stack_responsive_design", "Responsive design",
             "Adapt integrated web interfaces to differing viewport sizes.", SkillImportance.INTERMEDIATE),
            ("full_stack_form_handling", "Form handling",
             "Submit validated form data and present service validation errors in the interface.", SkillImportance.INTERMEDIATE),
            ("full_stack_client_side_routing", "Client-side routing",
             "Coordinate browser navigation with route state and application views.", SkillImportance.INTERMEDIATE),
            ("full_stack_data_validation", "Data validation",
             "Validate shared input contracts and enforce server-side constraints.", SkillImportance.INTERMEDIATE),
            ("full_stack_session_management", "Session management",
             "Maintain authenticated application state through sign-in, expiry and sign-out.", SkillImportance.INTERMEDIATE),
        ),
    ),
    *_role_definitions(
        "data_analyst",
        (
            ("data_analyst_data_preparation", "Data preparation",
             "Collect and structure source data for analysis.", SkillImportance.CRITICAL),
            ("data_analyst_data_cleaning", "Data cleaning",
             "Address inconsistent formats, missing values and duplicate records.", SkillImportance.CRITICAL),
            ("data_analyst_data_querying", "Data querying",
             "Retrieve relevant records using filters, joins and query expressions.", SkillImportance.CRITICAL),
            ("data_analyst_exploratory_data_analysis", "Exploratory data analysis",
             "Examine distributions, relationships and anomalies before drawing conclusions.", SkillImportance.CRITICAL),
            ("data_analyst_statistical_analysis", "Statistical analysis",
             "Apply statistical methods that fit the question and available data.", SkillImportance.CRITICAL),
            ("data_analyst_data_visualization", "Data visualization",
             "Choose and build charts that communicate data patterns accurately.", SkillImportance.CRITICAL),
            ("data_analyst_data_transformation", "Data transformation",
             "Reshape, derive and standardize fields for analytical use.", SkillImportance.INTERMEDIATE),
            ("data_analyst_data_aggregation", "Data aggregation",
             "Group records and compute summaries at the required level of detail.", SkillImportance.INTERMEDIATE),
            ("data_analyst_data_quality_validation", "Data quality validation",
             "Check data completeness, consistency and validity against explicit criteria.", SkillImportance.INTERMEDIATE),
            ("data_analyst_analytical_interpretation", "Analytical interpretation",
             "Explain findings in context, including uncertainty and limitations.", SkillImportance.INTERMEDIATE),
            ("data_analyst_analytical_reporting", "Analytical reporting",
             "Communicate evidence-backed findings in a clear report for decision-makers.", SkillImportance.INTERMEDIATE),
        ),
    ),
    *_role_definitions(
        "mobile_app_developer",
        (
            ("mobile_mobile_ui_implementation", "Mobile UI implementation",
             "Build touch-friendly screens and reusable mobile interface components.", SkillImportance.CRITICAL),
            ("mobile_screen_navigation", "Screen navigation",
             "Manage screen transitions, parameters and back navigation.", SkillImportance.CRITICAL),
            ("mobile_state_management", "State management",
             "Keep mobile application and screen state consistent across interactions.", SkillImportance.CRITICAL),
            ("mobile_api_integration", "API integration",
             "Connect mobile features to remote services and handle network failures.", SkillImportance.CRITICAL),
            ("mobile_local_data_persistence", "Local data persistence",
             "Store and retrieve device data across application sessions.", SkillImportance.CRITICAL),
            ("mobile_form_handling", "Form handling",
             "Collect and validate input with mobile-appropriate controls and feedback.", SkillImportance.INTERMEDIATE),
            ("mobile_asynchronous_operations", "Asynchronous operations",
             "Handle background work and asynchronous responses without blocking the interface.", SkillImportance.INTERMEDIATE),
            ("mobile_responsive_mobile_layouts", "Responsive mobile layouts",
             "Adapt screens to device sizes, orientations and safe areas.", SkillImportance.INTERMEDIATE),
            ("mobile_application_lifecycle", "Application lifecycle",
             "Handle launch, backgrounding and resume events without losing required state.", SkillImportance.INTERMEDIATE),
            ("mobile_application_permissions", "Application permissions",
             "Request, explain and handle access to protected device capabilities.", SkillImportance.INTERMEDIATE),
        ),
    ),
)
_SKILLS_BY_ID = {skill.id: skill for skill in _ROLE_SKILLS}


def _require_active_role(role_id: str) -> None:
    role = get_role(role_id)
    if role is None or not role.active:
        raise SkillCatalogueValidationError(f"Unknown or inactive internship role ID: {role_id!r}")


def list_active_role_skills() -> tuple[SkillDefinition, ...]:
    return tuple(skill for skill in _ROLE_SKILLS if skill.active)


def get_skill(skill_id: str) -> SkillDefinition:
    skill = _SKILLS_BY_ID.get(skill_id)
    if skill is None:
        raise SkillCatalogueValidationError(f"Unknown predefined skill ID: {skill_id!r}")
    return skill


def list_skills_for_role(role_id: str) -> tuple[SkillDefinition, ...]:
    _require_active_role(role_id)
    return tuple(skill for skill in list_active_role_skills() if skill.role_id == role_id)


def filter_skills_by_importance(
    skills: Iterable[SkillDefinition], importance: SkillImportance,
) -> tuple[SkillDefinition, ...]:
    category = SkillImportance(importance)
    return tuple(skill for skill in skills if skill.importance == category)


def validate_skill_ownership(role_id: str, skill_id: str) -> SkillDefinition:
    _require_active_role(role_id)
    skill = get_skill(skill_id)
    if skill.role_id != role_id or not skill.active:
        raise SkillCatalogueValidationError(f"Skill {skill_id!r} is not active for role {role_id!r}")
    return skill


def validate_self_rating(rating: object) -> int:
    if type(rating) is not int or not 0 <= rating <= 5:
        raise SkillCatalogueValidationError("Self-rating must be an integer from 0 through 5")
    return rating


def is_willing_to_use_technology(rating: object) -> bool:
    return validate_self_rating(rating) > 0


def get_skill_rating_notice(skill: SkillDefinition, rating: object) -> SkillRatingNotice | None:
    """Report preferences and knowledge gaps without modifying skill definitions."""
    value = validate_self_rating(rating)
    if not skill.active:
        return None
    if value == 0 and skill.source == SkillSource.ROLE_SPECIFIC and skill.importance != SkillImportance.OPTIONAL:
        return SkillRatingNotice.MANDATORY_PREFERENCE_CONFLICT
    if value == 1 and skill.importance == SkillImportance.CRITICAL:
        return SkillRatingNotice.CRITICAL_KNOWLEDGE_GAP
    return None


def validate_applicable_catalogue_capacity(role_id: str, skills: Iterable[SkillDefinition]) -> None:
    """Check a finalized role catalogue against available baseline slots by tier."""
    _require_active_role(role_id)
    counts: Counter[SkillImportance] = Counter()
    seen: set[str] = set()
    for skill in skills:
        if skill.role_id != role_id or not skill.active:
            raise SkillCatalogueValidationError(f"Skill {skill.id!r} is not active for role {role_id!r}")
        if skill.id in seen:
            raise SkillCatalogueValidationError(f"Duplicate applicable skill ID: {skill.id!r}")
        seen.add(skill.id)
        counts[SkillImportance(skill.importance)] += 1

    has_optional = counts[SkillImportance.OPTIONAL] > 0
    limits = {
        SkillImportance.CRITICAL: 16 if has_optional else 17,
        SkillImportance.INTERMEDIATE: 6 if has_optional else 7,
        SkillImportance.OPTIONAL: 2,
    }
    for importance, limit in limits.items():
        if counts[importance] > limit:
            raise SkillCatalogueValidationError(
                f"Applicable catalogue has {counts[importance]} {importance.value} skills "
                f"for {limit} available baseline slots"
            )
