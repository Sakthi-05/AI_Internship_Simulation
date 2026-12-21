"""Immutable Phase 2 role frameworks and confirmed-stack coverage opportunities."""

from collections.abc import Sequence
from dataclasses import dataclass
from types import MappingProxyType
from typing import Literal

from app.schemas.technical_onboarding import ApplicableSkillView
from app.schemas.technology_stacks import NormalizedTechnology
from app.services.internship_framework_data import BACKEND_SLOTS, DATA_SLOTS, FRONTEND_SLOTS, FULL_STACK_SLOTS, MOBILE_SLOTS
from app.services.technology_catalogue import ANALYTICS, BACKEND, FRONTEND, FULL_STACK, MOBILE, Purpose


FRAMEWORK_VERSION = "1.0.0"
SPRINT_DAYS = 7
SLOTS_PER_SPRINT = 5
DIFFICULTIES = ("BEGINNER", "INTERMEDIATE", "ADVANCED", "EXPERT")
SPRINT_NAMES = (
    "Foundation & Initial Implementation",
    "Feature Development",
    "Refinement & Real-World Challenges",
    "Integration & Completion",
)
SPRINT_PURPOSES = (
    "Establish the project foundation and initial working components.",
    "Develop and integrate the primary project features.",
    "Improve reliability and quality under realistic constraints.",
    "Complete integration, verify consistency and prepare the handoff.",
)
COMMON_COMPETENCIES = MappingProxyType({
    "TC01": "Code Quality",
    "TC02": "Problem Solving",
    "TC03": "Testing and Validation",
    "TC04": "Debugging",
    "TC05": "Security and Data Protection",
    "TC06": "Performance and Efficiency",
    "TC07": "Error Handling and Robustness",
    "TC08": "Technical Documentation",
})
CoverageState = Literal["not_yet_addressed", "opportunity_assigned", "evidence_available", "assessed"]


@dataclass(frozen=True, slots=True)
class Dependency:
    slot_id: str
    artifact_category: str


@dataclass(frozen=True, slots=True)
class TaskSlot:
    id: str
    role_id: str
    sprint_number: int
    slot_number: int
    sequence: int
    objective: str
    technical_outcome: str
    role_skill_ids: tuple[str, ...]
    competencies: tuple[str, ...]
    artifact_categories: tuple[str, ...]
    dependencies: tuple[Dependency, ...]
    deliverable_formats: tuple[str, ...]
    difficulty_levels: tuple[str, ...] = DIFFICULTIES
    difficulty_boundary: str = (
        "Vary scope, constraints and scaffolding within the fixed objective, confirmed stack and evidence formats."
    )


@dataclass(frozen=True, slots=True)
class SprintFramework:
    number: int
    name: str
    purpose: str
    slots: tuple[TaskSlot, ...]
    planned_days: int = SPRINT_DAYS


@dataclass(frozen=True, slots=True)
class RoleFramework:
    role_id: str
    sprints: tuple[SprintFramework, ...]
    version: str = FRAMEWORK_VERSION

    @property
    def slots(self) -> tuple[TaskSlot, ...]:
        return tuple(slot for sprint in self.sprints for slot in sprint.slots)


_FORMATS = {
    "source_code": ("source", "patch"),
    "configuration": ("configuration", "source"),
    "database_schema": ("schema", "migration"),
    "api_contract": ("openapi", "markdown"),
    "ui_component": ("source", "patch"),
    "data_preparation_script": ("source", "notebook"),
    "analytical_notebook": ("notebook", "source"),
    "dataset_metadata": ("markdown", "json", "csv"),
    "visualization": ("source", "notebook", "image"),
    "test_artifact": ("source", "markdown", "json"),
    "technical_document": ("markdown", "pdf"),
    "project_readme": ("markdown",),
    "architecture_description": ("markdown",),
}


def _framework(role: str, prefix: str, skill_prefix: str, rows: Sequence[str]) -> RoleFramework:
    slots: list[TaskSlot] = []
    for index, row in enumerate(rows):
        objective, outcome, categories, competencies, *role_skills = row.split("|")
        artifacts = tuple(categories.split())
        sprint, slot = divmod(index, SLOTS_PER_SPRINT)
        dependencies = ()
        if slots:
            previous = slots[-1]
            dependencies = (Dependency(previous.id, previous.artifact_categories[0]),)
        slots.append(TaskSlot(
            id=f"{prefix}_s{sprint + 1}_t{slot + 1}", role_id=role,
            sprint_number=sprint + 1, slot_number=slot + 1, sequence=index + 1,
            objective=objective, technical_outcome=outcome,
            role_skill_ids=tuple(f"{skill_prefix}_{skill}" for skill in role_skills[0].split()) if role_skills else (),
            competencies=tuple(competencies.split()), artifact_categories=artifacts, dependencies=dependencies,
            deliverable_formats=tuple(dict.fromkeys(fmt for category in artifacts for fmt in _FORMATS[category])),
        ))
    return RoleFramework(role, tuple(
        SprintFramework(index + 1, name, SPRINT_PURPOSES[index], tuple(slots[index * 5:index * 5 + 5]))
        for index, name in enumerate(SPRINT_NAMES)
    ))


FRAMEWORKS = MappingProxyType({
    FRONTEND: _framework(FRONTEND, "frontend", "frontend", FRONTEND_SLOTS),
    BACKEND: _framework(BACKEND, "backend", "backend", BACKEND_SLOTS),
    FULL_STACK: _framework(FULL_STACK, "full_stack", "full_stack", FULL_STACK_SLOTS),
    ANALYTICS: _framework(ANALYTICS, "data", "data_analyst", DATA_SLOTS),
    MOBILE: _framework(MOBILE, "mobile", "mobile", MOBILE_SLOTS),
})


# Sequence numbers identify the slots where a confirmed purpose can be demonstrated.
P = Purpose
_PURPOSE_SLOTS = {
    FRONTEND: {
        P.MARKUP: (2, 3, 12), P.STYLE: (3, 4, 19), P.WEB_STYLE_SUPPORT: (4, 19),
        P.BROWSER_LANGUAGE: (6, 7, 8, 10, 18), P.WEB_UI: (3, 5, 9, 10, 16),
    },
    BACKEND: {
        P.SERVER_LANGUAGE: (4, 7, 10, 13), P.SERVER_RUNTIME: (1, 10, 15),
        P.SERVER_API: (4, 6, 10, 14), P.SERVER_STORE: (2, 3, 5, 6, 17), P.QUERY: (2, 3, 5, 6, 17),
    },
    FULL_STACK: {
        P.MARKUP: (4, 7), P.STYLE: (4, 7, 19), P.WEB_STYLE_SUPPORT: (7, 19),
        P.BROWSER_LANGUAGE: (4, 5, 7, 8), P.WEB_UI: (4, 7, 10, 19),
        P.SERVER_LANGUAGE: (3, 6, 8, 11), P.SERVER_RUNTIME: (1, 10, 15),
        P.SERVER_API: (3, 5, 6, 10), P.SERVER_STORE: (2, 8, 17), P.QUERY: (2, 8, 17),
    },
    ANALYTICS: {
        P.ANALYSIS_LANGUAGE: (2, 4, 7, 9, 16), P.QUERY: (6,), P.LOCAL_QUERY_STORE: (6,),
        P.ANALYSIS_DATA: (2, 4, 7, 8), P.NUMERICS: (9, 10), P.VISUALIZATION: (13, 17),
        P.VISUALIZATION_SUPPORT: (13, 17), P.NOTEBOOK: (9, 13, 16),
    },
    MOBILE: {
        P.MOBILE_LANGUAGE: (5, 6, 9, 11, 16), P.MOBILE_SDK: (1, 8, 12, 14),
        P.MOBILE_UI: (2, 3, 7, 15), P.MOBILE_STORE: (8,),
    },
}


def skill_opportunities(
    role_id: str, skills: list[ApplicableSkillView], choices: list[NormalizedTechnology],
) -> dict[str, tuple[str, ...]]:
    """Resolve credible fixed opportunities. Empty entries require explicit feasibility review."""
    framework = FRAMEWORKS[role_id]
    confirmed = {choice.technology_id: choice.purposes for choice in choices}
    opportunities = {}
    for skill in skills:
        slots = ()
        if skill.role_id == role_id and skill.source == "ROLE_SPECIFIC":
            slots = tuple(slot.id for slot in framework.slots if skill.id in slot.role_skill_ids)
        elif skill.role_id == role_id and skill.source == "STACK_SPECIFIC":
            sequences = {
                sequence for purpose in confirmed.get(skill.technology_id, ())
                for sequence in _PURPOSE_SLOTS[role_id].get(purpose, ())
            }
            slots = tuple(slot.id for slot in framework.slots if slot.sequence in sequences)
        opportunities[skill.id] = slots
    return opportunities
