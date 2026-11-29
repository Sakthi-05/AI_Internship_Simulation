"""Run the browser acceptance API only against a disposable PostgreSQL target."""

import os

import uvicorn
from sqlalchemy.engine import make_url

from test_baseline_generation import Provider
from test_internship_blueprints import BlueprintProvider
from test_internship_submissions import AdaptiveProvider, EvaluationProvider
from test_internship_workplace import WorkplaceProvider
from test_internship_defence import DefenceProvider


def main():
    target = make_url(os.environ["DATABASE_URL"])
    if (
        target.drivername != "postgresql+psycopg" or target.host != "127.0.0.1"
        or target.database != "aiwse_phase16_test" or target.port in (None, 5432)
    ):
        raise SystemExit("Only the disposable Phase 1 acceptance database is allowed")

    from app.main import app
    from app.services import (
        baseline_generation, internship_blueprint, internship_evaluator, internship_submissions, internship_task_generation,
        internship_workplace_ai, internship_workplace_events,
    )

    calls = 0

    def fixture_provider():
        nonlocal calls
        calls += 1
        return Provider("timeout" if calls == 1 else "normal")

    baseline_generation.get_ai_service = fixture_provider
    internship_blueprint.get_ai_service = lambda: BlueprintProvider([])
    internship_task_generation.get_ai_service = lambda: AdaptiveProvider([])
    internship_evaluator.get_ai_service = EvaluationProvider
    class BrowserProvider(WorkplaceProvider):
        async def generate_json(self, prompt, system_prompt):
            import json
            if json.loads(prompt)["schema"]["title"] in {"QuestionSet", "SprintAssessment"}:
                return await DefenceProvider([]).generate_json(prompt, system_prompt)
            return await super().generate_json(prompt, system_prompt)

    internship_workplace_ai.get_ai_service = BrowserProvider
    # Exercise both planned categories in one browser sprint. Production retains the full four-sprint schedule.
    internship_workplace_events.PLANS[1] = ("light", "substantial")
    # Backend cooldown boundaries are covered by the PostgreSQL integration tests.
    internship_submissions.cooldown_minutes = lambda _: 0
    uvicorn.run(app, host="127.0.0.1", port=58016)


if __name__ == "__main__":
    main()
