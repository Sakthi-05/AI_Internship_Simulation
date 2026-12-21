import copy
from collections import Counter

import pytest

from evaluation_revalidation_benchmark import build
from evaluation_revalidation_grade import score
from evaluation_revalidation_metrics import summarize


def test_frozen_review_package_is_blinded_and_balanced():
    package = build()
    assert len(package["cases"]) == 40
    assert set(Counter(item["role"] for item in package["cases"]).values()) == {8}
    assert sum(item["partition"] == "held_out_unreviewed" for item in package["cases"]) == 15
    assert all(item["human_judgment"]["outcome"] is None for item in package["cases"])
    assert all("result" not in item and "reference" not in item for item in package["cases"])


def test_comparison_refuses_tampering_and_ungraded_is_not_reported_as_accuracy():
    package = build()
    result = score(package, [])
    assert result["held_out_unreviewed"]["status"] == "human_judgments_incomplete"
    changed = copy.deepcopy(package)
    changed["cases"][0]["evidence"] = {"fake": "changed"}
    with pytest.raises(ValueError, match="Frozen case inputs"):
        score(changed, [])


def test_confusion_matrix_counts_missed_class_as_zero_f1():
    rows = [{"reference": {"outcome": "UNRELATED", "score": None, "criteria": {}},
             "result": {"outcome": "CHANGES_REQUESTED", "score": 0, "criteria": {}}}]
    result = summarize(rows)
    assert result["per_class"]["UNRELATED"]["f1"] == 0
    assert result["confusion_matrix"]["UNRELATED"]["CHANGES_REQUESTED"] == 1
    assert result["scored_pairs"] == 0
