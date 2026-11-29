"""Publish two isolated live syntheses on controlled, independently frozen journeys."""

import argparse
import json
import logging
import time
from pathlib import Path
from functools import partial
from unittest.mock import patch

import httpx
from pytest import MonkeyPatch
from sqlalchemy import create_engine, select
from sqlalchemy.engine import make_url
from sqlalchemy.orm import Session
from uuid import UUID

from app.core.config import settings
from app.main import scheduler
from app.models import InternshipFinal
from app.services.ai.ai_service import GeminiAuthenticationError, parse_json_response
from phase8_demo import ProjectDefence, ProjectEvaluation, ProjectTasks, accept_project_task, project_answer
from test_technical_onboarding import api, checked
import test_internship_defence as fixture


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("--cap", type=int, default=8, choices=range(1, 9))
    parser.add_argument("--demo", action="store_true", help="Use published workplace responses instead of fixture-only observations")
    parser.add_argument("--recover-demo", action="store_true", help="Recover a controlled invalid response on the same frozen snapshot")
    args = parser.parse_args()
    url = make_url(settings.DATABASE_URL)
    assert (url.host, url.username, url.database) == ("127.0.0.1", "phase16", "aiwse_phase16_test")
    assert url.port not in (None, 5432) and not scheduler.running
    logging.getLogger("httpx").setLevel(logging.WARNING)
    engine = create_engine(url)
    session = api.__wrapped__(engine)
    client, sessions = next(session)
    rows, calls, role, stop = [], [], None, None
    original = httpx.AsyncClient.post

    def save():
        args.output.write_text(json.dumps({"requests": calls, "outcomes": rows}, indent=2), encoding="utf-8")

    async def counted(http, endpoint, *values, **options):
        nonlocal stop
        if "generativelanguage.googleapis.com" not in str(endpoint):
            return await original(http, endpoint, *values, **options)
        if stop or len(calls) >= args.cap:
            if calls:
                calls[-1]["additional_attempt_blocked"] = True
                save()
            raise GeminiAuthenticationError("Phase 8.1 transport stop")
        item = {"role": role, "operation": "final_synthesis",
                "model": str(endpoint).split("/models/")[-1].split(":")[0]}
        calls.append(item)
        started = time.perf_counter()
        try:
            response = await original(http, endpoint, *values, **options)
            item["http_status"] = response.status_code
            if response.status_code in {401, 403, 429} or (
                response.status_code == 503 and [row.get("http_status") for row in calls[-2:]] == [503, 503]
            ):
                stop = response.status_code
            if response.is_success:
                body = response.json()
                usage = body.get("usageMetadata") or {}
                item["tokens"] = {key: usage.get(key) for key in ("promptTokenCount", "candidatesTokenCount")}
                try:
                    item["candidate"] = parse_json_response(body["candidates"][0]["content"]["parts"][0]["text"])
                except (ValueError, RuntimeError, KeyError, IndexError, TypeError):
                    item["candidate"] = None
            prompt_payload = options.get("json", {}).get("contents", [])
            try:
                context = json.loads(prompt_payload[-1]["parts"][0]["text"])["context"]
                item["correction_reason"] = context.get("contract_diagnostic")
                item["evidence"] = {key: context[key] for key in (
                    "evidence_index", "source_summaries", "task_context", "defence_samples", "learning_states",
                )}
            except (KeyError, ValueError, IndexError, TypeError):
                pass
            return response
        finally:
            item["latency_ms"] = round(1000 * (time.perf_counter() - started), 1)
            save()

    try:
        for role in (("frontend_developer",) if args.demo else ("frontend_developer", "backend_developer")):
            if stop or len(calls) >= args.cap:
                break
            with MonkeyPatch.context() as mp:
                mp.setattr(fixture, "DefenceProvider", ProjectDefence)
                if args.demo:
                    mp.setattr(fixture, "AdaptiveProvider", ProjectTasks)
                    mp.setattr(fixture, "EvaluationProvider", ProjectEvaluation)
                    mp.setattr(fixture, "accept_core", partial(accept_project_task, engine=engine))
                path, auth, _, provider, review = fixture.defence_journey(
                    (client, sessions), engine, mp, role, final=True,
                    answer_for=project_answer, review_scores=(61, 76, 81, 84), seed_workplace=not args.demo)
                frozen = None
                if args.recover_demo:
                    provider.final_reject = True
                    failed = checked(client.post(path + "/final", headers=auth))
                    assert failed["status"] == "failed"
                    with Session(engine) as db:
                        frozen = db.get(InternshipFinal, UUID(failed["id"])).snapshot
            with patch.object(httpx.AsyncClient, "post", counted):
                result = checked(client.post(path + "/final", headers=auth))
            record = {"role": role, "status": result["status"], "failure": result.get("failure_code"),
                      "workspace_status": checked(client.get(path, headers=auth))["status"]}
            if result["status"] == "completed":
                assert result["data"]["final_competencies"] == review["assessment"]["cumulative_competencies"]
                assert client.get(path + "/final/pdf", headers=auth).content.startswith(b"%PDF-")
                record["clauses"] = result["synthesis"]
                record["canonical_scores_equal"] = True
            if frozen is not None:
                with Session(engine) as db:
                    report = db.scalar(select(InternshipFinal).where(
                        InternshipFinal.workspace_id == UUID(path.rsplit("/", 1)[-1])))
                    assert report.snapshot == frozen
                record["recovered_same_snapshot"] = result["status"] == "completed"
            rows.append(record)
            save()
        print(f"{len(calls)} actual requests. Canonical statuses: {[row['status'] for row in rows]}.")
    finally:
        session.close()
        engine.dispose()


if __name__ == "__main__":
    main()
