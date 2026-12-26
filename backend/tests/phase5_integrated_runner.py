"""Phase 5 integration request accounting for isolated verification processes."""

from contextlib import contextmanager
from dataclasses import dataclass, field
import json
from pathlib import Path
from time import perf_counter

from sqlalchemy import text
from sqlalchemy.engine import make_url

STAGES = (
    "A1.generate", "A1.review", "A2.evaluate", "A3.generate", "A3.review",
    "A4.evaluate", "B1.generate", "B1.review", "B2.evaluate", "B3.competencies",
    "B3.satisfaction", "B3.defence", "B4.synthesis",
)


class StopVerification(BaseException):
    """Escape provider and application retry handlers on a safety stop."""


def verify_database(url, database_identity):
    target = make_url(url)
    if (target.drivername, target.host, target.username, target.database) != (
        "postgresql+psycopg", "127.0.0.1", "phase16", "aiwse_phase16_test"
    ) or not target.port or target.port == 5432:
        raise StopVerification("non-disposable database URL")
    if database_identity != (target.database, target.username, target.port):
        raise StopVerification("disposable database identity mismatch")


@dataclass
class VerificationBudget:
    calls: list = field(default_factory=list)
    outcomes: list = field(default_factory=list)
    stopped: str | None = None
    current_call: dict | None = None
    validation_failures: set = field(default_factory=set)
    local_stages: set = field(default_factory=set)
    journal: Path | None = None

    def __post_init__(self):
        if self.journal is not None:
            try:
                with self.journal.open("x", encoding="utf-8") as stream:
                    stream.write("{}")
            except FileExistsError:
                raise StopVerification("existing verification journal requires reconciliation") from None
            self.record()

    def record(self):
        if self.journal is not None:
            pending = self.journal.with_suffix(self.journal.suffix + ".pending")
            pending.write_text(json.dumps({
                "calls": self.calls, "outcomes": self.outcomes, "stopped": self.stopped,
                "local_stages": sorted(self.local_stages),
            }), encoding="utf-8")
            pending.replace(self.journal)

    def stop(self, reason):
        self.stopped = self.stopped or reason
        self.record()
        raise StopVerification(self.stopped)

    def next_stage(self):
        started = {call["stage"] for call in self.calls} | self.local_stages
        return next((name for name in STAGES if name not in started), None)

    def local_verification(self, stage, status):
        if self.stopped:
            self.stop(self.stopped)
        if stage != "B1.review" or self.next_stage() != stage or status != "APPROVED":
            self.stop("unexpected local verification result")
        self.local_stages.add(stage)
        self.publication(stage, status)

    def begin_call(self, stage):
        if self.stopped:
            self.stop(self.stopped)
        if stage not in STAGES or self.current_call is not None:
            self.stop("unexpected provider call")
        previous = [call for call in self.calls if call["stage"] == stage]
        if len(previous) >= 2:
            self.stop("stage logical budget exhausted")
        if previous and stage not in self.validation_failures:
            self.stop("repair lacks a recorded validation failure")
        if not previous:
            if stage != self.next_stage():
                self.stop("stage out of order")
        if len(self.calls) >= 20 or (previous and len(self.calls) - len({
            call["stage"] for call in self.calls
        }) >= 7):
            self.stop("shared logical budget exhausted")
        if previous and stage.endswith(".generate"):
            review = stage.replace(".generate", ".review")
            additional = len(self.calls) - len({call["stage"] for call in self.calls})
            review_used = sum(call["stage"] == review for call in self.calls)
            if review_used >= 2 or (review_used and additional >= 6):
                self.stop("corrected event lacks independent review budget")
        self.validation_failures.discard(stage)
        self.current_call = {"stage": stage, "repair": bool(previous), "attempts": []}
        self.calls.append(self.current_call)
        self.record()

    def end_call(self):
        self.current_call = None

    def validation(self, stage, code):
        self.outcomes.append({"stage": stage, "validation_failure": code})
        if sum(call["stage"] == stage for call in self.calls) >= 2:
            self.stop("repeated validation failure: " + code)
        self.validation_failures.add(stage)
        self.record()

    def publication(self, stage, status, identifier=None):
        self.outcomes.append({"stage": stage, "publication": status, "id": identifier})
        self.record()

    @contextmanager
    def logical(self, stage):
        self.begin_call(stage)
        try:
            yield
        finally:
            self.end_call()

    def attempts(self):
        return sum(len(call["attempts"]) for call in self.calls)

    @contextmanager
    def attempt(self):
        if self.stopped:
            self.stop(self.stopped)
        if self.current_call is None:
            self.stop("transport without matching logical call")
        rows = self.current_call["attempts"]
        if len(rows) == 2 or self.attempts() >= 40:
            self.stop("HTTP budget exhausted")
        if rows and not rows[-1].get("retryable"):
            self.stop("unexpected transport retry")
        item = {"retry": bool(rows)}
        rows.append(item)
        self.record()
        start = perf_counter()
        try:
            yield item
        finally:
            item["duration_seconds"] = perf_counter() - start
            self.record()
        if item.get("status") in {400, 401, 403}:
            self.stop("non-retryable provider configuration or authentication failure")
        if len(rows) == 2 and item.get("retryable"):
            self.stop("stage transport retry exhausted")


class OfflineExecutor:
    """Exercise a stage through guarded workspace routing and scripted transport."""

    def __init__(self, client, checkpoints, budget):
        self.client = client
        self.checkpoints = checkpoints
        self.budget = budget

    def request(self, workspace, method, suffix, **kwargs):
        from urllib.parse import urlsplit

        if workspace not in self.checkpoints:
            self.budget.stop("workspace is outside this disposable run")
        parsed = urlsplit(suffix)
        if (not suffix.startswith("/") or parsed.scheme or parsed.netloc or parsed.query
                or parsed.fragment or any(segment in {"", ".", ".."} for segment in suffix[1:].split("/"))
                or any(char in suffix for char in "%\\") or "headers" in kwargs):
            self.budget.stop("unapproved workspace route")
        path, headers = self.checkpoints[workspace]
        return self.client.request(method, path + suffix, headers=headers, **kwargs)

    async def scripted_call(self, stage, scripted_transport):
        """Run a provider-boundary rehearsal without a network-capable client."""
        with self.budget.logical(stage):
            for _ in range(2):
                with self.budget.attempt() as attempt:
                    response = await scripted_transport()
                    attempt["status"] = response.status_code
                    attempt["retryable"] = response.status_code in {429, 500, 502, 503, 504}
                    if response.is_success:
                        body = response.json()
                        usage = body.get("usageMetadata", {})
                        attempt["tokens"] = {
                            key: usage[key] for key in ("promptTokenCount", "candidatesTokenCount", "totalTokenCount")
                            if type(usage.get(key)) is int
                        }
                        return body
                if not attempt["retryable"]:
                    self.budget.stop("provider response failed")


@contextmanager
def production_dispatch(budget, monkeypatch, respond=None, *, live_target=None):
    """Guard the Gemini client. Real transport requires an explicit verified target."""
    if (respond is None) == (live_target is None):
        budget.stop("exactly one transport mode is required")
    if live_target is not None:
        target = live_target.url
        verify_database(target, (target.database, target.username, target.port))
        if budget.journal is None:
            budget.stop("live verification requires a durable run journal")
        with live_target.connect() as connection:
            identity = connection.execute(text(
                "SELECT current_database(), current_user, inet_server_port()"
            )).one()
        verify_database(target, tuple(identity))
    import asyncio
    from contextvars import ContextVar

    import httpx
    from app.services.ai.ai_service import GeminiAIService

    binding = ContextVar("phase5_operation", default=None)
    transport_owner = ContextVar("phase5_transport_owner", default=None)
    generate = GeminiAIService.generate_json
    send = httpx.AsyncClient.send
    schema_by_stage = {
        "A1.generate": "OptionalEvent", "A1.review": "BlueprintReview",
        "A2.evaluate": "ResponseEvaluation", "A3.generate": "OptionalEvent",
        "A3.review": "BlueprintReview", "A4.evaluate": "ResponseEvaluation",
        "B1.generate": "OptionalEvent", "B2.evaluate": "ResponseEvaluation",
        "B3.competencies": "CompetencyJudgments", "B3.satisfaction": "SatisfactionFacts",
        "B3.defence": "SprintAssessment", "B4.synthesis": "Synthesis",
    }

    @contextmanager
    def operation(*stages):
        by_schema = {schema_by_stage[stage]: stage for stage in stages}
        if len(by_schema) != len(stages):
            budget.stop("ambiguous production stage binding")
        token = binding.set({"by_schema": by_schema, "owner": None})
        try:
            yield
        finally:
            binding.reset(token)

    async def guarded_generate(provider, prompt, system_prompt=None, **kwargs):
        scope = binding.get()
        task = asyncio.current_task()
        if scope is None or scope["owner"] not in (None, task):
            budget.stop("unbound or background production provider operation")
        scope["owner"] = task
        payload = json.loads(prompt)
        title = payload.get("schema", {}).get("title")
        stage = scope["by_schema"].get(title)
        if stage is None:
            budget.stop("unbound or unexpected production provider operation")
        if provider.model != "gemini-3.5-flash-lite":
            budget.stop("unexpected verification model")
        if any(call["stage"] == stage for call in budget.calls):
            context = payload.get("context", {})
            diagnostic = context.get("repair") or context.get("correction") or context.get("contract_diagnostic")
            if (stage.endswith(".review") and budget.calls[-1]["stage"] == stage.replace(".review", ".generate")
                    and budget.calls[-1]["repair"]):
                diagnostic = "corrected_proposal_requires_independent_review"
            if not diagnostic:
                budget.stop("repeat provider operation lacks validation feedback")
            budget.validation(stage, diagnostic)
        with budget.logical(stage):
            token = transport_owner.set(asyncio.current_task())
            try:
                return await generate(provider, prompt, system_prompt, **kwargs)
            finally:
                transport_owner.reset(token)

    async def guarded_send(client, request, **kwargs):
        if (transport_owner.get() is not asyncio.current_task()
                or request.method != "POST"
                or str(request.url) != "https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent"):
            budget.stop("unscoped or unexpected outbound request")
        with budget.attempt() as attempt:
            response = await respond(request) if respond is not None else await send(client, request, **kwargs)
            attempt["status"] = response.status_code
            attempt["retryable"] = response.status_code in {429, 500, 502, 503, 504}
            if response.is_success:
                try:
                    usage = response.json().get("usageMetadata", {})
                except (ValueError, AttributeError):
                    usage = {}
                attempt["tokens"] = {
                    key: usage[key] for key in ("promptTokenCount", "candidatesTokenCount", "totalTokenCount")
                    if type(usage.get(key)) is int
                }
            return response

    with monkeypatch.context() as isolated:
        isolated.setattr(GeminiAIService, "generate_json", guarded_generate)
        isolated.setattr(httpx.AsyncClient, "send", guarded_send)
        yield operation
