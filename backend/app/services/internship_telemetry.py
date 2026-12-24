"""Capture request metadata at the existing Gemini transport boundary."""

import logging
from contextlib import asynccontextmanager, contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.internship_timing import InternshipAIRequest
from app.services.baseline_lifecycle import now

logger = logging.getLogger(__name__)


@dataclass
class Observation:
    requests: list = field(default_factory=list)
    outcome: str = "not_validated"


current = ContextVar("internship_provider_observation", default=None)
phase = ContextVar("internship_provider_phase", default=None)


@contextmanager
def provider_phase(stage, cycle, corrective):
    token = phase.set({"stage": stage, "cycle": cycle, "corrective": corrective})
    try:
        yield
    finally:
        phase.reset(token)


@asynccontextmanager
async def observe(db, workspace_id, operation_id, operation, *, reference_id=None):
    observation = Observation()
    token = current.set(observation)
    try:
        yield observation
    finally:
        current.reset(token)
        if observation.requests:
            try:
                with Session(db.get_bind()) as writer, writer.begin():
                    for attempt, request in enumerate(observation.requests, 1):
                        metadata = {key: value for key, value in request.items() if key != "outcome"}
                        outcome = request["outcome"]
                        if attempt == len(observation.requests) and outcome == "provider_success":
                            outcome = observation.outcome if observation.outcome != "not_validated" else outcome
                        writer.add(InternshipAIRequest(
                            workspace_id=workspace_id, reference_id=reference_id,
                            operation_id=operation_id, operation=operation, attempt=attempt,
                            outcome=outcome[:80], **metadata,
                        ))
            except Exception:
                logger.warning("Internship provider telemetry could not be persisted")


def sanitized_provider_configuration_error(error):
    """Record actionable schema diagnostics without retaining provider-echoed input."""
    if not isinstance(error, dict) or error.get("code") != 400:
        return {}
    import re

    result = {"provider_error_code": 400}
    message = error.get("message")
    if isinstance(message, str) and "too many states for serving" in message.lower():
        result["provider_message"] = "The specified schema produces a constraint that has too many states for serving."
        result["provider_parameter"] = "generationConfig.responseJsonSchema"
    else:
        result["provider_message"] = "Gemini rejected the request configuration; raw provider text withheld."
    violations = []
    details = error.get("details")
    if isinstance(details, list):
        for detail in details[:8]:
            entries = detail.get("fieldViolations") if isinstance(detail, dict) else None
            if not isinstance(entries, list):
                continue
            for entry in entries[:8]:
                field = entry.get("field") if isinstance(entry, dict) else None
                if isinstance(field, str) and re.fullmatch(
                    r"(?:generation_config|generationConfig)(?:\.[a-zA-Z_][a-zA-Z_0-9]{0,48}|\[\d{1,4}\])*", field
                ) and len(field) <= 150:
                    violations.append({"field": field})
    if violations:
        result["provider_field_violations"] = violations[:8]
    return result


def transport_result(model, started, response, body, outcome, *, attempt=None, decision=None, category=None):
    observation = current.get()
    if observation is None:
        return
    raw = body.get("usageMetadata") if isinstance(body, dict) else None
    raw = raw if isinstance(raw, dict) else {}
    usage = {key: raw[key] for key in ("promptTokenCount", "candidatesTokenCount", "totalTokenCount")
             if type(raw.get(key)) is int}
    if (details := phase.get()) is not None:
        diagnostic = {**details, "transport_attempt": attempt, "retry_decision": decision}
        if category:
            diagnostic["provider_category"] = category
        try:
            error = response.json().get("error") if response is not None and response.is_error else None
        except (ValueError, AttributeError):
            error = None
        if isinstance(error, dict) and error.get("status") in (
            "UNAVAILABLE", "RESOURCE_EXHAUSTED", "DEADLINE_EXCEEDED", "INTERNAL",
            "INVALID_ARGUMENT", "PERMISSION_DENIED", "UNAUTHENTICATED", "NOT_FOUND",
        ):
            diagnostic["provider_status"] = error["status"]
        if category == "provider_configuration_error":
            diagnostic.update(sanitized_provider_configuration_error(error))
        usage["diagnostic"] = diagnostic
    finished = now()
    observation.requests.append({
        "model": model[:120], "started_at": started, "finished_at": finished,
        "latency_ms": max(0, int((finished - started).total_seconds() * 1000)),
        "http_status": response.status_code if response is not None else None, "usage": usage, "outcome": outcome,
    })


def validation_failed(code, *, detail=None):
    observation = current.get()
    if observation and observation.requests and observation.requests[-1]["outcome"] == "provider_success":
        observation.requests[-1]["outcome"] = code
        diagnostic = observation.requests[-1]["usage"].get("diagnostic")
        if diagnostic is not None and detail is not None:
            diagnostic["validation"] = detail


def validation_passed(**kwargs):
    validation_failed("validated", **kwargs)


def mark_published(db, operation_id):
    if operation_id:
        db.execute(update(InternshipAIRequest).where(
            InternshipAIRequest.operation_id == operation_id, InternshipAIRequest.published_at.is_(None),
        ).values(published_at=now()))
