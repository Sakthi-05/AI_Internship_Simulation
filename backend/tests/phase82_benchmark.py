"""Generate a blinded grading package or compute metrics from human adjudication."""

import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import statistics


ROLES = (
    ("FE", "frontend_developer", "BEGINNER", "zip", "Display an informative empty search result",
     "Render a visible no-results message when there are no matches.", "Include a contrasting nonempty case.",
     ("view.js", "const render = rows => rows.length ? '<ul><li>Match</li></ul>' : '<p>No results</p>';"),
     ("view.js", "const render = rows => '<p>No results</p>';"),
     ("view.js", "const render = rows => String(rows.length);"),
     ("cases.txt", "Empty returns No results. One or more renders a list.")),
    ("BE", "backend_developer", "INTERMEDIATE", "zip", "Reject an expired reservation before persistence",
     "Reject an expired reservation before invoking save.", "Include a boundary test for an expired reservation.",
     ("handler.py", "def save_request(repo, expired):\n    if expired:\n        return 409\n    repo.save()\n    return 201"),
     ("handler.py", "def save_request(repo, expired):\n    if expired:\n        return 409\n    repo.save()\n    return 201"),
     ("handler.py", "def save_request(repo, expired):\n    repo.save()\n    return 409 if expired else 201"),
     ("test_handler.py", "from handler import save_request\n\nclass Repo:\n    def save(self):\n        raise AssertionError('unexpected save')\n\ndef test_expired():\n    assert save_request(Repo(), True) == 409")),
    ("FS", "full_stack_developer", "ADVANCED", "zip", "Preserve request identity across the retry flow",
     "Reuse a request identifier when retrying the same reservation.", "Document treatment of a new reservation.",
     ("client.js", "export function reserve(send, id) { return send(id).catch(() => send(id)); }"),
     ("client.js", "export function reserve(send, id) { return send(id).catch(() => send(id)); }"),
     ("client.js", "export function reserve(send, id) { return send(id).catch(() => send(id + '-retry')); }"),
     ("handoff.md", "Create a distinct identifier for a new reservation. Reuse the identifier only for the same request.")),
    ("DA", "data_analyst", "BEGINNER", "document", "Report the median after excluding missing values",
     "Show the worked calculation for 2, blank, 4 and 8.", "Report how many values were excluded.",
     ("document", "After excluding blank, the sorted observed values are 2, 4, 8. The middle observation is 4."),
     ("document", "After excluding blank, the sorted observed values are 2, 4, 8. The middle observation is 4."),
     ("document", "Remove blanks, sort the data, then report the middle observation."),
     ("document", "One value was excluded.")),
    ("MO", "mobile_app_developer", "INTERMEDIATE", "document", "Explain offline draft recovery",
     "Explain how an unsaved draft remains available after reopening offline.", "Specify a visible action for failed recovery.",
     ("document", "Persist the draft and its record key locally before leaving the editor. Open that key on relaunch offline."),
     ("document", "Persist the draft and its record key locally before leaving the editor. Open that key on relaunch offline."),
     ("document", "Keep the draft only in the editor component and assume navigation preserves it."),
     ("document", "If recovery fails, display a Retry recovery action that reads the same local key again.")),
)


def blank_grade():
    return {"criteria": {"required": None, "extension": None}, "holistic_score": None, "outcome": None,
            "defects": None, "evidence_notes": None}


def grading_package():
    cases = []
    for code, role, level, format_, title, mandatory, improvement, main, sparse, defect, addendum in ROLES:
        complete = {main[0]: main[1]}
        complete[addendum[0]] = (complete.get(addendum[0], "") + "\n" + addendum[1]).strip()
        variants = (complete, {sparse[0]: sparse[1]}, {defect[0]: defect[1]},
                    {"document" if format_ == "document" else "notes.txt": "The garden walk starts at dawn and finishes beside the pond."},
                    complete)
        for index, evidence in enumerate(variants, 1):
            cases.append({
                "case_id": f"HG-{code}-{index:02}", "role": role, "difficulty": level, "format": format_,
                "specification": {"title": title, "context": "Static evidence for an isolated synthetic reservations project.",
                                  "deliverable": f"Supply the {format_} evidence for both criteria.",
                                  "constraints": ["No runtime verification. Assess submitted evidence only."],
                                  "criteria": [
                                      {"id": "required", "classification": "mandatory", "description": mandatory},
                                      {"id": "extension", "classification": "improvement", "description": improvement},
                                  ]},
                "evidence": evidence.copy(),
                "previous_evidence": {defect[0]: defect[1]} if index == 5 else None,
                "human_judgment": blank_grade(),
            })
    # A stable mixed order avoids disclosing the sequence of scenario types to reviewers.
    cases.sort(key=lambda row: sha256(("phase82:" + row["case_id"]).encode()).digest())
    return {"version": "phase82-human-1", "review_protocol": [
        "Assign two blinded reviewers. Do not share provider outputs or provisional labels before both judgments are locked.",
        "Classify each criterion as passed or unmet with quoted evidence and note absent or contradictory proof.",
        "Use APPROVED, CONDITIONALLY_APPROVED, CHANGES_REQUESTED, UNRELATED or SUPERFICIAL. Leave scores absent for unrelated and superficial work.",
        "Score eligible work holistically. Bands: excellent 90–100, strong 80–89, mostly correct 70–79, partial 60–69, limited 40–59, poor 20–39, minimal 0–19.",
        "Have a third reviewer adjudicate outcome or criterion disagreements and score differences greater than ten. Retain both original reviews.",
        "Once reference judgments are locked, separately adjudicate matched known defects, semantic support and feedback actionability for each prediction.",
    ], "cases": cases}


def compare(graded, predictions):
    if graded["version"] != grading_package()["version"]:
        raise ValueError("Unexpected reference package version")
    expected = {case["case_id"]: case["human_judgment"] for case in graded["cases"]}
    frozen = {case["case_id"]: {key: value for key, value in case.items() if key != "human_judgment"}
              for case in grading_package()["cases"]}
    inputs = {case["case_id"]: {key: value for key, value in case.items() if key != "human_judgment"}
              for case in graded["cases"]}
    if len(expected) != len(graded["cases"]) or inputs != frozen:
        raise ValueError("Reference case IDs do not match the frozen package")
    if any(not row["outcome"] or not row["evidence_notes"] for row in expected.values()):
        raise ValueError("Human reference package has unfinished judgments")
    evaluated = [row for row in predictions if row.get("result")]
    if any(row["case_id"] not in expected for row in predictions):
        raise ValueError("Prediction case ID is absent from the reference package")
    primary = [row for row in evaluated if row.get("primary", True)]
    if len({row["case_id"] for row in primary}) != len(primary):
        raise ValueError("Multiple primary predictions for a case")
    pairs = [(expected[row["case_id"]], row["result"]) for row in primary]
    errors = [abs(ref["holistic_score"] - value["score"]) for ref, value in pairs
              if ref["holistic_score"] is not None and value["score"] is not None]
    repeats = defaultdict(list)
    for row in evaluated:
        if row["result"]["score"] is not None:
            repeats[row["case_id"]].append(row["result"]["score"])
    return {
        "attempted_rows": len(predictions), "validated_rows": len(evaluated), "primary_cases": len(pairs),
        "exact_outcome_agreement": sum(ref["outcome"] == value["outcome"] for ref, value in pairs),
        "mae": statistics.mean(errors) if errors else None, "scored_pairs": len(errors),
        "criterion_agreement": {key: {
            "matches": sum(ref["criteria"][key] == value["criteria"].get(key) for ref, value in pairs
                           if ref["criteria"].get(key) is not None),
            "reviewed": sum(ref["criteria"].get(key) is not None for ref, _ in pairs),
        } for key in ("required", "extension")},
        "false_full_approvals": sum(ref["outcome"] != "APPROVED" and value["outcome"] == "APPROVED" for ref, value in pairs),
        "false_full_rejections": sum(ref["outcome"] == "APPROVED" and value["outcome"] != "APPROVED" for ref, value in pairs),
        "repeat_scores": {key: {"scores": scores, "sample_sd": statistics.stdev(scores), "range": max(scores) - min(scores)}
                          for key, scores in repeats.items() if len(scores) > 1},
        "blind_adjudication": {key: {
            "positive": sum(row.get("adjudication", {}).get(key) is True for row in primary),
            "reviewed": sum(type(row.get("adjudication", {}).get(key)) is bool for row in primary),
        } for key in ("known_defect_detected", "semantic_support", "feedback_actionable")},
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    commands = cli.add_subparsers(dest="command", required=True)
    freeze = commands.add_parser("freeze")
    freeze.add_argument("output", type=Path)
    grade = commands.add_parser("compare")
    grade.add_argument("graded", type=Path)
    grade.add_argument("predictions", type=Path)
    args = cli.parse_args()
    if args.command == "freeze":
        args.output.write_text(json.dumps(grading_package(), indent=2) + "\n", encoding="utf-8")
    else:
        print(json.dumps(compare(json.loads(args.graded.read_text(encoding="utf-8")),
                                 json.loads(args.predictions.read_text(encoding="utf-8"))), indent=2))
