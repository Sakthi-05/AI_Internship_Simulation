import json
from pathlib import Path

from numerical_calibration_analysis import compare, metrics
from numerical_calibration_leakage import check
from numerical_calibration_review import review_sheet

ROOT = Path(__file__).resolve().parents[2]


def test_blinded_sheets_contain_no_predictions_or_completed_reviews():
    package = json.loads((ROOT / "docs/implementation/evaluation_revalidation/benchmark_blinded_40.json").read_text(encoding="utf8"))
    sheets = review_sheet(package, "synthetic-hash")
    assert len(sheets["cases"]) == 40
    for case in sheets["cases"]:
        assert sum(item["weight_units"] for item in case["criterion_weights"]) == case["total_weight_units"]
        assert case["reviewer_a"]["locked_at"] is None and case["reviewer_b"]["locked_at"] is None
        assert case["adjudication"]["outcome"] is None
        assert all(row["credit_percent"] is None for row in case["reviewer_a"]["criterion_decisions"])
    assert check(package)["exact_cross_partition_overlaps"] == []


def test_provisional_binary_sensitivity_is_explicit_and_preserves_unscored_case():
    baseline = json.loads((ROOT / "backend/tests/phase8_observations.json").read_text(encoding="utf8"))
    rerun = json.loads((ROOT / "docs/implementation/evaluation_revalidation/development_live.json").read_text(encoding="utf8"))
    rows = compare(baseline["observations"], rerun["observations"])
    assert len(rows) == 5
    result = metrics(rows, "binary_sensitivity_not_partial_credit")
    assert result["scored_pairs"] == 4 and result["excluded"] == 1
    assert result["mae"] is not None and result["mse"] >= 0
