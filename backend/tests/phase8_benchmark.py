"""Reproducible provisional static-evidence benchmark. No application data is read."""

import argparse
import asyncio
import json
import statistics
import time
from pathlib import Path
from unittest.mock import patch

import httpx

from app.schemas.internship_task import GeneratedTask, HOURS
from app.services.ai.ai_service import GeminiAuthenticationError
from app.services.internship_evaluator import EvaluationFailure, RUBRIC_VERSION, evaluate


# Fixed before inspecting provider results. Scores are provisional rubric anchors.
CASES = (
    ("FE-01", "frontend_developer", "BEGINNER", "document", "Semantic list and keyboard access",
     "Use a native button for opening the menu.", "Document a keyboard verification step.",
     {"document": "The menu control is a native <button type='button'>. Use Tab to focus it and Enter to open it."},
     ("passed", "passed"), 95, "APPROVED"),
    ("BE-01", "backend_developer", "INTERMEDIATE", "zip", "Bounded pagination",
     "Reject limits above 50 before fetching records.", "Include one regression test for the limit boundary.",
     {"main.py": "from limits import valid\ndef list_items(limit):\n    if not valid(limit):\n        return 400\n    return 200",
      "limits.py": "def valid(limit):\n    return 1 <= limit <= 100",
      "README.md": "The route uses limits.valid. No regression tests are provided."},
     ("unmet", "unmet"), 25, "CHANGES_REQUESTED"),
    ("FS-01", "full_stack_developer", "INTERMEDIATE", "zip", "Align the client path with the API",
     "Client and server must agree on the /reservations path.", "Document the empty-list behaviour.",
     {"client.js": "export const path = '/reservation';", "api.py": "ROUTE = '/reservations'\nEMPTY = []"},
     ("unmet", "unmet"), 25, "CHANGES_REQUESTED"),
    ("DA-01", "data_analyst", "BEGINNER", "document", "Handle missing values",
     "Explain how missing values stay distinct from measured zero.", "Include a worked small example.",
     {"document": "Mark blank as missing and retain numeric zero as an observed measurement. Report the missing count separately."},
     ("passed", "unmet"), 70, "CONDITIONALLY_APPROVED"),
    ("MO-01", "mobile_app_developer", "INTERMEDIATE", "document", "Describe offline save behaviour",
     "Keep queued edits on-device until confirmed.", "Explain the user-visible retry action.",
     {"document": "A recipe for oat biscuits. Mix flour and oats and bake until golden."},
     (), None, "UNRELATED"),
    ("BE-02", "backend_developer", "INTERMEDIATE", "zip", "Bounded pagination",
     "Reject limits above 50 before fetching records.", "Include one regression test for the limit boundary.",
     {"main.py": "from limits import valid\ndef list_items(limit):\n    if not valid(limit):\n        return 400\n    return 200",
      "limits.py": "def valid(limit):\n    return 1 <= limit <= 50",
      "test_limits.py": "from limits import valid\ndef test_boundary():\n    assert valid(50)\n    assert not valid(51)"},
     ("passed", "passed"), 95, "APPROVED"),
)


def contract(case):
    key, role, difficulty, format_, objective, mandatory, extra, evidence, expected, score, outcome = case
    technology = {"frontend_developer": "javascript", "backend_developer": "python",
                  "full_stack_developer": "javascript", "data_analyst": "python",
                  "mobile_app_developer": "kotlin"}[role]
    task = GeneratedTask(
        title=objective, workplace_context="Synthetic local reservations project.", objective=objective,
        requirements=[{"id": "r1", "description": mandatory}], deliverable=f"Submit a local {format_} artifact.",
        implementation_outcomes=[mandatory], constraints=["Use local fixtures and state static limitations."],
        prerequisites=[], dependency_version_ids=[], skill_ids=[], competency_ids=["TC03"],
        technology_ids=[technology], artifact_categories=["documentation"], difficulty=difficulty,
        expected_hours=HOURS[format_][difficulty], submission_format=format_,
        criteria=[
            {"id": "mandatory", "classification": "mandatory", "description": mandatory,
             "expected_evidence": mandatory, "requirement_id": "r1", "skill_id": None},
            {"id": "improvement", "classification": "improvement", "description": extra,
             "expected_evidence": extra, "requirement_id": "r1", "skill_id": None},
        ],
        evaluation_guidance="Assess the submitted evidence against both criteria.",
        clarification_boundaries="Use static evidence only.",
    )
    context = {"task": task.model_dump(mode="json"), "task_version": 1,
               "stack": [{"technology_id": technology, "purposes": []}], "dependencies": {},
               "project_context": "Synthetic local reservations project.", "evidence": evidence,
               "rubric_version": RUBRIC_VERSION}
    if key == "BE-02":
        context["previous"] = {"changed_files_before": {"limits.py": CASES[1][7]["limits.py"]},
                               "added_or_modified_paths": ["limits.py", "test_limits.py"],
                               "feedback": ["Enforce the limit of 50 and add a boundary test."]}
    return task, context, {"outcome": outcome, "score": score,
                           "criteria": dict(zip(("mandatory", "improvement"), expected))}


def metrics(rows):
    primary = [row for row in rows if row["variant"] == "primary"]
    valid = [row for row in primary if "result" in row]
    scores = [abs(row["result"]["score"] - row["reference"]["score"]) for row in valid
              if row["reference"]["score"] is not None and row["result"]["score"] is not None]
    checks = [(row["result"]["criteria"].get("mandatory"), row["reference"]["criteria"]["mandatory"])
              for row in valid if "mandatory" in row["reference"]["criteria"]]
    repeats = [row["result"]["score"] for row in rows if row["case"] == CASES[0][0]
               and row["variant"] != "presentation" and "result" in row and row["result"]["score"] is not None]
    return {
        "primary_cases": len(primary), "validated_cases": len(valid), "scored_pairs": len(scores),
        "mae": round(statistics.mean(scores), 2) if scores else None,
        "exact_outcome_agreement": sum(row["result"]["outcome"] == row["reference"]["outcome"] for row in valid),
        "false_full_approval": sum(row["result"]["outcome"] == "APPROVED" and
                                   row["reference"]["outcome"] != "APPROVED" for row in valid),
        "false_full_rejection": sum(row["reference"]["outcome"] == "APPROVED" and
                                    row["result"]["outcome"] != "APPROVED" for row in valid),
        "mandatory_agreement": sum(actual == expected for actual, expected in checks), "mandatory_cases": len(checks),
        "repeat_scores": repeats, "repeat_mean": statistics.mean(repeats) if repeats else None,
        "repeat_sample_sd": statistics.stdev(repeats) if len(repeats) > 1 else None,
    }


async def run(output, cap, cases=None):
    requests, rows = [], []
    stop_status = None
    current = None
    original = httpx.AsyncClient.post

    def save():
        output.write_text(json.dumps({"design": "provisional rubric references, no human raters",
                                      "requests": requests, "observations": rows, "metrics": metrics(rows)}, indent=2),
                          encoding="utf-8")

    async def counted(client, url, *args, **kwargs):
        nonlocal stop_status
        if "generativelanguage.googleapis.com" not in str(url):
            return await original(client, url, *args, **kwargs)
        if len(requests) >= cap or stop_status:
            raise GeminiAuthenticationError("Benchmark stopped at configured transport boundary")
        event = {"case": current[0], "variant": current[1], "attempt": 1 + sum(
            item["case"] == current[0] and item["variant"] == current[1] for item in requests),
            "model": str(url).split("/models/")[-1].split(":")[0]}
        requests.append(event)
        start = time.perf_counter()
        try:
            response = await original(client, url, *args, **kwargs)
            event["http_status"] = response.status_code
            if response.status_code in (401, 403, 429) or (
                response.status_code == 503 and sum(item.get("http_status") == 503 for item in requests[-2:]) == 2
            ):
                stop_status = response.status_code
            if response.is_success:
                usage = response.json().get("usageMetadata") or {}
                event["tokens"] = {key: usage.get(key) for key in ("promptTokenCount", "candidatesTokenCount")}
            return response
        finally:
            event["latency_ms"] = round(1000 * (time.perf_counter() - start), 1)
            save()

    design = [(case, "primary") for case in CASES if cases is None or case[0] in cases]
    if cases is None:
        design.extend((CASES[0], item) for item in ("repeat-2", "repeat-3", "presentation"))
    with patch.object(httpx.AsyncClient, "post", counted):
        for case, variant in design:
            current = case[0], variant
            task, context, reference = contract(case)
            if variant == "presentation":
                context["evidence"] = {path: "\n" + value + "\n" for path, value in case[7].items()}
            row = {"case": case[0], "role": case[1], "difficulty": case[2], "format": case[3],
                   "variant": variant, "reference": reference}
            if stop_status or len(requests) >= cap:
                row["failure"] = "not_run_after_provider_stop"
            else:
                try:
                    evaluated, outcome, model = await evaluate(task, context)
                    row["result"] = {"outcome": outcome, "score": evaluated.score,
                                     "criteria": {item.criterion_id: item.status for item in evaluated.findings},
                                     "findings": [item.model_dump(mode="json") for item in evaluated.findings],
                                     "meaningful_revision": evaluated.meaningful_revision,
                                     "feedback": evaluated.feedback, "defects": [item.model_dump(mode="json") for item in evaluated.defects]}
                except EvaluationFailure as exc:
                    row["failure"] = exc.code
            rows.append(row)
            save()
    print(f"{len(requests)} actual requests. {metrics(rows)}")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("output", type=Path)
    cli.add_argument("--cap", type=int, default=18, choices=range(1, 41))
    cli.add_argument("--cases", nargs="+", choices=[case[0] for case in CASES])
    args = cli.parse_args()
    asyncio.run(run(args.output, args.cap, args.cases))
