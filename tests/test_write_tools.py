import asyncio
from copy import deepcopy
import json
from urllib.parse import quote

import httpx
from mcp import Client
import pytest

from gitlab_task_mcp.gitlab_client import GitLabClient, GitLabError
from gitlab_task_mcp.server import create_server


def project(number):
    path = f'team/project-{number}'
    return {'id': number, 'path_with_namespace': path, 'web_url': f'https://gitlab.example.test/{path}'}


def issue(number=11, iid=7):
    return {
        'iid': iid, 'project_id': number, 'title': 'Existing title', 'description': 'Existing details',
        'state': 'opened', 'labels': ['backend'],
        'milestone': {'id': 71, 'title': 'Release', 'state': 'active'},
        'assignees': [{'id': 3, 'username': 'synthetic', 'name': 'Synthetic User'}],
        'due_date': '2027-01-01', 'web_url': f'https://gitlab.example.test/{number}/-/issues/{iid}',
    }


class GitLabAPI:
    def __init__(self):
        self.records = {(11, 7): issue(), (22, 7): issue(22)}
        self.requests = []
        self.writes = []
        self.write_error = None
        self.apply_write = True
        self.write_status = None
        self.create_response = None
        self.read_error_after_write = None
        self.after_write = {}
        self.metadata_error = None
        self.known_labels = ['backend', 'review', 'Any']

    def __call__(self, request):
        self.requests.append(request)
        raw = request.url.raw_path.decode().split('?')[0].removeprefix('/prefix/api/v4/')
        for number in (11, 22):
            if raw in (f'projects/{number}', 'projects/' + quote(project(number)['path_with_namespace'], safe='')):
                assert request.method == 'GET'
                return httpx.Response(200, json=project(number))
        parts = raw.split('/')
        assert parts[0] == 'projects'
        number = int(parts[1])
        resource = '/'.join(parts[2:])
        if request.method == 'GET' and resource in ('labels', 'milestones', 'members/all'):
            if self.metadata_error:
                return httpx.Response(self.metadata_error)
            if resource == 'labels':
                data = [{'id': index + 1, 'name': name, 'color': '#112233'} for index, name in enumerate(self.known_labels)]
            elif resource == 'milestones':
                data = [{'id': 71, 'title': 'Release', 'state': 'active'}]
            else:
                data = [{'id': user_id, 'username': f'user{user_id}', 'name': 'Synthetic'} for user_id in (3, 4)]
            return httpx.Response(200, json=data)
        if request.method == 'GET':
            assert resource.startswith('issues/')
            if self.writes and self.read_error_after_write:
                return httpx.Response(self.read_error_after_write)
            record = self.records.get((number, int(parts[3])))
            return httpx.Response(200, json=deepcopy(record)) if record else httpx.Response(404)
        assert request.method in ('POST', 'PUT')
        data = json.loads(request.content)
        self.writes.append((request.method, number, data))
        iid = 8 if request.method == 'POST' else int(parts[3])
        if self.apply_write:
            if request.method == 'POST':
                self.records[(number, iid)] = issue(number, iid) | {
                    'title': '', 'description': None, 'labels': [], 'milestone': None,
                    'assignees': [], 'due_date': None,
                }
            record = self.records[(number, iid)]
            for key, value in data.items():
                if key == 'state_event':
                    record['state'] = 'closed' if value == 'close' else 'opened'
                elif key == 'labels':
                    record['labels'] = value.split(',') if value else []
                elif key == 'milestone_id':
                    record['milestone'] = {'id': value, 'title': 'Release', 'state': 'active'} if value else None
                elif key == 'assignee_ids':
                    record['assignees'] = [{'id': user_id, 'username': f'user{user_id}', 'name': 'Synthetic'} for user_id in value if user_id]
                elif key == 'due_date':
                    record[key] = value or None
                else:
                    record[key] = value
            record.update(self.after_write)
        if self.write_error:
            raise self.write_error('synthetic lost response', request=request)
        status = self.write_status or (201 if request.method == 'POST' else 200)
        if self.create_response == 'malformed' and request.method == 'POST':
            return httpx.Response(status, text='not json')
        response = self.create_response if self.create_response is not None and request.method == 'POST' else self.records.get((number, iid), {})
        return httpx.Response(status, json=deepcopy(response))


def invoke(settings, api, tool, args, mode='auto'):
    async def scenario():
        async with Client(create_server(settings, transport=httpx.MockTransport(api)), mode=mode) as client:
            await client.list_tools()
            return await client.call_tool(tool, args)
    return asyncio.run(scenario())


@pytest.mark.parametrize('tool, fields', [
    ('create_issue', {'title': 'New title'}),
    ('update_issue', {'issue_iid': 7, 'changes': {'title': 'Updated'}}),
])
@pytest.mark.parametrize('confirmed', [None, False])
def test_without_confirmation_no_request_is_sent(settings, tool, fields, confirmed):
    api = GitLabAPI()
    args = {'project': 11} | fields
    if confirmed is not None:
        args['confirmed'] = confirmed
    result = invoke(settings, api, tool, args)
    assert result.is_error
    assert result.structured_content['error']['code'] == 'CONFIRMATION_REQUIRED'
    assert result.structured_content['write_attempted'] is False
    assert api.requests == []


@pytest.mark.parametrize('mode', ['auto', 'legacy'])
def test_create_verifies_current_issue_and_existing_metadata(settings, mode):
    api = GitLabAPI()
    result = invoke(settings, api, 'create_issue', {
        'project': 'team/project-22', 'title': 'Synthetic new task', 'description': 'Full details',
        'labels': ['backend', 'review'], 'milestone_id': 71, 'assignee_ids': [3, 4],
        'due_date': '2027-02-01', 'confirmed': True,
    }, mode)
    data = result.structured_content
    assert not result.is_error
    assert data['outcome'] == 'created' and data['verified']
    assert data['project']['id'] == 22 and data['issue']['project_id'] == 22
    assert data['issue']['iid'] == data['issue_iid'] == 8
    assert len(api.writes) == 1
    assert api.writes[0] == ('POST', 22, {
        'title': 'Synthetic new task', 'description': 'Full details', 'labels': 'backend,review',
        'milestone_id': 71, 'assignee_ids': [3, 4], 'due_date': '2027-02-01',
    })
    assert api.requests[-1].method == 'GET' and api.requests[-1].url.path.endswith('/issues/8')
    assert settings.token.get_secret_value() not in result.model_dump_json()


def test_minimal_create_does_not_infer_metadata(settings):
    api = GitLabAPI()
    result = invoke(settings, api, 'create_issue', {'project': 11, 'title': 'Only title', 'confirmed': True})
    assert result.structured_content['verified']
    assert api.writes[0][2] == {'title': 'Only title'}
    assert not any(request.url.path.endswith(('/labels', '/milestones', '/members/all')) for request in api.requests)


@pytest.mark.parametrize('changes, payload', [
    ({'title': 'Changed title'}, {'title': 'Changed title'}),
    ({'description': 'Changed details'}, {'description': 'Changed details'}),
    ({'description': None}, {'description': ''}),
    ({'labels': ['review']}, {'labels': 'review'}),
    ({'labels': []}, {'labels': ''}),
    ({'milestone_id': None}, {'milestone_id': 0}),
    ({'assignee_ids': [4]}, {'assignee_ids': [4]}),
    ({'assignee_ids': []}, {'assignee_ids': [0]}),
    ({'due_date': None}, {'due_date': ''}),
    ({'due_date': '2027-02-01'}, {'due_date': '2027-02-01'}),
    ({'state': 'closed'}, {'state_event': 'close'}),
])
def test_update_only_requested_fields_and_preserves_every_other_field(settings, changes, payload):
    api = GitLabAPI()
    baseline = deepcopy(api.records[(11, 7)])
    result = invoke(settings, api, 'update_issue', {'project': 11, 'issue_iid': 7, 'changes': changes, 'confirmed': True})
    assert not result.is_error
    assert result.structured_content['outcome'] == 'updated'
    assert result.structured_content['verified']
    assert api.writes == [('PUT', 11, payload)]
    translated = {'milestone_id': 'milestone', 'assignee_ids': 'assignees', 'state': 'state'}
    excluded = {translated.get(name, name) for name in changes}
    for name, value in baseline.items():
        if name not in excluded:
            assert api.records[(11, 7)][name] == value
    assert api.requests[-1].method == 'GET'


@pytest.mark.parametrize('state', ['closed', 'opened'])
def test_status_mapping_and_noop_repeated_request(settings, state):
    api = GitLabAPI()
    api.records[(11, 7)]['state'] = 'opened' if state == 'closed' else 'closed'
    args = {'project': 11, 'issue_iid': 7, 'changes': {'state': state}, 'confirmed': True}
    first = invoke(settings, api, 'update_issue', args)
    assert first.structured_content['verified']
    assert api.writes[0][2] == {'state_event': 'close' if state == 'closed' else 'reopen'}
    second = invoke(settings, api, 'update_issue', args)
    assert not second.is_error
    assert second.structured_content['outcome'] == 'unchanged'
    assert not second.structured_content['write_attempted']
    assert len(api.writes) == 1


def test_update_two_projects_same_iid_does_not_cross_targets(settings):
    api = GitLabAPI()
    baseline = deepcopy(api.records[(11, 7)])
    result = invoke(settings, api, 'update_issue', {'project': 'team/project-22', 'issue_iid': 7, 'changes': {'title': 'Other project'}, 'confirmed': True})
    assert result.structured_content['issue']['project_id'] == 22
    assert api.records[(11, 7)] == baseline
    assert api.writes[0][1] == 22


@pytest.mark.parametrize('fields', [{'labels': ['new-unapproved']}, {'milestone_id': 99}, {'assignee_ids': [99]}])
@pytest.mark.parametrize('tool', ['create_issue', 'update_issue'])
def test_unknown_metadata_blocks_write(settings, fields, tool):
    api = GitLabAPI()
    args = {'project': 11, 'confirmed': True}
    args |= {'title': 'New task'} | fields if tool == 'create_issue' else {'issue_iid': 7, 'changes': fields}
    result = invoke(settings, api, tool, args)
    assert result.is_error
    assert result.structured_content['error']['code'] == 'INVALID_INPUT'
    assert api.writes == []


def test_all_update_fields_together(settings):
    api = GitLabAPI()
    api.records[(11, 7)]['milestone'] = None
    result = invoke(settings, api, 'update_issue', {
        'project': 11, 'issue_iid': 7, 'confirmed': True,
        'changes': {'title': 'Changed', 'description': 'New details', 'labels': ['review'],
                    'milestone_id': 71, 'assignee_ids': [4], 'due_date': '2027-02-01', 'state': 'closed'},
    })
    assert not result.is_error
    assert result.structured_content['verified']
    assert set(api.writes[0][2]) == {'title', 'description', 'labels', 'milestone_id', 'assignee_ids', 'due_date', 'state_event'}


@pytest.mark.parametrize('metadata_error', [403, 404])
def test_metadata_access_failure_never_writes(settings, metadata_error):
    api = GitLabAPI()
    api.metadata_error = metadata_error
    result = invoke(settings, api, 'create_issue', {'project': 11, 'title': 'New', 'labels': ['backend'], 'confirmed': True})
    assert result.is_error and not result.structured_content['write_attempted']
    assert api.writes == []


@pytest.mark.parametrize('tool, fields', [
    ('create_issue', {'title': ''}), ('create_issue', {'title': ' '}),
    ('create_issue', {'title': None}), ('create_issue', {'title': 123}),
    ('create_issue', {'title': 'New', 'due_date': '2027-02-30'}),
    ('create_issue', {'title': 'New', 'due_date': 123}),
    ('create_issue', {'title': 'New', 'due_date': '2027-01-01T00:00:00'}),
    ('create_issue', {'title': 'New', 'assignee_ids': [0]}),
    ('create_issue', {'title': 'New', 'milestone_id': -1}),
    ('create_issue', {'title': 'New', 'labels': ['backend,review']}),
    ('create_issue', {'title': 'New', 'confirmed': 'true'}),
    ('update_issue', {'issue_iid': 0, 'changes': {'title': 'New'}}),
    ('update_issue', {'issue_iid': True, 'changes': {'title': 'New'}}),
    ('update_issue', {'issue_iid': 7, 'changes': {}}),
    ('update_issue', {'issue_iid': 7, 'changes': {'title': None}}),
    ('update_issue', {'issue_iid': 7, 'changes': {'labels': None}}),
    ('update_issue', {'issue_iid': 7, 'changes': {'assignee_ids': None}}),
    ('update_issue', {'issue_iid': 7, 'changes': {'state': None}}),
    ('update_issue', {'issue_iid': 7, 'changes': {'state': 'close'}}),
    ('update_issue', {'issue_iid': 7, 'changes': {'state_event': 'close'}}),
    ('update_issue', {'issue_iid': 7, 'changes': {'project_id': 22}}),
    ('update_issue', {'issue_iid': 7, 'changes': {'title': 'Valid', 'confidential': True}}),
])
def test_invalid_write_arguments_never_access_api(settings, tool, fields):
    api = GitLabAPI()
    result = invoke(settings, api, tool, {'project': 11, 'confirmed': True} | fields)
    assert result.is_error
    assert api.requests == []


@pytest.mark.parametrize('error', [httpx.ReadTimeout, httpx.WriteTimeout, httpx.ConnectTimeout, httpx.ConnectError])
def test_create_timeout_has_unknown_outcome_without_retry_or_title_matching(settings, error):
    api = GitLabAPI()
    api.write_error = error
    result = invoke(settings, api, 'create_issue', {'project': 11, 'title': 'New', 'confirmed': True})
    assert result.is_error
    assert result.structured_content['outcome'] == 'unknown'
    assert result.structured_content['error']['code'] == 'UNKNOWN_OUTCOME'
    assert result.structured_content['issue_iid'] is None
    assert len(api.writes) == 1 and (11, 8) in api.records
    assert not any('search' in request.url.params for request in api.requests)


@pytest.mark.parametrize('applied', [True, False])
def test_update_timeout_reconciles_by_same_project_and_iid(settings, applied):
    api = GitLabAPI()
    api.write_error = httpx.ReadTimeout
    api.apply_write = applied
    result = invoke(settings, api, 'update_issue', {'project': 11, 'issue_iid': 7, 'changes': {'title': 'Changed'}, 'confirmed': True})
    data = result.structured_content
    assert data['reconciled']
    assert data['verified'] is applied
    assert result.is_error is (not applied)
    assert data['outcome'] == ('updated' if applied else 'unknown')
    assert len(api.writes) == 1
    assert api.requests[-1].method == 'GET' and api.requests[-1].url.path.endswith('/projects/11/issues/7')


@pytest.mark.parametrize('override', [{'title': 'Ignored change'}, {'labels': ['review']}, {'project_id': 22}, {'iid': 99}])
def test_partial_result_or_wrong_identity_is_not_claimed_verified(settings, override):
    api = GitLabAPI()
    api.after_write = override
    result = invoke(settings, api, 'update_issue', {'project': 11, 'issue_iid': 7, 'changes': {'title': 'Changed'}, 'confirmed': True})
    assert result.is_error and not result.structured_content['verified']
    assert result.structured_content['outcome'] in ('partial', 'unknown')
    assert len(api.writes) == 1
    if 'labels' in override:
        assert result.structured_content['unexpected_changes'] == ['labels']
    if 'title' in override:
        assert result.structured_content['unverified_fields'] == ['title']


@pytest.mark.parametrize('tool', ['create_issue', 'update_issue'])
def test_readback_failure_keeps_known_identity_and_never_retries_write(settings, tool):
    api = GitLabAPI()
    api.read_error_after_write = 403
    args = {'title': 'New'} if tool == 'create_issue' else {'issue_iid': 7, 'changes': {'title': 'Changed'}}
    result = invoke(settings, api, tool, {'project': 11, 'confirmed': True} | args)
    assert result.is_error and result.structured_content['outcome'] == 'unknown'
    assert result.structured_content['issue_iid'] == (8 if tool == 'create_issue' else 7)
    assert len(api.writes) == 1


@pytest.mark.parametrize('response', ['malformed', {}, {'iid': 8, 'project_id': 22}, {'iid': True, 'project_id': 11}])
def test_invalid_create_response_never_leads_to_another_post(settings, response):
    api = GitLabAPI()
    api.create_response = response
    result = invoke(settings, api, 'create_issue', {'project': 11, 'title': 'New', 'confirmed': True})
    assert result.is_error and result.structured_content['outcome'] == 'unknown'
    assert len(api.writes) == 1


@pytest.mark.parametrize('status', [400, 401, 403, 404, 409, 422, 429, 500, 502, 503, 504, 302, 204])
@pytest.mark.parametrize('method', ['create_issue', 'update_issue'])
def test_client_write_statuses_are_never_automatically_retried(settings, status, method):
    calls, sleeps = [], []

    def handler(request):
        calls.append(request)
        return httpx.Response(status, text=settings.token.get_secret_value(), headers={'Retry-After': '0', 'Location': 'https://other.example.test/'})

    async def sleep(delay):
        sleeps.append(delay)

    async def scenario():
        async with GitLabClient(settings, transport=httpx.MockTransport(handler), sleep=sleep) as client:
            with pytest.raises(GitLabError) as caught:
                if method == 'create_issue':
                    await client.create_issue(11, {'title': 'New'})
                else:
                    await client.update_issue(11, 7, {'title': 'Changed'})
            assert settings.token.get_secret_value() not in str(caught.value)
    asyncio.run(scenario())
    assert len(calls) == 1
    assert calls[0].method == ('POST' if method == 'create_issue' else 'PUT')
    assert sleeps == []


@pytest.mark.parametrize('tool', ['create_issue', 'update_issue'])
def test_environment_credential_cannot_be_copied_into_issue(settings, tool):
    api = GitLabAPI()
    fields = {'title': settings.token.get_secret_value()} if tool == 'create_issue' else {'issue_iid': 7, 'changes': {'description': settings.token.get_secret_value()}}
    result = invoke(settings, api, tool, {'project': 11, 'confirmed': True} | fields)
    assert result.is_error and not result.structured_content['write_attempted']
    assert result.structured_content['error']['code'] == 'INVALID_INPUT'
    assert api.writes == []
    assert settings.token.get_secret_value() not in result.model_dump_json()


@pytest.mark.parametrize('field', ['description', 'labels', 'milestone', 'assignees', 'due_date'])
def test_missing_snapshot_field_blocks_write_instead_of_assuming_empty(settings, field):
    api = GitLabAPI()
    api.records[(11, 7)].pop(field)
    result = invoke(settings, api, 'update_issue', {'project': 11, 'issue_iid': 7, 'changes': {'title': 'Changed'}, 'confirmed': True})
    assert result.is_error and not result.structured_content['write_attempted']
    assert result.structured_content['error']['code'] == 'INVALID_RESPONSE'
    assert api.writes == []


def test_incomplete_readback_cannot_be_claimed_verified(settings):
    api = GitLabAPI()

    def handler(request):
        response = api(request)
        if request.method == 'GET' and api.writes and request.url.path.endswith('/issues/7'):
            data = response.json()
            data.pop('labels')
            return httpx.Response(200, json=data)
        return response

    result = invoke(settings, handler, 'update_issue', {'project': 11, 'issue_iid': 7, 'changes': {'title': 'Changed'}, 'confirmed': True})
    assert result.is_error and not result.structured_content['verified']
    assert result.structured_content['outcome'] == 'unknown'
    assert len(api.writes) == 1


@pytest.mark.parametrize('operation', ['create', 'update'])
def test_service_confirmation_guard_precedes_all_requests(settings, operation):
    from gitlab_task_mcp.issues import IssueService
    from gitlab_task_mcp.models import IssueChanges, NewIssue
    api = GitLabAPI()

    async def scenario():
        async with GitLabClient(settings, transport=httpx.MockTransport(api)) as client:
            service = IssueService(client)
            with pytest.raises(GitLabError) as caught:
                if operation == 'create':
                    await service.create_issue(11, NewIssue(title='New'), False)
                else:
                    await service.update_issue(11, 7, IssueChanges(title='Changed'), False)
            assert caught.value.detail.code == 'CONFIRMATION_REQUIRED'
    asyncio.run(scenario())
    assert api.requests == []


@pytest.mark.parametrize('tool', ['create_issue', 'update_issue'])
def test_backend_5xx_is_reconciled_without_repeating_write(settings, tool):
    api = GitLabAPI()
    api.write_status = 503
    fields = {'title': 'New'} if tool == 'create_issue' else {'issue_iid': 7, 'changes': {'title': 'Changed'}}
    result = invoke(settings, api, tool, {'project': 11, 'confirmed': True} | fields)
    assert len(api.writes) == 1
    assert result.structured_content['verified'] is (tool == 'update_issue')
    assert result.structured_content['outcome'] == ('updated' if tool == 'update_issue' else 'unknown')
