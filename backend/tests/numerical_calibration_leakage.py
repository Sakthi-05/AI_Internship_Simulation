"""Report exact cross-partition overlap; semantic similarity still needs human review."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "docs/implementation/evaluation_revalidation"


def normalize(text):
    return " ".join(text.casefold().split())


def check(package):
    calibration = [c for c in package["cases"] if c["partition"] == "calibration"]
    held_out = [c for c in package["cases"] if c["partition"] == "held_out_unreviewed"]
    overlaps = []
    for left in calibration:
        for right in held_out:
            title = normalize(left["specification"]["title"]) == normalize(right["specification"]["title"])
            left_text = {normalize(v) for v in [*left["evidence"].values(), *(left.get("previous_evidence") or {}).values()] if v.strip()}
            right_text = {normalize(v) for v in [*right["evidence"].values(), *(right.get("previous_evidence") or {}).values()] if v.strip()}
            left_criteria = {normalize(c["description"]) for c in left["specification"]["criteria"]}
            right_criteria = {normalize(c["description"]) for c in right["specification"]["criteria"]}
            if title or left_text & right_text or left_criteria & right_criteria:
                overlaps.append({"calibration": left["case_id"], "held_out": right["case_id"],
                                 "same_title": title, "exact_evidence_overlap": bool(left_text & right_text),
                                 "exact_criterion_overlap": bool(left_criteria & right_criteria)})
    return {"exact_cross_partition_overlaps": overlaps,
            "limitation": "Exact-text screening does not rule out semantic similarity or shared task concepts; independent human review is required."}


if __name__ == "__main__":
    path = OUT / "benchmark_blinded_40.json"
    raw = path.read_bytes()
    result = check(json.loads(raw)) | {"benchmark_sha256": hashlib.sha256(raw).hexdigest()}
    output = OUT / "numerical_partition_overlap.json"
    if output.exists():
        raise SystemExit("Refusing to overwrite existing overlap report")
    output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result))
