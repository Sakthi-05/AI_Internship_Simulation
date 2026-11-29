import json

import httpx
import pytest

from app.schemas.internship_workplace import EventProposal, ResponseEvaluation
from app.services.ai.ai_service import GeminiAIService, MalformedAIJSONError, compact_wire_schema, generate_structured_json
from app.services.ai.structured_response import bind_evidence_paths, revision_response_schema
from app.services.internship_evaluator import Evaluation
from app.services.internship_task_generation import AdaptiveTask, AdaptiveTaskWithEvent
from app.services.internship_workplace_ai import WorkplaceFailure
from app.services.internship_workplace_responses import validate_evaluation


@pytest.mark.asyncio
async def test_native_grammar_keeps_local_schema_and_rejects_truncation(monkeypatch):
    schema = revision_response_schema(Evaluation, False)
    bind_evidence_paths(schema, {"Reference": ("path",)}, {"src/a.py": "return 1"})
    calls = []

    def respond(request):
        calls.append(json.loads(request.content))
        return httpx.Response(200, json={"candidates": [{
            "finishReason": "STOP" if len(calls) == 1 else "MAX_TOKENS",
            "content": {"parts": [{"text": '{"example":true}'}]},
        }]})

    client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kwargs: client(transport=httpx.MockTransport(respond), **kwargs))
    provider = GeminiAIService("fixture", "gemini-fixture")
    assert await generate_structured_json(provider, {"schema": schema}, "Schema fixture") == {"example": True}
    with pytest.raises(MalformedAIJSONError, match="output limit"):
        await generate_structured_json(provider, {"schema": schema}, "Schema fixture")
    assert len(calls) == 2
    config = calls[0]["generationConfig"]
    assert config["responseMimeType"] == "application/json" and "responseSchema" not in config
    wire = config["responseJsonSchema"]
    assert wire["properties"]["meaningful_revision"]["type"] == "null"
    assert wire["$defs"]["Reference"]["properties"]["path"]["enum"] == ["src/a.py"]
    assert "maxItems" not in wire["properties"]["findings"]
    assert "maxItems" in schema["properties"]["findings"]
    assert revision_response_schema(Evaluation, True)["properties"]["meaningful_revision"]["type"] == "boolean"


def test_native_combined_event_is_required_and_typed_without_coupling_publication():
    wire = compact_wire_schema(AdaptiveTaskWithEvent.model_json_schema())
    assert "event" in wire["required"]
    assert {"$ref": "#/$defs/EventProposal"} in wire["properties"]["event"]["anyOf"]
    assert {"type": "null"} in wire["properties"]["event"]["anyOf"]
    assert AdaptiveTask.model_fields["event"].default is None


def test_response_checks_exact_excerpt_after_schema_accepts_it():
    proposal = EventProposal(
        event_type="requirement_clarification", agent_id="manager", mode="written",
        description="Check empty totals.", justification="A stated requirement.", references=["blueprint:r1"],
        action="Explain the check.", effort_hours=0.1, acknowledgement_hours=24,
        resolution_policy="within_24_active_hours", change=None,
    )
    response = ResponseEvaluation.model_validate({
        "verdict": "ACCEPTED", "meaningful_revision": None, "feedback": "Clear plan.",
        "findings": [], "artifact_path": None, "observations": [{
            "dimension": "communication", "explanation": "Clear plan.",
            "path": "document", "excerpt": "Verify the empty total.",
        }],
    })
    evidence = {"document": "I will verify the empty total."}
    with pytest.raises(WorkplaceFailure, match="invalid_response_evidence_excerpt"):
        validate_evaluation(response, proposal, evidence, False, None)
    response.observations[0].excerpt = "verify the empty total."
    validate_evaluation(response, proposal, evidence, False, None)
