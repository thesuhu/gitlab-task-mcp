"""Exercise all 14 production tools against synthetic GitLab responses."""

import asyncio
from pathlib import Path
import sys

import httpx
from mcp import Client
from mcp.client.stdio import StdioServerParameters
import pytest

from gitlab_task_mcp.server import create_server
from test_checklist_import import ImportAPI, SIMPLE
from test_server import PRODUCTION_TOOLS


class AcceptanceAPI(ImportAPI):
    def __call__(self, request):
        path = request.url.path.removeprefix('/prefix/api/v4/')
        if request.method == 'DELETE':
            self.requests.append(request)
            parts = path.split('/')
            assert len(parts) == 4 and parts[0] == 'projects' and parts[2] == 'issues'
            assert not request.content
            removed = self.issues.pop((int(parts[1]), int(parts[3])), None)
            return httpx.Response(204 if removed else 404)
        if request.method == 'GET':
            if path == 'user' or path.endswith('/members/all'):
                account = {'id': 3, 'username': 'synthetic', 'name': 'Synthetic User'}
                return httpx.Response(200, json=account if path == 'user' else [account])
            if path == 'projects':
                assert request.url.params['membership'] == 'true'
                return httpx.Response(200, json=[self.project(11), self.project(22)])
        return super().__call__(request)


@pytest.mark.parametrize('mode', ['auto', 'legacy'])
@pytest.mark.parametrize('transport', ['memory', 'stdio'])
def test_all_fourteen_tools_complete_mvp_workflow(settings, tmp_path, mode, transport):
    if transport == 'memory':
        server = create_server(settings, transport=httpx.MockTransport(AcceptanceAPI()))
    else:
        # Hanya proses test: production server yang sama, transport HTTP mock.
        program = (
            'import sys; sys.path.insert(0, sys.argv[1]); '
            'import httpx; from test_acceptance import AcceptanceAPI; '
            'from gitlab_task_mcp.config import Settings, configure_logging; '
            'from gitlab_task_mcp.server import create_server; '
            'configure_logging(); '
            'create_server(Settings.from_env(), transport=httpx.MockTransport(AcceptanceAPI())).run(transport="stdio")'
        )
        server = StdioServerParameters(
            command=sys.executable, args=['-c', program, str(Path(__file__).parent)], cwd=tmp_path,
            env={'GITLAB_BASE_URL': settings.base_url,
                 'GITLAB_TOKEN': settings.token.get_secret_value(), 'LOG_LEVEL': 'INFO'},
        )

    async def scenario():
        called = set()
        async with Client(server, mode=mode, read_timeout_seconds=20) as client:
            assert {tool.name for tool in (await client.list_tools()).tools} == PRODUCTION_TOOLS

            async def call(name, **arguments):
                called.add(name)
                result = await client.call_tool(name, arguments)
                assert not result.is_error, name
                assert settings.token.get_secret_value() not in result.model_dump_json()
                return result.structured_content

            assert (await call('check_connection'))['authenticated']
            assert {project['id'] for project in (await call('list_projects'))['items']} == {11, 22}
            assert (await call('get_project', project='team/project-11'))['project']['id'] == 11
            for name in ('list_labels', 'list_milestones', 'list_project_members'):
                result = await call(name, project=11)
                assert result['complete'] and result['items']
            assert not (await call('list_issues', project=11))['items']
            created = await call('create_issue', project=11, title='Synthetic task',
                                 description='Synthetic details', confirmed=True)
            assert created['verified'] and created['outcome'] == 'created'
            iid = created['issue_iid']
            changed = await call('update_issue', project=11, issue_iid=iid,
                                 changes={'state': 'closed'}, confirmed=True)
            assert changed['verified'] and changed['issue']['state'] == 'closed'
            assert (await call('get_issue', project=11, issue_iid=iid))['issue']['state'] == 'closed'
            preview = await call('preview_checklist_import', project=22,
                                 source_key='acceptance', markdown_content=SIMPLE)
            assert preview['complete'] and preview['opened'] == preview['closed'] == 1
            imported = await call('import_checklist', plan_id=preview['plan_id'], confirmed=True)
            assert imported['complete'] and all(item['status'] == 'created' for item in imported['items'])
            again = await call('preview_checklist_import', project=22,
                               source_key='acceptance', markdown_content=SIMPLE)
            assert all(item['action'] == 'skip' for item in again['items'])
            repeated = await call('import_checklist', plan_id=again['plan_id'], confirmed=True)
            assert repeated['complete'] and all(item['status'] == 'skipped' for item in repeated['items'])
            for project, total, closed in [(11, 1, 1), (22, 2, 1), (11, 1, 1)]:
                data = await call('get_progress', project=project)
                assert data['complete'] and data['project']['id'] == project
                assert (data['total'], data['closed']) == (total, closed)
                assert data['progress_percent'] == (100.0 if project == 11 else 50.0)
            deleted = await call('delete_issue', project=11, issue_iid=iid, confirmed=True)
            assert deleted['outcome'] == 'deleted' and deleted['verified'] and deleted['issue_absent']
            assert not (await call('list_issues', project=11))['items']
            assert (await call('get_progress', project=11))['total'] == 0
            assert (await call('get_progress', project=22))['total'] == 2
            assert called == PRODUCTION_TOOLS
    asyncio.run(scenario())
