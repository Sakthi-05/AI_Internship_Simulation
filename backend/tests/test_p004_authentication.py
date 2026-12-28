from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import User
from test_technical_onboarding import api, checked, postgres


@pytest.mark.parametrize(("field", "value"), [
    ("email", "a@@example.com"),
    ("email", "abc@"),
    ("email", "first..last@example.com"),
    ("full_name", " \t\u2003 "),
    ("password", "short"),
    ("password", "é" * 37),
    ("password", "private" * 30),
    ("email", []),
    ("role", "admin"),
])
def test_invalid_registration_does_not_create_accounts(api, postgres, field, value):
    client, _ = api
    payload = {"email": f"p004-{uuid4().hex}@example.invalid",
               "full_name": "Synthetic Learner", "password": "test-password"}
    with Session(postgres) as db:
        before = db.scalar(select(func.count()).select_from(User))
    failure = checked(client.post("/api/auth/register", json=payload | {field: value}), 422)
    assert failure["detail"]["field"] == (field if field != "role" else None)
    assert failure["detail"]["message"]
    assert "input" not in failure["detail"]
    with Session(postgres) as db:
        assert db.scalar(select(func.count()).select_from(User)) == before


def test_normalized_concurrent_registration_and_legacy_login_contract(api):
    client, _ = api
    email = f"p004-{uuid4().hex}@example.invalid"
    password = " " + "é" * 35 + " "
    name = "Ana-María O’Neill"
    payload = {"email": email, "password": password, "full_name": name}
    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(client.post, "/api/auth/register", json=payload)
        b = pool.submit(client.post, "/api/auth/register", json=payload | {"email": f" {email.upper()} "})
        responses = a.result(), b.result()
    assert sorted(response.status_code for response in responses) == [201, 409]
    logged = checked(client.post("/api/auth/login", json={"email": f" {email.upper()} ", "password": password}))
    assert (logged["email"], logged["full_name"], logged["role"]) == (email, name, "student")
    checked(client.post("/api/auth/login", json={"email": email, "password": password.strip()}), 401)


@pytest.mark.parametrize("name", ["", " \t\u2003 "])
def test_blank_profile_name_cannot_replace_saved_profile(api, name):
    from test_technical_onboarding import ROOT, account

    client, _ = api
    headers, _ = account(client)
    saved = checked(client.get(ROOT, headers=headers))
    error = checked(client.put(ROOT, headers=headers, json={
        "full_name": name, "career_goal": "A change that should not persist",
    }), 422)
    assert error["detail"]["field"] == "full_name"
    current = checked(client.get(ROOT, headers=headers))
    assert current["full_name"] == saved["full_name"]
    assert current["career_goal"] == saved["career_goal"]
