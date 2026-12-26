"""Compute actionable elapsed time from UTC lifecycle events and exclusion unions."""

from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import select

from app.models import InternshipClockEvent, InternshipDefence, InternshipSlot, InternshipSprint, WorkplaceEvent
from app.services.baseline_lifecycle import fail, now
from app.services.onboarding_access import lock_student

DAY = 86400
EXTENSION_HOURS = (24, 36, 60, 84, 108, 144)
EXTENSION_MAX_HOURS = (48, 48, 72, 96, 120, 168)


def record(db, workspace_id, kind, *, at=None, **details):
    db.add(InternshipClockEvent(workspace_id=workspace_id, kind=kind, occurred_at=at or now(), details=details))
    db.flush()


def events(db, workspace_id):
    return list(db.scalars(select(InternshipClockEvent).where(
        InternshipClockEvent.workspace_id == workspace_id,
    ).order_by(InternshipClockEvent.occurred_at, InternshipClockEvent.id)))


def actionable_seconds(start, end, exclusions):
    """Clip exclusions to the relevant interval and subtract their union once."""
    if end <= start:
        return 0
    cursor, excluded = start, 0.0
    for lower, upper in sorted((max(start, a), min(end, b)) for a, b in exclusions):
        lower = max(cursor, lower)
        if upper > lower:
            excluded += (upper - lower).total_seconds()
            cursor = upper
    return max(0, int((end - start).total_seconds() - excluded))


def exclusions(rows, until, *, task_id=None, event_id=None):
    open_intervals, result = {}, []
    for item in rows:
        data = item.details
        responsibility = data.get("responsibility_event_id")
        if responsibility and responsibility != str(event_id) and not data.get("blocks_workspace"):
            continue
        key = data.get("operation", item.kind.removesuffix("_start").removesuffix("_end"))
        if item.kind in {"pause_start", "suspension_start", "delay_start"}:
            open_intervals[key] = (item.occurred_at, datetime.fromisoformat(data["lease_until"])
                                   if "lease_until" in data else until)
        elif item.kind in {"pause_end", "suspension_end", "delay_end"} and key in open_intervals:
            start, cap = open_intervals.pop(key)
            result.append((start, min(item.occurred_at, cap)))
        elif item.kind == "cooldown" and task_id and data["task_id"] == str(task_id):
            result.append((item.occurred_at, datetime.fromisoformat(data["until"])))
    return result + list(open_intervals.values())


def timing_view(db, workspace, *, at=None):
    current = at or now()
    rows = events(db, workspace.id)
    started = next((row.occurred_at for row in rows if row.kind == "internship_start"), None)
    ended = next((row.occurred_at for row in rows if row.kind == "internship_end"), current)
    intervals = exclusions(rows, current)
    sprints = []
    for number in range(1, 5):
        start = next((row.occurred_at for row in rows if row.kind == "sprint_start"
                      and row.details["sprint"] == number), None)
        stop = next((row.occurred_at for row in rows if row.kind == "sprint_end"
                     and row.details["sprint"] == number), None)
        extensions = [row.details for row in rows if row.kind == "extension" and row.details["sprint"] == number]
        budget = 7 * DAY + sum(item["seconds"] for item in extensions)
        elapsed = actionable_seconds(start, stop or ended, intervals) if start else None
        sprints.append({"number": number, "planned_seconds": 7 * DAY, "elapsed_seconds": elapsed,
                        "remaining_seconds": max(0, budget - elapsed) if elapsed is not None else None,
                        "overdue": stop is None and elapsed is not None and elapsed >= budget
                        and workspace.status in {"active", "sprint_review", "paused"}, "extensions": extensions})
    pauses = [row for row in rows if row.kind == "pause_start"]
    return {"sampled_at": current, "planned_seconds": 28 * DAY,
            "elapsed_seconds": actionable_seconds(started, ended, intervals) if started else None,
            "sprints": sprints, "pause_count": len(pauses),
            "suspended": any(row.kind == "suspension_start" for row in rows)
            and next(row for row in reversed(rows) if row.kind.startswith("suspension_")).kind == "suspension_start"}


def guard_action(db, workspace, sprint_number):
    if timing_view(db, workspace)["sprints"][sprint_number - 1]["overdue"]:
        fail(409, "SPRINT_EXTENSION_REQUIRED")


def reconcile_workplace(db, workspace, *, enqueue=False):
    rows = events(db, workspace.id)
    started = next((row.occurred_at for row in rows if row.kind == "internship_start"), None)
    if not started or workspace.status not in {"active", "paused", "sprint_review"}:
        return
    current = now()
    delivered = list(db.scalars(select(WorkplaceEvent).where(
        WorkplaceEvent.workspace_id == workspace.id, WorkplaceEvent.status == "delivered",
        WorkplaceEvent.delivered_at >= started)))
    for event in delivered:
        elapsed = actionable_seconds(event.delivered_at, current, exclusions(rows, current, event_id=event.id))
        if elapsed >= (event.active_seconds or 0):
            event.active_seconds = elapsed
    if enqueue and workspace.status == "active":
        from app.services.internship_workplace_handoff import record_manager_enquiry
        from app.services.internship_tasks import _spec, current_slot

        slot = current_slot(db, workspace)
        task = _spec(db, slot) if slot and slot.status == "started" else None
        overrun = None
        if task and task.started_at and task.started_at >= started:
            elapsed = actionable_seconds(task.started_at, current, exclusions(rows, current, task_id=task.id))
            if elapsed > 1.5 * task.content["expected_hours"][-1] * 3600:
                overrun = task.id
        db.flush()
        record_manager_enquiry(db, workspace.student_id, workspace.id, overrun_task_id=overrun)


def transition(db, student, workspace_id, action, reason=None, request_id=None):
    from app.services.internship_workspace import owned_workspace

    lock_student(db, student, require_active_student=True)
    workspace = owned_workspace(db, student, workspace_id)
    rows = events(db, workspace_id)
    if request_id and any(row.details.get("request_id") == str(request_id) for row in rows):
        return workspace
    state = workspace.status
    if action == "pause" and state in {"active", "sprint_review"}:
        if db.scalar(select(InternshipDefence.id).where(InternshipDefence.workspace_id == workspace_id,
                                                      InternshipDefence.status == "started",
                                                      InternshipDefence.deadline_at > now())):
            fail(409, "ACTIVE_DEFENCE_CANNOT_PAUSE")
        record(db, workspace_id, "pause_start", previous=state)
        workspace.status = "paused"
    elif action == "resume" and state == "paused":
        pause = next((row for row in reversed(rows) if row.kind == "pause_start"), None)
        if pause is None:
            fail(409, "PAUSE_RECORD_REQUIRED")
        workspace.status = pause.details["previous"]
        record(db, workspace_id, "pause_end")
        from app.services.internship_submissions import publish_deferred
        publish_deferred(db, student, workspace_id)
        from app.services.internship_defence import publish_deferred_review
        publish_deferred_review(db, student, workspace)
        from app.services.internship_workplace_responses import deliver_completed_responses
        from app.services.internship_progression import reconcile_sprint_review

        deliver_completed_responses(db, workspace)
        reconcile_sprint_review(db, workspace)
    elif action == "discontinue" and state in {"active", "paused", "sprint_review"}:
        if not reason:
            fail(422, "DISCONTINUATION_REASON_REQUIRED")
        record(db, workspace_id, "internship_end", action="discontinued", reason=reason)
        workspace.status = "discontinued"
    elif action == "extension" and state in {"active", "sprint_review", "paused"}:
        sprint = db.scalar(select(InternshipSprint).where(
            InternshipSprint.workspace_id == workspace_id, InternshipSprint.status.in_(("active", "review"))))
        if not sprint or not timing_view(db, workspace)["sprints"][sprint.number - 1]["overdue"]:
            fail(409, "SPRINT_NOT_OVERDUE")
        if not reason or request_id is None:
            fail(422, "RECOVERY_PLAN_REQUIRED")
        outstanding = list(db.scalars(select(InternshipSlot.status).where(
            InternshipSlot.workspace_id == workspace_id, InternshipSlot.sprint_number == sprint.number)))
        count = sum(status != "accepted" for status in outstanding)
        responsibilities = list(db.scalars(select(WorkplaceEvent.id).where(
            WorkplaceEvent.workspace_id == workspace_id, WorkplaceEvent.sprint_number == sprint.number,
            WorkplaceEvent.status.in_(("delivered", "deferred")), WorkplaceEvent.mode != "informational",
        )))
        timing = timing_view(db, workspace)["sprints"][sprint.number - 1]
        hours = min(EXTENSION_MAX_HOURS[count], EXTENSION_HOURS[count] + 6 * (
            len(responsibilities) + int(sprint.status == "review")))
        seconds = hours * 3600
        effective = max(7 * DAY + sum(item["seconds"] for item in timing["extensions"]), timing["elapsed_seconds"])
        duration = effective + seconds - (7 * DAY + sum(item["seconds"] for item in timing["extensions"]))
        record(db, workspace_id, "extension", sprint=sprint.number, reason=reason, decision="granted",
               request_id=str(request_id), seconds=duration, grant_seconds=seconds, revised_budget=effective + seconds,
               outstanding_tasks=count, outstanding_responsibilities=len(responsibilities),
               review_pending=sprint.status == "review")
    elif (action, state) not in {("pause", "paused"), ("resume", "active"), ("resume", "sprint_review"),
                                ("discontinue", "discontinued")}:
        fail(409, "LIFECYCLE_TRANSITION_BLOCKED")
    db.flush()
    return workspace
