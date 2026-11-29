"""Baseline projection and lease behavior without an external service."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

from app.services import baseline_lifecycle as lifecycle


def test_ready_projection_never_reads_or_exposes_private_questions(monkeypatch):
    def forbidden(*args):
        raise AssertionError("Ready state must not read or project private questions")

    monkeypatch.setattr(lifecycle, "snapshot_for", forbidden)
    attempt = SimpleNamespace(
        id=uuid4(), profile_revision_id=uuid4(), status="ready", started_at=None,
        deadline_at=None, assessment_spec_version="fixture", failure_info=None,
    )
    result = lifecycle.attempt_view(None, attempt)
    assert result.questions == [] and result.started_at is None
    assert result.duration_seconds == 1800 and result.unanswered_count == 24


def test_generation_lease_expires_at_boundary(monkeypatch):
    deadline = datetime.now(timezone.utc)
    attempt = SimpleNamespace(generation_metadata={"lease_until": deadline.isoformat()})
    monkeypatch.setattr(lifecycle, "now", lambda: deadline - timedelta(microseconds=1))
    assert not lifecycle._lease_expired(attempt)
    monkeypatch.setattr(lifecycle, "now", lambda: deadline)
    assert lifecycle._lease_expired(attempt)
