"""Grounded workplace scheduling and separate publication of verified events."""

from datetime import timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.models import (
    InternshipArtifact, InternshipArtifactVersion, InternshipBlueprint, InternshipSlot, InternshipSprint,
    InternshipTaskSpec, InternshipWorkspace, TechnicalProfileRevision, WorkplaceEvent,
)
from app.schemas.internship_blueprint import BlueprintReview
from app.schemas.internship_workplace import EventProposal, OptionalEvent
from app.services.baseline_lifecycle import fail, now
from app.services.internship_artifacts import associated_version_ids
from app.services.internship_workplace_ai import (
    TIMEOUT, WorkplaceFailure, finish_operation, reconcile_operation, request_json, start_operation,
)
from app.services.internship_workspace import owned_workspace
from app.services.onboarding_access import lock_student

PLANS = {1: ("light",), 2: ("light", "substantial"), 3: ("light", "substantial"), 4: ("substantial",)}
VERIFY_CRITERIA = ("grounding", "feasibility", "stack", "consistency", "workload", "student_action")
_PROPOSE = (
    "Propose one grounded workplace event. If genuine evidence or workload does not support one, "
    "return the JSON object with its event field set to null. "
    "Select reference IDs verbatim from eligible_references. Do not invent a defect, an implemented feature or a workplace conflict. "
    "Prefer a distinct event type. Keep light events limited to information, acknowledgement or a brief written response. "
    "Substantial events require acknowledgement and an actionable decision, written response or bounded technical change. "
    "Copy the permitted mode, effort limit, acknowledgement hours and resolution policy from event_policy. "
    "For a technical change, target one accepted current-sprint artifact and define event-specific criteria. "
    "Preserve original requirements, interfaces, locked stack, and all completed task history."
)
_VERIFY = (
    "Act as the internship manager and independently verify the proposed event using the given facts. "
    "Reject unsupported claims, incompatible interfaces or stack, excessive scope, and unjustified student action. "
    "Require the event to address an actual project requirement or accepted evidence. Return one finding for every "
    "named criterion and APPROVED only if the event is grounded, feasible and appropriate."
)


def active_sprint(db: Session, workspace_id: UUID) -> InternshipSprint | None:
    return db.scalar(select(InternshipSprint).where(
        InternshipSprint.workspace_id == workspace_id, InternshipSprint.status == "active",
    ))


def _accepted_count(db: Session, workspace_id: UUID, sprint_number: int) -> int:
    return db.scalar(select(func.count()).select_from(InternshipSlot).where(
        InternshipSlot.workspace_id == workspace_id, InternshipSlot.sprint_number == sprint_number,
        InternshipSlot.status.in_(("accepted", "conditional_pass")),
    ))


def _plan(db: Session, workspace: InternshipWorkspace, sprint: InternshipSprint):
    existing = list(db.scalars(select(WorkplaceEvent).where(
        WorkplaceEvent.workspace_id == workspace.id, WorkplaceEvent.sprint_number == sprint.number,
    )))
    completed = _accepted_count(db, workspace.id, sprint.number)
    for category in PLANS[sprint.number]:
        key = f"s{sprint.number}:{category}"
        if not any(row.schedule_key == key for row in existing) and (1 if category == "light" else 2) <= completed <= 4:
            if any(row.status == "pending" or (row.status == "delivered" and row.mode != "informational") for row in existing):
                continue
            return key, category, completed
    return None


RECOVERY_PREFIX = "recovery:"


def recovery_target(event):
    return event.schedule_key.split(":")[1] if event.schedule_key.startswith(RECOVERY_PREFIX) else None


def system_unavailable(event):
    return (event.delivered_at is None and event.category in {"light", "substantial"}
            and event.status in {"failed", "skipped", "cancelled"}
            and bool(event.failure_code))


def recovery_state(db, workspace, sprint):
    """Wait for scheduled opportunities before replacing evidenced system losses."""
    from app.services.internship_workplace_handoff import DIMENSIONS, workplace_handoff

    rows = list(db.scalars(select(WorkplaceEvent).where(WorkplaceEvent.workspace_id == workspace.id)))
    lost = [row for row in rows if system_unavailable(row)]
    state = {"unavailable": len(lost), "missing": [], "required": False, "eligible": False,
             "completed": sum(bool(recovery_target(row)) and row.status == "resolved" for row in rows)}
    if not sprint or sprint.number != 4 or _accepted_count(db, workspace.id, 4) != 5:
        return state
    if any(row.sprint_number == 4 and row.status in {"pending", "delivered", "deferred"} for row in rows):
        state["required"] = True
        return state
    if not lost:
        return state
    observations = {dimension: set() for dimension in DIMENSIONS}
    for number in range(1, 5):
        for item in workplace_handoff(db, workspace.student_id, workspace.id, number)["observations"]:
            if not item["exclusion_reason"] and item["dimension"] in observations:
                observations[item["dimension"]].add(item["source_id"])
    state["missing"] = [dimension for dimension in DIMENSIONS if len(observations[dimension]) < 2]
    state["required"] = bool(state["missing"])
    failed = any(recovery_target(row) and row.status == "failed" for row in rows)
    state["eligible"] = state["required"] and not failed
    if state["eligible"]:
        target = state["missing"][0]
        # One stable key per new opportunity; retries reuse their existing row.
        ordinal = 1 + sum(recovery_target(row) == target for row in rows)
        state["next_key"] = f"recovery:{target}:{ordinal}"
    return state


def _recovery_context(db, workspace, sprint, target):
    context = _context(db, workspace, sprint.number, "substantial", 4)
    context["category"] = "reactive"
    context["recovery_target"] = target
    context["difficulty"] = db.scalar(select(InternshipTaskSpec.content["difficulty"].astext).join(
        InternshipSlot, InternshipSlot.id == InternshipTaskSpec.slot_id,
    ).where(InternshipSlot.workspace_id == workspace.id, InternshipSlot.sequence == 20)
        .order_by(InternshipTaskSpec.version.desc()).limit(1))
    context["event_policy"] = {
        "allowed_modes": ["written", "decision"], "maximum_effort_hours": 1,
        "required": {"acknowledgement_hours": 24, "resolution_policy": "before_sprint_review"},
    }
    return context


def _context(db: Session, workspace: InternshipWorkspace, sprint_number: int, category: str, accepted: int) -> dict:
    blueprint = db.get(InternshipBlueprint, workspace.blueprint_id)
    role = db.get(TechnicalProfileRevision, blueprint.profile_revision_id).role_id
    requirements = {
        f"blueprint:r{index}": description
        for index, description in enumerate(blueprint.content["functional_requirements"], 1)
    }
    rows = db.execute(select(InternshipTaskSpec, InternshipSlot).join(InternshipSlot).where(
        InternshipSlot.workspace_id == workspace.id, InternshipSlot.sprint_number == sprint_number,
        InternshipSlot.status.in_(("accepted", "conditional_pass")),
    ).order_by(InternshipSlot.sequence, InternshipTaskSpec.version.desc()))
    task_ids = []
    for spec, slot in rows:
        task_ids.append(spec.id)
        requirements.update({
            f"task:{spec.id}:{item['id']}": item["description"] for item in spec.content["requirements"]
        })
    artifacts = {}
    associated = associated_version_ids(db, workspace.id, task_ids)
    associated_artifacts = select(InternshipArtifactVersion.artifact_id).where(
        InternshipArtifactVersion.id.in_(associated),
    )
    versions = db.execute(select(InternshipArtifactVersion, InternshipArtifact).join(
        InternshipArtifact, InternshipArtifact.id == InternshipArtifactVersion.artifact_id,
    ).join(InternshipSlot, InternshipSlot.id == InternshipArtifactVersion.slot_id).where(
        InternshipArtifactVersion.workspace_id == workspace.id,
        or_(InternshipSlot.sprint_number == sprint_number, InternshipArtifact.id.in_(associated_artifacts)),
        InternshipArtifact.latest_accepted_version == InternshipArtifactVersion.version,
    ).order_by(InternshipArtifactVersion.accepted_at.desc()).limit(12))
    for version, artifact in versions:
        artifacts[str(version.id)] = {
            "category": artifact.category, "path": artifact.logical_path,
            "capabilities": version.capabilities, "requirements": version.requirement_refs,
        }
    past = db.scalars(select(WorkplaceEvent).where(
        WorkplaceEvent.workspace_id == workspace.id, WorkplaceEvent.specification.is_not(None),
    ).order_by(WorkplaceEvent.created_at)).all()
    return {
        "category": category, "sprint": sprint_number, "remaining_slots": 5 - accepted,
        "event_policy": (
            {"allowed_modes": ["informational", "acknowledgement", "written"], "maximum_effort_hours": 0.5,
             "informational": {"acknowledgement_hours": None, "resolution_policy": "none"},
             "required": {"acknowledgement_hours": 24, "resolution_policy": "within_24_active_hours"}}
            if category == "light" else
            {"allowed_modes": ["written", "decision", "technical_change"], "maximum_effort_hours": min(3, 5 - accepted),
             "required": {"acknowledgement_hours": 24, "resolution_policy": "before_sprint_review"}}
        ),
        "project": blueprint.content["title"], "scenario": blueprint.content["scenario"], "role_id": role,
        "stack": workspace.locked_stack, "requirements": requirements, "artifacts": artifacts,
        "eligible_references": sorted(requirements.keys() | {f"artifact:{key}" for key in artifacts}),
        "past_event_types": [row.specification["event_type"] for row in past],
    }


def validate_proposal(proposal: EventProposal, context: dict):
    known = set(context["requirements"]) | {f"artifact:{key}" for key in context["artifacts"]}
    if len(proposal.references) != len(set(proposal.references)) or not set(proposal.references) <= known:
        raise WorkplaceFailure("event_references_invalid")
    light = context["category"] == "light"
    recovery = bool(context.get("recovery_target"))
    if recovery and (proposal.mode not in {"written", "decision"} or proposal.effort_hours > 1):
        raise WorkplaceFailure("event_action_invalid")
    if (
        (light and proposal.mode not in {"informational", "acknowledgement", "written"})
        or (not light and proposal.mode not in {"written", "decision", "technical_change"})
        or proposal.effort_hours > (0.5 if light else min(3, context["remaining_slots"]))
        or proposal.acknowledgement_hours != (None if proposal.mode == "informational" else 24)
        or proposal.resolution_policy != (
            "none" if proposal.mode == "informational" else "within_24_active_hours" if light else "before_sprint_review"
        )
        or (proposal.action is None) != (proposal.mode == "informational")
        or (proposal.change is not None) != (proposal.mode == "technical_change")
    ):
        raise WorkplaceFailure("event_action_invalid")
    if proposal.event_type in {"bug_report", "integration_issue", "review_feedback"} and not any(
        ref.startswith("artifact:") for ref in proposal.references
    ):
        raise WorkplaceFailure("event_evidence_required")
    if proposal.change:
        target = str(proposal.change.target_version_id)
        ids = {criterion.id for criterion in proposal.change.criteria}
        source_categories = {"source_code", "ui_component", "configuration", "database_schema", "data_preparation_script"}
        if (
            target not in context["artifacts"] or f"artifact:{target}" not in proposal.references
            or len(ids) != len(proposal.change.criteria)
            or (context["artifacts"][target]["category"] in source_categories and proposal.change.format != "zip")
        ):
            raise WorkplaceFailure("event_change_target_invalid")


async def verify_proposal(proposal: EventProposal, context: dict) -> tuple[dict, str | None]:
    validate_proposal(proposal, context)
    if context["category"] == "light":
        return {"verdict": "APPROVED", "method": "deterministic"}, None
    instructions = _VERIFY
    if context.get("recovery_target"):
        instructions += " Verify the activity specifically elicits observable evidence of recovery_target at the supplied difficulty."
    review, model = await request_json(BlueprintReview, {
        "event": proposal.model_dump(mode="json"), "project_context": context, "criteria": VERIFY_CRITERIA,
    }, instructions)
    if (
        review.verdict != "APPROVED" or review.feasibility != "FEASIBLE"
        or sorted(item.criterion for item in review.findings) != sorted(VERIFY_CRITERIA)
        or any(item.verdict != "APPROVED" or item.severity != "none" for item in review.findings)
    ):
        raise WorkplaceFailure("event_verification_rejected", model)
    return review.model_dump(mode="json"), model


def _deliver(db: Session, row: WorkplaceEvent):
    row.status = "resolved" if row.mode == "informational" else "delivered"
    row.delivered_at = now()
    from app.services.internship_telemetry import mark_published

    correlation = row.operations[-1].get("correlation_id") if row.operations else None
    if correlation:
        mark_published(db, UUID(correlation))
    if row.mode == "informational":
        row.resolved_at = row.delivered_at


def event_view(row: WorkplaceEvent) -> dict:
    public = row.status not in {"pending", "failed", "deferred", "skipped"} or row.delivered_at is not None
    return {
        "id": row.id, "sprint_number": row.sprint_number, "category": row.category,
        "status": row.status, "specification": row.specification if public else None, "failure_code": row.failure_code,
        "delivered_at": row.delivered_at, "acknowledged_at": row.acknowledged_at, "resolved_at": row.resolved_at,
        "acknowledgement_late": row.acknowledgement_late, "resolution_late": row.resolution_late,
        "active_seconds": row.active_seconds, "recorded_at": row.created_at,
        "recovery_target": recovery_target(row), "system_unavailable": system_unavailable(row),
    }


def owned_event(db: Session, workspace_id: UUID, event_id: UUID) -> WorkplaceEvent:
    row = db.get(WorkplaceEvent, event_id)
    if not row or row.workspace_id != workspace_id:
        fail(404, "WORKPLACE_EVENT_NOT_FOUND")
    return row


def list_events(db: Session, student: str, workspace_id: UUID) -> dict:
    from app.services.internship_workplace_responses import cancel_superseded_changes, deliver_completed_responses

    lock_student(db, student, require_active_student=True)
    workspace = owned_workspace(db, student, workspace_id)
    from app.services.internship_timing import reconcile_workplace

    reconcile_workplace(db, workspace, enqueue=True)
    cancel_superseded_changes(db, workspace)
    deliver_completed_responses(db, workspace)
    sprint = active_sprint(db, workspace.id)
    rows = list(db.scalars(select(WorkplaceEvent).where(
        WorkplaceEvent.workspace_id == workspace_id,
    ).order_by(WorkplaceEvent.created_at)))
    for row in rows:
        reconcile_operation(row)
        if row.status == "deferred" and workspace.status == "active" and sprint and row.sprint_number == sprint.number:
            _deliver(db, row)
    from app.services.internship_progression import reconcile_sprint_review

    reconcile_sprint_review(db, workspace)
    sprint = active_sprint(db, workspace.id)
    recovery = recovery_state(db, workspace, sprint)
    response = {
        "events": [event_view(row) for row in rows],
        "recovery": recovery,
        "eligible": bool(workspace.status == "active" and sprint and (_plan(db, workspace, sprint) or recovery["eligible"])),
        "counts": {
            "generated": sum(row.specification is not None for row in rows),
            "delivered": sum(row.delivered_at is not None for row in rows),
            **{status: sum(row.status == status for row in rows) for status in ("resolved", "skipped", "cancelled")},
        },
    }
    db.commit()
    return response


def planned_prompt(db: Session, workspace: InternshipWorkspace) -> dict | None:
    sprint = active_sprint(db, workspace.id)
    plan = _plan(db, workspace, sprint) if sprint else None
    if not plan:
        return None
    key, category, accepted = plan
    return {"key": key, "context": _context(db, workspace, sprint.number, category, accepted)}


async def prepare_event(db: Session, student: str, workspace_id: UUID, *, retry_id: UUID | None = None,
                        combined: dict | None = None) -> dict | None:
    lock_student(db, student, require_active_student=True)
    workspace = owned_workspace(db, student, workspace_id)
    sprint = active_sprint(db, workspace_id)
    if workspace.status != "active" or not sprint:
        fail(409, "WORKPLACE_EVENT_GENERATION_BLOCKED")
    if retry_id:
        row = owned_event(db, workspace_id, retry_id)
        reconcile_operation(row)
        if row.status != "failed" or row.sprint_number != sprint.number:
            response = event_view(row)
            db.commit()
            return response
        accepted = _accepted_count(db, workspace_id, sprint.number)
        target = recovery_target(row)
        context = _recovery_context(db, workspace, sprint, target) if target else _context(db, workspace, sprint.number, row.category, accepted)
        if context["remaining_slots"] <= 0:
            finish_operation(row, "skipped", "workload_window_closed")
            response = event_view(row)
            db.commit()
            return response
    else:
        plan = planned_prompt(db, workspace)
        if not plan and not combined:
            recovery = recovery_state(db, workspace, sprint)
            if recovery["eligible"]:
                plan = {"key": recovery["next_key"],
                        "context": _recovery_context(db, workspace, sprint, recovery["missing"][0])}
        if not plan or (combined and combined["key"] != plan["key"]):
            db.commit()
            return None
        context = plan["context"]
        row = WorkplaceEvent(
            workspace_id=workspace_id, sprint_number=sprint.number, schedule_key=plan["key"],
            category=context["category"], operations=[],
        )
        db.add(row)
    token = uuid4()
    start_operation(row, token, now() + timedelta(seconds=3 * TIMEOUT + 30))
    db.flush()
    event_id = row.id
    db.commit()

    from app.services.internship_telemetry import observe

    async with observe(db, workspace_id, token, "workplace_event") as telemetry:
        proposal = verification = model = failure = None
        attempts = []
        for cycle in range(2):
            try:
                if combined and cycle == 0:
                    candidate = combined.get("candidate")
                    if candidate is None:
                        break
                    try:
                        proposed = EventProposal.model_validate(candidate)
                    except ValueError:
                        raise WorkplaceFailure("invalid_event") from None
                else:
                    schema = OptionalEvent.model_json_schema()
                    schema["$defs"]["EventProposal"]["properties"]["references"]["items"] = {
                        "type": "string", "enum": context["eligible_references"],
                    }
                    instructions = _PROPOSE
                    if context.get("recovery_target"):
                        instructions += (" This is a required replacement assessment opportunity. Generate a written or decision "
                                         "activity grounded in this role and project that specifically elicits evidence of recovery_target. "
                                         "Do not return null. Do not imply the student missed the original system-unavailable event.")
                    generated, model = await request_json(
                        OptionalEvent, context | {"correction": {
                            "code": failure, "guidance": {
                                "event_references_invalid": "Select distinct reference IDs from eligible_references.",
                                "event_action_invalid": "Match event_policy for mode, action, effort, deadline and change.",
                            }.get(failure),
                        } if failure else None}, instructions, response_schema=schema,
                    )
                    if generated.event is None:
                        failure = "replacement_not_generated" if context.get("recovery_target") else None
                        break
                    proposed = generated.event
                review, verifier_model = await verify_proposal(proposed, context)
                proposal, verification = proposed, review
                model = verifier_model or model
                attempts.append({"cycle": cycle + 1, "result": "approved"})
                failure = None
                break
            except WorkplaceFailure as exc:
                failure, model = exc.code, exc.model or model
                attempts.append({"cycle": cycle + 1, "result": failure})
                if failure.startswith("provider_"):
                    break
        telemetry.outcome = failure or "validated"

    lock_student(db, student, require_active_student=True)
    workspace = owned_workspace(db, student, workspace_id)
    row = owned_event(db, workspace_id, event_id)
    reconcile_operation(row)
    if row.lease_token == token:
        sprint = active_sprint(db, workspace_id)
        if workspace.status not in {"active", "paused"} or not sprint or sprint.number != row.sprint_number:
            finish_operation(row, "cancelled", "workplace_context_changed", model, attempts=attempts)
        elif not proposal:
            recoverable = failure is not None
            finish_operation(row, "failed" if recoverable else "skipped", failure or "no_suitable_event", model, attempts=attempts)
        else:
            accepted = _accepted_count(db, workspace_id, row.sprint_number)
            target = recovery_target(row)
            current = _recovery_context(db, workspace, sprint, target) if target else _context(db, workspace, row.sprint_number, row.category, accepted)
            try:
                if not current["remaining_slots"]:
                    raise WorkplaceFailure("workload_window_closed")
                validate_proposal(proposal, current)
            except WorkplaceFailure:
                finish_operation(row, "failed" if target else "skipped", "event_context_changed", model, attempts=attempts)
            else:
                row.specification, row.verification = proposal.model_dump(mode="json"), verification
                row.mode = proposal.mode
                finish_operation(row, "deferred", model=model, attempts=attempts, correlation_id=str(token))
                if workspace.status == "active":
                    _deliver(db, row)
    response = event_view(row)
    db.commit()
    return response
