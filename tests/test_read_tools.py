import asyncio
from urllib.parse import quote

import httpx
from mcp import Client
import pytest

from gitlab_task_mcp.server import create_server


def project(number):
    path = {11: 'team/alpha', 22: 'team/sub/beta'}[number]
    return {'id': number, 'path_with_namespace': path, 'web_url': f'https://gitlab.example.test/{path}', 'private_token': 'ignored-extra-field'}


def issue(number, iid=7):
    return {
        'id': 9000 + number, 'iid': iid, 'project_id': number, 'title': f'Task {number}',
        'description': 'Synthetic details', 'state': 'opened',
        'web_url': f'https://gitlab.example.test/{number}/-/issues/{iid}',
        'labels': ['backend'], 'milestone': {'id': 1, 'title': 'Release', 'state': 'active'},
        'assignees': [{'id': 3, 'username': 'synthetic', 'name': 'Synthetic User', 'email': 'private@example.test'}],
        'due_date': '2027-01-01',
    }


def invoke(settings, handler, tool, arguments, mode='auto'):
    async def scenario():
        async with Client(create_server(settings, transport=httpx.MockTransport(handler)), mode=mode) as client:
            await client.list_tools()
            return await client.call_tool(tool, arguments)
    return asyncio.run(scenario())


def api_handler(request):
    assert request.method == 'GET'
    path = request.url.raw_path.decode().split('?')[0].removeprefix('/prefix/api/v4/')
    if path == 'projects':
        assert request.url.params['membership'] == 'true'
        return httpx.Response(200, json=[project(11), project(22)])
    for number in (11, 22):
        if path in (f'projects/{number}', 'projects/' + quote(project(number)['path_with_namespace'], safe='')):
            return httpx.Response(200, json=project(number))
        if path == f'projects/{number}/issues':
            assert request.url.params['scope'] == 'all'
            return httpx.Response(200, json=[issue(number)])
        if path == f'projects/{number}/issues/7':
            return httpx.Response(200, json=issue(number))
        if path == f'projects/{number}/labels':
            return httpx.Response(200, json=[{'id': number, 'name': 'backend', 'color': '#112233'}])
        if path == f'projects/{number}/milestones':
            return httpx.Response(200, json=[{'id': number, 'title': 'Release', 'state': 'active'}])
        if path == f'projects/{number}/members/all':
            return httpx.Response(200, json=[{'id': number, 'username': f'user{number}', 'name': 'Synthetic', 'email': 'private@example.test', 'is_admin': True}])
    return httpx.Response(404)


@pytest.mark.parametrize('mode', ['auto', 'legacy'])
def test_all_read_tools_switch_two_projects_without_global_state(settings, mode):
    requests = []

    def handler(request):
        requests.append(request)
        return api_handler(request)

    async def scenario():
        async with Client(create_server(settings, transport=httpx.MockTransport(handler)), mode=mode) as client:
            await client.list_tools()
            listed = await client.call_tool('list_projects', {'per_page': 100})
            assert not listed.is_error
            assert {item['id'] for item in listed.structured_content['items']} == {11, 22}
            for number in (11, 22, 11):
                ref = project(number)['path_with_namespace'] if number == 22 else number
                resolved = await client.call_tool('get_project', {'project': ref})
                assert resolved.structured_content['project']['id'] == number
                for tool in ('list_issues', 'get_issue', 'list_labels', 'list_milestones', 'list_project_members'):
                    args = {'project': ref} | ({'issue_iid': 7} if tool == 'get_issue' else {})
                    result = await client.call_tool(tool, args)
                    assert not result.is_error, tool
                    data = result.structured_content
                    assert data['project']['id'] == number
                    if tool in ('list_issues', 'get_issue'):
                        record = data['issue'] if tool == 'get_issue' else data['items'][0]
                        assert record['project_id'] == number and record['iid'] == 7
                        assert record['due_date'] == '2027-01-01'
                        assert set(record['assignees'][0]) == {'id', 'username', 'name'}
                    if tool == 'list_project_members':
                        assert set(data['items'][0]) == {'id', 'username', 'name'}
                        assert data['complete'] is True
                    assert 'private@example.test' not in result.model_dump_json()
                    assert settings.token.get_secret_value() not in result.model_dump_json()
    asyncio.run(scenario())
    assert any(b'team%2Fsub%2Fbeta' in request.url.raw_path for request in requests)
    assert all(request.method == 'GET' for request in requests)


def test_issue_filters_and_pagination_are_sent_exactly(settings):
    def handler(request):
        if request.url.path.endswith('/projects/11/issues'):
            assert dict(request.url.params) == {
                'scope': 'all', 'state': 'closed', 'labels': 'backend,ready',
                'milestone': 'Release 1', 'search': 'specific task', 'page': '2', 'per_page': '5',
            }
            return httpx.Response(200, json=[], headers={'X-Next-Page': '', 'X-Total': '5', 'X-Total-Pages': '1'})
        return api_handler(request)
    result = invoke(settings, handler, 'list_issues', {
        'project': 11, 'state': 'closed', 'labels': ['backend', 'ready'],
        'milestone': 'Release 1', 'search': 'specific task', 'page': 2, 'per_page': 5,
    })
    assert not result.is_error
    assert result.structured_content['pagination']['page'] == 2
    assert result.structured_content['complete'] is False


def test_project_search_and_numeric_string_id(settings):
    def handler(request):
        if request.url.path.endswith('/projects'):
            assert request.url.params['search'] == 'alpha'
            assert request.url.params['membership'] == 'true'
            return httpx.Response(200, json=[project(11)])
        assert request.url.path.endswith('/projects/11')
        return api_handler(request)
    result = invoke(settings, handler, 'list_projects', {'search': 'alpha'})
    assert result.structured_content['items'][0]['id'] == 11
    result = invoke(settings, handler, 'get_project', {'project': '11'})
    assert result.structured_content['project']['id'] == 11


@pytest.mark.parametrize('value', [0, -1, True, False, 1.5, '', '0', '-1', 'short-name', '/team/alpha', 'team/alpha/', 'team//alpha', 'team/../alpha', 'team/./alpha', 'https://gitlab.example.test/team/alpha', 'team%2Falpha', 'team/alpha?x=1', 'team/alpha#fragment', 'team/alpha\n'])
def test_invalid_project_is_rejected_before_http(settings, value):
    calls = []
    result = invoke(settings, lambda request: calls.append(request), 'get_project', {'project': value})
    assert result.is_error
    assert calls == []


@pytest.mark.parametrize('tool, arguments', [
    ('get_project', {}), ('get_issue', {'project': 11, 'issue_iid': 0}),
    ('get_issue', {'project': 11, 'issue_iid': True}),
    ('get_issue', {'project': 11, 'issue_iid': 1.5}),
    ('list_projects', {'page': 0}), ('list_projects', {'per_page': 101}),
    ('list_projects', {'per_page': True}), ('list_projects', {'search': ' '}),
    ('list_issues', {'project': 11, 'state': 'done'}),
    ('list_issues', {'project': 11, 'milestone': 1}),
    ('list_issues', {'project': 11, 'milestone': ''}),
    ('list_issues', {'project': 11, 'labels': ['']}),
    ('list_issues', {'project': 11, 'labels': ['backend,ready']}),
    ('list_issues', {'project': 11, 'labels': ['Any', 'backend']}),
    ('list_issues', {'project': 11, 'labels': 'backend'}),
    ('list_issues', {'project': 11, 'labels': [True]}),
    ('list_labels', {}), ('list_milestones', {}), ('list_project_members', {}),
])
def test_invalid_arguments_never_request_gitlab(settings, tool, arguments):
    calls = []
    result = invoke(settings, lambda request: calls.append(request), tool, arguments)
    assert result.is_error
    assert calls == []


@pytest.mark.parametrize('tool, status, code', [
    ('get_project', 401, 'AUTH_FAILED'), ('get_project', 403, 'FORBIDDEN'),
    ('get_issue', 404, 'NOT_FOUND'), ('list_issues', 403, 'FORBIDDEN'),
    ('list_labels', 404, 'NOT_FOUND'), ('list_milestones', 403, 'FORBIDDEN'),
    ('list_project_members', 403, 'FORBIDDEN'),
])
def test_access_failure_is_structured_and_does_not_echo_response(settings, tool, status, code):
    def handler(request):
        if tool != 'get_project' and request.url.path.endswith('/projects/11'):
            return api_handler(request)
        return httpx.Response(status, text=settings.token.get_secret_value())
    result = invoke(settings, handler, tool, {'project': 11} | ({'issue_iid': 7} if tool == 'get_issue' else {}))
    assert result.is_error
    assert result.structured_content['error']['code'] == code
    assert settings.token.get_secret_value() not in result.model_dump_json()
    if tool != 'get_project':
        assert result.structured_content['project']['id'] == 11


@pytest.mark.parametrize('tool, changed', [
    ('get_project', {'id': 22}), ('get_issue', {'project_id': 22}),
    ('get_issue', {'iid': 99}), ('list_issues', {'project_id': 22}),
])
def test_wrong_project_or_iid_response_is_not_forwarded(settings, tool, changed):
    def handler(request):
        if tool == 'get_project':
            return httpx.Response(200, json=project(11) | changed)
        if request.url.path.endswith('/projects/11'):
            return api_handler(request)
        data = issue(11) | changed
        return httpx.Response(200, json=[data] if tool == 'list_issues' else data)
    result = invoke(settings, handler, tool, {'project': 11} | ({'issue_iid': 7} if tool == 'get_issue' else {}))
    assert result.is_error
    assert result.structured_content['error']['code'] == 'INVALID_RESPONSE'
    assert not result.structured_content.get('issue') and not result.structured_content.get('items')


@pytest.mark.parametrize('tool, resource, payload', [
    ('list_labels', 'labels', lambda n: {'id': n, 'name': f'label{n}', 'color': '#112233'}),
    ('list_milestones', 'milestones', lambda n: {'id': n, 'title': f'Release {n}', 'state': 'active'}),
    ('list_project_members', 'members/all', lambda n: {'id': n, 'username': f'user{n}', 'name': 'Synthetic'}),
])
@pytest.mark.parametrize('partial', [False, True])
def test_metadata_fetches_all_pages_and_reports_partial_failure(settings, tool, resource, payload, partial):
    pages = []

    def handler(request):
        if request.url.path.endswith('/projects/11'):
            return api_handler(request)
        assert request.url.path.endswith('/' + resource)
        number = int(request.url.params['page'])
        pages.append(number)
        if number == 2 and partial:
            return httpx.Response(403)
        return httpx.Response(200, json=[payload(number)], headers={'X-Next-Page': '2' if number == 1 else ''})

    result = invoke(settings, handler, tool, {'project': 11})
    data = result.structured_content
    assert pages == [1, 2]
    assert data['complete'] is (not partial)
    assert result.is_error is partial
    assert [item['id'] for item in data['items']] == ([1] if partial else [1, 2])
    assert data['project']['id'] == 11
    if partial:
        assert data['error']['code'] == 'FORBIDDEN'
        assert data['pagination']['next_page'] == 2


def test_credential_echo_is_blocked_after_projection(settings):
    result = invoke(settings, lambda _: httpx.Response(200, json=project(11) | {'path_with_namespace': settings.token.get_secret_value()}),
                    'get_project', {'project': 11})
    assert result.is_error
    assert result.structured_content['error']['code'] == 'INVALID_RESPONSE'
    assert settings.token.get_secret_value() not in result.model_dump_json()
