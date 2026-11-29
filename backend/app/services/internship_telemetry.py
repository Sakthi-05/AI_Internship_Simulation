"""Capture request metadata at the existing Gemini transport boundary."""

import logging
from contextlib import asynccontextmanager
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


def transport_result(model, started, response, body, outcome):
    observation = current.get()
    if observation is None:
        return
    raw = body.get("usageMetadata") if isinstance(body, dict) else None
    raw = raw if isinstance(raw, dict) else {}
    usage = {key: raw[key] for key in ("promptTokenCount", "candidatesTokenCount", "totalTokenCount")
             if type(raw.get(key)) is int}
    finished = now()
    observation.requests.append({
        "model": model[:120], "started_at": started, "finished_at": finished,
        "latency_ms": max(0, int((finished - started).total_seconds() * 1000)),
        "http_status": response.status_code if response is not None else None, "usage": usage, "outcome": outcome,
    })


def validation_failed(code):
    observation = current.get()
    if observation and observation.requests and observation.requests[-1]["outcome"] == "provider_success":
        observation.requests[-1]["outcome"] = code


def validation_passed():
    validation_failed("validated")


def mark_published(db, operation_id):
    if operation_id:
        db.execute(update(InternshipAIRequest).where(
            InternshipAIRequest.operation_id == operation_id, InternshipAIRequest.published_at.is_(None),
        ).values(published_at=now()))
