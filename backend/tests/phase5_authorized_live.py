"""Explicitly invoked, operator-assisted Phase 5 verification entry point."""

from contextlib import contextmanager
import json
import os
from pathlib import Path
import time

import httpx
import pytest

from app.services.ai.ai_service import GeminiAIService, get_ai_service
from app.services import internship_workplace_ai
from phase5_integrated_runner import STAGES, StopVerification, VerificationBudget, production_dispatch
from test_phase5_integrated_runner import test_closed_phase5b_evidence_remains_frozen
import test_phase5_integrated_checkpoints as checkpoints
from test_technical_onboarding import api, postgres

REAL_SEND = httpx.AsyncClient.send


class LiveBudget(VerificationBudget):
    def capture(self, stage, data):
        path = self.journal.parent / (stage + ".json")
        with path.open("x", encoding="utf-8") as stream:
            json.dump(data, stream, indent=2, ensure_ascii=False)

    def review_input(self, stage, event, **source):
        self.capture(stage + "-proposal", {"event": event, **source})
        print(f"INPUT REQUIRED {stage}", flush=True)
        path = self.journal.parent / (stage + "-response.json")
        deadline = time.monotonic() + 240
        while time.monotonic() < deadline:
            if path.exists():
                answer = json.loads(path.read_text(encoding="utf-8"))
                if answer.get("event_id") != event["id"]:
                    self.stop("operator response does not match validated event")
                value = answer.get("response")
                if not isinstance(value, str) or not value.strip():
                    self.stop("operator response is missing")
                return value
            time.sleep(1)
        self.stop("no suitable response supplied for validated proposal within operator window")


def test_authorized_integrated_live(api, postgres, monkeypatch):
    directory = os.environ.get("PHASE5_AUTHORIZED_LIVE_DIRECTORY")
    if not directory:
        pytest.skip("Separate signed-off live invocation and dedicated run directory required")
    root = Path.cwd().resolve()
    target = Path(directory).resolve()
    assert target.parent == root and target.name == "phase5-integrated-live-run"
    assert target.is_dir()
    test_closed_phase5b_evidence_remains_frozen()
    provider = get_ai_service()
    assert isinstance(provider, GeminiAIService) and provider.model == "gemini-3.5-flash-lite"
    baseline = checkpoints.existing_rows(postgres)
    budget = LiveBudget(journal=target / "journal.json")
    result = {"decision": "FAIL", "baseline_checksums": "passed", "model": provider.model}
    boundary_a = None

    @contextmanager
    def stage(budget, monkeypatch, fixture, *stages):
        with monkeypatch.context() as isolated:
            isolated.setattr(httpx.AsyncClient, "send", REAL_SEND)
            isolated.setattr(internship_workplace_ai, "get_ai_service", lambda: provider)
            with production_dispatch(budget, isolated, live_target=postgres) as operation, operation(*stages):
                yield

    monkeypatch.setattr(checkpoints, "production_stage", stage)
    clock = time.perf_counter()
    try:
        a = checkpoints.scheduled_boundary(api, postgres, monkeypatch, "backend_developer", budget)
        result["A"] = "completed"
        boundary_a = checkpoints.existing_rows(postgres)
        checkpoints.scheduled_boundary(api, postgres, monkeypatch, "data_analyst", budget, foreign_path=a)
        result["B"] = "completed"
        assert budget.next_stage() is None
        result["decision"] = "PASS"
    except (AssertionError, StopVerification) as error:
        result["stop"] = str(error)[:1500] or "A required checkpoint assertion did not pass"
        result["decision"] = "PARTIAL PASS" if budget.outcomes else "FAIL"
        if budget.stopped is None:
            budget.stopped = result["stop"]
    finally:
        budget.record()
        result["elapsed_seconds"] = time.perf_counter() - clock
        test_closed_phase5b_evidence_remains_frozen()
        result["final_checksums"] = "all ten matched"
        after = checkpoints.existing_rows(postgres)
        for snapshot in [baseline] + ([boundary_a] if boundary_a is not None else []):
            for table, rows in snapshot.items():
                assert {key: after[table].get(key) for key in rows} == rows, table
        workspace_table = "internship_workspaces"
        result["created_workspaces"] = sorted(str(key[0]) for key in (
            after[workspace_table].keys() - baseline[workspace_table].keys()
        ))
        assert len(result["created_workspaces"]) <= 2
        result["isolation"] = "all pre-existing row fingerprints matched"
        budget.capture("run-result", result)
    assert result["decision"] == "PASS", result.get("stop")
