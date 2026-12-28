"""Reserve final synthesis and render operations, then publish atomically."""

from datetime import timedelta
from uuid import uuid4

from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from app.models import InternshipFinal, User
from app.services.baseline_lifecycle import fail, now
from app.services.internship_final_evidence import final_evidence, report_statistics
from app.services.internship_final_pdf import render_pdf
from app.services.internship_final_synthesis import synthesize
from app.services.internship_workplace_ai import TIMEOUT, finish_operation, reconcile_operation, start_operation
from app.services.internship_workspace import owned_workspace
from app.services.onboarding_access import lock_student


def _load(db, student, workspace_id, *, allow_suspended=False):
    lock_student(db, student, require_active_student=True, allow_suspended=allow_suspended)
    workspace = owned_workspace(db, student, workspace_id)
    row = db.scalar(select(InternshipFinal).where(InternshipFinal.workspace_id == workspace_id))
    if row:
        reconcile_operation(row)
    return workspace, row


def _view(db, row=None, blockers=None, eligible=False):
    result = {"status": "ready" if eligible else "blocked", "blockers": blockers or [], "stage": "synthesis"}
    if row:
        result.update(id=row.id, version=row.version, status=row.status, blockers=row.blockers,
                      stage="report" if row.synthesis else "synthesis", failure_code=row.failure_code,
                      completed_at=row.completed_at)
        if row.status == "completed":
            result.update(data=row.report_data, synthesis=row.synthesis, generated_at=row.generated_at)
    db.commit()
    return result


def _same_evidence(snapshot, current):
    if "timing" in snapshot:
        return snapshot == current
    legacy = {key: value for key, value in current.items() if key not in {"timing", "competency_labels"}}
    legacy["tasks"] = [{key: value for key, value in task.items() if key != "timing"} for task in current["tasks"]]
    return snapshot == legacy


def get_final(db, student, workspace_id):
    workspace, row = _load(db, student, workspace_id)
    if row and row.status != "blocked":
        return _view(db, row)
    blockers, evidence = final_evidence(db, workspace)
    if row and row.snapshot is not None and evidence and not _same_evidence(row.snapshot, evidence):
        blockers = [{"code": "frozen_evidence_changed"}]
    if blockers and workspace.status == "sprint_review" and (
        row or any(gap["code"] == "competency_coverage" for gap in blockers)
    ):
        if not row:
            row = InternshipFinal(workspace_id=workspace.id, version=1, status="blocked", operations=[])
            db.add(row)
        row.blockers = blockers
        db.flush()
        return _view(db, row)
    return _view(db, blockers=blockers, eligible=not blockers)


async def generate(db, student, workspace_id):
    workspace, row = _load(db, student, workspace_id)
    if row and row.status in {"pending", "completed"}:
        return _view(db, row)
    blockers, evidence = final_evidence(db, workspace)
    if row and row.snapshot is not None and evidence and not _same_evidence(row.snapshot, evidence):
        blockers = [{"code": "frozen_evidence_changed"}]
    if blockers:
        if not row:
            row = InternshipFinal(workspace_id=workspace.id, version=1, status="blocked", operations=[])
            db.add(row)
        row.blockers = blockers
        row.status = "blocked"
        db.flush()
        return _view(db, row)
    if not row:
        row = InternshipFinal(workspace_id=workspace.id, version=1, blockers=[], operations=[])
        db.add(row)
    row.blockers = []
    if row.snapshot is None:
        row.snapshot = evidence
    snapshot, synthesis = row.snapshot, row.synthesis
    token = uuid4()
    start_operation(row, token, now() + timedelta(seconds=2 * TIMEOUT + 30))
    db.flush()
    report_id, version = row.id, row.version
    db.commit()

    if synthesis is None:
        from app.services.internship_telemetry import observe

        async with observe(db, workspace_id, token, "final_synthesis") as telemetry:
            synthesis, model, failure = await synthesize(snapshot, workspace_id)
            telemetry.outcome = failure or "validated"
        _, row = _load(db, student, workspace_id, allow_suspended=True)
        if row.lease_token != token:
            return _view(db, row)
        if failure:
            finish_operation(row, "failed", failure, model, stage="synthesis")
            return _view(db, row)
        row.synthesis = synthesis
        finish_operation(row, "synthesized", model=model, stage="synthesis", correlation_id=str(token))
        token = uuid4()
        start_operation(row, token, now() + timedelta(seconds=90))
        db.commit()

    generated_at = now()
    try:
        data = report_statistics(snapshot)
        # Student identity is report-local metadata and is never included in the
        # provider evidence or synthesis request.
        data["student"] = {"id": student, "name": db.scalar(select(User.full_name).where(User.student_id == student))}
        db.commit()
        pdf = await run_in_threadpool(render_pdf, report_id, version, generated_at, data, synthesis)
        if not pdf.startswith(b"%PDF-"):
            raise ValueError("invalid_pdf")
    except Exception:
        _, row = _load(db, student, workspace_id, allow_suspended=True)
        if row.lease_token == token:
            finish_operation(row, "failed", "report_render_failed", stage="report")
        return _view(db, row)

    workspace, row = _load(db, student, workspace_id, allow_suspended=True)
    if row.lease_token == token:
        blockers, current = final_evidence(db, workspace)
        if not blockers and not _same_evidence(snapshot, current):
            blockers = [{"code": "frozen_evidence_changed"}]
        if blockers:
            row.blockers = blockers
            finish_operation(row, "blocked", "final_eligibility_changed", stage="report")
        else:
            row.report_data, row.pdf = data, pdf
            row.generated_at = row.completed_at = generated_at
            workspace.status = "completed"
            from uuid import UUID
            from app.services.internship_telemetry import mark_published

            correlation = next((entry["correlation_id"] for entry in row.operations
                                if entry.get("stage") == "synthesis" and entry.get("correlation_id")), None)
            if correlation:
                mark_published(db, UUID(correlation))
            finish_operation(row, "completed", stage="report")
    return _view(db, row)


def download(db, student, workspace_id, *, published=False):
    owned_workspace(db, student, workspace_id)
    result = db.execute(select(
        InternshipFinal.id, InternshipFinal.version, InternshipFinal.generated_at,
        InternshipFinal.report_data, InternshipFinal.synthesis, InternshipFinal.pdf,
    ).where(
        InternshipFinal.workspace_id == workspace_id, InternshipFinal.status == "completed")).one_or_none()
    if result is None or not result.pdf:
        fail(404, "FINAL_REPORT_NOT_AVAILABLE")
    if published or not result.report_data or not result.synthesis or not result.generated_at:
        return result.id, result.pdf
    return result.id, render_pdf(
        result.id, result.version, result.generated_at, result.report_data, result.synthesis,
    )
