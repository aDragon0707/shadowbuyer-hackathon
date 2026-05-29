"""Screenshot AI reviewer configuration tests."""

from __future__ import annotations

from shadowbuyer.config import Settings


def test_screenshot_ai_defaults_disabled() -> None:
    settings = Settings(_env_file=None)

    assert settings.screenshot_ai_enabled is False
    assert settings.screenshot_ai_provider == "disabled"
    assert settings.screenshot_ai_model == ""
    assert settings.screenshot_ai_api_key == ""


def test_screenshot_ai_env_aliases(monkeypatch) -> None:
    monkeypatch.setenv("SCREENSHOT_AI_ENABLED", "true")
    monkeypatch.setenv("SCREENSHOT_AI_PROVIDER", "openai")
    monkeypatch.setenv("SCREENSHOT_AI_MODEL", "gpt-4.1-mini")
    monkeypatch.setenv("VISION_API_KEY", "secret-value")

    settings = Settings(_env_file=None)

    assert settings.screenshot_ai_enabled is True
    assert settings.screenshot_ai_provider == "openai"
    assert settings.screenshot_ai_model == "gpt-4.1-mini"
    assert settings.screenshot_ai_api_key == "secret-value"
