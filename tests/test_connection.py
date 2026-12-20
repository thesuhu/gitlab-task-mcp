import asyncio
import ssl

import httpx
import pytest

from gitlab_task_mcp.config import Settings
from gitlab_task_mcp.gitlab_client import check_connection


def run(settings: Settings, handler):
    return asyncio.run(check_connection(settings, transport=httpx.MockTransport(handler)))


def test_connection_uses_configured_instance_prefix_and_limited_account(settings: Settings) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.method == "GET"
        assert str(request.url) == "https://gitlab.example.test/prefix/api/v4/user"
        assert request.headers["PRIVATE-TOKEN"] == settings.token.get_secret_value()
        assert request.extensions["timeout"] == {key: 30 for key in ("connect", "read", "write", "pool")}
        return httpx.Response(200, json={
            "id": 42, "username": "synthetic-user", "name": "Synthetic User",
            "email": "private@example.test", "is_admin": True,
            "private_token": settings.token.get_secret_value(),
        })

    result = run(settings, handler)
    assert result.model_dump() == {
        "authenticated": True, "user": {"id": 42, "username": "synthetic-user", "name": "Synthetic User"},
        "error": None,
    }
    assert settings.token.get_secret_value() not in result.model_dump_json()


@pytest.mark.parametrize("status, code", [
    (401, "AUTH_FAILED"), (403, "FORBIDDEN"), (404, "NOT_FOUND"),
    (429, "RATE_LIMITED"), (500, "GITLAB_ERROR"), (503, "GITLAB_ERROR"),
    (204, "GITLAB_ERROR"), (201, "GITLAB_ERROR"),
])
def test_status_errors_never_echo_response(settings: Settings, status: int, code: str) -> None:
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(status, text=settings.token.get_secret_value(), headers={"Retry-After": "30"})

    result = run(settings, handler)
    assert not result.authenticated
    assert result.user is None
    assert result.error.code == code
    assert len(calls) == 1
    assert settings.token.get_secret_value() not in result.model_dump_json()


@pytest.mark.parametrize("status", [301, 302, 303, 307, 308])
@pytest.mark.parametrize("location", ["https://other.example.test/user", "/login"])
def test_redirects_are_never_followed(settings: Settings, status: int, location: str) -> None:
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(status, headers={"Location": location})

    assert run(settings, handler).error.code == "REDIRECT_REFUSED"
    assert len(calls) == 1


@pytest.mark.parametrize("exception, code", [
    (httpx.ConnectTimeout, "TIMEOUT"), (httpx.ReadTimeout, "TIMEOUT"),
    (httpx.WriteTimeout, "TIMEOUT"), (httpx.PoolTimeout, "TIMEOUT"),
    (httpx.ConnectError, "CONNECTION_FAILED"), (httpx.RemoteProtocolError, "CONNECTION_FAILED"),
])
def test_transport_errors_are_safe(settings: Settings, exception, code: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise exception(settings.token.get_secret_value(), request=request)

    result = run(settings, handler)
    assert result.error.code == code
    assert settings.token.get_secret_value() not in result.model_dump_json()


@pytest.mark.parametrize("payload", [
    {}, [], None, {"id": 0, "username": "u", "name": "User"},
    {"id": True, "username": "u", "name": "User"},
    {"id": 1, "username": "", "name": "User"},
    {"id": 1, "username": "u"},
])
def test_invalid_account_responses(settings: Settings, payload) -> None:
    assert run(settings, lambda _: httpx.Response(200, json=payload)).error.code == "INVALID_RESPONSE"


def test_html_response_is_invalid(settings: Settings) -> None:
    assert run(settings, lambda _: httpx.Response(200, text="<html>login</html>")).error.code == "INVALID_RESPONSE"


def test_credential_echo_in_account_is_refused(settings: Settings) -> None:
    result = run(settings, lambda _: httpx.Response(200, json={
        "id": 1, "username": settings.token.get_secret_value(), "name": "User",
    }))
    assert result.error.code == "INVALID_RESPONSE"
    assert settings.token.get_secret_value() not in result.model_dump_json()


def test_tls_verification_and_custom_timeout(settings: Settings, monkeypatch) -> None:
    original_client = httpx.AsyncClient
    observed = {}

    def client_factory(**kwargs):
        observed.update(kwargs)
        return original_client(**kwargs)

    monkeypatch.setattr(httpx, "AsyncClient", client_factory)
    custom = settings.model_copy(update={"timeout_seconds": 1.5})
    run(custom, lambda _: httpx.Response(401))
    assert observed["verify"] is True
    assert observed["follow_redirects"] is False
    assert observed["timeout"].read == 1.5


def test_tls_failure_is_safe(settings: Settings) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        try:
            raise ssl.SSLCertVerificationError("untrusted certificate")
        except ssl.SSLCertVerificationError as exc:
            raise httpx.ConnectError(settings.token.get_secret_value(), request=request) from exc

    assert run(settings, handler).error.code == "CONNECTION_FAILED"


def test_http_opt_in_stays_on_configured_instance(settings: Settings) -> None:
    config = Settings(
        allow_http=True, base_url="http://gitlab.example.test/prefix", token=settings.token,
    )
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        assert str(request.url) == "http://gitlab.example.test/prefix/api/v4/user"
        assert request.method == "GET"
        return httpx.Response(302, headers={"Location": "http://other.example.test/user"})

    assert run(config, handler).error.code == "REDIRECT_REFUSED"
    assert len(calls) == 1
