"""Deterministic stack rules, preference decisions and applicable skill assembly."""

from collections import defaultdict
from dataclasses import dataclass
import hashlib
import json
import re

from app.schemas.technology_stacks import (
    AssessedTechnologySkill, CatalogueVersions, DeterministicResult, ExcludedStack, NormalizedCandidate,
    NormalizedTechnology, RatingNotice, StackPreferences, StackRecommendation, StackRecommendations,
    StackTemplateView, StackValidationRequest, TechnologyChoice, TechnologyView, ValidationIssue,
)
from app.services.technical_domain_catalog import CATALOGUE_VERSION, is_valid_domain_role_pair
from app.services.technical_skill_catalogue import (
    SKILL_CATALOGUE_VERSION, SkillCatalogueValidationError, SkillDefinition, SkillImportance, SkillSource,
    get_skill_rating_notice, is_willing_to_use_technology, list_skills_for_role, validate_applicable_catalogue_capacity,
    validate_self_rating, validate_skill_ownership,
)
from app.services.technology_catalogue import (
    ANALYTICS, BACKEND, COMPLEMENTARY_PURPOSES, FRONTEND, FULL_STACK, MOBILE, PURPOSE_ROLES, ROLE_CAPABILITIES,
    TECHNOLOGIES_BY_ID, TECHNOLOGY_CATALOGUE_VERSION, Category, Purpose as P, StackTemplate, Technology, domain_id_for_role,
    resolve_technology, templates_for_role,
)


def catalogue_versions() -> CatalogueVersions:
    return CatalogueVersions(
        catalogue_version=CATALOGUE_VERSION,
        skill_catalogue_version=SKILL_CATALOGUE_VERSION,
        technology_catalogue_version=TECHNOLOGY_CATALOGUE_VERSION,
    )


def technology_view(technology: Technology) -> TechnologyView:
    return TechnologyView(
        definition=technology, supported_roles=technology.supported_roles, exclusive_purposes=technology.exclusive_purposes,
    )


def template_view(template: StackTemplate) -> StackTemplateView:
    return StackTemplateView(
        template=template,
        required_technologies=[technology_view(TECHNOLOGIES_BY_ID[item]) for item in template.required_technology_ids],
        optional_technologies=[technology_view(TECHNOLOGIES_BY_ID[item]) for item in template.optional_technology_ids],
        supported_capabilities=template.supported_capabilities,
    )


def template_choices(template: StackTemplate) -> list[TechnologyChoice]:
    choices: dict[str, list[P]] = defaultdict(list)
    for technology_id, purpose in template.assignments:
        choices[technology_id].append(purpose)
    return [TechnologyChoice(technology=item, purposes=tuple(purposes)) for item, purposes in choices.items()]


_REQUIRED_PURPOSES = {
    FRONTEND: (P.MARKUP, P.STYLE, P.BROWSER_LANGUAGE),
    BACKEND: (P.SERVER_LANGUAGE, P.SERVER_API, P.SERVER_STORE),
    FULL_STACK: (P.MARKUP, P.STYLE, P.BROWSER_LANGUAGE, P.SERVER_LANGUAGE, P.SERVER_API, P.SERVER_STORE),
    ANALYTICS: (P.ANALYSIS_LANGUAGE, P.ANALYSIS_DATA, P.QUERY, P.LOCAL_QUERY_STORE, P.VISUALIZATION),
    MOBILE: (P.MOBILE_LANGUAGE, P.MOBILE_UI),
}
# These constraints describe the supported internship implementations.
_RELATIONAL_STORES = {"postgresql", "mysql", "sqlite"}
_MOBILE_STORAGE = {
    "react_native": "Use a local React Native persistence adapter such as AsyncStorage, or compatible SQLite bindings if selected.",
    "flutter": "Use app-sandbox file storage or the adapter for the selected local database.",
    "jetpack_compose": "Use Android app-local files, preferences or a selected SQLite database.",
}
_CORRECTION_CHOICES = {
    P.MARKUP: "html",
    P.STYLE: "css",
    P.QUERY: "sql",
    P.LOCAL_QUERY_STORE: "sqlite",
}


def _issue(code: str, detail: str, *technology_ids: str, skill_ids: tuple[str, ...] = ()) -> ValidationIssue:
    return ValidationIssue(code=code, detail=detail, technology_ids=technology_ids, skill_ids=skill_ids)


def _normalize_preferences(preferences: dict[str, int]) -> tuple[dict[str, int], list[ValidationIssue]]:
    normalized: dict[str, int] = {}
    issues: list[ValidationIssue] = []
    for label, rating in preferences.items():
        validate_self_rating(rating)
        technology = resolve_technology(label)
        key = technology.id if technology else label.casefold()
        if key in normalized:
            issues.append(_issue("duplicate_preference", f"Provide one preference for {key!r}.", key))
            continue
        normalized[key] = rating
    return normalized, issues


def _skill_notices(
    role_id: str, ratings: dict[str, int], available: tuple[SkillDefinition, ...] | None = None,
    *, defer_unassembled: bool = False,
) -> tuple[list[RatingNotice], list[ValidationIssue]]:
    notices = []
    issues = []
    skills = {skill.id: skill for skill in available or ()}
    for skill_id, rating in ratings.items():
        try:
            skill = skills.get(skill_id) or validate_skill_ownership(role_id, skill_id)
        except SkillCatalogueValidationError as exc:
            if not defer_unassembled:
                issues.append(_issue("invalid_skill_rating", str(exc), skill_ids=(skill_id,)))
            continue
        notice = get_skill_rating_notice(skill, rating)
        if notice:
            notices.append(RatingNotice(skill_id=skill_id, notice=notice))
    return notices, issues


def _default_purposes(
    technology: Technology, role_id: str, selected: set[str], choices: dict[str, TechnologyChoice],
) -> tuple[P, ...]:
    allowed = tuple(purpose for purpose in technology.purposes if role_id in PURPOSE_ROLES[purpose])
    if allowed == (P.BROWSER_LANGUAGE, P.SERVER_LANGUAGE):
        server_frameworks = selected & {t.id for t in TECHNOLOGIES_BY_ID.values() if P.SERVER_API in t.purposes}
        node_selected = "node_js" in selected or bool(server_frameworks & {"express_js", "nestjs"})
        editor_selected = selected & {"javascript", "typescript"}
        if not node_selected:
            return (P.BROWSER_LANGUAGE,)
        if len(editor_selected) == 1:
            return allowed
        browser_framework = selected & {"angular", "react", "vue"}
        if "angular" in browser_framework and "nestjs" in server_frameworks:
            return (P.BROWSER_LANGUAGE, P.SERVER_LANGUAGE) if technology.id == "typescript" else ()
        if "angular" in browser_framework:
            return (P.BROWSER_LANGUAGE,) if technology.id == "typescript" else (P.SERVER_LANGUAGE,)
        if "nestjs" in server_frameworks:
            return (P.SERVER_LANGUAGE,) if technology.id == "typescript" else (P.BROWSER_LANGUAGE,)
        other = "typescript" if technology.id == "javascript" else "javascript"
        assigned = choices[other].purposes
        if assigned == (P.BROWSER_LANGUAGE,):
            return (P.SERVER_LANGUAGE,)
        if assigned == (P.SERVER_LANGUAGE,):
            return (P.BROWSER_LANGUAGE,)
        return ()
    if allowed == (P.VISUALIZATION, P.VISUALIZATION_SUPPORT):
        if selected & {"matplotlib", "ggplot2"}:
            return (P.VISUALIZATION_SUPPORT,)
        return (P.VISUALIZATION,)
    return allowed


def _normalize_choices(request: StackValidationRequest, issues: list[ValidationIssue]) -> NormalizedCandidate:
    choices: dict[str, TechnologyChoice] = {}
    unknown: dict[str, TechnologyChoice] = {}
    for choice in request.technologies:
        technology = resolve_technology(choice.technology)
        if technology is None:
            key = choice.technology.casefold()
            if key in unknown:
                issues.append(_issue("duplicate_technology", f"Duplicate technology: {choice.technology!r}."))
            unknown[key] = choice
            continue
        if technology.id in choices:
            issues.append(_issue("duplicate_technology", f"Duplicate technology after alias normalization: {technology.name}.", technology.id))
            continue
        choices[technology.id] = choice

    normalized = []
    for technology_id in sorted(choices, key=lambda key: TECHNOLOGIES_BY_ID[key].display_order):
        technology = TECHNOLOGIES_BY_ID[technology_id]
        if not technology.active or request.role_id not in technology.supported_roles:
            issues.append(_issue("unsupported_role_technology", f"{technology.name} is not supported for that role.", technology.id))
        purposes = choices[technology_id].purposes or _default_purposes(technology, request.role_id, set(choices), choices)
        if not purposes:
            issues.append(_issue("purpose_required", f"Provide the intended functional purpose of {technology.name}.", technology.id))
        if len(purposes) != len(set(purposes)) or any(
            purpose not in technology.purposes or request.role_id not in PURPOSE_ROLES[purpose] for purpose in purposes
        ):
            issues.append(_issue("invalid_purpose", f"Invalid functional purpose for {technology.name} in this role.", technology.id))
        normalized.append(NormalizedTechnology(technology_id=technology.id, purposes=tuple(sorted(set(purposes)))))
    assignments = _assignments(normalized)
    template = next((item for item in templates_for_role(request.role_id) if set(item.assignments) == assignments), None)
    return NormalizedCandidate(
        role_id=request.role_id, domain_id=request.domain_id or domain_id_for_role(request.role_id),
        technologies=tuple(normalized), unverified_technologies=tuple(unknown.values()),
        template_id=template.id if template and not unknown else None,
    )


def _assignments(choices: list[NormalizedTechnology] | tuple[NormalizedTechnology, ...]) -> set[tuple[str, P]]:
    return {(choice.technology_id, purpose) for choice in choices for purpose in choice.purposes}


def _compatibility(
    candidate: NormalizedCandidate, issues: list[ValidationIssue], preferences: dict[str, int],
) -> dict[str, set[P]]:
    stack: dict[P, set[str]] = defaultdict(set)
    additions: dict[str, set[P]] = defaultdict(set)
    for item in candidate.technologies:
        for purpose in item.purposes:
            stack[purpose].add(item.technology_id)
    for purpose in P:
        items = sorted(stack[purpose])
        if len(items) > 1 and purpose not in COMPLEMENTARY_PURPOSES:
            issues.append(_issue("competing_technologies", f"Choose one primary technology for {purpose.value}.", *items))
    for item in candidate.technologies:
        for dependency in TECHNOLOGIES_BY_ID[item.technology_id].dependencies:
            matching = stack[dependency.purpose] & set(dependency.any_of)
            if matching:
                continue
            names = " or ".join(TECHNOLOGIES_BY_ID[key].name for key in dependency.any_of)
            code = "incompatible_dependency" if stack[dependency.purpose] else "missing_dependency"
            issues.append(_issue(code, f"{TECHNOLOGIES_BY_ID[item.technology_id].name} requires {names} for {dependency.purpose.value}.",
                                 item.technology_id, *dependency.any_of))
            if not stack[dependency.purpose]:
                preferred = next((key for key in dependency.any_of if preferences.get(key) not in (None, 0)), None)
                alternative = preferred or next((key for key in dependency.any_of if preferences.get(key) is None), None)
                if alternative:
                    additions[alternative].add(dependency.purpose)
    for purpose in _REQUIRED_PURPOSES.get(candidate.role_id, ()):
        if stack[purpose]:
            continue
        issues.append(_issue("missing_capability", f"Provide a supported technology for {purpose.value}."))
        if purpose in _CORRECTION_CHOICES:
            additions[_CORRECTION_CHOICES[purpose]].add(purpose)
    if candidate.role_id in (BACKEND, FULL_STACK) and stack[P.QUERY] and not stack[P.SERVER_STORE] & _RELATIONAL_STORES:
        issues.append(_issue("unsupported_combination", "SQL server queries require a supported relational store.", "sql"))
    if "django" in stack[P.SERVER_API] and "mongodb" in stack[P.SERVER_STORE]:
        issues.append(_issue("unsupported_combination", "The supported Django implementation requires a relational store.", "django", "mongodb"))
    if "seaborn" in stack[P.VISUALIZATION]:
        issues.append(_issue("unsupported_combination", "The supported Seaborn implementation complements Matplotlib as the primary visualizer.", "seaborn"))
    return additions


def _prerequisites(candidate: NormalizedCandidate) -> tuple[str, ...]:
    problems = []
    if candidate.role_id == MOBILE:
        problems.append("Use a local Android toolchain and emulator or available Android device.")
        problems.extend(_MOBILE_STORAGE[item.technology_id] for item in candidate.technologies if item.technology_id in _MOBILE_STORAGE)
    if candidate.role_id == ANALYTICS:
        problems.append("Load local dataset fixtures into the selected SQL database for query activities.")
    if candidate.role_id in (BACKEND, FULL_STACK):
        problems.append("Run the database locally and use the framework's supported database driver, authentication and authorization libraries.")
    return tuple(problems)


def assessment_identity(label: str) -> str:
    return re.sub(r"[^\w]+", "", label.casefold()).replace("_", "")


def assemble_applicable_skills(
    candidate: NormalizedCandidate, *, validated_additional: tuple[SkillDefinition, ...] = (),
) -> tuple[tuple[SkillDefinition, ...], list[AssessedTechnologySkill]]:
    """Assemble trusted definitions. Additional entries must be vetted by the caller."""
    role_skills = list_skills_for_role(candidate.role_id)
    skills = list(role_skills)
    links: list[AssessedTechnologySkill] = []
    seen_assessment_ids = set()
    for item in candidate.technologies:
        technology = TECHNOLOGIES_BY_ID[item.technology_id]
        for mapping in technology.assessment_mappings:
            if mapping.purpose not in item.purposes:
                continue
            if mapping.purpose == P.QUERY and candidate.role_id != ANALYTICS:
                continue
            skill_id = f"{candidate.role_id}_stack_{technology.id}"
            if skill_id in seen_assessment_ids:
                continue
            seen_assessment_ids.add(skill_id)
            skills.append(SkillDefinition(
                id=skill_id, role_id=candidate.role_id, name=f"{technology.name} proficiency", description=mapping.description,
                source=SkillSource.STACK_SPECIFIC, importance=mapping.importance, display_order=len(skills) + 1,
            ))
            links.append(AssessedTechnologySkill(skill_id=skill_id, technology_id=technology.id))
    seen_names = {assessment_identity(label) for skill in skills for label in (skill.name, skill.id)}
    for skill in validated_additional:
        identity = assessment_identity(skill.name)
        if (
            skill.source != SkillSource.ADDITIONAL or not identity or identity in seen_names
            or resolve_technology(skill.name) is not None
        ):
            raise SkillCatalogueValidationError(f"Invalid or duplicate additional assessment skill: {skill.name!r}")
        seen_names.add(identity)
        skills.append(skill)
    return tuple(skills), links


@dataclass(slots=True)
class DeterministicAssessment:
    candidate: NormalizedCandidate
    result: DeterministicResult
    skills: tuple[SkillDefinition, ...]
    links: list[AssessedTechnologySkill]
    notices: list[RatingNotice]
    additions: dict[str, set[P]]


def assess_stack(
    request: StackValidationRequest, *, validated_additional: tuple[SkillDefinition, ...] = (),
    check_preferences: bool = True, check_skill_ratings: bool = True,
) -> DeterministicAssessment:
    preferences, issues = _normalize_preferences(request.preferences if check_preferences else {})
    role_domain = domain_id_for_role(request.role_id)
    domain_id = request.domain_id or role_domain
    if domain_id is None or not is_valid_domain_role_pair(domain_id, request.role_id):
        issues.append(_issue("invalid_domain_role", "Use a canonical role and its associated technical domain."))
    candidate = _normalize_choices(request, issues)
    additions = _compatibility(candidate, issues, preferences)
    if candidate.unverified_technologies:
        issues.append(_issue("unverified_technology", "Unknown technologies require clarification and deterministic catalogue support."))
    prerequisites = _prerequisites(candidate) if not issues else ()
    capabilities = ROLE_CAPABILITIES.get(request.role_id, ()) if not issues else ()
    missing = []
    for item in candidate.technologies:
        if not check_preferences:
            continue
        rating = preferences.get(item.technology_id)
        if rating is None:
            missing.append(item.technology_id)
        elif not is_willing_to_use_technology(rating):
            issues.append(_issue("unwanted_technology", f"Selected technology {item.technology_id!r} has rating 0.", item.technology_id))

    skills, links, capacity_valid = (), [], None
    if capabilities:
        try:
            skills, links = assemble_applicable_skills(candidate, validated_additional=validated_additional)
            validate_applicable_catalogue_capacity(candidate.role_id, skills)
            capacity_valid = True
        except SkillCatalogueValidationError as exc:
            capacity_valid = False
            tier = next((importance for importance in SkillImportance if f" {importance.value} " in str(exc)), None)
            contributors = tuple(skill.id for skill in skills if tier is None or skill.importance == tier)
            removable = tuple(link.technology_id for link in links if link.skill_id in contributors)
            detail = str(exc)
            if removable:
                detail += ". Consider a smaller compatible stack with fewer independent assessments."
            issues.append(_issue("capacity_conflict", detail, *removable, skill_ids=contributors))
    ratings = dict(request.skill_ratings) if check_skill_ratings else {}
    if check_skill_ratings:
        for link in links:
            rating = preferences.get(link.technology_id)
            if rating is not None:
                ratings.setdefault(link.skill_id, rating)
    notices, rating_issues = _skill_notices(request.role_id, ratings, skills, defer_unassembled=not capabilities)
    issues.extend(rating_issues)
    return DeterministicAssessment(
        candidate=candidate, result=DeterministicResult(
            issues=issues, missing_preferences=missing, capacity_valid=capacity_valid,
            supported_capabilities=capabilities, supporting_prerequisites=prerequisites,
        ),
        skills=skills, links=links, notices=notices, additions=additions,
    )


def deterministic_correction(request: StackValidationRequest, assessment: DeterministicAssessment) -> tuple[NormalizedTechnology, ...]:
    if not assessment.additions or assessment.candidate.unverified_technologies:
        return ()
    assignments = defaultdict(set, {item.technology_id: set(item.purposes) for item in assessment.candidate.technologies})
    for key, purposes in assessment.additions.items():
        assignments[key].update(purposes)
    if "matplotlib" in assignments and P.VISUALIZATION in assignments.get("seaborn", ()):
        assignments["seaborn"] = {P.VISUALIZATION_SUPPORT}
    proposed = request.model_copy(update={
        "technologies": [TechnologyChoice(technology=key, purposes=tuple(sorted(purposes))) for key, purposes in assignments.items()],
    })
    corrected = assess_stack(proposed, check_skill_ratings=False)
    return corrected.candidate.technologies if not corrected.result.issues else ()


def _familiarity(template: StackTemplate, preferences: dict[str, int]) -> tuple[int, int]:
    languages = frameworks = 0
    for key in template.required_technology_ids:
        category = TECHNOLOGIES_BY_ID[key].category
        rating = preferences.get(key, 0)
        if category == Category.PROGRAMMING_LANGUAGE:
            languages += rating >= 2
        if category in {Category.FRONTEND_FRAMEWORK, Category.BACKEND_FRAMEWORK, Category.MOBILE_FRAMEWORK}:
            frameworks += rating >= 2
    return languages, frameworks


def recommend_stacks(request: StackPreferences) -> StackRecommendations:
    preferences, issues = _normalize_preferences(request.preferences)
    notices, rating_issues = _skill_notices(request.role_id, request.skill_ratings)
    issues.extend(rating_issues)
    templates = templates_for_role(request.role_id)
    if not templates:
        issues.append(_issue("invalid_role", "Use an active canonical internship role."))
    recommendations, excluded = [], []
    for template in templates if not issues else ():
        assessment = assess_stack(StackValidationRequest(
            role_id=request.role_id, technologies=template_choices(template), preferences=preferences,
        ))
        if assessment.result.issues:
            excluded.append(ExcludedStack(
                stack_id=template.id, explanation=" ".join(issue.detail for issue in assessment.result.issues),
                technology_ids=tuple(dict.fromkeys(key for issue in assessment.result.issues for key in issue.technology_ids)),
            ))
            continue
        missing = assessment.result.missing_preferences
        familiar_languages, familiar_frameworks = _familiarity(template, preferences)
        rationale = f"{familiar_languages} familiar primary languages and {familiar_frameworks} familiar frameworks."
        if not familiar_languages and not familiar_frameworks:
            rationale = "Compatible learning opportunity."
        recommendations.append(StackRecommendation(
            stack=template_view(template), missing_preferences=missing,
            willing_to_learn=[key for key in template.required_technology_ids if preferences.get(key) == 1],
            unavailable_optional_technologies=[key for key in template.optional_technology_ids if preferences.get(key) == 0],
            skill_rating_notices=assessment.notices,
            explanation=rationale + (" Confirm missing required preferences." if missing else ""),
        ))
    recommendations.sort(key=lambda item: (
        bool(item.missing_preferences),
        *(-count for count in _familiarity(item.stack.template, preferences)),
        item.stack.template.display_order,
    ))
    return StackRecommendations(
        versions=catalogue_versions(), role_id=request.role_id, recommendations=recommendations, excluded_stacks=excluded,
        issues=issues, skill_rating_notices=notices,
        explanation="Choose a template or submit a custom stack." if recommendations else
        "No curated stack matches the supplied preferences or role. Submit a custom stack or review the reported issues.",
    )


def validation_fingerprint(
    candidate: NormalizedCandidate, skills: tuple[SkillDefinition, ...], request: StackValidationRequest,
) -> str:
    """Content identity for later server-owned confirmation. This is not an approval credential."""
    payload = {
        "candidate": candidate.model_dump(mode="json"),
        "versions": catalogue_versions().model_dump(mode="json"),
        "skills": [(skill.id, skill.importance.value, skill.source.value) for skill in skills],
        "preferences": _normalize_preferences(request.preferences)[0],
        "skill_ratings": request.skill_ratings,
        "explanation": request.explanation,
        "additional_skill_inputs": request.additional_skill_inputs,
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
