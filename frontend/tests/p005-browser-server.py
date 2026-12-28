"""Run the real app on a dedicated P0-05 browser fixture database."""

import json
import os
from contextlib import closing
from pathlib import Path

from sqlalchemy.engine import make_url

target = make_url(os.environ["DATABASE_URL"])
assert (target.host, target.port, target.username, target.database) == (
    "127.0.0.1", 55472, "phase16", "aiwse_phase16_test",
)
os.environ["GEMINI_API_KEY"] = ""

from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from pytest import MonkeyPatch
import uvicorn

from app.main import app
from app.services import baseline_generation
from test_baseline_generation import Provider
from test_p004_custom_onboarding import CUSTOM_SCOPES, finalize_custom_profile
from test_phase1_baseline_e2e import finalize_profile
from test_technical_onboarding import account, checked

command.upgrade(Config("alembic.ini"), "head")
accounts = []
with closing(TestClient(app)) as client:
    for role, domain, template in CUSTOM_SCOPES:
        for mode in ("predefined", "custom"):
            headers, _ = account(client)
            me = checked(client.get("/api/auth/me", headers=headers))
            if mode == "custom":
                with MonkeyPatch.context() as patch:
                    profile, _, _ = finalize_custom_profile(client, headers, patch, role, domain, template)
            else:
                profile = finalize_profile(client, headers, role)
            accounts.append({"role": role, "mode": mode, "email": me["email"], "skills": len(profile["skills"])})
Path(os.environ["P005_BROWSER_FIXTURES"]).write_text(json.dumps(accounts), encoding="utf-8")

first_failure = True


def fixture_provider():
    global first_failure
    if first_failure:
        first_failure = False
        return Provider("timeout")
    return Provider()


baseline_generation.get_ai_service = fixture_provider
uvicorn.run(app, host="127.0.0.1", port=8008, lifespan="off")
