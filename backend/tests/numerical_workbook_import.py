"""Validate separately locked blinded workbooks and export adjudicated references."""
import argparse
import copy
import hashlib
import json
from pathlib import Path

import openpyxl

from evaluation_revalidation_grade import score

ROOT = Path(__file__).resolve().parents[2]
FROZEN = ROOT / "docs/implementation/evaluation_revalidation/benchmark_blinded_40.json"
OUTCOMES = {"APPROVED", "CONDITIONALLY_APPROVED", "CHANGES_REQUESTED", "UNRELATED", "SUPERFICIAL", "INSUFFICIENT_EVIDENCE"}


def evidence_cell(case, key):
    value = case.get(key)
    if not value:
        return "None" if key == "previous_evidence" else ""
    return "\n\n".join(f"--- {path} ---\n{text}" for path, text in value.items())


def read_reviews(path, frozen, partition, adjudicator=False):
    workbook = openpyxl.load_workbook(path, data_only=False, read_only=False)
    if "Review" not in workbook or "Cases" not in workbook:
        raise ValueError("Workbook must include Review and Cases sheets")
    sheet, source = workbook["Review"], workbook["Cases"]
    expected = {case["case_id"]: case for case in frozen["cases"]}
    seen_source = set()
    for cells in source.iter_rows(min_row=2, max_col=11):
        values = [cell.value for cell in cells]
        key = values[0]
        if not key:
            continue
        if key not in expected or key in seen_source:
            raise ValueError("Unknown or duplicate case in Cases sheet")
        seen_source.add(key)
        case = expected[key]
        spec = case["specification"]
        frozen_values = [key, case["partition"], case["role"], case["difficulty"], case["format"], spec["title"],
                         spec["context"] + "\n" + spec["deliverable"] + "\n" + "\n".join(spec["constraints"]),
                         spec["criteria"][0]["description"], spec["criteria"][1]["description"],
                         evidence_cell(case, "evidence"), evidence_cell(case, "previous_evidence")]
        if values != frozen_values:
            raise ValueError(f"Frozen case or evidence changed: {key}")
    if seen_source != set(expected):
        raise ValueError("Cases sheet is incomplete")
    rows, reviewer_ids = {}, set()
    for cells in sheet.iter_rows(min_row=2, max_col=23):
        values = [cell.value for cell in cells]
        key = values[0]
        if not key:
            continue
        if key not in expected or key in rows:
            raise ValueError("Unknown or duplicate case in Review sheet")
        case = expected[key]
        fixed = [key, case["partition"], case["role"], case["difficulty"], case["specification"]["title"],
                 case["specification"]["criteria"][0]["description"], case["specification"]["criteria"][1]["description"]]
        if values[:7] != fixed:
            raise ValueError(f"Frozen review fields changed: {key}")
        rows[key] = values
        if case["partition"] != partition:
            continue
        if any(cell.data_type == "f" for cell in cells[7:21]) or cells[22].data_type == "f":
            raise ValueError(f"Formulas are not allowed in reviewer inputs: {key}")
        reviewer = values[7]
        outcome = values[8]
        if not isinstance(reviewer, str) or not reviewer.strip() or values[10] != "LOCKED" or outcome not in OUTCOMES:
            raise ValueError(f"Reviewer, valid outcome and LOCKED are required: {key}")
        reviewer_ids.add(reviewer.strip())
        if outcome in {"UNRELATED", "SUPERFICIAL"}:
            if values[9] is not None or values[11] is not None or values[16] is not None:
                raise ValueError(f"Unrelated/superficial submissions must remain unscored: {key}")
            if not isinstance(values[14], str) or not values[14].strip():
                raise ValueError(f"Explain the unrelated/superficial decision in Mandatory justification: {key}")
        else:
            if outcome == "INSUFFICIENT_EVIDENCE" and values[9] is not None:
                raise ValueError(f"Insufficient evidence must remain unscored: {key}")
            if outcome != "INSUFFICIENT_EVIDENCE" and (type(values[9]) not in (int, float) or int(values[9]) != values[9] or not 0 <= values[9] <= 100):
                raise ValueError(f"A holistic reference score from 0 to 100 is required: {key}")
            for index in (11, 16):
                value, path_value, excerpt, reason, missing = values[index:index + 5]
                if value == "INSUFFICIENT":
                    pass
                elif isinstance(value, str) and value in {"0", "25", "50", "75", "100"}:
                    value = int(value)
                if value != "INSUFFICIENT" and (type(value) is not int or value not in (0, 25, 50, 75, 100)):
                    raise ValueError(f"Choose a valid criterion credit: {key}")
                if not isinstance(reason, str) or not reason.strip():
                    raise ValueError(f"Criterion justification is required: {key}")
                if value != 100 and (not isinstance(missing, str) or not missing.strip()):
                    raise ValueError(f"Missing requirements or limitations are required: {key}")
                if value in (25, 50, 75, 100) and (not isinstance(path_value, str) or path_value not in case["evidence"]
                        or not isinstance(excerpt, str) or not excerpt or excerpt not in case["evidence"][path_value]):
                    raise ValueError(f"Positive credit needs a verbatim evidence reference: {key}")
                if (path_value or excerpt) and (not isinstance(path_value, str) or path_value not in case["evidence"]
                        or not isinstance(excerpt, str) or not excerpt or excerpt not in case["evidence"][path_value]):
                    raise ValueError(f"Evidence must cite a verbatim submitted excerpt: {key}")
                values[index] = value
            has_insufficient = "INSUFFICIENT" in (values[11], values[16])
            expected_outcome = ("INSUFFICIENT_EVIDENCE" if has_insufficient else
                                "CHANGES_REQUESTED" if values[11] < 100 else
                                "CONDITIONALLY_APPROVED" if values[16] < 100 else "APPROVED")
            if outcome != expected_outcome:
                raise ValueError(f"Outcome conflicts with criterion decisions: {key}")
        if adjudicator and (not isinstance(values[22], str) or not values[22].strip()):
            raise ValueError(f"Adjudication rationale is required: {key}")
    if set(rows) != set(expected):
        raise ValueError("Review sheet is incomplete")
    if len(reviewer_ids) != 1:
        raise ValueError("Each workbook must have one consistent reviewer pseudonym per selected partition")
    return rows, next(iter(reviewer_ids))


def import_reviews(a_path, b_path, adjudication_path, partition):
    frozen_bytes = FROZEN.read_bytes()
    frozen = json.loads(frozen_bytes)
    a, a_id = read_reviews(a_path, frozen, partition)
    b, b_id = read_reviews(b_path, frozen, partition)
    final, final_id = read_reviews(adjudication_path, frozen, partition, adjudicator=True)
    if len({a_id.casefold(), b_id.casefold(), final_id.casefold()}) != 3:
        raise ValueError("Two independent reviewers and a distinct adjudicator are required")
    output = copy.deepcopy(frozen)
    for case in output["cases"]:
        if case["partition"] != partition:
            continue
        row = final[case["case_id"]]
        def state(value):
            return "insufficient" if value == "INSUFFICIENT" else "passed" if value == 100 else "unmet" if value is not None else None
        case["human_judgment"] = {"criteria": {"required": state(row[11]), "extension": state(row[16])},
                                  "holistic_score": int(row[9]) if row[9] is not None else None, "outcome": row[8], "defects": None,
                                  "criterion_credit": {"required": row[11], "extension": row[16]},
                                  "rubric_version": "criterion-equal-v1",
                                  "criterion_details": {"required": {"path": row[12], "excerpt": row[13],
                                                                       "justification": row[14], "missing": row[15]},
                                                        "extension": {"path": row[17], "excerpt": row[18],
                                                                        "justification": row[19], "missing": row[20]}},
                                  "rubric_score": (row[11] + row[16] + 1) // 2 if type(row[11]) is int and type(row[16]) is int else None,
                                  "exclusion_reason": "insufficient_evidence" if row[8] == "INSUFFICIENT_EVIDENCE" else None,
                                  "evidence_notes": row[22]}
    output["review_audit"] = {"partition": partition, "frozen_sha256": hashlib.sha256(frozen_bytes).hexdigest(),
                              "reviewer_a": a_id, "reviewer_b": b_id, "adjudicator": final_id,
                              "disagreement_case_ids": [case["case_id"] for case in output["cases"]
                                  if case["partition"] == partition and
                                  (a[case["case_id"]][8:10] != b[case["case_id"]][8:10] or
                                   a[case["case_id"]][11:21] != b[case["case_id"]][11:21])],
                              "workbook_sha256": [hashlib.sha256(p.read_bytes()).hexdigest() for p in (a_path, b_path, adjudication_path)],
                              "independence": "Self-attested; verify review timing and independence outside the workbook."}
    assert score(output, [])[partition]["status"] == "compared"
    return output


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("reviewer_a", type=Path)
    cli.add_argument("reviewer_b", type=Path)
    cli.add_argument("adjudication", type=Path)
    cli.add_argument("partition", choices=["calibration", "held_out_unreviewed"])
    cli.add_argument("output", type=Path)
    args = cli.parse_args()
    if args.output.exists():
        raise SystemExit("Refusing to overwrite an existing locked reference file")
    result = import_reviews(args.reviewer_a, args.reviewer_b, args.adjudication, args.partition)
    args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"Validated references for {args.partition}; retained hashes for all three workbooks")
