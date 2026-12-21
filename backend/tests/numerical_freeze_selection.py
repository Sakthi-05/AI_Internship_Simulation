"""Freeze a documented method selection from a completed calibration comparison."""
import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path


def create_selection(comparison_path, checkpoint_path, method, justification):
    comparison = json.loads(comparison_path.read_text(encoding="utf-8"))
    raw_checkpoint = checkpoint_path.read_bytes()
    checkpoint = json.loads(raw_checkpoint)
    if comparison.get("partition") != "calibration" or comparison.get("checkpoint_sha256") != hashlib.sha256(raw_checkpoint).hexdigest():
        raise ValueError("Selection requires the matching calibration comparison and checkpoint")
    if comparison.get("paired_completed", 0) < 1:
        raise ValueError("No paired calibration evaluations are available")
    if len(justification.strip()) < 30:
        raise ValueError("Give a substantive, pre-held-out selection rationale")
    metadata = checkpoint["metadata"]
    keys = ("runner_version", "rubric_version", "benchmark_sha256", "model", "holistic_prompt_sha256",
            "candidate_prompt_sha256", "implementation_sha256", "commit", "temperature", "max_output_tokens")
    return {"version": "selection-v1", "chosen_method": method, "justification": justification.strip(),
            "frozen_at_utc": datetime.now(timezone.utc).isoformat(),
            "calibration_comparison_sha256": hashlib.sha256(comparison_path.read_bytes()).hexdigest(),
            "calibration_checkpoint_sha256": hashlib.sha256(raw_checkpoint).hexdigest(),
            "configuration": {key: metadata[key] for key in keys}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("comparison", type=Path)
    parser.add_argument("checkpoint", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--method", required=True, choices=["holistic", "criterion_equal"])
    parser.add_argument("--justification", required=True)
    args = parser.parse_args()
    if args.output.exists():
        raise SystemExit("Refusing to overwrite the frozen selection")
    value = create_selection(args.comparison, args.checkpoint, args.method, args.justification)
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")
    print("Selection frozen. Do not change it after examining held-out results.")
