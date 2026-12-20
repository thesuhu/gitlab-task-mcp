import asyncio
import logging
from pathlib import Path
import sys

import httpx
from mcp import Client
from mcp.client.stdio import StdioServerParameters
import pytest

from gitlab_task_mcp.config import Settings
from gitlab_task_mcp.server import create_server

PRODUCTION_TOOLS = {
    "check_connection", "list_projects", "get_project", "list_issues", "get_issue",
    "list_labels", "list_milestones", "list_project_members",
    "create_issue", "update_issue", "delete_issue",
    "preview_checklist_import", "import_checklist",
    "get_progress",
}


@pytest.mark.parametrize("mode", ["auto", "legacy"])
def test_discovery_and_production_tool(settings: Settings, mode: str) -> None:
    async def scenario() -> None:
        server = create_server(settings, transport=httpx.MockTransport(lambda _: httpx.Response(
            200, json={"id": 7, "username": "synthetic", "name": "Synthetic User"}
        )))
        async with Client(server, mode=mode) as client:
            tools = (await client.list_tools()).tools
            assert {tool.name for tool in tools} == PRODUCTION_TOOLS
            assert all(tool.annotations.read_only_hint and not tool.annotations.destructive_hint for tool in tools if tool.name not in {"create_issue", "update_issue", "delete_issue", "import_checklist"})
            writes = {tool.name: tool for tool in tools if tool.name in {"create_issue", "update_issue", "delete_issue"}}
            assert not writes['create_issue'].annotations.read_only_hint
            assert not writes['create_issue'].annotations.idempotent_hint
            assert not writes['update_issue'].annotations.read_only_hint
            assert writes['update_issue'].annotations.destructive_hint
            assert not writes['delete_issue'].annotations.read_only_hint
            assert writes['delete_issue'].annotations.destructive_hint
            assert writes['delete_issue'].annotations.idempotent_hint
            importer = next(tool for tool in tools if tool.name == 'import_checklist')
            assert not importer.annotations.read_only_hint and not importer.annotations.idempotent_hint
            assert all(tool.output_schema is not None for tool in tools)
            tool = next(tool for tool in tools if tool.name == "check_connection")
            assert tool.input_schema.get("properties", {}) == {}
            assert tool.output_schema is not None
            assert tool.annotations.read_only_hint is True
            assert tool.annotations.destructive_hint is False
            assert tool.annotations.idempotent_hint is True
            result = await client.call_tool("check_connection", {})
            assert result.is_error is False
            assert result.structured_content["authenticated"] is True
            assert result.structured_content["user"]["id"] == 7
            assert settings.token.get_secret_value() not in result.model_dump_json()

    asyncio.run(scenario())


def test_unexpected_exception_is_sanitized(settings: Settings, caplog) -> None:
    def handler(request):
        raise RuntimeError(settings.token.get_secret_value())

    async def scenario():
        async with Client(create_server(settings, transport=httpx.MockTransport(handler))) as client:
            await client.list_tools()
            return await client.call_tool("check_connection", {})

    with caplog.at_level(logging.WARNING):
        result = asyncio.run(scenario())
    assert result.structured_content["error"]["code"] == "INTERNAL_ERROR"
    assert result.is_error is True
    assert settings.token.get_secret_value() not in result.model_dump_json() + caplog.text


@pytest.mark.parametrize("mode", ["auto", "legacy"])
@pytest.mark.parametrize("entrypoint", ["module", "console"])
def test_real_stdio_entrypoints_without_credentials(tmp_path: Path, mode: str, entrypoint: str) -> None:
    # Child process memakai environment kosong, tidak mengakses GitLab atau secret lokal.
    command = sys.executable if entrypoint == "module" else str(Path(sys.executable).parent / "gitlab-task-mcp")
    params = StdioServerParameters(
        command=command, args=["-m", "gitlab_task_mcp"] if entrypoint == "module" else [],
        cwd=tmp_path,
        env={"GITLAB_BASE_URL": "", "GITLAB_TOKEN": "", "LOG_LEVEL": "INFO"},
    )

    async def scenario():
        async with Client(params, mode=mode, read_timeout_seconds=10) as client:
            assert {tool.name for tool in (await client.list_tools()).tools} == PRODUCTION_TOOLS
            result = await client.call_tool("check_connection", {})
            assert result.structured_content["authenticated"] is False
            assert result.structured_content["error"]["code"] == "CONFIG_ERROR"
            assert result.is_error is True

    asyncio.run(scenario())


@pytest.mark.parametrize("mode", ["auto", "legacy"])
def test_real_stdio_success_with_mock_api(settings: Settings, tmp_path: Path, mode: str) -> None:
    # Harness pengujian saja: tool produksi dan protokol stdio tetap yang asli.
    program = """
import httpx
from gitlab_task_mcp.config import Settings, configure_logging
from gitlab_task_mcp.server import create_server
def handler(request):
    assert request.method == 'GET'
    assert request.url.path == '/prefix/api/v4/user'
    return httpx.Response(200, json={'id': 9, 'username': 'synthetic', 'name': 'Synthetic User'})
server = create_server(Settings.from_env(), transport=httpx.MockTransport(handler))
configure_logging()
server.run(transport='stdio')
"""
    params = StdioServerParameters(
        command=sys.executable, args=["-c", program], cwd=tmp_path,
        env={"GITLAB_BASE_URL": settings.base_url, "GITLAB_TOKEN": settings.token.get_secret_value()},
    )

    async def scenario():
        async with Client(params, mode=mode, read_timeout_seconds=10) as client:
            await client.list_tools()
            result = await client.call_tool("check_connection", {})
            assert result.structured_content["authenticated"] is True
            assert result.structured_content["user"]["id"] == 9
            assert settings.token.get_secret_value() not in result.model_dump_json()

    asyncio.run(scenario())
