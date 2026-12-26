from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import pytest

from app.models.enums import TaskStatus
from app.services.manager_progress import apply_progress, gap_penalty

NOW = datetime(2026, 1, 10, tzinfo=timezone.utc)
HOUR = timedelta(hours=1)


def example():
    state = SimpleNamespace(manager_satisfaction=70, missed_deadlines=0, completed_tasks=1,
                            pending_tasks=2, avg_completion_time_hours=2)
    task = SimpleNamespace(task_metadata={"keep": True}, status=TaskStatus.IN_PROGRESS,
                           deadline=NOW, started_at=NOW - HOUR, completed_at=None, estimated_hours=4)
    return state, task


@pytest.mark.parametrize("hours,estimate,expected", [
    (23, 4, 0), (24, 4, 3), (47, 4, 3), (48, 4, 6), (240, 4, 12),
    (36, 20, 0), (40, 20, 3),
])
def test_gap_thresholds(hours, estimate, expected):
    assert gap_penalty(NOW - hours * HOUR, NOW, estimate) == expected


def test_first_task_and_deadline_boundary():
    state, task = example()
    apply_progress(state, task, None, NOW)
    assert state.manager_satisfaction == 70
    for _ in range(3):
        apply_progress(state, task, None, NOW + HOUR)
    assert (state.manager_satisfaction, state.missed_deadlines) == (62, 1)
    assert task.task_metadata["keep"]


def test_gap_only_charges_increments_and_stops_at_submission():
    state, task = example()
    previous = NOW - 25 * HOUR
    apply_progress(state, task, previous, NOW)
    assert state.manager_satisfaction == 67
    apply_progress(state, task, previous, NOW + 24 * HOUR, submitted=True)
    assert state.manager_satisfaction == 56
    task.status = TaskStatus.COMPLETED
    task.completed_at = NOW + 120 * HOUR
    apply_progress(state, task, previous, task.completed_at)
    apply_progress(state, task, previous, task.completed_at)
    assert (state.manager_satisfaction, state.missed_deadlines) == (56, 1)
    assert (state.completed_tasks, state.pending_tasks) == (2, 1)


def test_on_time_submission_waiting_for_review_earns_credit_once():
    state, task = example()
    apply_progress(state, task, NOW - HOUR, NOW, submitted=True)
    task.status = TaskStatus.COMPLETED
    task.completed_at = NOW + 96 * HOUR
    for _ in range(2):
        apply_progress(state, task, NOW - HOUR, task.completed_at)
    assert (state.manager_satisfaction, state.missed_deadlines) == (72, 0)


def test_later_progress_recovers_and_scores_are_bounded():
    state, task = example()
    state.manager_satisfaction = 4
    apply_progress(state, task, None, NOW + HOUR)
    assert state.manager_satisfaction == 0
    _, next_task = example()
    next_task.status = TaskStatus.COMPLETED
    apply_progress(state, next_task, None, NOW)
    assert state.manager_satisfaction == 2
    state.manager_satisfaction = 99
    _, last_task = example()
    last_task.status = TaskStatus.COMPLETED
    apply_progress(state, last_task, None, NOW)
    assert state.manager_satisfaction == 100


@pytest.mark.parametrize("value,category", [
    (0, "Dissatisfied"), (39, "Dissatisfied"), (40, "Neutral"),
    (62, "Neutral"), (64, "Neutral"), (65, "Satisfied"), (100, "Satisfied"),
])
def test_manager_category_matches_workspace_and_chat(value, category):
    from uuid import uuid4
    from app.schemas.project import ProjectStateRead
    from app.services.ai.ai_manager import _state_summary

    state = ProjectStateRead(project_id=uuid4(), completed_tasks=1, pending_tasks=2,
                             avg_completion_time_hours=2, missed_deadlines=0, bug_count=0,
                             communication_frequency=0, stress_level=20, manager_satisfaction=value,
                             team_satisfaction=70, current_sprint_number=1)
    assert state.model_dump()["manager_satisfaction_category"] == category
    assert f"manager_satisfaction={category}," in _state_summary(state)
