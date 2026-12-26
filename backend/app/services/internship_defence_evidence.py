"""Freeze the authoritative evidence for a single review-ready sprint."""

from uuid import UUID

from fastapi.encoders import jsonable_encoder
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import (
    ApplicableSkillSnapshot, InternshipArtifact, InternshipArtifactVersion, InternshipBlueprint,
    InternshipEvaluation, InternshipSlot, InternshipSubmission, InternshipTaskSpec, WorkplaceEvent, WorkplaceResponse,
)
from app.services.baseline_lifecycle import fail
from app.services.internship_artifacts import associated_version_ids
from app.services.internship_progression import workplace_review_blockers
from app.services.internship_workplace_handoff import DIMENSIONS, workplace_handoff


def freeze_evidence(db: Session, student: str, workspace, sprint_number: int) -> dict:
    if workplace_review_blockers(db, workspace.id, sprint_number):
        fail(409, "WORKPLACE_RESPONSIBILITIES_PENDING")
    if db.scalar(select(WorkplaceResponse.id).join(WorkplaceEvent).where(
        WorkplaceEvent.workspace_id == workspace.id, WorkplaceEvent.sprint_number == sprint_number,
        WorkplaceEvent.status.not_in(("cancelled", "skipped")), WorkplaceResponse.status.in_(("submitted", "pending")),
    ).limit(1)):
        fail(409, "SPRINT_EVALUATION_PENDING")
    slots = list(db.scalars(select(InternshipSlot).where(
        InternshipSlot.workspace_id == workspace.id, InternshipSlot.sprint_number == sprint_number,
    ).order_by(InternshipSlot.number)))
    if len(slots) != 5 or any(slot.status != "accepted" for slot in slots):
        fail(409, "SPRINT_CORE_TASKS_PENDING")
    tasks = []
    sources = {}
    blueprint = db.get(InternshipBlueprint, workspace.blueprint_id)
    skills = db.get(ApplicableSkillSnapshot, blueprint.skill_snapshot_id)
    for slot in slots:
        spec = db.scalar(select(InternshipTaskSpec).where(
            InternshipTaskSpec.slot_id == slot.id,
        ).order_by(InternshipTaskSpec.version.desc()).limit(1))
        if not spec:
            fail(409, "SPRINT_ACCEPTED_EVIDENCE_REQUIRED")
        rows = list(db.execute(select(InternshipSubmission, InternshipEvaluation).outerjoin(InternshipEvaluation).where(
            InternshipSubmission.task_id == spec.id,
        ).order_by(InternshipSubmission.version)))
        if any(not result or result.status in ("pending", "evaluating") for _, result in rows):
            fail(409, "SPRINT_EVALUATION_PENDING")
        approved = [(submission, result) for submission, result in rows if result and result.outcome == "APPROVED"]
        if not approved:
            fail(409, "SPRINT_ACCEPTED_EVIDENCE_REQUIRED")
        latest, accepted = approved[-1]
        evaluated = [result for _, result in rows if result and result.result and result.result.get("score") is not None]
        competencies = sorted(set(spec.content["skill_ids"] + spec.content["competency_ids"]))
        reference = f"task:{slot.number}"
        sources[reference] = {"scope": "technical", "competencies": competencies, "task_id": str(spec.id)}
        associated = associated_version_ids(db, workspace.id, [spec.id])
        artifacts = list(db.execute(select(InternshipArtifactVersion, InternshipArtifact.logical_path).join(
            InternshipArtifact, InternshipArtifact.id == InternshipArtifactVersion.artifact_id,
        ).where(InternshipArtifactVersion.workspace_id == workspace.id,
                 or_((InternshipArtifactVersion.slot_id == slot.id) & (InternshipArtifactVersion.specification_id == spec.id),
                     InternshipArtifactVersion.id.in_(associated)))
            .order_by(InternshipArtifactVersion.artifact_id, InternshipArtifactVersion.version)))
        tasks.append({
            "ref": reference, "task_id": spec.id, "specification": spec.content, "adaptation": spec.adaptation,
            "dependencies": spec.dependency_snapshot, "accepted_submission_id": latest.id,
            "accepted_manifest": latest.manifest, "accepted_evidence": latest.evidence,
            "initial_correctness": evaluated[0].result["score"] if evaluated else None,
            "accepted_correctness": accepted.result["score"],
            "revisions": [{"submission_id": item.id, "evaluation_id": result.id, "outcome": result.outcome,
                           "finding": result.result} for item, result in rows if result and result.status == "completed"],
            "artifacts": [{"version_id": version.id, "path": path, "hash": version.content_hash,
                           "submission_id": version.submission_id, "event_id": version.workplace_event_id,
                           "response_id": version.workplace_response_id} for version, path in artifacts],
        })
    workplace = workplace_handoff(db, student, workspace.id, sprint_number)
    from app.services.internship_workplace_behaviour import VERSION, prospective
    versioned = prospective(db, workspace.id)
    for index, observation in enumerate(workplace["observations"], 1):
        if (not observation["exclusion_reason"] and observation["dimension"] in DIMENSIONS
                and (not versioned or observation.get("behaviour"))):
            sources[f"workplace:{index}"] = {
                "scope": "workplace", "competencies": [observation["dimension"]],
                "observation": observation["observation"], "source_id": str(observation["source_id"]),
                **({"behaviour": observation["behaviour"]} if observation.get("behaviour") else {}),
            }
    return jsonable_encoder({
        "sprint_number": sprint_number, "stack": workspace.locked_stack, "tasks": tasks, "workplace": workplace,
        "sources": sources, "skills": [entry.skill_id for entry in skills.skills],
        **({"workplace_methodology": VERSION} if versioned else {}),
        "timing_available": any(event.get("delivered_at") and event["status"] not in {"failed", "cancelled", "skipped"}
                                and event.get("active_seconds") is not None for event in workplace["events"]),
    })


def technical_context(snapshot: dict, answers: dict | None = None) -> dict:
    """Send bounded, actual excerpts while keeping the complete snapshot privately persisted."""
    accepted_content = {}
    for task in snapshot["tasks"]:
        for entry in task.get("accepted_manifest", []):
            path = entry["path"]
            if path in task["accepted_evidence"]:
                accepted_content.setdefault((path, entry["sha256"]), []).append(
                    (task.get("accepted_submission_id"), task["accepted_evidence"][path])
                )
    tasks = []
    for task in snapshot["tasks"]:
        inventory = []
        for artifact in task["artifacts"]:
            candidates = accepted_content.get((artifact["path"], artifact["hash"]), [])
            content = next((value for submission_id, value in candidates
                            if submission_id is not None and submission_id == artifact.get("submission_id")), None)
            if content is None and candidates and len({value for _, value in candidates}) == 1:
                content = candidates[0][1]
            inventory.append({
                **artifact, "reference_id": f'{task["ref"]}:artifact:{artifact["version_id"]}',
                "content_available": content is not None,
                "sample": content[:1200] if content is not None else None,
            })
        paths = list(task["accepted_evidence"])
        answer = (answers or {}).get(task["ref"], "")
        preferred = {item["path"] for item in task["artifacts"]}
        paths.sort(key=lambda path: (
            0 if path in preferred else 1 if path in answer or path.rsplit("/", 1)[-1] in answer else 2, path,
        ))
        tasks.append({
            "ref": task["ref"], "specification": task["specification"],
            "initial_correctness": task["initial_correctness"], "accepted_correctness": task["accepted_correctness"],
            "artifacts": inventory, "accepted_file_inventory": task.get("accepted_manifest", []),
            "evidence_samples": {path: task["accepted_evidence"][path][:900] for path in paths[:16]},
            "feedback": [row["finding"].get("feedback", []) for row in task["revisions"][-3:] if row["finding"]],
        })
    return {
        "stack": snapshot["stack"], "sprint": snapshot["sprint_number"],
        "tasks": tasks,
    }


def competency_evidence(snapshot: dict, questions: list, answers: dict, *, prefix="",
                        assessment: dict | None = None) -> dict:
    """Project frozen sources onto the exact identifiers allowed for competency judgments."""
    inventory = {}
    questions_by_task = {item["task_ref"]: item for item in questions}
    findings = {item["question_id"]: item for item in (assessment or {}).get("findings", [])}
    frozen = {task["ref"]: task for task in snapshot["tasks"]}
    for task in technical_context(snapshot, answers)["tasks"]:
        ref = task["ref"]
        approved = next((row["finding"] for row in reversed(frozen[ref]["revisions"])
                         if row["outcome"] == "APPROVED" and row["finding"]), {})
        criterion_findings = approved.get("findings", [])
        cited_paths = {entry["path"] for finding in criterion_findings for entry in finding.get("evidence", [])
                       if entry.get("excerpt")}
        supplemental = {path: sample[:650] for path, sample in task["evidence_samples"].items()
                        if path not in cited_paths}
        samples = dict(list(supplemental.items())[:3])
        question = questions_by_task.get(ref)
        record = {
            "kind": "technical", "sprint": snapshot["sprint_number"],
            "task": {key: task["specification"][key] for key in ("title", "objective", "difficulty")},
            "accepted_submission": frozen[ref]["accepted_submission_id"],
            "samples": samples,
            "artifacts": [{
                "path": item["path"], "version_id": item["version_id"],
                **({"sample": item["sample"][:650]} if item["sample"] and (
                    item["submission_id"] != frozen[ref]["accepted_submission_id"]
                    or item["path"] not in cited_paths | samples.keys()
                ) else {}),
            } for item in task["artifacts"]],
            "acceptance_criteria": task["specification"].get("criteria", []),
            "accepted_findings": criterion_findings,
        }
        if question and answers.get(question["id"], "").strip():
            record["defence"] = {"question": question["text"], "answer": answers[question["id"]]}
            if prior := findings.get(question["id"]):
                record["defence"]["prior_observation"] = {
                    key: prior[key] for key in ("status", "feedback", "missing_concepts") if key in prior
                }
        inventory[prefix + ref] = record
    for ref, source in snapshot["sources"].items():
        if source["scope"] == "workplace":
            inventory[prefix + ref] = {"kind": "workplace", "sprint": snapshot["sprint_number"],
                                       "observation": source["observation"],
                                       **({"behaviour": source["behaviour"]} if source.get("behaviour") else {})}
    return inventory
