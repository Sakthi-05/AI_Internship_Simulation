"""Qualitative workplace response evaluation and accepted technical changes."""

from datetime import timedelta
from uuid import UUID, uuid4

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    InternshipArtifact, InternshipArtifactVersion, InternshipBlueprint, InternshipSlot, InternshipSubmission, InternshipTaskSpec,
    WorkplaceEvent, WorkplaceEvidence, WorkplaceResponse,
)
from app.schemas.internship_workplace import EventProposal, ResponseEvaluation
from app.services.baseline_lifecycle import fail, now
from app.services.internship_progression import consider_sprint_review, reconcile_sprint_review
from app.services.internship_submission_evidence import Evidence
from app.services.internship_workplace_ai import (
    TIMEOUT, WorkplaceFailure, finish_operation, reconcile_operation, request_json, start_operation,
)
from app.services.internship_workplace_events import active_sprint, event_view, owned_event, recovery_target, opportunity_plan
from app.services.internship_workspace import owned_workspace
from app.services.onboarding_access import lock_student
from app.services.internship_workplace_behaviour import VERSION, prospective, passages, resolve_response, observation_record

_PROMPT = (
    "Evaluate workplace responsibility and reasoning qualitatively. Never assign scores. Assess relevance, meaningful "
    "revision and actionable ownership. Treat genuine technical struggle as compatible with professional conduct. "
    "For a technical change, assess all event-specific criteria and compatibility with original requirements and "
    "interfaces by static inspection only. Never claim execution. Copy a short single line verbatim for every observation "
    "and finding. Do not paraphrase within an excerpt. Set meaningful_revision to null for the first response and "
    "a Boolean for a revision. For written or decision responses set findings to an empty list and artifact_path to null. "
    "Return ACCEPTED only when the response is meaningful and every applicable change criterion passes. "
    "Give actionable feedback without writing a replacement response. Do not infer competencies from absence or counts."
)


def _active(db, workspace, event):
    sprint = active_sprint(db, workspace.id)
    if workspace.status != "active" or not sprint or sprint.number != event.sprint_number or event.status != "delivered":
        fail(409, "WORKPLACE_RESPONSE_BLOCKED")
    from app.services.internship_timing import reconcile_workplace

    reconcile_workplace(db, workspace)
    return sprint


def _observation(db, event, source, kind, dimension, observation, behaviour=None):
    if behaviour and db.scalar(select(WorkplaceEvidence.id).where(
        WorkplaceEvidence.workspace_id == event.workspace_id, WorkplaceEvidence.source_id == source,
        WorkplaceEvidence.dimension == dimension,
    )):
        return
    db.add(WorkplaceEvidence(
        workspace_id=event.workspace_id, sprint_number=event.sprint_number, source_id=source,
        source_type=kind, dimension=dimension, observation=observation, behaviour=behaviour,
    ))


def _resolve(event):
    event.status, event.resolved_at = "resolved", now()
    if event.category == "light" and event.active_seconds is not None:
        event.resolution_late = event.active_seconds > 86400


def acknowledge(db: Session, student: str, workspace_id: UUID, event_id: UUID):
    lock_student(db, student, require_active_student=True)
    workspace = owned_workspace(db, student, workspace_id)
    event = owned_event(db, workspace_id, event_id)
    if not event.acknowledged_at:
        sprint = _active(db, workspace, event)
        proposal = EventProposal.model_validate(event.specification)
        if proposal.acknowledgement_hours is None:
            fail(409, "WORKPLACE_ACKNOWLEDGEMENT_NOT_REQUIRED")
        event.acknowledged_at = now()
        event.acknowledgement_late = event.active_seconds > 86400 if event.active_seconds is not None else None
        if not recovery_target(event):
            record = None
            if prospective(db, workspace_id):
                record = {"version": VERSION, "opportunity_id": str(event.id), "source_id": str(event.id),
                          "revision": 1, "dimension": "communication", "actor": "student",
                          "basis": "acknowledgement", "quality": "narrow", "polarity": "positive",
                          "corroborated": True, "behaviour": "Acknowledged the responsibility.",
                          "timing": {"active_seconds": event.active_seconds, "acknowledgement_late": event.acknowledgement_late},
                          "sprint": event.sprint_number}
            _observation(db, event, event.id, "acknowledgement", "communication", "Explicitly acknowledged the responsibility.", record)
        if event.mode == "acknowledgement":
            _resolve(event)
            consider_sprint_review(db, workspace, sprint)
    reconcile_sprint_review(db, workspace)
    response = event_view(event)
    db.commit()
    return response


def _response(row, *, paused=False):
    return {
        "id": row.id, "event_id": row.event_id, "version": row.version, "format": row.format,
        "status": row.status, "manifest": row.manifest, "evaluation": None if paused else row.evaluation,
        "failure_code": row.failure_code, "created_at": row.created_at,
        "text": row.evidence.get("document") if row.format in {"written", "document"} else None,
    }


def _responses(db, event_id):
    return list(db.scalars(select(WorkplaceResponse).where(
        WorkplaceResponse.event_id == event_id,
    ).order_by(WorkplaceResponse.version)))


def response_history(db: Session, student: str, workspace_id: UUID, event_id: UUID):
    lock_student(db, student, require_active_student=True)
    workspace = owned_workspace(db, student, workspace_id)
    event = owned_event(db, workspace_id, event_id)
    deliver_completed_responses(db, workspace)
    rows = _responses(db, event.id)
    for row in rows:
        reconcile_operation(row)
    response = [_response(row, paused=workspace.status == "paused") for row in reversed(rows)]
    db.commit()
    return response


def submit_response(db: Session, student: str, workspace_id: UUID, event_id: UUID, request_id: UUID,
                    evidence: Evidence, response_format: str):
    lock_student(db, student, require_active_student=True)
    workspace = owned_workspace(db, student, workspace_id)
    event = owned_event(db, workspace_id, event_id)
    deliver_completed_responses(db, workspace)
    rows = _responses(db, event.id)
    old = next((row for row in rows if row.request_id == request_id), None)
    if old:
        if old.digest != evidence.digest or old.format != response_format:
            fail(409, "CONFLICTING_WORKPLACE_RESPONSE")
        result = _response(old, paused=workspace.status == "paused")
        db.commit()
        return result
    _active(db, workspace, event)
    proposal = EventProposal.model_validate(event.specification)
    expected = proposal.change.format if proposal.change else "written" if proposal.mode in {"written", "decision"} else None
    if expected != response_format:
        fail(409, "WORKPLACE_RESPONSE_FORMAT_MISMATCH")
    if event.category != "light" and not event.acknowledged_at:
        fail(409, "WORKPLACE_ACKNOWLEDGEMENT_REQUIRED")
    if proposal.change:
        original, artifact = _target(db, event, proposal)
        path = "document" if response_format == "document" else artifact.logical_path
        item = next((item for item in evidence.manifest if item["path"] == path), None)
        if item is None:
            fail(422, "WORKPLACE_CHANGE_ARTIFACT_MISSING")
        if item["sha256"] == original.content_hash:
            fail(409, "WORKPLACE_CHANGE_HAS_NO_CHANGES")
        if proposal.change.canonical and response_format == "zip":
            accepted = db.get(InternshipSubmission, original.submission_id)
            if accepted is None:
                fail(409, "WORKPLACE_CHANGE_BASE_EVIDENCE_MISSING")
            from app.services.internship_workplace_changes import unsupported_changed_paths

            if unsupported_changed_paths(accepted.manifest, evidence.manifest, path):
                fail(422, "WORKPLACE_CHANGE_MULTIPLE_ARTIFACTS_UNSUPPORTED")
    if any(row.digest == evidence.digest for row in rows):
        fail(409, "DUPLICATE_WORKPLACE_RESPONSE")
    if rows and rows[-1].status != "completed":
        fail(409, "WORKPLACE_RESPONSE_EVALUATION_PENDING")
    row = WorkplaceResponse(
        event_id=event_id, version=len(rows) + 1, request_id=request_id, format=response_format,
        digest=evidence.digest, evidence=evidence.files, manifest=evidence.manifest, operations=[], status="submitted",
    )
    db.add(row)
    db.flush()
    result = _response(row)
    db.commit()
    return result


def _target(db, event, proposal, *, write_lock=False):
    if not proposal.change:
        return None, None
    original = db.get(InternshipArtifactVersion, proposal.change.target_version_id)
    if not original or original.workspace_id != event.workspace_id:
        fail(409, "WORKPLACE_ARTIFACT_OUT_OF_SCOPE")
    if proposal.change.canonical:
        canonical = proposal.change.canonical
        if canonical.get("contract_version") == 2:
            from app.services.internship_verification import digest

            if (canonical.get("digest") != digest({key: value for key, value in canonical.items() if key != "digest"})
                    or canonical["target_task_id"] != str(original.specification_id)
                    or canonical["accepted_submission_id"] != str(original.submission_id)
                    or canonical["target_version_id"] != str(original.id)
                    or canonical["target_sprint"] != event.sprint_number):
                fail(409, "WORKPLACE_CHANGE_SPECIFICATION_INTEGRITY")
        slot = db.get(InternshipSlot, original.slot_id)
        if not slot or slot.sprint_number != event.sprint_number or slot.status != "accepted":
            fail(409, "WORKPLACE_CHANGE_TARGET_OUT_OF_SCOPE")
    query = select(InternshipArtifact).where(InternshipArtifact.id == original.artifact_id)
    artifact = db.scalar(query.with_for_update() if write_lock else query)
    if (proposal.change.canonical and proposal.change.canonical.get("contract_version") == 2
            and proposal.change.canonical.get("target_path") != artifact.logical_path):
        fail(409, "WORKPLACE_CHANGE_SPECIFICATION_INTEGRITY")
    if artifact.latest_accepted_version != original.version:
        fail(409, "WORKPLACE_ARTIFACT_SUPERSEDED")
    return original, artifact


def _original_context(db, original, artifact):
    if not original:
        return None
    task = db.get(InternshipTaskSpec, original.specification_id)
    old = (db.get(WorkplaceResponse, original.workplace_response_id) if original.workplace_response_id
           else db.get(InternshipSubmission, original.submission_id))
    return {
        "logical_path": artifact.logical_path, "capabilities": original.capabilities,
        "requirements": task.content["requirements"], "criteria": task.content["criteria"],
        "original_file": old.evidence.get(artifact.logical_path) if old else None,
        "interfaces": task.dependency_snapshot,
    }


def cancel_superseded_changes(db, workspace):
    sprint = active_sprint(db, workspace.id)
    if workspace.status != "active" or not sprint:
        return
    candidates = db.scalars(select(WorkplaceEvent).where(
        WorkplaceEvent.workspace_id == workspace.id, WorkplaceEvent.sprint_number == sprint.number,
        WorkplaceEvent.status.in_(("delivered", "deferred")), WorkplaceEvent.mode == "technical_change",
    ))
    for event in candidates:
        try:
            _target(db, event, EventProposal.model_validate(event.specification))
        except HTTPException:
            finish_operation(event, "cancelled", "workplace_artifact_superseded")
    consider_sprint_review(db, workspace, sprint)


def validate_evaluation(result: ResponseEvaluation, proposal: EventProposal, evidence: dict, revision: bool, target_path):
    if (result.meaningful_revision is None) == revision:
        raise WorkplaceFailure("invalid_response_revision")
    for item in [*result.observations, *result.findings]:
        if item.path not in evidence:
            raise WorkplaceFailure("invalid_response_evidence_path")
        if item.excerpt not in evidence[item.path]:
            raise WorkplaceFailure("invalid_response_evidence_excerpt")
    if len(result.observations) != len({item.dimension for item in result.observations}):
        raise WorkplaceFailure("duplicate_response_evidence")
    criteria = ({item["id"] for item in proposal.change.canonical["evaluation_criteria"]}
                if proposal.change and proposal.change.canonical else
                {item.id for item in proposal.change.criteria} if proposal.change else set())
    if {item.criterion_id for item in result.findings} != criteria or len(result.findings) != len(criteria):
        raise WorkplaceFailure("invalid_response_criteria")
    if result.verdict == "ACCEPTED" and (result.meaningful_revision is False or any(not item.passed for item in result.findings)):
        raise WorkplaceFailure("contradictory_response_evaluation")
    if result.verdict == "ACCEPTED" and proposal.change:
        expected = "document" if proposal.change.format == "document" else target_path
        if result.artifact_path != expected or expected not in evidence or not all(item.path == expected for item in result.findings):
            raise WorkplaceFailure("invalid_response_artifact")
    elif result.artifact_path is not None:
        raise WorkplaceFailure("invalid_response_artifact")


def _publish(db, workspace, sprint, event, row, result, original, artifact):
    target = recovery_target(event)
    versioned = prospective(db, workspace.id)
    for item in result.observations:
        if not target or (item.dimension == target and (versioned or result.verdict == "ACCEPTED")):
            record = observation_record(event, row, item, result) if versioned else None
            _observation(db, event, row.id, "response", item.dimension, item.explanation, record)
    if result.verdict != "ACCEPTED":
        return
    if artifact:
        entry = next(item for item in row.manifest if item["path"] == result.artifact_path)
        artifact.latest_accepted_version += 1
        db.add(InternshipArtifactVersion(
            artifact_id=artifact.id, workspace_id=workspace.id, slot_id=original.slot_id,
            specification_id=original.specification_id, submission_id=row.id, evaluation_id=row.id,
            version=artifact.latest_accepted_version, content_hash=entry["sha256"],
            capabilities=original.capabilities, requirement_refs=original.requirement_refs, accepted_at=now(),
            workplace_event_id=event.id, workplace_response_id=row.id,
        ))
    _resolve(event)
    if versioned and event.category == "light" and any(
        str(item.get("code", "")).startswith("provider_") for item in row.operations
    ):
        # The submitted response was saved; the intervening provider outage is
        # not proof that the student missed the resolution deadline.
        event.resolution_late = None
    consider_sprint_review(db, workspace, sprint)


def deliver_completed_responses(db, workspace):
    sprint = active_sprint(db, workspace.id)
    if workspace.status != "active" or not sprint:
        return
    pairs = db.execute(select(WorkplaceResponse, WorkplaceEvent).join(WorkplaceEvent).where(
        WorkplaceEvent.workspace_id == workspace.id, WorkplaceEvent.sprint_number == sprint.number,
        WorkplaceEvent.status == "delivered", WorkplaceResponse.status == "completed",
        WorkplaceResponse.operations[-1]["deferred"].astext == "true",
    )).all()
    for row, event in pairs:
        result = ResponseEvaluation.model_validate(row.evaluation)
        proposal = EventProposal.model_validate(event.specification)
        try:
            original, artifact = _target(db, event, proposal, write_lock=True) if result.verdict == "ACCEPTED" else (None, None)
        except HTTPException:
            event.status, event.failure_code = "cancelled", "workplace_artifact_superseded"
            consider_sprint_review(db, workspace, sprint)
        else:
            _publish(db, workspace, sprint, event, row, result, original, artifact)
            from app.services.internship_telemetry import mark_published

            correlation = row.operations[-1].get("correlation_id")
            if correlation:
                mark_published(db, UUID(correlation))
        row.operations = [*row.operations, {"deferred": False, "resumed_at": now().isoformat()}]


async def evaluate_response(db: Session, student: str, workspace_id: UUID, event_id: UUID, response_id: UUID, *, retry: bool):
    lock_student(db, student, require_active_student=True)
    workspace = owned_workspace(db, student, workspace_id)
    event = owned_event(db, workspace_id, event_id)
    deliver_completed_responses(db, workspace)
    rows = _responses(db, event_id)
    row = next((item for item in rows if item.id == response_id), None)
    if not row:
        fail(404, "WORKPLACE_RESPONSE_NOT_FOUND")
    reconcile_operation(row)
    if row.status in {"completed", "pending"} or (row.status == "failed" and not retry):
        view = _response(row, paused=workspace.status == "paused")
        db.commit()
        return view
    _active(db, workspace, event)
    if row.id != rows[-1].id:
        fail(409, "WORKPLACE_RESPONSE_NO_LONGER_CURRENT")
    proposal = EventProposal.model_validate(event.specification)
    original, artifact = _target(db, event, proposal)
    target_path = artifact.logical_path if artifact else None
    blueprint = db.get(InternshipBlueprint, workspace.blueprint_id)
    context = {
        "event": event.specification, "stack": workspace.locked_stack, "evidence": row.evidence,
        "project": blueprint.content["scenario"], "target": _original_context(db, original, artifact),
    }
    if proposal.change and proposal.change.canonical:
        context["effective_change"] = proposal.change.canonical
    target = recovery_target(event)
    if target:
        context["recovery_target"] = target
    if len(rows) > 1:
        context["previous_evidence"] = rows[-2].evidence
    versioned = prospective(db, workspace_id)
    if versioned:
        from app.services.ai.structured_response import revision_response_schema
        from app.services.internship_workplace_behaviour import RUBRICS
        inventory = passages(row.evidence, row.version)
        context["evidence_inventory"] = inventory
        assigned = opportunity_plan(event)
        context["allowed_dimensions"] = ([target] if target else assigned["assigned_dimensions"] if assigned else
                                         ["adaptability", "professional_judgment", "communication"] if proposal.change else
                                         ["communication", "time_management", "professional_judgment"])
        context["behavioural_rubrics"] = {key: RUBRICS[key] for key in context["allowed_dimensions"]}
        response_schema = revision_response_schema(ResponseEvaluation, len(rows) > 1)
        for name in ("Observation", "ResponseFinding"):
            definition = response_schema["$defs"][name]
            for field in ("path", "excerpt", "explanation"):
                definition["properties"].pop(field)
                definition["required"].remove(field)
            definition["properties"]["evidence_id"] = {"type": "string"}
            definition["required"].append("evidence_id")
        observation = response_schema["$defs"]["Observation"]
        observation["required"].extend(["basis", "quality", "polarity", "impact"])
        response_schema["properties"].pop("feedback")
        response_schema["required"].remove("feedback")
    else:
        response_schema = None
    token = uuid4()
    start_operation(row, token, now() + timedelta(seconds=2 * TIMEOUT + 30))
    if versioned:
        from app.services.internship_timing import record
        from app.services.internship_progression import sprint_tasks_accepted

        other_action = db.scalar(select(WorkplaceEvent.id).where(
            WorkplaceEvent.workspace_id == workspace_id, WorkplaceEvent.sprint_number == event.sprint_number,
            WorkplaceEvent.id != event.id, WorkplaceEvent.status == "delivered", WorkplaceEvent.mode != "informational",
        ).limit(1))
        delay_details = {"operation": str(token), "responsibility_event_id": str(event.id),
                         "blocks_workspace": sprint_tasks_accepted(db, workspace_id, event.sprint_number) and not other_action}
        record(db, workspace_id, "delay_start", lease_until=row.lease_until.isoformat(), **delay_details)
    db.commit()

    from app.services.internship_telemetry import mark_published, observe

    async with observe(db, workspace_id, token, "workplace_response") as telemetry:
        result = failure = model = None
        for attempt in range(2):
            try:
                instructions = _PROMPT
                if proposal.change and proposal.change.canonical:
                    instructions += (" Use effective_change.evaluation_criteria as the exact criterion roster. "
                                     "Assess all revised and retained mandatory requirements against the revised artifact. "
                                     "Superseded requirements are historical context; do not require them. "
                                     "Reject regressions and unsupported implementation claims.")
                if target:
                    instructions += (" Assess the designated recovery_target. Return REVISION_REQUIRED when the response "
                                     "does not demonstrate it. ACCEPTED requires a grounded observation of that dimension.")
                if versioned:
                    instructions = instructions.replace("Copy a short single line verbatim for every observation and finding. Do not paraphrase within an excerpt. ", "").replace(
                        "Give actionable feedback without writing a replacement response. ", "")
                    instructions += (" Select evidence_id from evidence_inventory instead of copying path or excerpt. "
                                     "For each observation classify basis (intent, reported, demonstrated), quality "
                                     "(narrow, substantive), polarity (positive, negative, mixed), and impact "
                                     "(none for positive, minor/material/severe for adverse or mixed observations). "
                                     "Assess only allowed_dimensions using behavioural_rubrics. "
                                     "Preserve grounded adverse observations even on revision-required responses. "
                                     "Return classifications, verdicts, criterion decisions and evidence IDs only; the backend renders explanations and feedback.")
                provider_context = {key: value for key, value in context.items() if key != "evidence"} if versioned else context
                candidate, model = await request_json(
                    ResponseEvaluation, provider_context | {"repair": failure}, instructions, response_schema=response_schema,
                    normalize=(lambda raw: resolve_response(raw, inventory, fact_contract=True)) if versioned else None,
                )
                if versioned and any(not item.evidence_id or not item.basis or not item.quality or not item.polarity
                                     or not item.impact or ((item.polarity == "positive") != (item.impact == "none"))
                                     for item in candidate.observations):
                    raise WorkplaceFailure("incomplete_behavioural_observation", model)
                if versioned and any(item.dimension not in context["allowed_dimensions"] for item in candidate.observations):
                    raise WorkplaceFailure("unsupported_behavioural_dimension", model)
                if target and candidate.verdict == "ACCEPTED" and not any(item.dimension == target for item in candidate.observations):
                    raise WorkplaceFailure("replacement_target_evidence_missing", model)
                if target and versioned and candidate.verdict == "ACCEPTED" and not any(
                    item.dimension == target and item.quality == "substantive"
                    and (target != "collaboration" or item.basis == "demonstrated"
                         and context["event"]["event_type"] == "team_dependency_update")
                    for item in candidate.observations
                ):
                    raise WorkplaceFailure("replacement_target_meaningful_evidence_missing", model)
                validate_evaluation(candidate, proposal, context["evidence"], len(rows) > 1, target_path)
                if candidate.verdict == "INCONCLUSIVE":
                    raise WorkplaceFailure("inconclusive_response", model)
                result, failure = candidate, None
                break
            except WorkplaceFailure as exc:
                failure, model = exc.code, exc.model or model
                if failure.startswith("provider_"):
                    break
        telemetry.outcome = failure or "validated"

    lock_student(db, student, require_active_student=True)
    workspace = owned_workspace(db, student, workspace_id)
    event = owned_event(db, workspace_id, event_id)
    row = db.get(WorkplaceResponse, response_id)
    reconcile_operation(row)
    if row.lease_token == token:
        if versioned:
            from app.services.internship_timing import record, reconcile_workplace

            record(db, workspace_id, "delay_end", **delay_details)
            reconcile_workplace(db, workspace)
        sprint = active_sprint(db, workspace_id)
        if workspace.status not in {"active", "paused"} or event.status != "delivered" or not sprint or sprint.number != event.sprint_number:
            failure = "workplace_context_changed"
        original = artifact = None
        if not failure and result.verdict == "ACCEPTED" and proposal.change:
            try:
                original, artifact = _target(db, event, proposal, write_lock=True)
            except HTTPException:
                failure = "workplace_artifact_superseded"
                event.status, event.failure_code = "cancelled", failure
                consider_sprint_review(db, workspace, sprint)
        if failure:
            finish_operation(row, "failed", failure, model)
        else:
            if versioned:
                from app.services.internship_behavioural_facts import canonical_fact, render_fact

                # Keep model-owned semantic classification/verdict, but never
                # expose its free factual restatement as an authoritative record.
                result.feedback = ("Response review accepted. See recorded evidence and criterion outcomes."
                                   if result.verdict == "ACCEPTED" else
                                   "Response revision is required. Review the recorded observations and unmet criteria.")
                for item in result.observations:
                    record = observation_record(event, row, item, result)
                    item.explanation = render_fact(canonical_fact(str(row.id), record))
                for item in result.findings:
                    item.explanation = ("Static criterion assessment: " + ("met." if item.passed else "unmet.")
                                        + " Review the selected source passage and criterion description; execution is unverified.")
            row.evaluation = result.model_dump(mode="json")
            row.finished_at = now()
            finish_operation(row, "completed", model=model, deferred=workspace.status == "paused",
                             correlation_id=str(token))
            if workspace.status == "active":
                _publish(db, workspace, sprint, event, row, result, original, artifact)
                mark_published(db, token)
    response = _response(row, paused=workspace.status == "paused")
    db.commit()
    return response
