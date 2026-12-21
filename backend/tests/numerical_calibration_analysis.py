"""Provisional offline sensitivity comparison; never constructs partial-credit claims."""
import json
import math
import statistics
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/implementation/evaluation_revalidation"


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def compare(old_rows, new_rows):
    old = {r["case"]: r for r in old_rows if r.get("variant") == "primary" and "result" in r}
    new = {r["case"]: r for r in new_rows if r.get("variant") == "primary" and "result" in r}
    cases = []
    for key in sorted(old.keys() & new.keys()):
        before, after = old[key], new[key]
        reference = after["reference"].get("score")
        baseline = before["result"].get("score")
        anchored = after["result"].get("score")
        states = after["result"].get("criteria", {})
        # Existing findings have only passed/unmet. This deliberately extreme
        # binary sensitivity analysis is not the partial-credit rubric output.
        binary = None
        if set(states) == {"mandatory", "improvement"} and all(v in {"passed", "unmet"} for v in states.values()):
            binary = int((sum(Decimal(100 if v == "passed" else 0) for v in states.values()) / 2)
                         .quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        cases.append({"case": key, "role": after["role"], "reference_outcome": after["reference"]["outcome"],
                      "reference_score": reference, "baseline_holistic": baseline, "anchored_holistic": anchored,
                      "binary_sensitivity_not_partial_credit": binary, "criterion_states": states})
    return cases


def metrics(rows, field):
    pairs = [(r["reference_score"], r[field]) for r in rows if r["reference_score"] is not None and r[field] is not None]
    errors = [predicted - ref for ref, predicted in pairs]
    return {"scored_pairs": len(pairs), "excluded": len(rows) - len(pairs),
            "mae": statistics.mean(abs(x) for x in errors) if errors else None,
            "mse": statistics.mean(x*x for x in errors) if errors else None,
            "rmse": math.sqrt(statistics.mean(x*x for x in errors)) if errors else None,
            "mean_signed_error": statistics.mean(errors) if errors else None,
            "median_absolute_error": statistics.median(abs(x) for x in errors) if errors else None,
            "maximum_absolute_error": max((abs(x) for x in errors), default=None)}


def main():
    before = read(ROOT / "backend/tests/phase8_observations.json")
    after = read(OUT / "development_live.json")
    rows = compare(before["observations"], after["observations"])
    fields = ("baseline_holistic", "anchored_holistic", "binary_sensitivity_not_partial_credit")
    result = {"provenance": "Provisional coding-agent references, matched development cases, no human adjudication",
              "warning": "The binary sensitivity calculation imputes 0 for all unmet criteria. It is not an observed or validated partial-credit assessment and is not used in production.",
              "cases": rows, "overall": {field: metrics(rows, field) for field in fields},
              "by_role": {role: {field: metrics([r for r in rows if r["role"] == role], field) for field in fields}
                          for role in sorted({r["role"] for r in rows})},
              "by_reference_outcome": {outcome: {field: metrics([r for r in rows if r["reference_outcome"] == outcome], field) for field in fields}
                                       for outcome in sorted({r["reference_outcome"] for r in rows})},
              "task_specific_weights": "not evaluated; no predefined task-specific weights",
              "statistical_calibration": "not fitted; independent calibration judgments unavailable"}
    path = OUT / "numerical_offline_sensitivity.json"
    if path.exists():
        raise SystemExit("Refusing to overwrite prior numerical analysis")
    path.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["overall"], indent=2))


if __name__ == "__main__":
    main()
