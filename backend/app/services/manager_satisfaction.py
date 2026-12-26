"""Read-only manager status for the workspace and AI prompts."""
from datetime import datetime, timedelta, timezone
from typing import NamedTuple

from sqlalchemy import String, cast, func, or_, select
from sqlalchemy.orm import object_session

from app.models.activity_log import ActivityLog
from app.models.enums import MessageSenderType, SimulationStatus, TaskStatus, WorkflowEventStatus
from app.models.message import Message
from app.models.project_state import ProjectState, satisfaction_category
from app.models.simulation import Simulation, WorkflowEvent
from app.models.submission import Submission, SubmissionVersion
from app.models.task import Task
from app.models.task_path import SimulationTaskPath

REPLY_WINDOW = timedelta(hours=24)


class Assessment(NamedTuple):
    category: str
    reason: str | None = None


def communication(db, sim, since, now):
    """One update is sufficient. A newer reminder cannot restart an older timer."""
    log = ActivityLog
    scope = (log.company_id == sim.company_id, log.created_at.between(since, now))
    last_update = db.scalar(select(func.max(log.created_at)).where(
        *scope, log.action == "chat:manager", log.actor == sim.student_id,
        func.coalesce(log.metadata_json["project_id"].as_string(), str(sim.project_id)) == str(sim.project_id),
    ))
    cutoff = now - REPLY_WINDOW
    sender = log.metadata_json["sender_type"].as_string()
    pending = select(log.id).where(
        *scope, log.created_at <= cutoff,
        log.action.in_(["chat:proactive:checkin", "chat:proactive:reminder",
                        "chat:proactive:question", "chat:proactive:meeting_request"]),
        or_(sender == MessageSenderType.MANAGER.value,
            # Older check-ins and reminders were manager-only.
            sender.is_(None) & log.action.in_(["chat:proactive:checkin", "chat:proactive:reminder"])),
    )
    if last_update:
        pending = pending.where(log.created_at > last_update)
    if db.scalar(pending.limit(1)):
        return False, True

    # A required scenario response must be submitted on that request.
    event = WorkflowEvent
    requests = db.execute(
        select(Message.created_at, event.responded_at, event.status)
        .join_from(event, Message, cast(Message.id, String) == event.metadata_json["manager_message_id"].as_string())
        .where(event.simulation_id == sim.id, event.action_required.is_(True),
               event.status != WorkflowEventStatus.DISMISSED,
               Message.company_id == sim.company_id, Message.sender_type == MessageSenderType.MANAGER,
               Message.created_at.between(since, now))
    )
    contacted = last_update is not None
    for sent, replied, status in requests:
        if replied and replied <= now:
            contacted = True
        elif status != WorkflowEventStatus.RESOLVED and sent <= cutoff:
            return False, True
    return contacted, False


def manager_assessment(state, *, now=None):
    baseline = satisfaction_category(state.manager_satisfaction)
    db = object_session(state) if isinstance(state, ProjectState) else None
    if db is None:
        return Assessment(baseline)
    sim = db.scalar(select(Simulation).where(Simulation.project_id == state.project_id)
                    .order_by(Simulation.created_at.desc()).limit(1))
    if not sim:
        return Assessment(baseline)
    if sim.status == SimulationStatus.NOT_STARTED:
        return Assessment("Neutral", "Waiting for the first assignment.")
    now = sim.completed_at or now or datetime.now(timezone.utc)
    first_submission = (select(func.min(SubmissionVersion.submitted_at))
                        .join(Submission, Submission.id == SubmissionVersion.submission_id)
                        .where(Submission.task_id == Task.id, Submission.student_id == sim.student_id)
                        .correlate(Task).scalar_subquery())
    rows = db.execute(
        select(Task.status, Task.deadline, Task.completed_at, Task.task_metadata, first_submission)
        .join(SimulationTaskPath, SimulationTaskPath.task_id == Task.id)
        .where(SimulationTaskPath.simulation_id == sim.id,
               or_(Task.id == sim.current_task_id, Task.status == TaskStatus.COMPLETED))
        .order_by(SimulationTaskPath.sequence.desc()).limit(3)
    ).all()
    # Keep the last completed assignment in view until the next one is delivered.
    completed = [row.completed_at for row in rows if row.completed_at]
    since = completed[1] if len(completed) > 1 else sim.started_at or sim.created_at
    contacted, ignored = communication(db, sim, since, now)
    if ignored:
        return Assessment("Dissatisfied", "A manager request has been unanswered for at least 24 hours.")

    issues = 0
    for status, deadline, finished, metadata, submitted in rows[:2]:
        record = (metadata or {}).get("manager_progress", {})
        at = submitted or finished
        if not at and not record.get("submitted") and status in (TaskStatus.TODO, TaskStatus.IN_PROGRESS):
            at = now
        if record.get("late") or record.get("gap") or (deadline and at and at > deadline):
            issues += 1
    if issues >= 2:
        return Assessment("Dissatisfied", "Two recent assignments had missed deadlines or long gaps.")
    if issues:
        if not contacted:
            return Assessment("Dissatisfied", "Work was delayed without an update to the manager.")
        return Assessment("Dissatisfied" if baseline == "Dissatisfied" else "Neutral",
                          "The manager received an update, but work was delayed.")
    if baseline == "Dissatisfied":
        return Assessment(baseline, "Earlier delays still affect manager satisfaction.")
    if not completed:
        return Assessment("Neutral", "Waiting for the first completed task.")
    if not contacted:
        return Assessment("Neutral", "No manager update during recent work.")
    return Assessment(baseline)
