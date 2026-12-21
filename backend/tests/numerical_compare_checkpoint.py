"""Calculate partition-separated observed metrics from locked references and checkpoints."""
import argparse
import hashlib
import json
import math
import statistics
from pathlib import Path

from evaluation_revalidation_grade import score as validate_grades

CLASSES = ("APPROVED", "CONDITIONALLY_APPROVED", "CHANGES_REQUESTED", "UNRELATED", "SUPERFICIAL", "INSUFFICIENT_EVIDENCE")


def summarize(cases, records, method, reference_key):
    rows = []
    matrix = {actual: {predicted: 0 for predicted in CLASSES} for actual in CLASSES}
    for case in cases:
        reference = case["human_judgment"]
        record = records.get(case["case_id"], {}).get(method)
        row = {"case_id": case["case_id"], "role": case["role"], "reference_outcome": reference["outcome"],
               "reference_score": reference.get(reference_key), "status": "not_run", "predicted_score": None}
        if record:
            row["status"] = record["status"]
            if record["status"] == "completed":
                result = record["result"]
                if reference["outcome"] not in matrix or result["outcome"] not in matrix[reference["outcome"]]:
                    raise ValueError("Unknown outcome in checkpoint")
                matrix[reference["outcome"]][result["outcome"]] += 1
                row.update(predicted_score=result.get("score"), predicted_outcome=result["outcome"],
                           reference_criteria=reference.get("criteria", {}), predicted_criteria=result.get("criteria", {}))
            else:
                row["failure"] = record.get("failure")
        rows.append(row)
    completed = [row for row in rows if row["status"] == "completed"]
    errors = [row["predicted_score"] - row["reference_score"] for row in completed
              if row["predicted_score"] is not None and row["reference_score"] is not None]
    f1 = []
    for label in CLASSES:
        actual = sum(matrix[label].values())
        predicted = sum(matrix[x][label] for x in CLASSES)
        if actual + predicted:
            f1.append(2*matrix[label][label]/(actual+predicted))
    agreements = {}
    for actual_key, predicted_key in (("required", "mandatory"), ("extension", "improvement")):
        decisions = [(row["reference_criteria"].get(actual_key), row["predicted_criteria"].get(predicted_key))
                     for row in completed if row["reference_criteria"].get(actual_key) is not None]
        agreements[actual_key] = {"matches": sum(a == b for a, b in decisions), "reviewed": len(decisions)}
    return {"planned": len(rows), "completed": len(completed), "not_completed": len(rows)-len(completed),
            "outcome_matches": sum(row.get("predicted_outcome") == row["reference_outcome"] for row in completed),
            "scored_pairs": len(errors), "excluded_from_scoring": len(rows)-len(errors),
            "mae": statistics.mean(abs(x) for x in errors) if errors else None,
            "mse": statistics.mean(x*x for x in errors) if errors else None,
            "rmse": math.sqrt(statistics.mean(x*x for x in errors)) if errors else None,
            "mean_signed_error": statistics.mean(errors) if errors else None,
            "median_absolute_error": statistics.median(abs(x) for x in errors) if errors else None,
            "maximum_absolute_error": max((abs(x) for x in errors), default=None),
            "criterion_agreement": agreements,
            "macro_f1": statistics.mean(f1) if f1 else None, "confusion_matrix": matrix, "cases": rows}


def compare(reference_path, checkpoint_path):
    raw = reference_path.read_bytes()
    graded = json.loads(raw)
    checkpoint = json.loads(checkpoint_path.read_text(encoding="utf-8"))
    partition = checkpoint["metadata"]["partition"]
    if hashlib.sha256(raw).hexdigest() != checkpoint["metadata"]["reference_sha256"]:
        raise ValueError("Checkpoint was produced with different locked references")
    if validate_grades(graded, [])[partition]["status"] != "compared":
        raise ValueError("Human references are incomplete")
    all_cases = [case for case in graded["cases"] if case["partition"] == partition]
    exclusions = [{"case_id": case["case_id"], "reason": "insufficient_evidence"} for case in all_cases
                  if case["human_judgment"].get("exclusion_reason") == "insufficient_evidence"]
    cases = [case for case in all_cases if case["human_judgment"].get("exclusion_reason") != "insufficient_evidence"]
    records = checkpoint["results"]
    paired = [case for case in cases if all(records.get(case["case_id"], {}).get(method, {}).get("status") == "completed"
                                            for method in ("holistic", "criterion_equal"))]
    requests = checkpoint["requests"]
    latencies = sorted(item["latency_ms"] for item in requests if "latency_ms" in item)
    return {"partition": partition, "reference_sha256": checkpoint["metadata"]["reference_sha256"],
            "checkpoint_sha256": hashlib.sha256(checkpoint_path.read_bytes()).hexdigest(),
            "implementation": checkpoint["metadata"],
            "planned_cases": len(all_cases), "eligible_cases": len(cases),
            "reference_exclusions": exclusions, "paired_completed": len(paired),
            "all_planned": {method: summarize(cases, records, method, "rubric_score") for method in ("holistic", "criterion_equal")},
            "paired_against_equal_weight_reference": {method: summarize(paired, records, method, "rubric_score") for method in ("holistic", "criterion_equal")},
            "paired_against_human_holistic_reference": {method: summarize(paired, records, method, "holistic_score") for method in ("holistic", "criterion_equal")},
            "by_role_against_equal_weight_reference": {role: {method: summarize([c for c in cases if c["role"] == role], records, method, "rubric_score")
                                                                 for method in ("holistic", "criterion_equal")}
                                                       for role in sorted({c["role"] for c in cases})},
            "http": {"attempts": len(requests), "status_counts": {str(code): sum(r.get("http_status") == code for r in requests)
                       for code in sorted({r["http_status"] for r in requests if "http_status" in r})},
                     "median_ms": statistics.median(latencies) if latencies else None,
                     "p95_ms_nearest_rank": latencies[math.ceil(.95*len(latencies))-1] if latencies else None,
                     "input_tokens": sum((r.get("tokens") or {}).get("promptTokenCount") or 0 for r in requests),
                     "output_tokens": sum((r.get("tokens") or {}).get("candidatesTokenCount") or 0 for r in requests)},
            "stop": checkpoint.get("stop"), "validation_failures": checkpoint.get("validations", [])}


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("references", type=Path)
    cli.add_argument("checkpoint", type=Path)
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    if args.output.exists():
        raise SystemExit("Refusing to overwrite existing comparison")
    result = compare(args.references, args.checkpoint)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"planned": result["planned_cases"], "paired": result["paired_completed"], "stop": result["stop"]}, indent=2))
