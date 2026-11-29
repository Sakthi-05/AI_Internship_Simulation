"""Serve isolated demo data and the production deadline job without other schedulers."""

import argparse
from contextlib import asynccontextmanager

import uvicorn
from apscheduler.schedulers.asyncio import AsyncIOScheduler
from sqlalchemy.engine import make_url

from app.core.config import settings
from app.main import app, reconcile_baseline_deadlines


def seed_deadline(url):
    from datetime import timedelta
    from uuid import UUID

    from pytest import MonkeyPatch
    from sqlalchemy import create_engine
    from sqlalchemy.orm import Session

    from app.models import InternshipDefence
    from app.services import baseline_generation, internship_blueprint, internship_evaluator, internship_task_generation
    from app.services import internship_workplace_ai
    from app.services.baseline_lifecycle import now
    from test_baseline_generation import Provider
    from test_internship_blueprints import BlueprintProvider
    from test_internship_defence import DefenceProvider
    from test_internship_submissions import AdaptiveProvider, EvaluationProvider, bootstrap
    from test_internship_workplace import accept_core
    from test_technical_onboarding import account, api, checked

    engine = create_engine(url)
    fixture = api.__wrapped__(engine)
    client, sessions = next(fixture)
    try:
        with MonkeyPatch.context() as mp:
            mp.setattr(baseline_generation, "get_ai_service", Provider)
            mp.setattr(internship_blueprint, "get_ai_service", lambda: BlueprintProvider(sessions))
            mp.setattr(internship_task_generation, "get_ai_service", lambda: AdaptiveProvider(sessions))
            mp.setattr(internship_evaluator, "get_ai_service", EvaluationProvider)
            mp.setattr(internship_workplace_ai, "get_ai_service", lambda: DefenceProvider(sessions))
            auth, _ = account(client)
            path, _, task = bootstrap(client, auth, "frontend_developer")
            for index in range(5):
                if index:
                    task = checked(client.post(path + "/task/prepare", headers=auth))
                    checked(client.post(path + "/task/" + task["task_id"] + "/start", headers=auth))
                accept_core(client, auth, path, task)
            defence = path + "/sprints/1/defence"
            checked(client.post(defence + "/prepare", headers=auth))
            started = checked(client.post(defence + "/start", headers=auth))
        with Session(engine) as db, db.begin():
            row = db.get(InternshipDefence, UUID(started["id"]))
            row.deadline_at = now() - timedelta(seconds=1)
            row.started_at = row.deadline_at - timedelta(minutes=30)
        print(started["id"])
    finally:
        fixture.close()
        engine.dispose()


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("--port", type=int, default=56446)
    cli.add_argument("--deadlines", action="store_true")
    cli.add_argument("--seed-deadline", action="store_true")
    args = cli.parse_args()
    url = make_url(settings.DATABASE_URL)
    assert (url.host, url.username, url.database) == ("127.0.0.1", "phase16", "aiwse_phase16_test")
    assert url.port not in (None, 5432) and not settings.GEMINI_API_KEY
    if args.seed_deadline:
        seed_deadline(url)
        return

    @asynccontextmanager
    async def lifespan(_):
        scheduler = AsyncIOScheduler()
        if args.deadlines:
            scheduler.add_job(reconcile_baseline_deadlines, "interval", seconds=1, max_instances=1)
            scheduler.start()
        try:
            yield
        finally:
            if scheduler.running:
                scheduler.shutdown(wait=False)

    app.router.lifespan_context = lifespan
    uvicorn.run(app, host="127.0.0.1", port=args.port, access_log=False)


if __name__ == "__main__":
    main()
