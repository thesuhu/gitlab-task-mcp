import logging

import pytest

from gitlab_task_mcp.config import ConfigurationError, Settings, configure_logging


def environment(settings: Settings) -> dict[str, str]:
    return {"GITLAB_BASE_URL": settings.base_url, "GITLAB_TOKEN": settings.token.get_secret_value()}


def test_environment_defaults_and_secret_excluded(settings: Settings) -> None:
    result = Settings.from_env(environment(settings))
    assert result.timeout_seconds == 30
    assert result.log_level == "INFO"
    assert result.token.get_secret_value() not in repr(result)
    assert "token" not in result.model_dump()


@pytest.mark.parametrize("url", [
    "", "http://gitlab.example.test", "https://", "https:///path", "file:///tmp/gitlab",
    "https://user:password@gitlab.example.test", "https://@gitlab.example.test",
    "https://gitlab.example.test?", "https://gitlab.example.test?private=value",
    "https://gitlab.example.test#", "https://gitlab.example.test#fragment",
    " https://gitlab.example.test", "https://gitlab.example.test\n",
    "https://gitlab.example.test\\path", "https://gitlab.example.test:bad",
])
def test_invalid_urls_have_safe_errors(settings: Settings, url: str) -> None:
    env = environment(settings) | {"GITLAB_BASE_URL": url}
    with pytest.raises(ConfigurationError, match="GITLAB_BASE_URL") as caught:
        Settings.from_env(env)
    assert settings.token.get_secret_value() not in str(caught.value)
    assert "password" not in str(caught.value)
    assert "private=value" not in str(caught.value)


@pytest.mark.parametrize("timeout", ["0", "-1", "nan", "inf", "-inf", "invalid", ""])
def test_timeout_must_be_positive_and_finite(settings: Settings, timeout: str) -> None:
    with pytest.raises(ConfigurationError, match="GITLAB_TIMEOUT_SECONDS"):
        Settings.from_env(environment(settings) | {"GITLAB_TIMEOUT_SECONDS": timeout})


@pytest.mark.parametrize("token", ["", " ", "contains space", "\r\n", "non-ascii-ø"])
def test_invalid_token_does_not_expose_input(settings: Settings, token: str) -> None:
    with pytest.raises(ConfigurationError) as caught:
        Settings.from_env(environment(settings) | {"GITLAB_TOKEN": token})
    assert str(caught.value) == "Konfigurasi environment tidak valid: GITLAB_TOKEN."


def test_missing_environment_is_safe() -> None:
    with pytest.raises(ConfigurationError) as caught:
        Settings.from_env({})
    assert str(caught.value) == "Konfigurasi environment tidak valid: GITLAB_BASE_URL, GITLAB_TOKEN."


def test_custom_environment_and_prefix(settings: Settings) -> None:
    result = Settings.from_env(environment(settings) | {
        "GITLAB_BASE_URL": "https://gitlab.example.test:8443/nested/gitlab/",
        "GITLAB_TIMEOUT_SECONDS": "2.5", "LOG_LEVEL": "DEBUG",
    })
    assert result.base_url == "https://gitlab.example.test:8443/nested/gitlab"
    assert result.timeout_seconds == 2.5
    assert result.log_level == "DEBUG"


def test_invalid_log_level(settings: Settings) -> None:
    with pytest.raises(ConfigurationError, match="LOG_LEVEL"):
        Settings.from_env(environment(settings) | {"LOG_LEVEL": "VERBOSE"})


def test_http_requires_explicit_opt_in(settings: Settings) -> None:
    env = environment(settings) | {"GITLAB_BASE_URL": "http://gitlab.example.test/prefix"}
    with pytest.raises(ConfigurationError, match="GITLAB_BASE_URL"):
        Settings.from_env(env)
    result = Settings.from_env(env | {"GITLAB_ALLOW_HTTP": "true"})
    assert result.allow_http is True
    assert result.base_url == "http://gitlab.example.test/prefix"


@pytest.mark.parametrize("url", ["ftp://gitlab.example.test", "http://user:password@gitlab.example.test", "http://gitlab.example.test?private=value"])
def test_http_opt_in_preserves_other_url_restrictions(settings: Settings, url: str) -> None:
    with pytest.raises(ConfigurationError, match="GITLAB_BASE_URL"):
        Settings.from_env(environment(settings) | {"GITLAB_BASE_URL": url, "GITLAB_ALLOW_HTTP": "true"})


def test_invalid_http_opt_in_is_safe(settings: Settings) -> None:
    with pytest.raises(ConfigurationError, match="GITLAB_ALLOW_HTTP"):
        Settings.from_env(environment(settings) | {"GITLAB_ALLOW_HTTP": "invalid"})


def test_logs_use_stderr_and_redact_traceback(settings: Settings, monkeypatch, capsys) -> None:
    monkeypatch.setenv("GITLAB_TOKEN", settings.token.get_secret_value())
    monkeypatch.setenv("LOG_LEVEL", "DEBUG")
    root = logging.getLogger()
    old_handlers, old_level = root.handlers[:], root.level
    try:
        configure_logging()
        try:
            raise ValueError(settings.token.get_secret_value())
        except ValueError:
            logging.getLogger("gitlab_task_mcp.test").exception("Credential: %s", settings.token.get_secret_value())
        captured = capsys.readouterr()
        assert captured.out == ""
        assert "[REDACTED]" in captured.err
        assert settings.token.get_secret_value() not in captured.err
        assert logging.getLogger("httpcore").level == logging.WARNING
    finally:
        for handler in root.handlers:
            handler.close()
        root.handlers = old_handlers
        root.setLevel(old_level)
