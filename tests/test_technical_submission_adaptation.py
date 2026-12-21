"""The legacy creation endpoint cannot bypass stack-first adaptation."""

from uuid import uuid4


def test_fresh_student_technical_reviews_change_difficulty_and_next_task(client):
    """New adaptive journeys must enter through a verified blueprint.

    The corresponding authenticated weak/strong evaluation and next-task
    regression runs in backend/tests/test_internship_submissions.py.
    """
    registration = client.post("/api/auth/register", json={
        "email": f"adaptive-{uuid4().hex}@example.test",
        "password": "integration-pass", "full_name": "Adaptive Flow Test",
    })
    assert registration.status_code == 201, registration.text
    student = registration.json()
    headers = {"Authorization": f"Bearer {student['access_token']}"}
    response = client.post("/api/generate", headers=headers, json={
        "student_id": student["student_id"], "role": "Backend Developer",
        "technology_stack": ["Python", "FastAPI"], "difficulty": "intermediate", "company_type": "startup",
    })
    assert response.status_code == 409, response.text
    assert response.json()["detail"]["code"] == "STACK_FIRST_REQUIRED"
    assert client.get("/api/simulations/mine", headers=headers).json() == []
    assert client.get("/api/internships-v2/history", headers=headers).json() == []
