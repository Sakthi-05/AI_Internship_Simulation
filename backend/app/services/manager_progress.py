"""Manager satisfaction for the active project. Callers own the transaction."""
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError

from app.core.database import SessionLocal
from app.models.enums import ProjectStatus, SimulationStatus, TaskStatus
from app.models.manager import Manager
from app.models.project import Project
from app.models.project_state import ProjectState
from app.models.simulation import Simulation
from app.models.sprint import Sprint
from app.models.submission import Submission, SubmissionVersion
from app.models.task import Task

logger = logging.getLogger(__name__)
TRACKING_KEY = "manager_progress"
DAY = timedelta(days=1)


def gap_penalty(previous_completion, at, estimated_hours):
    if previous_completion is None:
        return 0
    allowance = max(DAY, timedelta(hours=2 * (estimated_hours or 0)))
    elapsed = at - previous_completion
    if elapsed < allowance:
        return 0
    return min(12, 3 * (1 + (elapsed - allowance) // DAY))


def apply_progress(state, task, previous_completion, at, *, submitted=False):
    """Apply only newly earned points or deductions, even on repeated checks."""
    metadata = task.task_metadata or {}
    prior = metadata.get(TRACKING_KEY) or {}
    if prior.get("completed"):
        return
    finished = task.status == TaskStatus.COMPLETED
    record = dict(prior)
    points = 0
    if not record.get("submitted"):
        if task.deadline and at > task.deadline and not record.get("late"):
            record["late"] = True
            state.missed_deadlines += 1
            points -= 8
        gap = gap_penalty(previous_completion, at, task.estimated_hours)
        if gap > record.get("gap", 0):
            points -= gap - record.get("gap", 0)
            record["gap"] = gap
        if submitted:
            record["submitted"] = True

    if finished:
        record["completed"] = True
        if not record.get("late"):
            points += 2
        state.completed_tasks += 1
        state.pending_tasks = max(0, state.pending_tasks - 1)
        if task.started_at and task.completed_at:
            hours = max(0, (task.completed_at - task.started_at).total_seconds() / 3600)
            n = state.completed_tasks
            state.avg_completion_time_hours = round(
                (state.avg_completion_time_hours * (n - 1) + hours) / n, 2
            )

    if record != prior:
        task.task_metadata = {**metadata, TRACKING_KEY: record}
    if points:
        state.manager_satisfaction = max(0, min(100, state.manager_satisfaction + points))


def sync_manager_score(db, project_id, score):
    manager = db.scalar(select(Manager).join(Project, Project.company_id == Manager.company_id)
                        .where(Project.id == project_id))
    if manager is not None and manager.satisfaction_score != score:
        manager.satisfaction_score = score


def record_progress(db, task, project_id, *, now=None):
    """Lock task before state. A submission freezes timing across AI waits and retries."""
    db.flush()
    db.refresh(task, with_for_update=True)
    tracking = (task.task_metadata or {}).get(TRACKING_KEY, {})
    if tracking.get("completed") or (tracking.get("submitted") and task.status != TaskStatus.COMPLETED):
        return
    state = db.scalar(select(ProjectState).where(ProjectState.project_id == project_id)
                      .with_for_update().execution_options(populate_existing=True))
    if state is None:
        return
    submitted_at = db.scalar(select(func.min(SubmissionVersion.submitted_at))
                             .join(Submission, Submission.id == SubmissionVersion.submission_id)
                             .where(Submission.task_id == task.id))
    # An old review with no reliable submission time must not accrue a
    # penalty just because the evaluator has not returned a decision.
    if now is not None and submitted_at is None and task.status not in (TaskStatus.TODO, TaskStatus.IN_PROGRESS):
        return
    at = submitted_at or task.completed_at or now or datetime.now(timezone.utc)
    previous = db.scalar(select(func.max(Task.completed_at)).join(Sprint, Sprint.id == Task.sprint_id)
                         .where(Sprint.project_id == project_id, Task.id != task.id,
                                Task.status == TaskStatus.COMPLETED, Task.completed_at <= at))
    # Do not count time before a dynamically created task existed.
    if previous and task.created_at:
        previous = max(previous, task.created_at)
    apply_progress(state, task, previous, at, submitted=bool(submitted_at or task.status == TaskStatus.SUBMITTED))
    sync_manager_score(db, project_id, state.manager_satisfaction)
    db.flush()


def check_active_progress():
    """Check only the unlocked current assignment, never future or paused work."""
    now = datetime.now(timezone.utc)
    with SessionLocal() as db:
        active = (select(Task.id, Simulation.project_id)
                  .join(Sprint, Sprint.id == Task.sprint_id)
                  .join(Simulation, Simulation.current_task_id == Task.id)
                  .join(Project, Project.id == Simulation.project_id)
                  .where(Simulation.status == SimulationStatus.IN_PROGRESS,
                         Sprint.project_id == Simulation.project_id,
                         Project.status.in_([ProjectStatus.ACTIVE, ProjectStatus.PLANNING]),
                         Task.status.in_([TaskStatus.TODO, TaskStatus.IN_PROGRESS,
                                          TaskStatus.SUBMITTED, TaskStatus.UNDER_REVIEW,
                                          TaskStatus.CHANGES_REQUESTED, TaskStatus.MANAGER_APPROVAL]),
                         Task.task_metadata[TRACKING_KEY]["submitted"].as_boolean().is_not(True)))
        candidates = db.execute(active).all()
        for task_id, project_id in candidates:
            # Recheck eligibility after any concurrent submission and skip busy rows.
            try:
                task = db.scalar(active.with_only_columns(Task)
                                 .where(Task.id == task_id, Simulation.project_id == project_id)
                                 .with_for_update(of=Task, skip_locked=True))
                if task is not None:
                    record_progress(db, task, project_id, now=now)
                db.commit()
            except SQLAlchemyError:
                db.rollback()
                logger.exception("Could not update manager satisfaction for task %s", task_id)
