import asyncio
from copy import deepcopy
import logging
from urllib.parse import quote

import httpx
import pytest

from gitlab_task_mcp.gitlab_client import GitLabClient, GitLabError
from gitlab_task_mcp.issues import IssueService
from test_write_tools import invoke, issue, project


class DeleteAPI:
    """Two independent projects with controllable DELETE and read-back responses."""

    def __init__(self):
        self.records = {(11, 7): issue(), (22, 7): issue(22)}
        self.requests = []
        self.deletes = []
        self.apply = True
        self.status = 204
        self.fault = None
        self.before_project = None
        self.before_issue = None
        self.after_project = None
        self.after_issue = None

    def __call__(self, request):
        self.requests.append(request)
        raw = request.url.raw_path.decode().split('?')[0].split('/api/v4/')[1]
        for number in (11, 22):
            if raw in (f'projects/{number}', 'projects/' + quote(project(number)['path_with_namespace'], safe='')):
                assert request.method == 'GET'
                response = self.after_project if self.deletes else self.before_project
                return response if response is not None else httpx.Response(200, json=project(number))
        parts = raw.split('/')
        assert len(parts) == 4 and parts[0] == 'projects' and parts[2] == 'issues'
        key = int(parts[1]), int(parts[3])
        if request.method == 'GET':
            response = self.after_issue if self.deletes else self.before_issue
            if response is not None:
                return response
            record = self.records.get(key)
            return httpx.Response(200, json=deepcopy(record)) if record else httpx.Response(404)
        assert request.method == 'DELETE'
        assert not request.content and not request.url.query
        self.deletes.append(key)
        if self.apply:
            self.records.pop(key, None)
        if self.fault:
            raise self.fault
        return httpx.Response(self.status, headers={'Retry-After': '30', 'Location': 'https://other.example.test/'})


def delete(settings, api, **arguments):
    return invoke(settings, api, 'delete_issue', {'project': 11, 'issue_iid': 7, 'confirmed': True} | arguments)


@pytest.mark.parametrize('confirmed', [False, None])
def test_confirmation_required_before_any_request(settings, confirmed):
    api = DeleteAPI()
    args = {'project': 11, 'issue_iid': 7}
    if confirmed is not None:
        args['confirmed'] = confirmed
    result = invoke(settings, api, 'delete_issue', args)
    assert result.is_error
    assert result.structured_content['error']['code'] == 'CONFIRMATION_REQUIRED'
    assert not result.structured_content['write_attempted']
    assert not api.requests


def test_service_also_requires_confirmation(settings):
    api = DeleteAPI()

    async def scenario():
        async with GitLabClient(settings, transport=httpx.MockTransport(api)) as client:
            with pytest.raises(GitLabError) as exc:
                await IssueService(client).delete_issue(11, 7, False)
            assert exc.value.detail.code == 'CONFIRMATION_REQUIRED'

    asyncio.run(scenario())
    assert not api.requests


@pytest.mark.parametrize('arguments', [
    {'project': 0}, {'project': True}, {'project': 'project'},
    {'project': 'https://gitlab.example.test/team/project'}, {'project': '../project'},
    {'project': 'team%2Fproject'}, {'project': 'team//project'},
    {'issue_iid': 0}, {'issue_iid': -1}, {'issue_iid': True}, {'issue_iid': 1.5},
    {'issue_iid': '7'}, {'confirmed': 'true'}, {'confirmed': 1}, {'confirmed': None},
])
def test_invalid_input_never_reaches_gitlab(settings, arguments):
    api = DeleteAPI()
    result = delete(settings, api, **arguments)
    assert result.is_error
    assert not api.requests


@pytest.mark.parametrize('mode', ['auto', 'legacy'])
@pytest.mark.parametrize('state', ['opened', 'closed'])
def test_delete_is_verified_and_isolated_to_target(settings, mode, state):
    api = DeleteAPI()
    api.records[(22, 7)]['state'] = state
    untouched = deepcopy(api.records[(11, 7)])
    result = invoke(settings, api, 'delete_issue', {
        'project': 'team/project-22', 'issue_iid': 7, 'confirmed': True,
    }, mode)
    data = result.structured_content
    assert not result.is_error and data['error'] is None
    assert data['outcome'] == 'deleted' and data['verified'] and data['issue_absent']
    assert data['write_attempted'] and not data['reconciled']
    assert data['project']['id'] == 22 and data['issue_iid'] == 7
    assert api.deletes == [(22, 7)] and api.records == {(11, 7): untouched}
    assert [request.method for request in api.requests] == ['GET', 'GET', 'DELETE', 'GET', 'GET']
    assert b'team%2Fproject-22' in api.requests[0].url.raw_path
    assert all(request.url.host == 'gitlab.example.test' for request in api.requests)
    assert all(request.headers['PRIVATE-TOKEN'] == settings.token.get_secret_value() for request in api.requests)
    assert settings.token.get_secret_value() not in result.model_dump_json()


def test_configured_gitlab_com_and_repeated_delete(settings):
    settings = settings.model_copy(update={'base_url': 'https://gitlab.com'})
    api = DeleteAPI()
    assert delete(settings, api).structured_content['verified']
    repeated = delete(settings, api).structured_content
    assert repeated['outcome'] == 'failed' and repeated['error']['code'] == 'NOT_FOUND'
    assert not repeated['write_attempted'] and repeated['issue_absent'] is None
    assert api.deletes == [(11, 7)]
    assert all(request.url.host == 'gitlab.com' for request in api.requests)


@pytest.mark.parametrize('stage', ['project', 'issue'])
@pytest.mark.parametrize('status, code', [(401, 'AUTH_FAILED'), (403, 'FORBIDDEN'), (404, 'NOT_FOUND')])
def test_unreadable_target_is_not_deleted(settings, stage, status, code):
    api = DeleteAPI()
    setattr(api, 'before_' + stage, httpx.Response(status))
    result = delete(settings, api).structured_content
    assert result['error']['code'] == code and result['outcome'] == 'failed'
    assert not result['write_attempted'] and not api.deletes


@pytest.mark.parametrize('response', [
    httpx.Response(200, json=issue(22)), httpx.Response(200, json=issue(iid=8)),
    httpx.Response(200, json={'iid': 7}), httpx.Response(200, text='not JSON'),
])
def test_invalid_issue_snapshot_blocks_delete(settings, response):
    api = DeleteAPI()
    api.before_issue = response
    result = delete(settings, api).structured_content
    assert result['error']['code'] == 'INVALID_RESPONSE'
    assert not result['write_attempted'] and not api.deletes


@pytest.mark.parametrize('status, code', [
    (401, 'AUTH_FAILED'), (403, 'FORBIDDEN'), (409, 'CONFLICT'),
    (422, 'INVALID_INPUT'), (429, 'RATE_LIMITED'),
])
def test_rejected_delete_is_not_retried(settings, status, code):
    api = DeleteAPI()
    api.apply = False
    api.status = status
    result = delete(settings, api).structured_content
    assert result['outcome'] == 'failed' and result['error']['code'] == code
    assert result['write_attempted'] and not result['verified']
    assert result['issue_absent'] is None and not result['reconciled']
    assert api.deletes == [(11, 7)] and len(api.requests) == 3
    if status == 429:
        assert result['error']['retry_after_seconds'] == 30


@pytest.mark.parametrize('status', [200, 202, 301, 302, 404, 408, 500, 502, 503])
@pytest.mark.parametrize('applied', [False, True])
def test_unacknowledged_delete_stays_unknown_after_read_only_reconciliation(settings, status, applied):
    api = DeleteAPI()
    api.status, api.apply = status, applied
    result = delete(settings, api).structured_content
    assert result['outcome'] == 'unknown' and result['error']['code'] == 'UNKNOWN_OUTCOME'
    assert result['reconciled'] and not result['verified']
    assert result['issue_absent'] is applied and api.deletes == [(11, 7)]
    assert all(request.url.host == 'gitlab.example.test' for request in api.requests)
    assert all(request.method == 'GET' for request in api.requests[3:])


@pytest.mark.parametrize('fault', [httpx.ReadTimeout, httpx.ConnectError, RuntimeError])
@pytest.mark.parametrize('applied', [False, True])
def test_lost_response_is_sanitized_and_never_retried(settings, caplog, fault, applied):
    api = DeleteAPI()
    api.apply = applied
    api.fault = fault(settings.token.get_secret_value())
    with caplog.at_level(logging.WARNING):
        result = delete(settings, api)
    data = result.structured_content
    assert result.is_error and data['outcome'] == 'unknown'
    assert data['reconciled'] and data['issue_absent'] is applied and not data['verified']
    assert api.deletes == [(11, 7)]
    assert settings.token.get_secret_value() not in result.model_dump_json() + caplog.text


def test_success_response_with_visible_issue_is_partial(settings):
    api = DeleteAPI()
    api.apply = False
    result = delete(settings, api).structured_content
    assert result['outcome'] == 'partial' and result['error']['code'] == 'PARTIAL'
    assert not result['issue_absent'] and not result['verified'] and not result['reconciled']
    assert api.deletes == [(11, 7)]


@pytest.mark.parametrize('stage, response', [
    ('issue', httpx.Response(403)), ('issue', httpx.Response(200, text='not JSON')),
    ('issue', httpx.Response(200, json=issue(22))),
    ('issue', httpx.Response(429, headers={'Retry-After': '30'})),
    ('project', httpx.Response(403)), ('project', httpx.Response(404)),
    ('project', httpx.Response(200, json=project(22))),
    ('project', httpx.Response(200, json=project(11) | {'path_with_namespace': 'other/path'})),
])
def test_inconclusive_read_back_never_claims_deletion(settings, stage, response):
    api = DeleteAPI()
    setattr(api, 'after_' + stage, response)
    result = delete(settings, api).structured_content
    assert result['outcome'] == 'unknown' and result['error']['code'] == 'UNKNOWN_OUTCOME'
    assert not result['verified'] and result['issue_absent'] is None
    assert api.deletes == [(11, 7)]
    if response.status_code == 429:
        assert result['error']['retry_after_seconds'] == 30


def test_secret_in_preflight_response_is_not_exposed_or_deleted(settings):
    api = DeleteAPI()
    api.records[(11, 7)]['description'] = settings.token.get_secret_value()
    result = delete(settings, api)
    assert result.structured_content['error']['code'] == 'INVALID_RESPONSE'
    assert settings.token.get_secret_value() not in result.model_dump_json()
    assert not api.deletes


def test_wrong_project_identity_blocks_delete(settings):
    api = DeleteAPI()
    api.before_project = httpx.Response(200, json=project(22))
    result = delete(settings, api).structured_content
    assert result['error']['code'] == 'INVALID_RESPONSE'
    assert not result['write_attempted'] and not api.deletes


def test_timeout_during_verification_stays_unknown(settings):
    api = DeleteAPI()
    reads = []

    def handler(request):
        if api.deletes and request.url.path.endswith('/issues/7'):
            reads.append(request)
            raise httpx.ReadTimeout('synthetic read-back timeout', request=request)
        return api(request)

    result = delete(settings, handler).structured_content
    assert result['outcome'] == 'unknown' and result['error']['code'] == 'UNKNOWN_OUTCOME'
    assert not result['verified'] and result['issue_absent'] is None
    assert len(reads) == 3 and api.deletes == [(11, 7)]


@pytest.mark.parametrize('confirmed', [False, True])
def test_missing_configuration_is_safe(monkeypatch, confirmed):
    from mcp import Client
    from gitlab_task_mcp.server import create_server

    monkeypatch.delenv('GITLAB_BASE_URL', raising=False)
    monkeypatch.delenv('GITLAB_TOKEN', raising=False)

    async def scenario():
        async with Client(create_server()) as client:
            await client.list_tools()
            return await client.call_tool('delete_issue', {'project': 11, 'issue_iid': 7, 'confirmed': confirmed})

    data = asyncio.run(scenario()).structured_content
    assert data['error']['code'] == ('CONFIG_ERROR' if confirmed else 'CONFIRMATION_REQUIRED')
    assert not data['write_attempted'] and data['outcome'] == 'failed'
