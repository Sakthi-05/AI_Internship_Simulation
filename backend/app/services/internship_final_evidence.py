"""Build final evidence only from canonical reviews and accepted work."""

from fastapi.encoders import jsonable_encoder
from sqlalchemy import select

from app.models import (
    ApplicableSkillSnapshot, AssessmentAttempt, InternshipBlueprint, InternshipDefence,
    InternshipEvaluation, InternshipProgressionEvent, InternshipSlot, InternshipSprint,
    InternshipSubmission, InternshipTaskSpec, TechnicalProfileRevision, WorkplaceEvent,
    WorkplaceMessage, WorkplaceResponse,
)
from app.services.internship_framework import COMMON_COMPETENCIES, SPRINT_DAYS
from app.services.internship_workplace_handoff import DIMENSIONS, workplace_handoff


def _coverage(skills, scores, sources, unavailable_events=0, *, versioned=False):
    final = {row["id"]: row for row in scores}
    gaps = []
    for key in sorted(set(skills) | set(COMMON_COMPETENCIES) | set(DIMENSIONS)):
        score = final.get(key, {})
        group = "workplace" if key in DIMENSIONS else "technical"
        eligible = {ref: item for ref, item in sources.items()
                    if item["scope"] == group and key in item["competencies"]}
        count = len({item["authority_id"] for item in eligible.values()})
        if versioned and group == "workplace":
            from app.services.internship_workplace_behaviour import coverage_count
            count = coverage_count([item.get("behaviour") for item in eligible.values()])
        if (score.get("score") is None or (not versioned and score.get("strength") not in {"Adequate", "Extensive"})
                or count < 2 or (key in skills and not any(item.get("substantial") for item in eligible.values()))):
            gaps.append({"code": "competency_coverage", "competency": key,
                         "strength": score.get("strength", "Insufficient"), "observations": count,
                         "required_observations": 2, "substantial_required": key in skills,
                         "substantial_available": any(item.get("substantial") for item in eligible.values()),
                         "evidence_unavailable": score.get("score") is None,
                         "system_unavailable_events": unavailable_events if group == "workplace" else 0})
    return gaps


def final_evidence(db, workspace):
    wid = workspace.id
    reviews = list(db.scalars(select(InternshipDefence).where(
        InternshipDefence.workspace_id == wid).order_by(InternshipDefence.sprint_number)))
    canonical = set(db.scalars(select(InternshipProgressionEvent.authority_id).where(
        InternshipProgressionEvent.workspace_id == wid, InternshipProgressionEvent.kind == "sprint_review")))
    sprints = list(db.scalars(select(InternshipSprint.status).where(InternshipSprint.workspace_id == wid)))
    slots = list(db.scalars(select(InternshipSlot).where(
        InternshipSlot.workspace_id == wid).order_by(InternshipSlot.sequence)))
    blockers = []
    if (workspace.status != "sprint_review" or sprints != ["completed"] * 4
            or [row.sprint_number for row in reviews] != [1, 2, 3, 4]
            or any(row.id not in canonical or row.status != "reviewed" or not row.finalized_at
                   or not row.assessment or len(row.questions or []) != 5
                   or len(row.assessment["findings"]) != 5 for row in reviews)):
        blockers.append({"code": "four_canonical_reviews_required"})
    if len(slots) != 20 or any(row.status != "accepted" for row in slots):
        blockers.append({"code": "twenty_approved_tasks_required"})
    if blockers:
        return blockers, None
    events = list(db.scalars(select(WorkplaceEvent).where(WorkplaceEvent.workspace_id == wid)))
    if any(row.status not in {"resolved", "skipped", "cancelled", "failed"}
           and row.mode != "informational" for row in events):
        blockers.append({"code": "workplace_responsibilities_pending"})
    pending_response = db.scalar(select(WorkplaceResponse.id).join(WorkplaceEvent).where(
        WorkplaceEvent.workspace_id == wid, WorkplaceEvent.status.not_in(("cancelled", "skipped")),
        WorkplaceResponse.status.in_(("submitted", "pending"))).limit(1))
    pending_task = db.scalar(select(InternshipSubmission.id).join(InternshipTaskSpec).join(InternshipSlot)
        .outerjoin(InternshipEvaluation).where(InternshipSlot.workspace_id == wid,
            (InternshipEvaluation.id.is_(None) | InternshipEvaluation.status.in_(("pending", "evaluating")))).limit(1))
    pending_chat = db.scalar(select(WorkplaceMessage.id).where(
        WorkplaceMessage.workspace_id == wid, WorkplaceMessage.status == "pending").limit(1))
    if pending_response or pending_task or pending_chat or any(row.status == "pending" for row in events):
        blockers.append({"code": "evaluation_operations_pending"})
    if blockers:
        return blockers, None

    blueprint = db.get(InternshipBlueprint, workspace.blueprint_id)
    profile = db.get(TechnicalProfileRevision, blueprint.profile_revision_id)
    baseline = db.get(AssessmentAttempt, workspace.baseline_attempt_id)
    skill_entries = db.get(ApplicableSkillSnapshot, blueprint.skill_snapshot_id).skills
    skills = [item.skill_id for item in skill_entries]
    from app.services.internship_timing import events, timing_view

    timing = timing_view(db, workspace)
    timing.pop("sampled_at")
    task_timing = {row.details["task_id"]: row.details for row in events(db, workspace.id)
                   if row.kind == "mandatory_acceptance"}
    snapshot = {"title": blueprint.content["title"], "blueprint": blueprint.content,
                "blueprint_id": blueprint.id, "role": profile.role_id, "domain": profile.domain_id,
                "stack": workspace.locked_stack, "skills": skills, "initial_difficulty": workspace.initial_difficulty,
                "baseline": {"attempt_id": baseline.id, "weighted_percentage": float(baseline.weighted_percentage)
                             if baseline.weighted_percentage is not None else None},
                "planned_days": 4 * SPRINT_DAYS, "active_duration": timing["elapsed_seconds"], "timing": timing,
                "competency_labels": dict(COMMON_COMPETENCIES) | {item.skill_id: item.name for item in skill_entries}
                | {key: key.replace("_", " ").title() for key in DIMENSIONS},
                "tasks": [], "reviews": [], "sources": {}}
    sources = snapshot["sources"]
    for review in reviews:
        sprint = review.sprint_number
        evidence = review.evidence
        handoff = workplace_handoff(db, workspace.student_id, wid, sprint)
        answers = [{"question": question["text"], "id": question["id"],
                    "answer": review.answers.get(question["id"]),
                    "evaluation": next(item for item in review.assessment["findings"]
                                       if item["question_id"] == question["id"])}
                   for question in review.questions]
        for index, answer in enumerate(answers, 1):
            answer["ref"] = f"defence:{sprint}:{index}"
            if answer["answer"] and answer["evaluation"]["status"] != "unanswered":
                question = review.questions[index - 1]
                assessed_answer = (answer["evaluation"]["status"] == "demonstrated"
                                   and f"answer:{answer['id']}" in answer["evaluation"]["evidence_refs"])
                sources[answer["ref"]] = {"scope": "technical", "authority_id": f"{review.id}:{index}",
                                          "competencies": evidence["sources"][question["task_ref"]]["competencies"]
                                          if assessed_answer else [], "summary": answer["evaluation"]["feedback"]}
        snapshot["reviews"].append({"sprint": sprint, "id": review.id, "defence": answers,
                                    "assessment": review.assessment, "workplace": handoff})
        for task in evidence["tasks"]:
            revisions = task["revisions"]
            accepted = [row for row in revisions if row["outcome"] in {"APPROVED", "CONDITIONALLY_APPROVED"}]
            if not accepted or accepted[-1]["outcome"] != "APPROVED":
                return [{"code": "canonical_task_evidence_required"}], None
            ref = f"technical:{sprint}:{task['ref'].split(':')[-1]}"
            snapshot["tasks"].append(task | {"ref": ref, "sprint": sprint, "timing": task_timing.get(task["task_id"]),
                                             "first_accepted": accepted[0]["finding"]["score"]})
            sources[ref] = {"scope": "technical", "authority_id": task["task_id"],
                            "competencies": evidence["sources"][task["ref"]]["competencies"],
                            "substantial": bool(task["accepted_evidence"] and any(
                                item["status"] == "passed" and item["evidence"]
                                for item in accepted[-1]["finding"].get("findings", []))),
                            "summary": accepted[-1]["finding"].get("feedback", [])}
        for index, row in enumerate(handoff["observations"], 1):
            if not row["exclusion_reason"] and row["dimension"] in DIMENSIONS:
                if review.assessment.get("workplace_methodology") and not row.get("behaviour"):
                    continue
                sources[f"workplace:{sprint}:{index}"] = {
                    "scope": "workplace", "authority_id": str(row["source_id"]),
                    "competencies": [row["dimension"]], "summary": row["observation"],
                    **({"behaviour": row["behaviour"]} if row.get("behaviour") else {}),
                }
        satisfaction = review.assessment["satisfaction"]
        if satisfaction["evidence_refs"]:
            sources[f"satisfaction:{sprint}"] = {"scope": "satisfaction", "authority_id": str(review.id),
                                                  "competencies": [], "summary": satisfaction["reasons"]}
        for index, item in enumerate(review.assessment["learning"], 1):
            sources[f"learning:{sprint}:{index}"] = {
                "scope": "learning", "authority_id": str(review.id), "competencies": [],
                "summary": item["observation"], "dimension": item["dimension"], "state": item["state"],
            }
    unavailable_events = sum(
        event["status"] in {"failed", "skipped", "cancelled"} and not event.get("delivered_at")
        for review in snapshot["reviews"] for event in review["workplace"]["events"]
    )
    versioned = bool(reviews[-1].assessment.get("workplace_methodology"))
    if versioned:
        snapshot["workplace_methodology"] = reviews[-1].assessment["workplace_methodology"]
    blockers = _coverage(skills, reviews[-1].assessment["cumulative_competencies"], sources, unavailable_events,
                         versioned=versioned)
    for gap in blockers:
        gap["label"] = snapshot["competency_labels"][gap["competency"]]
    return blockers, None if blockers else jsonable_encoder(snapshot)


def report_statistics(snapshot):
    tasks = []
    for task in snapshot["tasks"]:
        revisions = [row for row in task["revisions"] if row["finding"] and row["finding"].get("score") is not None]
        final = next(row["finding"] for row in revisions if row["submission_id"] == task["accepted_submission_id"])
        tasks.append({key: task[key] for key in ("ref", "task_id", "sprint", "initial_correctness", "first_accepted",
                                               "accepted_correctness", "artifacts", "adaptation")} | {
            "title": task["specification"]["title"], "difficulty": task["specification"]["difficulty"],
            **({"objective": task["specification"]["objective"]} if "objective" in task["specification"] else {}),
            "timing": task.get("timing"),
            "attempts": len(revisions),
            "submission_attempts": sum(row["finding"] is not None for row in task["revisions"]),
            "revisions": sum(row["finding"].get("meaningful_revision") is True for row in task["revisions"] if row["finding"]),
            "finding": final, "accepted_submission_id": task["accepted_submission_id"],
        })
    reviews = []
    for review in snapshot["reviews"]:
        assessment = review["assessment"]
        events = [{key: row.get(key) for key in ("id", "status", "category", "active_seconds",
                                                "acknowledgement_late", "resolution_late")}
                  for row in review["workplace"]["events"] if row.get("delivered_at")
                  and row["status"] not in {"cancelled", "skipped", "failed"}]
        reviews.append({key: review[key] for key in ("sprint", "defence")} | {
            key: assessment[key] for key in ("sprint_competencies", "cumulative_competencies",
                                             "review_performance", "satisfaction", "coverage", "learning", "adaptation")
        } | {"events": events, "satisfaction_default": not assessment["satisfaction"]["evidence_refs"]}
          | ({"defence_scoring": assessment["defence_scoring"]} if "defence_scoring" in assessment else {}))
        if snapshot.get("workplace_methodology"):
            from app.services.internship_behavioural_facts import unavailable_fact
            reviews[-1]["system_unavailable_events"] = [
                {"id": row["id"], "status": row["status"], "reason": row.get("failure_code"), "fact": unavailable_fact(row)}
                for row in review["workplace"]["events"] if row.get("system_unavailable")
            ]
    reference_index = {}
    for key, value in snapshot["sources"].items():
        if value["scope"] == "technical":
            continue
        entry = {"scope": value["scope"], "summary": value["summary"]}
        if snapshot.get("workplace_methodology") and value.get("behaviour"):
            from app.services.internship_behavioural_facts import canonical_fact, render_fact_summary
            fact = canonical_fact(key, value["behaviour"])
            entry.update(summary=render_fact_summary([fact]), behaviour=value["behaviour"], canonical_fact=fact,
                         canonical_review_ref=f"workplace:{key.split(':')[2]}" if key.split(':')[1] == "4" else f"s{key.split(':')[1]}:workplace:{key.split(':')[2]}")
        reference_index[key] = entry
    return {key: snapshot[key] for key in ("title", "role", "domain", "stack", "skills", "initial_difficulty",
                                         "baseline", "planned_days", "active_duration")} | {
        "timing": snapshot.get("timing"), "competency_labels": snapshot.get("competency_labels", {}),
        "tasks": tasks, "reviews": reviews, "final_competencies": reviews[-1]["cumulative_competencies"],
        "milestones": snapshot.get("blueprint", {}).get("milestones", []),
        "workplace_dimensions": list(DIMENSIONS),
        **({"workplace_methodology": snapshot["workplace_methodology"],
            "final_levels": snapshot["reviews"][-1]["assessment"]["levels"]["cumulative"]}
           if snapshot.get("workplace_methodology") else {}),
        "reference_index": reference_index,
    }
