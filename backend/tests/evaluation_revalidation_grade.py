"""Compare locked human judgments with predictions without combining partitions."""
import argparse
import json
from pathlib import Path

from evaluation_revalidation_benchmark import OUT as FROZEN_PATH
from evaluation_revalidation_metrics import summarize


def score(graded, predictions):
    frozen = json.loads(FROZEN_PATH.read_text(encoding="utf-8"))
    if graded.get("version") != frozen["version"]:
        raise ValueError("Wrong frozen benchmark version")
    expected = {item["case_id"]: item for item in frozen["cases"]}
    actual = {item["case_id"]: item for item in graded["cases"]}
    if len(actual) != len(graded["cases"]) or actual.keys() != expected.keys():
        raise ValueError("Missing, duplicated or added case IDs")
    for key, case in actual.items():
        if {k: v for k, v in case.items() if k != "human_judgment"} != {
                k: v for k, v in expected[key].items() if k != "human_judgment"}:
            raise ValueError("Frozen case inputs were changed")
    by_id = {row["case_id"]: row for row in predictions}
    if len(by_id) != len(predictions) or any(key not in expected for key in by_id):
        raise ValueError("Duplicate or unknown prediction ID")
    output = {}
    for partition in ("calibration", "held_out_unreviewed"):
        cases = [item for item in actual.values() if item["partition"] == partition]
        if any(not c["human_judgment"].get("outcome") or not c["human_judgment"].get("evidence_notes") for c in cases):
            output[partition] = {"status": "human_judgments_incomplete", "cases": len(cases)}
            continue
        rows, role_rows, exclusions = [], {}, []
        for case in cases:
            ref = case["human_judgment"]
            if ref["outcome"] == "INSUFFICIENT_EVIDENCE":
                if (ref.get("exclusion_reason") != "insufficient_evidence" or ref.get("holistic_score") is not None
                        or ref.get("rubric_score") is not None or "insufficient" not in ref.get("criteria", {}).values()):
                    raise ValueError("Insufficient evidence must be unscored and explicitly documented")
                exclusions.append({"case_id": case["case_id"], "reason": "insufficient_evidence"})
                continue
            if ref["outcome"] not in {"APPROVED", "CONDITIONALLY_APPROVED", "CHANGES_REQUESTED", "UNRELATED", "SUPERFICIAL"}:
                raise ValueError("Unknown human outcome")
            if ref["outcome"] in {"UNRELATED", "SUPERFICIAL"}:
                if ref["holistic_score"] is not None:
                    raise ValueError("Unrelated and superficial references must be unscored")
            elif (type(ref["holistic_score"]) is not int or not 0 <= ref["holistic_score"] <= 100
                  or any(ref["criteria"].get(key) not in {"passed", "unmet"} for key in ("required", "extension"))):
                raise ValueError("Relevant cases require both criterion decisions and a valid score")
            prediction = by_id.get(case["case_id"], {})
            row = {"reference": {"outcome": ref["outcome"], "score": ref["holistic_score"],
                                  "criteria": {"mandatory": ref["criteria"]["required"], "improvement": ref["criteria"]["extension"]}}}
            if prediction.get("result"):
                value = prediction["result"]
                if value.get("outcome") not in {"APPROVED", "CONDITIONALLY_APPROVED", "CHANGES_REQUESTED", "UNRELATED", "SUPERFICIAL"}:
                    raise ValueError("Unknown prediction outcome")
                predicted_score = value.get("score")
                if value["outcome"] in {"UNRELATED", "SUPERFICIAL"}:
                    if predicted_score is not None:
                        raise ValueError("Unrelated and superficial predictions must be unscored")
                elif (type(predicted_score) is not int or not 0 <= predicted_score <= 100
                      or any(value.get("criteria", {}).get(key) not in {"passed", "unmet"}
                             for key in ("required", "extension"))):
                    raise ValueError("Relevant predictions require a valid score and both criterion decisions")
                row["result"] = {"outcome": value["outcome"], "score": value.get("score"),
                                 "criteria": {"mandatory": value.get("criteria", {}).get("required"),
                                              "improvement": value.get("criteria", {}).get("extension")}}
            rows.append(row)
            role_rows.setdefault(case["role"], []).append(row)
        reviewed = [by_id[c["case_id"]] for c in cases if c["case_id"] in by_id and by_id[c["case_id"]].get("result")]
        checks = {key: {"reviewed": sum(type(row.get("adjudication", {}).get(key)) is bool for row in reviewed),
                        "positive": sum(row.get("adjudication", {}).get(key) is True for row in reviewed)}
                  for key in ("known_defect_detected", "semantic_support", "feedback_actionable", "artifact_reference_valid")}
        output[partition] = {"status": "compared", "metrics": summarize(rows),
                             "by_role": {role: summarize(items) for role, items in role_rows.items()},
                             "adjudication": checks, "reference_exclusions": exclusions}
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("graded", type=Path)
    parser.add_argument("predictions", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("Refusing to overwrite existing results")
    predictions = json.loads(args.predictions.read_text(encoding="utf-8"))
    result = score(json.loads(args.graded.read_text(encoding="utf-8")),
                   predictions["predictions"] if isinstance(predictions, dict) else predictions)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))
