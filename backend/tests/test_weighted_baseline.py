from collections import Counter
from types import SimpleNamespace
from uuid import UUID

import pytest

from app.schemas.baseline_snapshot import Complexity, DIFFICULTY_MARKS
from app.services import baseline_generation
from app.services.baseline_allocation import allocate_calibrated, allocate_personalized, plan_fingerprint
from app.services.baseline_scoring import Breakdown, classify_weighted, score_snapshot
from app.services.technical_skill_catalogue import SkillImportance, resolve_assessment_weight
from app.services.technology_stack_service import catalogue_versions
from test_baseline_generation import Provider


def entries(size, rating=None):
    return [
        SimpleNamespace(skill_id=f"skill-{index}", role_id="backend_developer", name=f"Skill {index}",
                        description="Static implementation", skill_source="STACK_SPECIFIC", importance=importance,
                        assessment_weight=resolve_assessment_weight(importance), display_order=index + 1,
                        technology_id="python", technology_label="Python", self_rating=rating or index % 5 + 1)
        for index in range(size) for importance in [list(SkillImportance)[index % 3]]
    ]


def allocation(items, allocator=allocate_personalized):
    return allocator(UUID(int=9), "backend_developer", catalogue_versions(), items)


@pytest.mark.parametrize("size", range(1, 13))
@pytest.mark.parametrize("rating", [None, 1, 2, 3, 4, 5])
def test_plan_has_deterministic_complete_coverage_and_minimum_levels(size, rating):
    items = entries(size, rating)
    plan = allocation(items)
    assert plan == allocation(reversed(items))
    assert plan.total_questions == 24 == len(plan.slots)
    assert set(plan.coverage) == {item.skill_id for item in items}
    assert all(plan.complexity_distribution[level] >= 3 for level in Complexity)
    assert plan.fingerprint == plan_fingerprint(plan)
    assert plan.weighted_maximum == sum(DIFFICULTY_MARKS[item.complexity] for item in plan.slots)


def test_proportional_allocation_and_rating_distributions():
    assert list(allocation(entries(3, 3)).coverage.values()) == [12, 8, 4]
    assert [list(allocation(entries(1, rating)).complexity_distribution.values()) for rating in range(1, 6)] == [
        [18, 3, 3], [14, 7, 3], [7, 12, 5], [5, 10, 9], [3, 7, 14],
    ]


def accuracy(correct, total):
    return Breakdown(total=total, correct=correct, incorrect=0, unanswered=total - correct)


def test_unrounded_difficulty_boundaries_and_unanswered_denominators():
    assert classify_weighted(40, 50, accuracy(2, 5), accuracy(3, 5)) == "ADVANCED"
    assert classify_weighted(39, 50, accuracy(2, 5), accuracy(3, 5)) == "INTERMEDIATE"
    assert classify_weighted(40, 50, accuracy(3, 5), accuracy(2, 5)) == "INTERMEDIATE"
    assert classify_weighted(25, 50, accuracy(4, 5), accuracy(1, 5)) == "INTERMEDIATE"
    assert classify_weighted(24, 50, accuracy(4, 5), accuracy(1, 5)) == "BEGINNER"
    assert classify_weighted(40, 50, accuracy(4, 5), accuracy(0, 5)) == "BEGINNER"
    assert classify_weighted(100, 100, accuracy(1, 1), accuracy(1, 1)) == "BEGINNER"


@pytest.mark.asyncio
async def test_weighted_scores_and_historical_calibration_are_separate(monkeypatch):
    monkeypatch.setattr(baseline_generation, "get_ai_service", Provider)
    plan = allocation(entries(3, 1))
    snapshot = await baseline_generation.generate_verified(plan, "web_development", [])
    keys = {row.question_id: row.correct_option_id for row in snapshot.questions}
    assert score_snapshot(snapshot, keys).initial_difficulty == "ADVANCED"
    none = score_snapshot(snapshot, {key: "B" for key in keys})
    assert none.raw.incorrect == 24 and none.weighted_earned == 0
    selection = {row.question_id: "A" for row in snapshot.questions if row.complexity == Complexity.FOUNDATIONAL}
    score = score_snapshot(snapshot, selection)
    assert score.raw.unanswered == 24 - len(selection)
    assert score.initial_difficulty == "BEGINNER"
    assert score.weighted_earned == score.raw.correct
    assert sum(row.weighted_maximum for row in score.skill_observations) == plan.weighted_maximum
    assert score.complexity[Complexity.ANALYTICAL].accuracy_percentage == 0
    assert Counter(row.weight for row in snapshot.questions) == Counter({DIFFICULTY_MARKS[key]: value
                                                                       for key, value in plan.complexity_distribution.items()})
    old = allocation(entries(3, 1), allocate_calibrated)
    historical = await baseline_generation.generate_verified(old, "web_development", [])
    historical_score = score_snapshot(historical, {row.question_id: "A" for row in historical.questions[:12]})
    assert historical_score.initial_difficulty == "ADVANCED"
    assert historical_score.weighted_maximum == old.weighted_maximum
    assert historical_score.skill_observations[0].weighted_percentage is None
