"""Score boundaries without provider, database or clock."""

import json

import pytest

from app.services.baseline_generation import GenerationResponse, structure
from app.schemas.baseline_snapshot import PrivateBaselineSnapshot
from app.services.baseline_scoring import classify, score_snapshot
from app.services.technical_skill_catalogue import SkillImportance, SkillSource
from app.services.technology_catalogue import TEMPLATES
from test_baseline_allocation import allocate, template_skills
from test_baseline_generation import Provider


@pytest.mark.asyncio
@pytest.mark.parametrize("optional,maximum", [(False, 65), (True, 62)])
async def test_weighted_extremes_and_exact_matrix(optional, maximum):
    template = TEMPLATES[0]
    skills = template_skills(template)
    if optional:
        skills += (skills[0].model_copy(update={
            "skill_id": "optional-demo", "skill_source": SkillSource.ADDITIONAL,
            "importance": SkillImportance.OPTIONAL, "assessment_weight": 1, "display_order": 50,
        }),)
    plan = allocate(template, skills)
    provider = Provider()
    response = await provider.generate_json(
        json.dumps({"context": {"slots": [{"slot_id": str(slot.slot_id), "order": slot.order} for slot in plan.slots]}}), "",
    )
    snapshot = PrivateBaselineSnapshot(snapshot_version=plan.assessment_version, questions=structure(
        plan, GenerationResponse.model_validate(response),
    ))
    correct = score_snapshot(snapshot, {row.question_id: "A" for row in snapshot.questions})
    assert correct.raw.correct == 24 and correct.weighted_earned == correct.weighted_maximum == maximum
    assert correct.initial_difficulty == "ADVANCED"
    incorrect = score_snapshot(snapshot, {row.question_id: "B" for row in snapshot.questions})
    assert incorrect.raw.incorrect == 24 and incorrect.weighted_earned == 0
    unanswered = score_snapshot(snapshot, {})
    assert unanswered.raw.unanswered == 24 and unanswered.initial_difficulty == "BEGINNER"
    mixed = score_snapshot(snapshot, {snapshot.questions[0].question_id: "A", snapshot.questions[-1].question_id: "B"})
    assert (mixed.raw.correct, mixed.raw.incorrect, mixed.raw.unanswered, mixed.weighted_earned) == (1, 1, 22, 3)


@pytest.mark.parametrize("inputs,expected", [
    ((10, 6, 3, 52, 65), "ADVANCED"), ((10, 6, 3, 51, 65), "INTERMEDIATE"),
    ((9, 8, 4, 55, 65), "INTERMEDIATE"), ((10, 5, 4, 55, 65), "INTERMEDIATE"),
    ((12, 8, 2, 55, 65), "INTERMEDIATE"), ((7, 4, 1, 30, 65), "INTERMEDIATE"),
    ((6, 4, 1, 30, 65), "BEGINNER"), ((7, 3, 1, 30, 65), "BEGINNER"),
    ((7, 4, 0, 30, 65), "BEGINNER"), ((10, 6, 3, 49, 62), "INTERMEDIATE"),
])
def test_difficulty_gates(inputs, expected):
    assert classify(*inputs) == expected
