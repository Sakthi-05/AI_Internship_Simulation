"""Verify dotenv discovery, process precedence and rotating the cached provider."""

import pytest

from app.core.config import Settings
from app.services.ai import ai_service


def test_dotenv_location_and_environment_precedence(monkeypatch, tmp_path):
    configured_path = Settings.model_config["env_file"]
    assert configured_path.is_absolute() and configured_path.parent.name == "backend"
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setitem(Settings.model_config, "env_file", tmp_path / "fixture.env")
    (tmp_path / "fixture.env").write_text("GEMINI_API_KEY=fixture-configured\n", encoding="utf-8")
    assert Settings().GEMINI_API_KEY == "fixture-configured"
    monkeypatch.setenv("GEMINI_API_KEY", "fixture-override")
    assert Settings().GEMINI_API_KEY == "fixture-override"


@pytest.mark.parametrize("key", ["fixture-first", "fixture-second"])
def test_gemini_client_uses_current_resolved_key(monkeypatch, key):
    monkeypatch.setattr(ai_service.settings, "GEMINI_API_KEY", "fixture-initial")
    initial = ai_service.get_ai_service()
    monkeypatch.setattr(ai_service.settings, "GEMINI_API_KEY", key)
    provider = ai_service.get_ai_service()
    assert provider is not initial and ai_service.get_ai_service() is provider
    assert provider.api_key == key
