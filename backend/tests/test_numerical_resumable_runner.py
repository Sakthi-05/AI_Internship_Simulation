"""Mocked implementation tests, not measured AI accuracy."""
import asyncio
import copy
import json
import hashlib

import pytest

from app.services.internship_evaluator import EvaluationFailure
from app.services.experimental_criterion_scoring import equal_rubric
from numerical_resumable_runner import candidate, candidate_result, make_task, pending_cases
import numerical_resumable_runner as runner
from numerical_compare_checkpoint import summarize
from numerical_freeze_selection import create_selection
from evaluation_revalidation_benchmark import build


@pytest.fixture
def example():
    case = next(c for c in build()["cases"] if c["case_id"] == "HG-FE-01")
    task, context = make_task(case)
    path = next(iter(context["evidence"]))
    excerpt = context["evidence"][path]
    return task, context, equal_rubric(task), path, excerpt


def raw_credit(key, value, path, excerpt):
    return {"criterion_id": key, "status": "passed" if value == 100 else "insufficient" if value is None else "unmet",
            "credit_percent": value, "explanation": "Controlled criterion assessment.",
            "missing": None if value == 100 else "A required detail is missing or unverifiable.",
            "evidence": [{"path": path, "excerpt": excerpt}] if value else []}


@pytest.mark.parametrize(("mandatory", "improvement", "score", "outcome"), [
    (100, 100, 100, "APPROVED"), (100, 75, 88, "CONDITIONALLY_APPROVED"),
    (50, 100, 75, "CHANGES_REQUESTED"), (25, 0, 13, "CHANGES_REQUESTED"),
    (0, 0, 0, "CHANGES_REQUESTED"), (None, 100, None, "INSUFFICIENT_EVIDENCE"),
])
def test_candidate_boundaries_and_outcomes(example, mandatory, improvement, score, outcome):
    task, context, rubric, path, excerpt = example
    raw = {"relevant": True, "meaningful_revision": None, "credits": [
        raw_credit("mandatory", mandatory, path, excerpt), raw_credit("improvement", improvement, path, excerpt)]}
    result = candidate_result(raw, task, context, rubric)
    assert result["score"] == score and result["outcome"] == outcome


def test_unrelated_unscored_and_unsupported_evidence_rejected(example):
    task, context, rubric, path, excerpt = example
    assert candidate_result({"relevant": False, "meaningful_revision": None, "credits": []}, task, context, rubric)["score"] is None
    raw = {"relevant": True, "meaningful_revision": None, "credits": [
        raw_credit("mandatory", 100, "not-submitted.py", excerpt), raw_credit("improvement", 100, path, excerpt)]}
    with pytest.raises(ValueError, match="unavailable"):
        candidate_result(raw, task, context, rubric)


def test_resume_never_repeats_completed_and_retries_failed_only_when_requested():
    cases = [{"case_id": "one"}, {"case_id": "two"}]
    state = {"results": {"one": {"holistic": {"status": "completed"}, "criterion_equal": {"status": "failed"}}}}
    assert [(c["case_id"], m) for c, m in pending_cases(cases, state)] == [("two", "holistic"), ("two", "criterion_equal")]
    assert [(c["case_id"], m) for c, m in pending_cases(cases, state, True)] == [("one", "criterion_equal"), ("two", "holistic"), ("two", "criterion_equal")]


def test_controlled_provider_repairs_invalid_output_without_network(example):
    task, context, rubric, path, excerpt = example
    valid = {"relevant": True, "meaningful_revision": None, "credits": [
        raw_credit("mandatory", 100, path, excerpt), raw_credit("improvement", 100, path, excerpt)]}
    invalid = copy.deepcopy(valid)
    invalid["credits"][0]["evidence"][0]["path"] = "missing.py"
    class Provider:
        def __init__(self):
            self.calls = 0
        async def generate_json(self, _prompt, _system):
            self.calls += 1
            return invalid if self.calls == 1 else valid
    provider = Provider()
    diagnostics = []
    result = asyncio.run(candidate(provider, task, context, rubric, diagnostics.append))
    assert provider.calls == 2 and diagnostics and result["outcome"] == "APPROVED"


def test_invalid_candidate_cannot_be_relabelled_unrelated(example):
    task, context, rubric, path, excerpt = example
    invalid = {"relevant": True, "meaningful_revision": None, "credits": [
        raw_credit("mandatory", 100, "missing.py", excerpt), raw_credit("improvement", 100, path, excerpt)]}
    class Provider:
        def __init__(self):
            self.calls = 0
        async def generate_json(self, _prompt, _system):
            self.calls += 1
            return invalid if self.calls == 1 else {"relevant": False, "meaningful_revision": None, "credits": []}
    with pytest.raises(EvaluationFailure, match="invalid_candidate"):
        asyncio.run(candidate(Provider(), task, context, rubric, lambda _: None))


def test_full_resume_skips_saved_results_and_rejects_changed_metadata(tmp_path, monkeypatch):
    case = next(c for c in build()["cases"] if c["case_id"] == "HG-FE-01")
    graded = {"cases": [case], "review_audit": {"partition": "calibration", "reviewer_a": "a", "reviewer_b": "b", "adjudicator": "c"}}
    reference = tmp_path / "references.json"
    reference.write_text(json.dumps(graded), encoding="utf8")
    output = tmp_path / "checkpoint.json"
    monkeypatch.setattr(runner, "validate_grades", lambda *_: {"calibration": {"status": "compared"}})
    monkeypatch.setattr(runner, "metadata", lambda *_: {"identity": "fixed"})
    monkeypatch.setattr(runner, "get_ai_service", lambda: type("Provider", (), {"model": runner.settings.GEMINI_MODEL})())
    calls = []
    async def fake_holistic(*_):
        calls.append("holistic")
        fake = type("Evaluation", (), {"score": 75, "findings": []})()
        return fake, "APPROVED", "controlled"
    async def fake_candidate(*_):
        calls.append("candidate")
        return {"outcome": "APPROVED", "score": 100, "criteria": {}, "credits": []}
    monkeypatch.setattr(runner, "evaluate", fake_holistic)
    monkeypatch.setattr(runner, "candidate", fake_candidate)
    asyncio.run(runner.run(reference, "calibration", output, 5, False, False, False))
    asyncio.run(runner.run(reference, "calibration", output, 5, False, False, False))
    assert calls == ["holistic", "candidate"]
    monkeypatch.setattr(runner, "metadata", lambda *_: {"identity": "changed"})
    with pytest.raises(ValueError, match="Checkpoint differs"):
        asyncio.run(runner.run(reference, "calibration", output, 5, False, False, False))


def test_retry_after_is_bounded_and_not_guessed():
    assert runner.retry_deadline("30", 1000) == 1030
    assert runner.retry_deadline("nonsense", 1000) is None


def test_checkpoint_counts_failures_and_insufficient_without_inventing_scores():
    cases = [{"case_id": "a", "role": "synthetic", "human_judgment": {
        "outcome": "APPROVED", "rubric_score": 100, "criteria": {"required": "passed", "extension": "passed"}}},
        {"case_id": "b", "role": "synthetic", "human_judgment": {
            "outcome": "CHANGES_REQUESTED", "rubric_score": 25, "criteria": {"required": "unmet", "extension": "unmet"}}}]
    records = {"a": {"criterion_equal": {"status": "completed", "result": {
        "outcome": "INSUFFICIENT_EVIDENCE", "score": None, "criteria": {"mandatory": "insufficient"}}}},
        "b": {"criterion_equal": {"status": "failed", "failure": "provider_stop_429"}}}
    result = summarize(cases, records, "criterion_equal", "rubric_score")
    assert result["planned"] == 2 and result["completed"] == 1 and result["not_completed"] == 1
    assert result["scored_pairs"] == 0 and result["mae"] is None
    assert result["confusion_matrix"]["APPROVED"]["INSUFFICIENT_EVIDENCE"] == 1


def test_selection_requires_a_matching_calibration_checkpoint(tmp_path):
    keys = ("runner_version", "rubric_version", "benchmark_sha256", "model", "holistic_prompt_sha256",
            "candidate_prompt_sha256", "implementation_sha256", "commit", "temperature", "max_output_tokens")
    checkpoint = tmp_path / "checkpoint.json"
    checkpoint.write_text(json.dumps({"metadata": {key: "controlled" for key in keys}}), encoding="utf8")
    comparison = tmp_path / "comparison.json"
    comparison.write_text(json.dumps({"partition": "calibration", "paired_completed": 2,
        "checkpoint_sha256": hashlib.sha256(checkpoint.read_bytes()).hexdigest()}), encoding="utf8")
    selection = create_selection(comparison, checkpoint, "criterion_equal", "Use criterion grounding after reviewing the controlled results.")
    assert selection["chosen_method"] == "criterion_equal"
    checkpoint.write_text("{}", encoding="utf8")
    with pytest.raises(ValueError, match="matching calibration"):
        create_selection(comparison, checkpoint, "criterion_equal", "Use criterion grounding after reviewing the controlled results.")
