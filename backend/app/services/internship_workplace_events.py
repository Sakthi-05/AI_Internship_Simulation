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
from app.services.internship_workplace_changes import (
    CHANGE_INSTRUCTIONS, ChangeProposalFailure, build_change_specification, change_target_options,
    configure_event_schema, resolve_event_selection,
)
from app.services.onboarding_access import lock_student

PLANS = {1: ("light",), 2: ("light", "substantial"), 3: ("light", "substantial"), 4: ("substantial",)}
OPPORTUNITIES = {
    "s1:light": (("communication",), ("requirement_clarification", "team_dependency_update")),
    "s2:light": (("time_management", "communication"), ("priority_change", "manager_progress_enquiry")),
    "s2:substantial": (("adaptability", "professional_judgment"), ("requirement_change", "technical_decision_request", "technical_constraint_change")),
    "s3:light": (("collaboration", "communication"), ("team_dependency_update", "review_feedback")),
    "s3:substantial": (("collaboration", "adaptability"), ("integration_issue", "requirement_change", "team_dependency_update")),
    "s4:substantial": (("professional_judgment", "time_management"), ("technical_decision_request", "priority_change", "requirement_change")),
}
BEHAVIOUR_OBJECTIVES = {
    "communication": "Provide a clear relevant status, clarification or concrete next action.",
    "time_management": "Prioritize competing obligations, explain sequencing and identify a realistic deadline or blocker.",
    "adaptability": "Respond to a genuine changed constraint, explain the adjustment and demonstrate it when implementation is required.",
    "professional_judgment": "Choose between credible alternatives and explain relevant risks and trade-offs.",
    "collaboration": "Coordinate an actual dependency or handoff, clarify ownership and obtain or request confirmation.",
}


def reserve_schedule(db, workspace):
    """Called under the student lock when creating a workspace."""
    existing = set(db.scalars(select(WorkplaceEvent.schedule_key).where(WorkplaceEvent.workspace_id == workspace.id)))
    for sprint, categories in PLANS.items():
        for category in categories:
            key = f"s{sprint}:{category}"
            if key not in existing:
                dimensions, types = OPPORTUNITIES.get(key, (("professional_judgment",), ("requirement_change",)))
                db.add(WorkplaceEvent(workspace_id=workspace.id, sprint_number=sprint, schedule_key=key,
                                      category=category, status="reserved", operations=[{
                                          "schedule_plan_version": 1, "opportunity_id": key,
                                          "workplace_methodology": "workplace-behaviour-v1",
                                          "assigned_dimensions": list(dimensions), "allowed_event_types": list(types),
                                          "behaviour_objectives": {dimension: BEHAVIOUR_OBJECTIVES[dimension] for dimension in dimensions},
                                      }]))
    db.flush()


def close_schedule_window(db, workspace_id, sprint_number):
    for row in db.scalars(select(WorkplaceEvent).where(
        WorkplaceEvent.workspace_id == workspace_id, WorkplaceEvent.sprint_number == sprint_number,
        WorkplaceEvent.status == "reserved",
    )):
        finish_operation(row, "skipped", "workload_window_closed")
    db.flush()


def opportunity_plan(event):
    return next((entry for entry in event.operations if entry.get("schedule_plan_version")), None)
VERIFY_CRITERIA = ("grounding", "feasibility", "stack", "consistency", "workload", "student_action")
_PROPOSE = (
    "Propose one grounded workplace event. If genuine evidence or workload does not support one, "
    "return the JSON object with its event field set to null. "
    "Select reference IDs verbatim from eligible_references. Do not invent a defect, an implemented feature or a workplace conflict. "
    "Prefer distinct event types and uncovered workplace dimensions; design observable decisions, feedback adjustments "
    "or reciprocal handoffs rather than repeated confirmations. Keep light events limited to information, acknowledgement or a brief written response. "
    "Substantial events require acknowledgement and an actionable decision, written response or bounded technical change. "
    "Copy the permitted mode, effort limit, acknowledgement hours and resolution policy from event_policy. "
    "For a technical change, target one accepted current-sprint artifact and define event-specific criteria. "
    "Preserve original requirements, interfaces, locked stack, and all completed task history."
    " For a requirement change use technical_change, choose a change_options ID, supply revised_description, "
    "revised_deliverable and requirements_delta; link each change criterion to its proposed requirement_id. "
    "Do not supply canonical metadata. Require genuinely new functionality and preserve fixed objectives."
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
        if not any(row.schedule_key == key and row.status != "reserved" for row in existing) and (1 if category == "light" else 2) <= completed <= 4:
            if any(row.status == "pending" or (row.status in {"delivered", "deferred"} and row.mode != "informational") for row in existing):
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
    from app.services.internship_workplace_behaviour import prospective, meaningful
    versioned = prospective(db, workspace.id)
    if not lost and not versioned:
        return state
    observations = {dimension: set() for dimension in DIMENSIONS}
    for number in range(1, 5):
        for item in workplace_handoff(db, workspace.student_id, workspace.id, number)["observations"]:
            if not item["exclusion_reason"] and item["dimension"] in observations:
                if not versioned:
                    observations[item["dimension"]].add(item["source_id"])
                elif meaningful(item.get("behaviour")):
                    observations[item["dimension"]].add(item["behaviour"]["opportunity_id"])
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
    context["change_options"] = {}
    context["recovery_target"] = target
    from app.services.internship_workplace_behaviour import VERSION, prospective
    if prospective(db, workspace.id):
        context["workplace_methodology"] = VERSION
    context["system_lost_opportunities"] = [
        {"schedule_key": row.schedule_key, "reason": row.failure_code}
        for row in db.scalars(select(WorkplaceEvent).where(WorkplaceEvent.workspace_id == workspace.id))
        if system_unavailable(row)
    ]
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
    ).order_by(InternshipSlot.sequence, InternshipTaskSpec.version.desc())).all()
    task_ids = []
    for spec, slot in rows:
        task_ids.append(spec.id)
        requirements.update({
            f"task:{spec.id}:{item['id']}": item["description"] for item in spec.content["requirements"]
        })
    artifacts = {}
    change_targets = {}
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
            "category": artifact.category, "path": artifact.logical_path, "version": version.version,
            "capabilities": version.capabilities, "requirements": version.requirement_refs,
        }
        slot = db.get(InternshipSlot, version.slot_id)
        spec = db.get(InternshipTaskSpec, version.specification_id)
        if (slot.sprint_number == sprint_number and slot.status == "accepted"
                and spec and not version.workplace_response_id):
            from app.models import InternshipEvaluation, InternshipSubmission
            submission = db.get(InternshipSubmission, version.submission_id)
            evaluation = db.get(InternshipEvaluation, version.evaluation_id)
            if submission and evaluation and evaluation.outcome == "APPROVED":
                change_targets[str(version.id)] = {
                    "task_id": str(spec.id), "sprint": sprint_number, "submission_id": str(submission.id),
                    "path": artifact.logical_path,
                    "specification": spec.content, "dependencies": spec.dependency_snapshot,
                    "original_file_sample": (submission.evidence.get(artifact.logical_path) or "")[:4000],
                    "accepted_findings": (evaluation.result or {}).get("findings", []),
                }
    consumers = db.scalars(select(InternshipTaskSpec).join(InternshipSlot).where(
        InternshipSlot.workspace_id == workspace.id,
    )).all()
    for target_id, target in change_targets.items():
        target["consumers"] = [
            {"task_id": str(spec.id), "dependencies": spec.dependency_snapshot, "requirements": spec.content["requirements"]}
            for spec in consumers if any(
                str(item["version_id"]) == target_id for group in spec.dependency_snapshot.values() for item in group
            )
        ]
    past = db.scalars(select(WorkplaceEvent).where(
        WorkplaceEvent.workspace_id == workspace.id, WorkplaceEvent.specification.is_not(None),
    ).order_by(WorkplaceEvent.created_at)).all()
    prior_changed_tasks = []
    for event in past:
        change = event.specification.get("change")
        if not change or event.status in {"cancelled", "failed", "skipped"}:
            continue
        if canonical := change.get("canonical"):
            prior_changed_tasks.append(canonical["target_task_id"])
        else:
            version = db.get(InternshipArtifactVersion, UUID(change["target_version_id"]))
            if version and version.workspace_id == workspace.id:
                prior_changed_tasks.append(str(version.specification_id))
    from app.models import WorkplaceEvidence
    from app.services.internship_workplace_handoff import DIMENSIONS
    observed = db.execute(select(WorkplaceEvidence.dimension, WorkplaceEvidence.source_id).where(
        WorkplaceEvidence.workspace_id == workspace.id, WorkplaceEvidence.exclusion_reason.is_(None),
    )).all()
    coverage = {dimension: len({source for key, source in observed if key == dimension}) for dimension in DIMENSIONS}
    context = {
        "category": category, "sprint": sprint_number, "remaining_slots": 5 - accepted,
        "difficulty": rows[-1][0].content["difficulty"] if rows else workspace.initial_difficulty,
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
        "change_targets": change_targets,
        "eligible_references": sorted(requirements.keys() | {f"artifact:{key}" for key in artifacts}),
        "past_event_types": [row.specification["event_type"] for row in past],
        "workplace_observation_counts": coverage,
        "preferred_dimensions": [key for key, count in coverage.items() if count < 2],
        "prior_change_targets": [row.specification["change"]["target_version_id"] for row in past
                                 if row.specification.get("change")],
        "prior_changed_tasks": prior_changed_tasks,
    }
    context["change_options"] = change_target_options(context) if category == "substantial" else {}
    if category == "substantial" and not context["change_options"]:
        context["event_policy"]["allowed_modes"].remove("technical_change")
    return context


def validate_proposal(proposal: EventProposal, context: dict):
    known = set(context["requirements"]) | {f"artifact:{key}" for key in context["artifacts"]}
    light = context["category"] == "light"
    recovery = bool(context.get("recovery_target"))
    if context.get("recovery_target") == "collaboration" and context.get("workplace_methodology"):
        if proposal.event_type != "team_dependency_update":
            raise WorkplaceFailure("replacement_collaboration_requires_handoff")
    plan = context.get("opportunity_plan")
    if plan and (proposal.event_type not in plan["allowed_event_types"]
                 or (plan["opportunity_id"] != "s1:light" and proposal.mode in {"acknowledgement", "informational"})):
        raise WorkplaceFailure("event_opportunity_mismatch")
    if proposal.event_type in {"requirement_change", "bug_report", "integration_issue", "technical_constraint_change"} and proposal.mode != "technical_change":
        raise WorkplaceFailure("requirement_change_requires_implementation")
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
    if not proposal.change and proposal.event_type in {"bug_report", "integration_issue", "review_feedback"} and not any(
        ref.startswith("artifact:") for ref in proposal.references
    ):
        raise WorkplaceFailure("event_evidence_required")
    if proposal.change:
        target = str(proposal.change.target_version_id)
        options = context.get("change_options")
        if options is None:
            options = change_target_options(context)
        if target in context.get("prior_change_targets", []) or (
            target in context["change_targets"]
            and context["change_targets"][target]["task_id"] in context.get("prior_changed_tasks", [])
        ):
            raise ChangeProposalFailure("duplicate_change_target", "previously_changed_target", "change.target_version_id",
                                        "Select a task without an existing change order.", sorted(options))
        if target not in options:
            reason = "ineligible_artifact_target" if target in context["artifacts"] else "unknown_or_stale_artifact_target"
            raise ChangeProposalFailure("event_change_target_invalid", reason, "change.target_version_id",
                                        "Select a current eligible accepted version from change_options.", sorted(options))
        option = options[target]
        if option["evidence_ref"] not in proposal.references:
            reason = ("mismatched_artifact_citation" if any(ref.startswith("artifact:") for ref in proposal.references)
                      else "missing_artifact_citation")
            raise ChangeProposalFailure("event_change_target_invalid", reason, "references",
                                        "Include the selected version's exact artifact evidence reference.", [option["evidence_ref"]])
        seen = set()
        for index, criterion in enumerate(proposal.change.criteria):
            if criterion.id in seen:
                raise ChangeProposalFailure("event_change_target_invalid", "duplicate_criterion_id",
                                            f"change.criteria.{index}.id", "Omit criterion IDs; the backend assigns them.")
            seen.add(criterion.id)
        if proposal.change.format not in option["formats"]:
            raise ChangeProposalFailure("event_change_target_invalid", "incompatible_submission_format", "change.format",
                                        "Use a permitted format for the selected artifact path.", option["formats"])
        if proposal.change.canonical is not None:
            raise WorkplaceFailure("provider_owned_change_metadata")
        build_change_specification(proposal.change, context["change_targets"][target])
    if len(proposal.references) != len(set(proposal.references)) or not set(proposal.references) <= known:
        raise ChangeProposalFailure("event_references_invalid", "invalid_event_references", "references",
                                    "Select distinct references verbatim from eligible_references.", sorted(known))


async def verify_proposal(proposal: EventProposal, context: dict) -> tuple[dict, str | None]:
    validate_proposal(proposal, context)
    if context["category"] == "light":
        return {"verdict": "APPROVED", "method": "deterministic"}, None
    instructions = _VERIFY
    if proposal.change:
        instructions += (" Reject no-op, already satisfied, contradictory or consumer-incompatible changes. "
                         "Reject changes requiring additional new or modified artifact paths; this contract authorizes one "
                         "changed artifact, with only unchanged supporting files. "
                         "Verify the actual revised requirements against the original accepted content.")
    if context.get("recovery_target"):
        instructions += " Verify the activity specifically elicits observable evidence of recovery_target at the supplied difficulty."
    if context.get("opportunity_plan"):
        instructions += " Verify a meaningful action for the assigned dimensions, without presuming successful performance."
    review, model = await request_json(BlueprintReview, {
        "event": proposal.model_dump(mode="json"), "project_context": context, "criteria": VERIFY_CRITERIA,
        **({"effective_change": build_change_specification(
            proposal.change, context["change_targets"][str(proposal.change.target_version_id)],
        )} if proposal.change else {}),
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
    specification = row.specification if public else None
    if specification and (specification.get("change") or {}).get("canonical"):
        change = specification["change"]
        canonical = change["canonical"]
        public_canonical = canonical | {
            field: {key: value for key, value in canonical[field].items() if key != "evaluation_guidance"}
            for field in ("original", "effective")
        }
        specification = specification | {"change": change | {"canonical": public_canonical}}
    response = {
        "id": row.id, "sprint_number": row.sprint_number, "category": row.category,
        "status": row.status, "specification": specification, "failure_code": row.failure_code,
        "delivered_at": row.delivered_at, "acknowledged_at": row.acknowledged_at, "resolved_at": row.resolved_at,
        "acknowledgement_late": row.acknowledgement_late, "resolution_late": row.resolution_late,
        "active_seconds": row.active_seconds, "recorded_at": row.created_at,
        "recovery_target": recovery_target(row), "system_unavailable": system_unavailable(row),
    }
    if plan := opportunity_plan(row):
        response["opportunity_plan"] = plan
    return response


def owned_event(db: Session, workspace_id: UUID, event_id: UUID) -> WorkplaceEvent:
    row = db.get(WorkplaceEvent, event_id)
    if not row or row.workspace_id != workspace_id:
        fail(404, "WORKPLACE_EVENT_NOT_FOUND")
    return row


def pending_notifications(db: Session, student: str, workspace_id: UUID) -> list[dict]:
    """Read persisted obligations without reconciling, scheduling, or delivering events."""
    workspace = owned_workspace(db, student, workspace_id)
    if workspace.status in {"completed", "discontinued"}:
        return []
    rows = db.scalars(select(WorkplaceEvent).where(
        WorkplaceEvent.workspace_id == workspace_id,
        WorkplaceEvent.status.in_(("delivered", "deferred")),
        WorkplaceEvent.delivered_at.is_not(None),
        WorkplaceEvent.mode != "informational",
    ).order_by(WorkplaceEvent.delivered_at.desc(), WorkplaceEvent.id))
    return [
        {
            "id": row.id,
            "sprint_number": row.sprint_number,
            "event_type": row.specification.get("event_type"),
            "agent_id": row.specification.get("agent_id"),
            "action": row.specification.get("action"),
            "competencies": (opportunity_plan(row) or {}).get("assigned_dimensions", []),
            "recovery_target": recovery_target(row),
            "acknowledged": row.acknowledged_at is not None,
            "acknowledgement_hours": row.specification.get("acknowledgement_hours"),
            "resolution_policy": row.specification.get("resolution_policy"),
        }
        for row in rows if row.specification
        and not (row.mode == "acknowledgement" and row.acknowledged_at is not None)
    ]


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
    context = _context(db, workspace, sprint.number, category, accepted)
    reservation = db.scalar(select(WorkplaceEvent).where(
        WorkplaceEvent.workspace_id == workspace.id, WorkplaceEvent.schedule_key == key,
    ))
    if reservation and (assigned := opportunity_plan(reservation)):
        bind_opportunity(context, assigned)
    return {"key": key, "context": context}


def bind_opportunity(context, assigned):
    context["opportunity_plan"] = assigned
    context["priority_dimensions"] = sorted(
        assigned["assigned_dimensions"], key=lambda key: context["workplace_observation_counts"].get(key, 0),
    )
    context["preferred_event_types"] = sorted(
        assigned["allowed_event_types"], key=lambda key: key in context["past_event_types"],
    )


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
        if db.scalar(select(WorkplaceEvent.id).where(
            WorkplaceEvent.workspace_id == workspace_id, WorkplaceEvent.sprint_number == sprint.number,
            WorkplaceEvent.id != row.id,
            or_(WorkplaceEvent.status == "pending",
                (WorkplaceEvent.status.in_(("delivered", "deferred"))) & (WorkplaceEvent.mode != "informational")),
        ).limit(1)):
            fail(409, "WORKPLACE_EVENT_ACTION_PENDING")
        accepted = _accepted_count(db, workspace_id, sprint.number)
        target = recovery_target(row)
        context = _recovery_context(db, workspace, sprint, target) if target else _context(db, workspace, sprint.number, row.category, accepted)
        if assigned := opportunity_plan(row):
            bind_opportunity(context, assigned)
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
        row = db.scalar(select(WorkplaceEvent).where(
            WorkplaceEvent.workspace_id == workspace_id, WorkplaceEvent.schedule_key == plan["key"],
        ))
        if row is None:
            row = WorkplaceEvent(workspace_id=workspace_id, sprint_number=sprint.number, schedule_key=plan["key"],
                                 category=context["category"], operations=[])
            db.add(row)
    token = uuid4()
    start_operation(row, token, now() + timedelta(seconds=3 * TIMEOUT + 30))
    if context.get("opportunity_plan"):
        row.operations = [*row.operations, {"priority_dimensions": context["priority_dimensions"],
                                           "preferred_event_types": context["preferred_event_types"]}]
    db.flush()
    event_id = row.id
    db.commit()

    from app.services.internship_telemetry import observe, provider_phase, validation_failed

    async with observe(db, workspace_id, token, "workplace_event") as telemetry:
        proposal = verification = model = failure = None
        attempts = []
        diagnostic = None
        for cycle in range(2):
            try:
                if combined and cycle == 0:
                    candidate = combined.get("candidate")
                    if candidate is None:
                        break
                    try:
                        proposed = EventProposal.model_validate(resolve_event_selection(candidate, context))
                    except ValueError:
                        raise WorkplaceFailure("invalid_event") from None
                else:
                    schema = configure_event_schema(OptionalEvent.model_json_schema(), context)
                    instructions = _PROPOSE + CHANGE_INSTRUCTIONS
                    if context.get("opportunity_plan"):
                        instructions += (" Elicit the behaviour_objectives for the assigned_dimensions, prioritizing priority_dimensions "
                                         "and using a feasible preferred_event_type."
                                         " An assigned opportunity is not demonstrated proficiency.")
                    if context.get("recovery_target"):
                        instructions += (" This is a required replacement assessment opportunity. Generate a written or decision "
                                         "activity grounded in this role and project that specifically elicits evidence of recovery_target. "
                                         "Do not return null. Do not imply the student missed the original system-unavailable event.")
                        if context.get("recovery_target") == "collaboration" and context.get("workplace_methodology"):
                            instructions += " Use a team_dependency_update with a concrete coordination or handoff action."
                    correction = {"code": failure, **(diagnostic or {})} if failure else None
                    with provider_phase("event_generation", cycle + 1, cycle > 0):
                        generated, model = await request_json(
                            OptionalEvent, context | {"correction": correction}, instructions, response_schema=schema,
                            normalize=lambda raw: raw | {"event": resolve_event_selection(raw["event"], context)}
                            if isinstance(raw, dict) and "event" in raw else raw,
                        )
                    if generated.event is None:
                        failure = failure or ("replacement_not_generated" if context.get("recovery_target") else None)
                        break
                    proposed = generated.event
                with provider_phase("event_verification", cycle + 1, cycle > 0):
                    review, verifier_model = await verify_proposal(proposed, context)
                proposal, verification = proposed, review
                model = verifier_model or model
                attempts.append({"cycle": cycle + 1, "result": "approved"})
                failure = None
                break
            except WorkplaceFailure as exc:
                failure, model = exc.code, exc.model or model
                diagnostic = exc.details if isinstance(exc, ChangeProposalFailure) else None
                if diagnostic is None and exc.diagnostic:
                    diagnostic = {"stage": exc.stage, "constraint": exc.diagnostic}
                if diagnostic is None and failure == "event_action_invalid":
                    diagnostic = {"field": "event", "constraint": "Match mode, action, effort and deadlines to event_policy."}
                attempts.append({"cycle": cycle + 1, "result": failure, **({"validation": diagnostic} if diagnostic else {})})
                validation_failed(failure, detail=diagnostic)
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
            if assigned := opportunity_plan(row):
                bind_opportunity(current, assigned)
            try:
                if not current["remaining_slots"]:
                    raise WorkplaceFailure("workload_window_closed")
                validate_proposal(proposal, current)
            except WorkplaceFailure as exc:
                metadata = {"validation": exc.details} if isinstance(exc, ChangeProposalFailure) else {}
                finish_operation(row, "failed" if target else "skipped", "event_context_changed", model,
                                 attempts=attempts, **metadata)
            else:
                if proposal.change:
                    proposal.change.canonical = build_change_specification(
                        proposal.change, current["change_targets"][str(proposal.change.target_version_id)],
                    )
                row.specification, row.verification = proposal.model_dump(mode="json"), verification
                row.mode = proposal.mode
                finish_operation(row, "deferred", model=model, attempts=attempts, correlation_id=str(token),
                                 **({"recovery": {"opportunity_id": row.schedule_key, "target": target,
                                                   "system_losses": current["system_lost_opportunities"]}}
                                    if target else {}))
                if workspace.status == "active":
                    _deliver(db, row)
    response = event_view(row)
    db.commit()
    return response
