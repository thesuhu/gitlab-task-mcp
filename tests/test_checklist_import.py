import asyncio
from copy import deepcopy
import json
from pathlib import Path
from urllib.parse import quote

import httpx
from mcp import Client
import pytest

from gitlab_task_mcp.checklist_import import CategoryLabel, ImportManager, PLAN_TTL, digest, marker
from gitlab_task_mcp.gitlab_client import GitLabClient, GitLabError
from gitlab_task_mcp.issues import IssueService
from gitlab_task_mcp.server import create_server

SIMPLE = '# Root\n- [ ] First <!-- task-id: first -->\n  Details [link](https://example.test/details).\n- [x] Second <!-- task-id: second -->'


class ImportAPI:
    def __init__(self):
        self.issues = {}
        self.requests = []
        self.writes = []
        self.labels = {'backend': {'id': 1, 'name': 'backend', 'color': '#112233', 'description': None}}
        self.post_fault = None
        self.close_fault = None
        self.label_fault = None
        self.read_error = None
        self.metadata_error = None
        self.pages = False
        self.current_project_path = None

    def project(self, number):
        path = self.current_project_path or f'team/project-{number}'
        return {'id': number, 'path_with_namespace': path, 'web_url': f'https://gitlab.example.test/{path}'}

    def add(self, item, number=11, *, iid=None, **changes):
        iid = iid or (max((key[1] for key in self.issues if key[0] == number), default=0) + 1)
        value = {
            'project_id': number, 'iid': iid, 'title': item.title, 'description': item.description,
            'state': item.state, 'labels': item.labels, 'milestone': {'id': item.milestone_id, 'title': 'Release', 'state': 'active'} if item.milestone_id else None,
            'assignees': [], 'due_date': None, 'web_url': f'https://gitlab.example.test/{number}/-/issues/{iid}',
        } | changes
        self.issues[(number, iid)] = deepcopy(value)
        return self.issues[(number, iid)]

    def __call__(self, request):
        self.requests.append(request)
        raw = request.url.raw_path.decode().split('?')[0].removeprefix('/prefix/api/v4/')
        for number in (11, 22):
            if raw in (f'projects/{number}', 'projects/' + quote(f'team/project-{number}', safe='')):
                return httpx.Response(200, json=self.project(number))
        parts = raw.split('/')
        assert parts[0] == 'projects'
        number, resource = int(parts[1]), '/'.join(parts[2:])
        if request.method == 'GET':
            if resource == 'issues':
                assert request.url.params['scope'] == 'all' and request.url.params['state'] == 'all'
                if self.read_error:
                    return httpx.Response(self.read_error)
                records = [deepcopy(value) for (project, _), value in sorted(self.issues.items()) if project == number]
                page = int(request.url.params['page'])
                per_page = int(request.url.params['per_page'])
                size = 1 if self.pages else per_page
                data = records[(page-1)*size:page*size]
                return httpx.Response(200, json=data, headers={'X-Next-Page': str(page+1) if len(records) > page*size else ''})
            if resource.startswith('issues/'):
                value = self.issues.get((number, int(parts[3])))
                return httpx.Response(200, json=deepcopy(value)) if value else httpx.Response(404)
            if self.metadata_error:
                return httpx.Response(self.metadata_error)
            if resource == 'labels':
                return httpx.Response(200, json=list(self.labels.values()))
            if resource == 'milestones':
                return httpx.Response(200, json=[{'id': 71, 'title': 'Release', 'state': 'active'}])
            raise AssertionError('Unexpected GET')
        data = json.loads(request.content)
        self.writes.append((request.method, number, resource, data))
        if resource == 'labels':
            assert request.method == 'POST'
            fault, self.label_fault = self.label_fault, None
            if fault == 'timeout_no_apply':
                raise httpx.ReadTimeout('synthetic label timeout', request=request)
            self.labels[data['name']] = {'id': len(self.labels)+1, 'name': data['name'], 'color': data['color'], 'description': None}
            if fault == 'timeout_apply':
                raise httpx.ReadTimeout('synthetic lost label response', request=request)
            return httpx.Response(201, json=self.labels[data['name']])
        if request.method == 'POST':
            assert resource == 'issues'
            fault, self.post_fault = self.post_fault, None
            if fault == 'forbidden':
                return httpx.Response(403)
            if fault == 'rate_limited':
                return httpx.Response(429, headers={'Retry-After': '30'})
            if fault == 'timeout_no_apply':
                raise httpx.ReadTimeout('synthetic timeout', request=request)
            iid = max((key[1] for key in self.issues if key[0] == number), default=0) + 1
            record = {
                'project_id': number, 'iid': iid, 'title': data['title'], 'description': data['description'],
                'state': 'opened', 'labels': data.get('labels', '').split(',') if data.get('labels') else [],
                'milestone': {'id': data['milestone_id'], 'title': 'Release', 'state': 'active'} if data.get('milestone_id') else None,
                'assignees': [], 'due_date': None, 'web_url': f'https://gitlab.example.test/{number}/-/issues/{iid}',
            }
            self.issues[(number, iid)] = record
            if fault == 'timeout_apply':
                raise httpx.ReadTimeout('synthetic lost response', request=request)
            if fault == 'malformed_apply':
                return httpx.Response(201, text='not json')
            if fault == 'strip_marker':
                record['description'] = 'marker removed by server'
            return httpx.Response(201, json=deepcopy(record))
        assert request.method == 'PUT' and resource.startswith('issues/')
        assert set(data) == {'state_event'}
        fault, self.close_fault = self.close_fault, None
        if fault == 'forbidden':
            return httpx.Response(403)
        record = self.issues[(number, int(parts[3]))]
        record['state'] = 'closed'
        if fault == 'timeout_apply':
            raise httpx.ReadTimeout('synthetic lost close response', request=request)
        return httpx.Response(200, json=deepcopy(record))


def run(settings, api, operation, manager=None):
    async def scenario():
        async with GitLabClient(settings, transport=httpx.MockTransport(api)) as client:
            return await operation(manager or ImportManager(), IssueService(client))
    return asyncio.run(scenario())


@pytest.mark.parametrize('mode', ['auto', 'legacy'])
def test_mcp_preview_import_and_reimport_are_bound_and_idempotent(settings, mode):
    api = ImportAPI()
    async def scenario():
        async with Client(create_server(settings, transport=httpx.MockTransport(api)), mode=mode) as client:
            await client.list_tools()
            preview = await client.call_tool('preview_checklist_import', {'project': 'team/project-11', 'source_key': 'synthetic', 'markdown_content': SIMPLE})
            assert not preview.is_error
            data = preview.structured_content
            assert data['opened'] == data['closed'] == 1 and data['complete']
            assert api.writes == []
            result = await client.call_tool('import_checklist', {'plan_id': data['plan_id'], 'confirmed': True})
            assert not result.is_error
            assert [item['status'] for item in result.structured_content['items']] == ['created', 'created']
            assert [item['state'] for item in result.structured_content['items']] == ['opened', 'closed']
            again = await client.call_tool('preview_checklist_import', {'project': 11, 'source_key': 'synthetic', 'markdown_content': SIMPLE})
            assert [item['action'] for item in again.structured_content['items']] == ['skip', 'skip']
            writes_before = len(api.writes)
            imported = await client.call_tool('import_checklist', {'plan_id': again.structured_content['plan_id'], 'confirmed': True})
            assert not imported.is_error
            assert all(item['status'] == 'skipped' for item in imported.structured_content['items'])
            assert len(api.writes) == writes_before
            assert all(marker(digest('synthetic'), item['item_id']) in api.issues[(11, item['issue_iid'])]['description'] for item in result.structured_content['items'])
    asyncio.run(scenario())
    assert len([write for write in api.writes if write[0] == 'POST']) == 2
    assert len([write for write in api.writes if write[0] == 'PUT']) == 1


def test_synthetic_fixture_import_preserves_all_details_and_markers(settings):
    api = ImportAPI()
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'fixture', Path('tests/fixtures/checklist.md').read_text())
        result = await manager.execute(service, preview.plan_id, True)
        assert result.complete and len(result.items) == 5
        for candidate, item in zip(preview.items, result.items):
            stored = api.issues[(11, item.issue_iid)]
            assert stored['description'] == candidate.description
            assert stored['state'] == candidate.state
        assert '[guide]: https://example.test/guide' in api.issues[(11, 1)]['description']
    run(settings, api, operation)


@pytest.mark.parametrize('mutation', ['title', 'description', 'state', 'labels', 'duplicate'])
def test_existing_changes_and_duplicate_markers_conflict_without_write(settings, mutation):
    api = ImportAPI()
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'source', SIMPLE)
        value = api.add(preview.items[0])
        if mutation == 'duplicate':
            api.add(preview.items[0])
        else:
            value[mutation] = {'title': 'Changed', 'description': value['description']+'\nedit', 'state': 'closed', 'labels': ['backend']}[mutation]
        api.pages = True
        changed = await manager.preview(service, 11, 'source', SIMPLE)
        assert changed.items[0].action == 'conflict'
        result = await manager.execute(service, changed.plan_id, True, [changed.items[0].item_id])
        assert result.items[0].status == 'conflict' and not result.complete
        assert api.writes == []
        assert any(request.url.params.get('page') == '2' for request in api.requests) if mutation == 'duplicate' else True
    run(settings, api, operation)


@pytest.mark.parametrize('text', ['# Root\n- [ ] Same <!-- task-id: same -->\n- [x] Other <!-- task-id: same -->', '# Root\n- [ ] Identical\n- [ ] Identical'])
def test_duplicate_source_identity_is_a_preview_conflict(settings, text):
    api = ImportAPI()
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'source', text)
        assert all(item.action == 'conflict' and 'DUPLICATE_SOURCE_ID' in item.conflicts for item in preview.items)
        await manager.execute(service, preview.plan_id, True)
        assert api.writes == []
    run(settings, api, operation)


def test_fallback_text_change_is_ambiguous_not_another_issue(settings):
    api = ImportAPI()
    async def operation(manager, service):
        old = await manager.preview(service, 11, 'source', '# Root\n- [ ] Old text')
        api.add(old.items[0])
        current = await manager.preview(service, 11, 'source', '# Root\n- [ ] Revised text')
        assert current.conflicts and current.items[0].action == 'conflict'
        assert 'AMBIGUOUS_FALLBACK_CHANGE' in current.items[0].conflicts
        await manager.execute(service, current.plan_id, True)
        assert api.writes == []
    run(settings, api, operation)


def test_same_title_different_explicit_id_is_not_deduplicated_by_title(settings):
    api = ImportAPI()
    async def operation(manager, service):
        one = await manager.preview(service, 11, 'source', '- [ ] Task <!-- task-id: a -->')
        api.add(one.items[0])
        two = await manager.preview(service, 11, 'source', '- [ ] Task <!-- task-id: b -->')
        assert two.items[0].action == 'create'
        assert (await manager.execute(service, two.plan_id, True)).items[0].status == 'created'
        assert len(api.issues) == 2
    run(settings, api, operation)


def test_items_appearing_after_preview_are_checked_before_create(settings):
    api = ImportAPI()
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'source', SIMPLE)
        api.add(preview.items[0])
        result = await manager.execute(service, preview.plan_id, True)
        assert [item.status for item in result.items] == ['skipped', 'created']
        assert len([write for write in api.writes if write[0] == 'POST']) == 1
    run(settings, api, operation)


def test_approval_guard_does_not_consume_plan_or_make_requests(settings):
    api = ImportAPI()
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'source', SIMPLE)
        calls = len(api.requests)
        with pytest.raises(GitLabError) as caught:
            await manager.execute(service, preview.plan_id, False)
        assert caught.value.detail.code == 'CONFIRMATION_REQUIRED' and len(api.requests) == calls
        result = await manager.execute(service, preview.plan_id, True, [preview.items[0].item_id])
        assert [item.status for item in result.items] == ['created', 'skipped']
        assert result.items[1].reason == 'NOT_APPROVED'
        with pytest.raises(GitLabError):
            await manager.execute(service, preview.plan_id, True)
    run(settings, api, operation)


def test_plan_expiry_capacity_and_invalid_selection(settings):
    api = ImportAPI()
    clock = [0.0]
    manager = ImportManager(clock=lambda: clock[0])
    async def operation(manager, service):
        previews = [await manager.preview(service, 11, f'source-{i}', SIMPLE) for i in range(10)]
        with pytest.raises(GitLabError):
            await manager.preview(service, 11, 'extra', SIMPLE)
        with pytest.raises(GitLabError):
            await manager.execute(service, previews[0].plan_id, True, ['0'*64])
        clock[0] = PLAN_TTL + 1
        with pytest.raises(GitLabError):
            await manager.execute(service, previews[0].plan_id, True)
        assert (await manager.preview(service, 11, 'fresh', SIMPLE)).plan_id
        assert api.writes == []
    run(settings, api, operation, manager)


@pytest.mark.parametrize('fault', ['timeout_apply', 'malformed_apply'])
def test_unknown_create_is_reconciled_by_marker_without_retry(settings, fault):
    api = ImportAPI()
    api.post_fault = fault
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'source', '- [x] Task <!-- task-id: task -->')
        result = await manager.execute(service, preview.plan_id, True)
        assert result.complete and result.items[0].status == 'created' and result.items[0].reconciled
        assert result.items[0].state == 'closed'
        assert len([write for write in api.writes if write[0] == 'POST']) == 1
    run(settings, api, operation)


def test_unresolved_create_stays_conflict_on_new_preview(settings):
    api = ImportAPI()
    api.post_fault = 'timeout_no_apply'
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'source', SIMPLE)
        result = await manager.execute(service, preview.plan_id, True, [preview.items[0].item_id])
        assert result.items[0].status == 'unknown'
        again = await manager.preview(service, 11, 'source', SIMPLE)
        assert 'PREVIOUS_WRITE_UNKNOWN' in again.items[0].conflicts
        await manager.execute(service, again.plan_id, True, [again.items[0].item_id])
        assert len(api.writes) == 1
    run(settings, api, operation)


def test_close_failure_is_partial_and_reimport_does_not_overwrite_state(settings):
    api = ImportAPI()
    api.close_fault = 'forbidden'
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'source', '- [x] Task <!-- task-id: task -->')
        result = await manager.execute(service, preview.plan_id, True)
        assert result.items[0].status == 'partial' and result.items[0].state == 'opened'
        again = await manager.preview(service, 11, 'source', '- [x] Task <!-- task-id: task -->')
        assert again.items[0].action == 'conflict'
        count = len(api.writes)
        await manager.execute(service, again.plan_id, True)
        assert len(api.writes) == count
    run(settings, api, operation)


@pytest.mark.parametrize('fault', ['forbidden', 'rate_limited'])
def test_permission_or_rate_limit_stops_remaining_writes(settings, fault):
    api = ImportAPI()
    api.post_fault = fault
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'source', SIMPLE)
        result = await manager.execute(service, preview.plan_id, True)
        assert result.items[0].status == 'failed' and result.items[1].status == 'skipped'
        assert not result.complete and len(api.writes) == 1
    run(settings, api, operation)


def test_new_label_requires_explicit_color_and_is_bound_to_selected_items(settings):
    api = ImportAPI()
    async def operation(manager, service):
        invalid = await manager.preview(service, 11, 'source', SIMPLE, category_labels={'Root': ['unknown']})
        assert all(item.action == 'conflict' for item in invalid.items)
        assert api.writes == []
        preview = await manager.preview(service, 11, 'source', SIMPLE, milestone_id=71, category_labels={'Root': [CategoryLabel(name='new', color='#aabbcc'), 'backend']})
        assert {action.action for action in preview.label_actions} == {'create', 'existing'}
        result = await manager.execute(service, preview.plan_id, True, [preview.items[1].item_id])
        assert result.complete and result.items[1].status == 'created'
        assert result.items[0].reason == 'NOT_APPROVED'
        assert len([write for write in api.writes if write[2] == 'labels']) == 1
        assert api.issues[(11, result.items[1].issue_iid)]['labels'] == ['backend', 'new']
    run(settings, api, operation)


def test_incomplete_read_or_metadata_prevents_preview_plan(settings):
    api = ImportAPI()
    api.read_error = 403
    async def operation(manager, service):
        with pytest.raises(GitLabError):
            await manager.preview(service, 11, 'source', SIMPLE)
        assert api.writes == []
    run(settings, api, operation)


def test_project_rename_between_preview_and_execution_is_conflict(settings):
    api = ImportAPI()
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'source', SIMPLE)
        api.current_project_path = 'team/renamed'
        with pytest.raises(GitLabError) as caught:
            await manager.execute(service, preview.plan_id, True)
        assert caught.value.detail.code == 'CONFLICT' and api.writes == []
    run(settings, api, operation)


def test_same_source_in_two_projects_stays_isolated(settings):
    api = ImportAPI()
    async def operation(manager, service):
        for project in (11, 22):
            preview = await manager.preview(service, project, 'source', SIMPLE)
            assert all(item.action == 'create' for item in preview.items)
            imported = await manager.execute(service, preview.plan_id, True)
            assert imported.complete and imported.project.id == project
        for project in (22, 11):
            again = await manager.preview(service, project, 'source', SIMPLE)
            assert all(item.action == 'skip' for item in again.items)
        assert len(api.issues) == 4
    run(settings, api, operation)


def test_public_preview_mutation_cannot_change_stored_plan(settings):
    api = ImportAPI()
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'source', SIMPLE)
        preview.items[0].title = 'Unapproved replacement'
        preview.project.id = 22
        result = await manager.execute(service, preview.plan_id, True)
        assert result.project.id == 11
        assert api.issues[(11, result.items[0].issue_iid)]['title'] == 'First'
    run(settings, api, operation)


def test_instance_change_cannot_retarget_plan(settings):
    api = ImportAPI()
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'source', SIMPLE)
        config = settings.model_copy(update={'base_url': 'https://another.example.test/prefix'})
        async with GitLabClient(config, transport=httpx.MockTransport(api)) as other:
            with pytest.raises(GitLabError) as caught:
                await manager.execute(IssueService(other), preview.plan_id, True)
            assert caught.value.detail.code == 'CONFLICT'
        assert api.writes == []
    run(settings, api, operation)


@pytest.mark.parametrize('field, value', [('title', 'New title'), ('state', 'closed')])
def test_changed_existing_item_after_preview_is_not_overwritten(settings, field, value):
    api = ImportAPI()
    async def operation(manager, service):
        first = await manager.preview(service, 11, 'source', SIMPLE)
        stored = api.add(first.items[0])
        second = await manager.preview(service, 11, 'source', SIMPLE)
        assert second.items[0].action == 'skip'
        stored[field] = value
        result = await manager.execute(service, second.plan_id, True, [second.items[0].item_id])
        assert result.items[0].status == 'conflict' and api.writes == []
    run(settings, api, operation)


def test_marker_removed_by_server_cannot_be_claimed_roundtrip_verified(settings):
    api = ImportAPI()
    api.post_fault = 'strip_marker'
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'source', SIMPLE)
        result = await manager.execute(service, preview.plan_id, True, [preview.items[0].item_id])
        assert result.items[0].status == 'unknown' and not result.complete
        again = await manager.preview(service, 11, 'source', SIMPLE)
        assert again.items[0].action == 'conflict'
        assert len(api.writes) == 1
    run(settings, api, operation)


def test_malformed_marker_blocks_new_write(settings):
    api = ImportAPI()
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'source', SIMPLE)
        stored = api.add(preview.items[0])
        stored['description'] = '<!-- gitlab-task-mcp:v1 source=' + digest('source') + ' item=invalid -->'
        again = await manager.preview(service, 11, 'source', SIMPLE)
        assert 'INVALID_SOURCE_MARKER' in again.conflicts
        assert all(item.action == 'conflict' for item in again.items)
        await manager.execute(service, again.plan_id, True)
        assert api.writes == []
    run(settings, api, operation)


def test_conflicting_label_definitions_block_all_affected_tasks(settings):
    api = ImportAPI()
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'source', '# A\n- [ ] Task A\n# B\n- [ ] Task B', category_labels={
            'A': [CategoryLabel(name='new', color='#112233')],
            'B': [CategoryLabel(name='new', color='#aabbcc')],
        })
        assert all(item.action == 'conflict' for item in preview.items)
        await manager.execute(service, preview.plan_id, True)
        assert api.writes == []
    run(settings, api, operation)


def test_unselected_item_cannot_create_its_label(settings):
    api = ImportAPI()
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'source', '# A\n- [ ] Task A\n# B\n- [ ] Task B', category_labels={
            'A': [CategoryLabel(name='new', color='#112233')],
        })
        result = await manager.execute(service, preview.plan_id, True, [preview.items[1].item_id])
        assert result.complete
        assert 'new' not in api.labels
        assert all(write[2] != 'labels' for write in api.writes)
    run(settings, api, operation)


def test_concurrent_execution_same_plan_cannot_create_twice(settings):
    api = ImportAPI()
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'source', '- [ ] Task')
        results = await asyncio.gather(manager.execute(service, preview.plan_id, True), manager.execute(service, preview.plan_id, True), return_exceptions=True)
        assert sum(isinstance(value, GitLabError) for value in results) == 1
        assert len(api.writes) == 1
    run(settings, api, operation)


def test_mcp_no_confirmation_or_bad_plan_has_no_write(settings):
    api = ImportAPI()
    async def scenario():
        async with Client(create_server(settings, transport=httpx.MockTransport(api))) as client:
            await client.list_tools()
            denied = await client.call_tool('import_checklist', {'plan_id': 'missing'})
            assert denied.structured_content['error']['code'] == 'CONFIRMATION_REQUIRED'
            assert api.requests == []
            invalid = await client.call_tool('import_checklist', {'plan_id': 'missing', 'confirmed': True})
            assert invalid.structured_content['error']['code'] == 'CONFLICT'
            assert api.requests == []
    asyncio.run(scenario())


def test_close_timeout_is_reported_as_reconciled(settings):
    api = ImportAPI()
    api.close_fault = 'timeout_apply'
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'source', '- [x] Task')
        result = await manager.execute(service, preview.plan_id, True)
        assert result.complete and result.items[0].reconciled
        assert result.items[0].state == 'closed'
        assert len([write for write in api.writes if write[0] == 'PUT']) == 1
    run(settings, api, operation)


@pytest.mark.parametrize('applied', [True, False])
def test_label_timeout_is_reconciled_without_retry_or_unapproved_issue(settings, applied):
    api = ImportAPI()
    api.label_fault = 'timeout_apply' if applied else 'timeout_no_apply'
    async def operation(manager, service):
        preview = await manager.preview(service, 11, 'source', SIMPLE, category_labels={'Root': [CategoryLabel(name='new', color='#112233')]})
        result = await manager.execute(service, preview.plan_id, True)
        assert len([write for write in api.writes if write[2] == 'labels']) == 1
        assert result.complete is applied
        if not applied:
            assert all(item.status == 'unknown' for item in result.items)
            assert not any(write[2] == 'issues' for write in api.writes)
        else:
            assert all(item.status == 'created' for item in result.items)
    run(settings, api, operation)


def test_full_uncertain_budget_still_allows_readonly_reconciliation(settings, monkeypatch):
    import gitlab_task_mcp.checklist_import as implementation
    monkeypatch.setattr(implementation, 'MAX_UNCERTAIN', 1)
    api = ImportAPI()
    api.post_fault = 'timeout_no_apply'
    async def operation(manager, service):
        first = await manager.preview(service, 11, 'source', '- [ ] First <!-- task-id: first -->')
        unknown = await manager.execute(service, first.plan_id, True)
        assert unknown.items[0].status == 'unknown'
        second = await manager.preview(service, 11, 'other', '- [ ] Other')
        blocked = await manager.execute(service, second.plan_id, True)
        assert blocked.items[0].status == 'conflict' and len(api.writes) == 1
        # Hasil terlambat kini muncul; preview tetap harus dapat merekonsiliasi.
        api.add(first.items[0])
        reconciled = await manager.preview(service, 11, 'source', '- [ ] First <!-- task-id: first -->')
        assert reconciled.items[0].action == 'skip'
        retry = await manager.preview(service, 11, 'other', '- [ ] Other')
        assert (await manager.execute(service, retry.plan_id, True)).items[0].status == 'created'
    run(settings, api, operation)


def test_truncated_issue_collection_blocks_preview_before_write(settings):
    api = ImportAPI()
    def handler(request):
        if request.method == 'GET' and request.url.path.endswith('/issues'):
            return httpx.Response(200, json=[], headers={'X-Total': '1', 'X-Next-Page': ''})
        return api(request)
    async def operation(manager, service):
        with pytest.raises(GitLabError) as caught:
            await manager.preview(service, 11, 'source', SIMPLE)
        assert caught.value.detail.code == 'INCOMPLETE'
        assert not manager._plans and api.writes == []
    run(settings, handler, operation)
