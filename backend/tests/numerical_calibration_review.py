"""Create an empty numerical grading sheet for the existing frozen benchmark."""
import hashlib
import json
import argparse
from copy import deepcopy
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/implementation/evaluation_revalidation"
SOURCE = OUT / "benchmark_blinded_40.json"
DESTINATION = OUT / "numerical_blinded_grading_sheet.json"


def review_sheet(package, source_hash):
    cases = []
    for case in package["cases"]:
        criteria = case["specification"]["criteria"]
        def empty_review():
            return {"reviewer_pseudonym": None, "criterion_decisions": [{"criterion_id": c["id"], "status": None, "credit_percent": None,
                                             "evidence": [], "explanation": None, "missing": None} for c in criteria],
                    "outcome": None, "holistic_score": None, "evidence_notes": None, "locked_at": None}
        cases.append({"case_id": case["case_id"], "partition": case["partition"],
                      "rubric_version": "criterion-equal-v1",
                      "criterion_weights": [{"criterion_id": c["id"], "weight_units": 1} for c in criteria],
                      "total_weight_units": len(criteria),
                      "reviewer_a": empty_review(), "reviewer_b": empty_review(),
                      "adjudication": empty_review() | {"disagreement_rationale": None}})
    return {"benchmark_version": package["version"], "benchmark_sha256": source_hash,
            "grading_instructions": [
                "Use the frozen case specification and evidence; do not access model predictions before locking both reviews.",
                "For each criterion independently select passed, unmet, or insufficient and record direct evidence excerpts.",
                "Choose 100 for fully satisfied, 75 for substantial evidence with a minor missing element, 50 for meaningful partial work, 25 for limited direct evidence, or 0 for demonstrably unmet work.",
                "Use null credit, not zero, when static evidence is insufficient to make a justified assessment.",
                "Give criterion-specific credit reasoning and describe missing requirements; never infer runtime behavior from static files.",
                "When any criterion is insufficient, the candidate rubric withholds the overall numeric score pending more evidence.",
                "Record outcome and holistic score independently for later comparison; unrelated and superficial work remains unscored.",
                "Use distinct reviewer pseudonyms; lock both independent reviews, retain them and document an adjudicator's resolution of disagreements before any predictions are viewed.",
            ], "cases": cases}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--refresh-blank", action="store_true")
    args = parser.parse_args()
    content = SOURCE.read_bytes()
    package = json.loads(content)
    updated = review_sheet(package, hashlib.sha256(content).hexdigest())
    if DESTINATION.exists():
        if not args.refresh_blank:
            raise SystemExit("Refusing to overwrite existing reviewer sheets")
        previous = json.loads(DESTINATION.read_text(encoding="utf-8"))
        legacy = deepcopy(updated)
        legacy["grading_instructions"][-1] = "Lock both independent reviews, retain them and document an adjudicator's resolution of disagreements before any predictions are viewed."
        for case in legacy["cases"]:
            for key in ("reviewer_a", "reviewer_b", "adjudication"):
                case[key].pop("reviewer_pseudonym")
        if previous not in (updated, legacy):
            raise SystemExit("Refusing to overwrite a modified review sheet")
    DESTINATION.write_text(json.dumps(updated, indent=2) + "\n", encoding="utf-8")
    print(f"Created blank grading sheet for {len(package['cases'])} cases")


if __name__ == "__main__":
    main()
