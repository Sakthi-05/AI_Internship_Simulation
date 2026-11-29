"""Run isolated native synthesis and task verification pilots from demo evidence."""

import argparse
import asyncio
import json
import time
from pathlib import Path
from unittest.mock import patch
from uuid import UUID

import httpx
from sqlalchemy import select
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.core.database import SessionLocal
from app.models import InternshipFinal, InternshipSlot, InternshipWorkspace
from app.services.ai.ai_service import GeminiAuthenticationError, parse_json_response
from app.services.internship_defence import _request
from app.services.internship_final_ai import PROMPT, Synthesis, synthesis_contract, validate_synthesis
from app.services.internship_task_generation import TaskGenerationFailure, generate_verified_task
from app.services.internship_tasks import _context


async def run(workspace_id, output, cap, synthesis_only):
    url = make_url(settings.DATABASE_URL)
    assert (url.host, url.username, url.database) == ("127.0.0.1", "phase16", "aiwse_phase16_test")
    assert url.port not in (None, 5432)
    with SessionLocal() as db:
        workspace = db.get(InternshipWorkspace, workspace_id)
        assert workspace and workspace.status == "completed"
        report = db.scalar(select(InternshipFinal).where(InternshipFinal.workspace_id == workspace_id))
        snapshot = report.snapshot
        slots = list(db.scalars(select(InternshipSlot).where(
            InternshipSlot.workspace_id == workspace_id, InternshipSlot.sequence.in_((1, 2))).order_by(InternshipSlot.sequence)))
        task_contexts = [] if synthesis_only else [
            _context(db, workspace, slot, slot.assigned_difficulty, correction=None)[0] for slot in slots]
    schema, context, eligible = synthesis_contract(snapshot)
    result = {"requests": [], "synthesis": None, "tasks": []}
    request = result["requests"]
    current, stop = None, None
    original = httpx.AsyncClient.post

    def save():
        output.write_text(json.dumps(result, indent=2), encoding="utf-8")

    async def counted(client, endpoint, *args, **kwargs):
        nonlocal stop
        if "generativelanguage.googleapis.com" not in str(endpoint):
            return await original(client, endpoint, *args, **kwargs)
        if stop or len(request) >= cap:
            raise GeminiAuthenticationError("Pilot stopped at configured boundary")
        entry = {"operation": current, "model": str(endpoint).split("/models/")[-1].split(":")[0]}
        request.append(entry)
        start = time.perf_counter()
        try:
            response = await original(client, endpoint, *args, **kwargs)
            entry["http_status"] = response.status_code
            if response.status_code in (401, 403, 429) or (
                response.status_code == 503 and sum(row.get("http_status") == 503 for row in request[-2:]) == 2
            ):
                stop = response.status_code
            if response.is_success:
                body = response.json()
                usage = body.get("usageMetadata") or {}
                entry["tokens"] = {key: usage.get(key) for key in ("promptTokenCount", "candidatesTokenCount")}
                if current.startswith("task"):
                    try:
                        raw = parse_json_response(body["candidates"][0]["content"]["parts"][0]["text"])
                        if "findings" in raw:
                            entry["review"] = {key: raw.get(key) for key in ("verdict", "feasibility", "findings")}
                        else:
                            task = raw.get("task", raw)
                            entry["candidate"] = {key: task.get(key) for key in (
                                "title", "objective", "difficulty", "requirements", "deliverable",
                                "constraints", "criteria", "prerequisites", "technology_ids",
                            )}
                    except (KeyError, IndexError, TypeError, ValueError, RuntimeError):
                        entry["candidate_parse"] = "unavailable"
                elif current == "synthesis":
                    try:
                        entry["candidate"] = parse_json_response(body["candidates"][0]["content"]["parts"][0]["text"])
                    except (KeyError, IndexError, TypeError, ValueError, RuntimeError):
                        entry["candidate_parse"] = "unavailable"
            return response
        finally:
            entry["latency_ms"] = round(1000 * (time.perf_counter() - start), 1)
            save()

    with patch.object(httpx.AsyncClient, "post", counted):
        current = "synthesis"
        synthesis, _, failure = await _request(Synthesis, context, PROMPT,
                                                lambda value: validate_synthesis(value, snapshot, eligible),
                                                response_schema=schema)
        result["synthesis"] = {"state": "validated" if synthesis else "failed", "reason": failure, "claims": synthesis,
                               "evidence": context["source_summaries"], "defence_samples": context["defence_samples"],
                               "task_context": context["task_context"]}
        save()
        for index, task_context in enumerate(task_contexts, 1):
            current = f"task-{index}"
            row = {"id": current, "scope": task_context["slot"]["objective"],
                   "allowed_difficulties": task_context["allowed_difficulties"]}
            if stop or len(request) >= cap:
                row["status"] = "not_run_after_stop"
            else:
                try:
                    task = await generate_verified_task(task_context)
                    row.update(status="verified", attempts=task.attempts, title=task.task.title,
                               adaptation=task.adaptation.model_dump(mode="json") if task.adaptation else None)
                except TaskGenerationFailure as exc:
                    row.update(status="failed", reason=exc.code, attempts=exc.attempts)
            result["tasks"].append(row)
            save()
    print(f"{len(request)} actual requests. Synthesis {result['synthesis']['state']}. "
          f"Task outcomes {[row['status'] for row in result['tasks']]}.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("workspace", type=UUID)
    cli.add_argument("output", type=Path)
    cli.add_argument("--cap", type=int, default=10, choices=range(1, 21))
    cli.add_argument("--synthesis-only", action="store_true")
    args = cli.parse_args()
    asyncio.run(run(args.workspace, args.output, args.cap, args.synthesis_only))
