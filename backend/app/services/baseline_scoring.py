"""Pure baseline scoring and idempotent result materialization."""

from collections import Counter
from datetime import datetime
from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID

from pydantic import BaseModel
from app.services.simulation_capabilities import PERSONALIZED_ASSESSMENT, PERSONALIZED_SCORING, WEIGHTED_ASSESSMENT, WEIGHTED_SCORING

from app.models import AssessmentAnswer, AssessmentAttempt
from app.schemas.baseline_snapshot import Complexity, DIFFICULTY_MARKS, PrivateBaselineSnapshot
from app.services.baseline_allocation import ASSESSMENT_VERSION, AllocationPlan, SCORING_VERSION, WITH_OPTIONAL, WITHOUT_OPTIONAL, plan_fingerprint
from app.services.technical_skill_catalogue import SkillImportance


class Breakdown(BaseModel):
    total: int
    correct: int
    incorrect: int
    unanswered: int
    accuracy_percentage: Decimal | None = None


class QuestionReview(BaseModel):
    question_id: str
    prompt: str
    options: list[dict[str, str]]
    selected_option_id: str | None
    correct_option_id: str
    correct: bool
    explanation: str
    primary_skill_id: str
    complexity: Complexity
    importance: SkillImportance
    weight: int
    earned_weight: int


class SkillObservation(BaseModel):
    skill_id: str
    assigned: int
    correct: int
    observation: str
    explanations: list[str]
    weighted_earned: int | None = None
    weighted_maximum: int | None = None
    weighted_percentage: Decimal | None = None


class BaselineScore(BaseModel):
    raw: Breakdown
    raw_percentage: Decimal
    weighted_earned: int
    weighted_maximum: int
    weighted_percentage: Decimal
    complexity: dict[Complexity, Breakdown]
    importance: dict[SkillImportance, Breakdown]
    initial_difficulty: str
    classification_explanation: str
    skill_observations: list[SkillObservation]
    review: list[QuestionReview]


class BaselineResult(BaseModel):
    attempt_id: UUID
    profile_revision_id: UUID
    skill_snapshot_id: UUID
    confirmed_stack_id: UUID
    assessment_version: str
    scoring_version: str
    submission_reason: str
    started_at: datetime
    finalized_at: datetime
    score: BaselineScore


def percentage(earned: int, maximum: int) -> Decimal:
    return (Decimal(100 * earned) / Decimal(maximum)).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def classify(foundational: int, application: int, analytical: int, earned: int, maximum: int) -> str:
    if foundational >= 10 and application >= 6 and analytical >= 3 and 5 * earned >= 4 * maximum:
        return "ADVANCED"
    if foundational >= 7 and application >= 4 and analytical >= 1:
        return "INTERMEDIATE"
    return "BEGINNER"


def classify_weighted(earned: int, maximum: int, intermediate: Breakdown, advanced: Breakdown) -> str:
    if 5 * earned >= 4 * maximum and advanced.total >= 3 and 5 * advanced.correct >= 3 * advanced.total:
        return "ADVANCED"
    higher_total = intermediate.total + advanced.total
    if 2 * earned >= maximum and higher_total >= 3 and 2 * (intermediate.correct + advanced.correct) >= higher_total:
        return "INTERMEDIATE"
    return "BEGINNER"


def _breakdown(reviews: list[QuestionReview]) -> Breakdown:
    correct = sum(row.correct for row in reviews)
    unanswered = sum(row.selected_option_id is None for row in reviews)
    return Breakdown(total=len(reviews), correct=correct, incorrect=len(reviews) - correct - unanswered, unanswered=unanswered)


def score_snapshot(snapshot: PrivateBaselineSnapshot, selections: dict[str, str | None]) -> BaselineScore:
    pairs = Counter((row.complexity, row.importance) for row in snapshot.questions)
    matrix = WITH_OPTIONAL if any(row.importance == SkillImportance.OPTIONAL for row in snapshot.questions) else WITHOUT_OPTIONAL
    personalized = snapshot.snapshot_version == PERSONALIZED_ASSESSMENT
    weighted = snapshot.snapshot_version == WEIGHTED_ASSESSMENT
    if not (personalized or weighted) and tuple(tuple(pairs[complexity, tier] for tier in SkillImportance) for complexity in Complexity) != matrix:
        raise ValueError("Question snapshot has an invalid assessment matrix")
    if set(selections) - {row.question_id for row in snapshot.questions}:
        raise ValueError("Saved selections reference an unknown question")
    review = []
    for question in snapshot.questions:
        selected = selections.get(question.question_id)
        if selected is not None and selected not in {option.id for option in question.options}:
            raise ValueError("Saved selection references an invalid option")
        correct = selected == question.correct_option_id
        review.append(QuestionReview(
            question_id=question.question_id, prompt=question.prompt, options=[item.model_dump() for item in question.options],
            selected_option_id=selected, correct_option_id=question.correct_option_id, correct=correct,
            explanation=question.explanation, primary_skill_id=question.primary_skill_id, complexity=question.complexity,
            importance=question.importance, weight=question.weight, earned_weight=question.weight if correct else 0,
        ))
    maximum = sum(row.weight for row in review)
    if not (personalized or weighted) and maximum != (62 if matrix == WITH_OPTIONAL else 65):
        raise ValueError("Question snapshot has an invalid weighted maximum")
    earned = sum(row.earned_weight for row in review)
    raw = _breakdown(review)
    complexity = {key: _breakdown([row for row in review if row.complexity == key]) for key in Complexity}
    importance = {key: _breakdown([row for row in review if row.importance == key]) for key in SkillImportance}
    difficulty = classify(*(complexity[key].correct for key in Complexity), earned, maximum)
    explanations = {
        "ADVANCED": "Met all Advanced complexity thresholds and the exact 80% weighted threshold.",
        "INTERMEDIATE": "Met all Intermediate complexity thresholds and did not meet every Advanced threshold.",
        "BEGINNER": "One or more Intermediate complexity thresholds were unmet.",
    }
    if weighted:
        if any(item.total < 3 for item in complexity.values()):
            raise ValueError("Weighted assessment lacks minimum difficulty coverage")
        for item in complexity.values():
            item.accuracy_percentage = percentage(item.correct, item.total)
        difficulty = classify_weighted(earned, maximum, complexity[Complexity.APPLICATION], complexity[Complexity.ANALYTICAL])
        explanations = {
            "ADVANCED": "Met the 80% proficiency and 60% Advanced accuracy thresholds.",
            "INTERMEDIATE": "Met the 50% proficiency and 50% combined Intermediate and Advanced accuracy thresholds.",
            "BEGINNER": "The proficiency or difficulty-level accuracy requirements for a higher classification were unmet.",
        }
    if personalized:
        from app.services.baseline_allocation import CALIBRATION_LEVELS

        calibration = snapshot.questions[:len(CALIBRATION_LEVELS)]
        if tuple(question.target_level for question in calibration) != CALIBRATION_LEVELS:
            raise ValueError("Invalid calibration coverage")
        correct = Counter(row.complexity for row in review[:len(calibration)] if row.correct)
        foundation, application, analytical = (correct[key] for key in Complexity)
        difficulty = (
            "ADVANCED" if foundation >= 5 and application >= 3 and analytical >= 2
            else "INTERMEDIATE" if foundation >= 4 and application >= 2 and analytical >= 1
            else "BEGINNER"
        )
        explanations[difficulty] = (
            f"Fixed-level calibration yielded {foundation}/6 foundational, {application}/4 application, "
            f"and {analytical}/2 analytical answers correct, establishing {difficulty.title()}."
        )
    observations = []
    for skill in dict.fromkeys(row.primary_skill_id for row in review):
        rows = [row for row in review if row.primary_skill_id == skill]
        stats = _breakdown(rows)
        skill_earned = sum(row.earned_weight for row in rows)
        skill_maximum = sum(row.weight for row in rows)
        observations.append(SkillObservation(
            skill_id=skill, assigned=stats.total, correct=stats.correct,
            observation=f"{stats.correct} of {stats.total} primary theoretical questions correct.",
            explanations=[row.explanation for row in rows if row.selected_option_id is not None and not row.correct],
            **({"weighted_earned": skill_earned, "weighted_maximum": skill_maximum,
                "weighted_percentage": percentage(skill_earned, skill_maximum)} if weighted else {}),
        ))
    return BaselineScore(
        raw=raw, raw_percentage=percentage(raw.correct, raw.total), weighted_earned=earned,
        weighted_maximum=maximum, weighted_percentage=percentage(earned, maximum), complexity=complexity,
        importance=importance, initial_difficulty=difficulty,
        classification_explanation=explanations[difficulty] + " This is theoretical evidence for initial task difficulty.",
        skill_observations=observations, review=review,
    )


def finalize_attempt(db, attempt: AssessmentAttempt, answers: list[AssessmentAnswer], instant: datetime) -> None:
    if attempt.status == "finalized":
        return
    weighted = attempt.assessment_spec_version == WEIGHTED_ASSESSMENT
    expected_scoring = {ASSESSMENT_VERSION: SCORING_VERSION, PERSONALIZED_ASSESSMENT: PERSONALIZED_SCORING,
                        WEIGHTED_ASSESSMENT: WEIGHTED_SCORING}.get(attempt.assessment_spec_version)
    if attempt.status != "submitted" or attempt.scoring_spec_version != expected_scoring:
        raise ValueError("Attempt is not ready for the current scoring policy")
    snapshot = PrivateBaselineSnapshot.model_validate(attempt.assessment_snapshot)
    plan = AllocationPlan.model_validate(attempt.generation_metadata["plan"])
    if (plan.snapshot_id != attempt.skill_snapshot_id or plan.fingerprint != plan_fingerprint(plan) or len(plan.slots) != 24
            or plan.assessment_version != snapshot.snapshot_version or plan.assessment_version != attempt.assessment_spec_version):
        raise ValueError("Attempt allocation binding is invalid")
    for slot, question in zip(plan.slots, snapshot.questions, strict=True):
        weight = DIFFICULTY_MARKS[slot.complexity] if weighted else slot.skill.assessment_weight
        if (str(slot.slot_id), slot.order, slot.complexity, slot.skill.skill_id, slot.skill.importance, weight) != (
            question.allocation_slot_id, question.display_order, question.complexity,
            question.primary_skill_id, question.importance, question.weight,
        ) or slot.target_level != question.target_level or question.verification_metadata.get("verdict") != "APPROVED":
            raise ValueError("Question does not match its verified allocation slot")
    score = score_snapshot(snapshot, {row.snapshot_question_id: row.selected_option_id for row in answers})
    if score.weighted_maximum != plan.weighted_maximum:
        raise ValueError("Attempt weighted maximum does not match the plan")
    attempt.raw_correct_count, attempt.raw_question_count = score.raw.correct, score.raw.total
    attempt.weighted_earned, attempt.weighted_maximum = score.weighted_earned, score.weighted_maximum
    attempt.weighted_percentage = score.weighted_percentage
    attempt.foundational_correct, attempt.application_correct, attempt.analytical_correct = (
        score.complexity[key].correct for key in Complexity
    )
    attempt.initial_difficulty = score.initial_difficulty
    attempt.completed_at = max(instant, attempt.submitted_at)
    attempt.status = "finalized"
    attempt.generation_metadata = dict(attempt.generation_metadata) | {"result": score.model_dump(mode="json")}
    for row in answers:
        row.finalized_at = max(attempt.completed_at, row.saved_at)
    db.flush()


def result_view(attempt: AssessmentAttempt) -> BaselineResult:
    if attempt.status != "finalized":
        raise ValueError("Attempt is not finalized")
    return BaselineResult(
        attempt_id=attempt.id, profile_revision_id=attempt.profile_revision_id,
        skill_snapshot_id=attempt.skill_snapshot_id, confirmed_stack_id=attempt.skill_snapshot.confirmed_stack_id,
        assessment_version=attempt.assessment_spec_version, scoring_version=attempt.scoring_spec_version,
        submission_reason=attempt.submission_reason, started_at=attempt.started_at,
        finalized_at=attempt.completed_at, score=attempt.generation_metadata["result"],
    )
