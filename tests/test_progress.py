import asyncio
from copy import deepcopy
import html

import httpx
from mcp import Client
import pytest

from gitlab_task_mcp.checklist_import import _description, marker
from gitlab_task_mcp.markdown_parser import digest, parse_checklist
from gitlab_task_mcp.server import create_server
from test_read_tools import api_handler, invoke, issue


def task(iid, state='opened', **changes):
    return issue(11, iid) | {'state': state, 'labels': [], 'milestone': None} | changes


def imported(iid, category='Project / Backend', source='checklist', state='opened'):
    parsed = parse_checklist(f'# {html.escape(category)}\n- [ ] Task {iid}')[0]
    return task(iid, state, description=_description(parsed, source, digest(source)))


class API:
    def __init__(self, pages):
        self.pages = pages
        self.requests = []

    def __call__(self, request):
        assert request.method == 'GET'
        self.requests.append(request)
        if request.url.path.endswith('/projects/11/issues'):
            params = dict(request.url.params)
            page = int(params.pop('page'))
            assert params.pop('per_page') == '100'
            assert params.pop('scope') == 'all' and params.pop('state') == 'all'
            assert params.pop('order_by') == 'created_at' and params.pop('sort') == 'asc'
            assert set(params) <= {'labels'}
            data = self.pages[page - 1]
            if isinstance(data, httpx.Response):
                return data
            if isinstance(data, Exception):
                raise data
            return httpx.Response(200, json=data, headers={
                'X-Next-Page': str(page + 1) if page < len(self.pages) else '',
            })
        return api_handler(request)


def run(settings, pages, **filters):
    api = API(pages)
    response = invoke(settings, api, 'get_progress', {'project': 11} | filters)
    return response, response.structured_content, api


def test_reference_counts_use_all_pages_and_one_decimal(settings):
    records = [task(i, 'closed' if i <= 34 else 'opened') for i in range(1, 59)]
    response, data, api = run(settings, [records[:20], records[20:40], records[40:]])
    assert not response.is_error
    assert (data['total'], data['opened'], data['closed'], data['progress_percent']) == (58, 24, 34, 58.6)
    assert data['complete'] and data['scope']['project'] == 11
    assert data['categories'][0]['name'] == '(tanpa heading)'
    assert data['categories'][0]['total'] == 58
    assert len(api.requests) == 4


def test_more_than_one_hundred_tasks(settings):
    records = [task(i, 'closed') for i in range(1, 103)]
    _, data, _ = run(settings, [records[:100], records[100:]])
    assert data['total'] == 102 and data['progress_percent'] == 100.0 and data['complete']


def test_identical_duplicates_and_overlapping_labels_not_summed(settings):
    first = task(1, 'closed', labels=['backend', 'ready', 'backend'])
    second = task(2, labels=['backend'])
    response, data, _ = run(settings, [[first, second], [deepcopy(first)]], group_by='labels')
    assert not response.is_error and data['total'] == 2 and data['closed'] == 1
    groups = {group['name']: group for group in data['categories']}
    assert groups['backend']['total'] == 2 and groups['backend']['progress_percent'] == 50.0
    assert groups['ready']['total'] == 1 and groups['ready']['progress_percent'] == 100.0
    assert sum(group['total'] for group in groups.values()) == 3


def test_same_title_or_source_item_with_different_iid_remains_distinct_issue(settings):
    first = imported(1)
    second = first | {'iid': 2}
    _, data, _ = run(settings, [[first, second]], source_key='checklist')
    assert data['total'] == 2 and data['complete']


def test_duplicate_label_order_and_repetition_are_semantically_identical(settings):
    first = task(1, 'closed', labels=['backend', 'ready'])
    second = first | {'labels': ['ready', 'backend', 'ready']}
    response, data, _ = run(settings, [[first], [second]], group_by='labels')
    assert not response.is_error and data['complete'] and data['total'] == 1
    assert data['progress_percent'] == 100.0
    assert all(group['total'] == 1 for group in data['categories'])


def test_unicode_source_and_nested_task_metadata_round_trip(settings):
    source_key = 'Sumber\u2028checklist'
    tasks = parse_checklist('# Proyek\n## API\n- [ ] Parent\n  - [x] Child')
    assert tasks[1].parent_titles
    records = [task(index, parsed.state, description=_description(parsed, source_key, digest(source_key)))
        for index, parsed in enumerate(tasks, 1)]
    response, data, _ = run(settings, [records], source_key=source_key)
    assert not response.is_error and data['complete'] and data['total'] == 2
    assert data['progress_percent'] == 50.0 and data['categories'][0]['name'] == 'Proyek / API'


@pytest.mark.parametrize('changes', [{'state': 'closed'}, {'description': 'changed'}])
def test_inconsistent_duplicate_excluded_and_all_percentages_null(settings, changes):
    response, data, _ = run(settings, [[task(1), task(2, 'closed')], [task(1, **changes)]])
    assert response.is_error and data['error']['code'] == 'INCOMPLETE'
    assert data['total'] == 1 and data['closed'] == 1 and data['excluded_issues'] == 1
    assert not data['complete'] and data['progress_percent'] is None
    assert all(not group['complete'] and group['progress_percent'] is None for group in data['categories'])


def test_irrelevant_duplicate_fields_do_not_change_progress(settings):
    _, data, _ = run(settings, [[task(1)], [task(1, title='Changed title', assignees=[])]])
    assert data['complete'] and data['total'] == 1


@pytest.mark.parametrize('failure, code', [
    (httpx.Response(403), 'FORBIDDEN'),
    (httpx.Response(429, headers={'Retry-After': '60'}), 'RATE_LIMITED'),
    (httpx.ReadTimeout('Synthetic timeout'), 'TIMEOUT'),
    (httpx.Response(200, json={'unexpected': 'object'}), 'INVALID_RESPONSE'),
    (httpx.Response(200, json=[task(9, state='unknown')]), 'INVALID_RESPONSE'),
])
def test_partial_failure_retains_observed_counts_without_percent(settings, failure, code, monkeypatch):
    async def no_wait(_):
        pass
    monkeypatch.setattr('gitlab_task_mcp.gitlab_client.asyncio.sleep', no_wait)
    response, data, _ = run(settings, [[task(1, 'closed')], failure])
    assert response.is_error and data['error']['code'] == code
    assert data['total'] == 1 and data['closed'] == 1 and not data['complete']
    assert data['progress_percent'] is None and data['categories'][0]['progress_percent'] is None
    if code == 'RATE_LIMITED':
        assert data['error']['retry_after_seconds'] == 60


@pytest.mark.parametrize('pages, filters', [([[]], {}), ([[task(1)]], {'source_key': 'not-imported'}),
    ([[task(1)]], {'milestone_id': 99}), ([[task(1)]], {'labels': ['backend']})])
def test_empty_results_are_complete_with_null_percent(settings, pages, filters):
    response, data, _ = run(settings, pages, **filters)
    assert not response.is_error and data['complete']
    assert data['total'] == data['opened'] == data['closed'] == 0
    assert data['progress_percent'] is None and data['categories'] == []


@pytest.mark.parametrize('labels, expected', [(['None'], 1), (['none'], 1), (['Any'], 2),
    (['any'], 2), (['backend', 'ready'], 1), ([], 3)])
def test_label_filter_semantics(settings, labels, expected):
    _, data, api = run(settings, [[task(1), task(2, labels=['backend']),
        task(3, labels=['backend', 'ready'])]], labels=labels, group_by='labels')
    assert data['total'] == expected and data['complete']
    assert api.requests[-1].url.params.get('labels') == (','.join(labels) if labels else None)


def test_all_filters_are_intersected_and_numeric_milestone_is_not_timebox_query(settings):
    records = [imported(i, source='checklist' if i != 4 else 'another') for i in range(1, 5)]
    for index, record in enumerate(records):
        record['labels'] = ['backend', 'ready'] if index != 1 else ['backend']
        record['milestone'] = {'id': 8 if index != 2 else 9, 'title': 'Duplicate title', 'state': 'active'}
    records[0]['state'] = 'closed'
    _, data, _ = run(settings, [records[:2], records[2:]], labels=['backend', 'ready'],
        source_key='checklist', milestone_id=8)
    assert data['complete'] and data['total'] == 1 and data['progress_percent'] == 100.0
    assert data['scope']['milestone_id'] == 8 and data['scope']['source_key'] == 'checklist'


def test_categories_reuse_import_envelope_and_decode_escaped_heading(settings):
    records = [imported(1, 'A & B / <API>', source='R&D'),
        imported(2, 'A & B / <API>', source='R&D', state='closed'), imported(3, 'Other'),
        task(4, description='Kategori: fake heading\n\nNot imported')]
    _, data, _ = run(settings, [records])
    groups = {group['name']: group for group in data['categories']}
    assert groups['A & B / <API>']['total'] == 2 and groups['A & B / <API>']['progress_percent'] == 50.0
    assert groups['(tanpa heading)']['total'] == 1 and groups['Other']['total'] == 1
    _, data, _ = run(settings, [records], source_key='R&D')
    assert data['total'] == 2 and data['complete']


@pytest.mark.parametrize('description', [
    '<!-- gitlab-task-mcp:v1 source=broken item=broken -->',
    marker(digest('checklist'), digest('task')),
    imported(1)['description'] + '\n' + imported(2)['description'],
    imported(1)['description'].replace('Sumber checklist: checklist', 'Sumber checklist: changed'),
    imported(1)['description'] + '\nUnexpected trailing data',
    imported(1)['description'].replace('Kategori: Project / Backend', 'Kategori: '),
])
def test_invalid_source_metadata_is_not_treated_as_empty_complete_scope(settings, description):
    response, data, _ = run(settings, [[task(1, description=description)]], source_key='checklist')
    assert response.is_error and not data['complete'] and data['excluded_issues'] == 1
    assert data['progress_percent'] is None


@pytest.mark.parametrize('field, filters', [
    ('description', {}), ('description', {'source_key': 'checklist', 'group_by': 'labels'}),
    ('labels', {'group_by': 'labels'}), ('labels', {'labels': ['None']}),
    ('milestone', {'milestone_id': 8}),
])
def test_missing_required_fields_are_not_assumed_empty(settings, field, filters):
    record = task(1)
    del record[field]
    response, data, _ = run(settings, [[record]], **filters)
    assert response.is_error and data['excluded_issues'] == 1 and not data['complete']
    assert data['total'] == 0 and data['progress_percent'] is None


def test_unused_optional_fields_need_not_exist(settings):
    record = task(1, labels=['backend'])
    for field in ('description', 'milestone', 'assignees', 'due_date'):
        del record[field]
    response, data, _ = run(settings, [[record]], group_by='labels')
    assert not response.is_error and data['complete'] and data['total'] == 1


def test_wrong_project_issue_is_excluded(settings):
    response, data, _ = run(settings, [[task(1), task(2, project_id=22)]])
    assert response.is_error and data['excluded_issues'] == 1 and data['total'] == 1
    assert not data['complete'] and data['progress_percent'] is None


def test_reported_total_disagreement_suppresses_percent(settings):
    response, data, _ = run(settings, [httpx.Response(200, json=[task(1)], headers={
        'X-Total': '2', 'X-Next-Page': '',
    })])
    assert response.is_error and data['error']['code'] == 'INCOMPLETE' and data['total'] == 1
    assert not data['complete'] and data['progress_percent'] is None


@pytest.mark.parametrize('arguments', [
    {}, {'project': 0}, {'project': True}, {'project': 'short'},
    {'project': 11, 'labels': ['Any', 'backend']}, {'project': 11, 'labels': ['a,b']},
    {'project': 11, 'labels': 'backend'}, {'project': 11, 'milestone_id': 0},
    {'project': 11, 'milestone_id': True}, {'project': 11, 'milestone_id': '8'},
    {'project': 11, 'source_key': ''}, {'project': 11, 'source_key': 'a\nb'},
    {'project': 11, 'source_key': 'a' * 201}, {'project': 11, 'group_by': 'state'},
])
def test_invalid_input_rejected_before_http(settings, arguments):
    calls = []
    response = invoke(settings, lambda request: calls.append(request), 'get_progress', arguments)
    assert response.is_error and calls == []


@pytest.mark.parametrize('mode', ['auto', 'legacy'])
def test_explicit_project_switch_and_schema(settings, mode):
    async def scenario():
        async with Client(create_server(settings, transport=httpx.MockTransport(api_handler)), mode=mode) as client:
            tools = (await client.list_tools()).tools
            tool = next(tool for tool in tools if tool.name == 'get_progress')
            assert tool.annotations.read_only_hint and tool.annotations.idempotent_hint
            assert tool.output_schema is not None
            for ref, number in [(11, 11), ('team/sub/beta', 22), ('11', 11)]:
                response = await client.call_tool('get_progress', {'project': ref})
                data = response.structured_content
                assert not response.is_error and data['complete'] and data['total'] == 1
                assert data['project']['id'] == number and data['scope']['project'] == number
                assert settings.token.get_secret_value() not in response.model_dump_json()
    asyncio.run(scenario())


@pytest.mark.parametrize('status, code', [(401, 'AUTH_FAILED'), (403, 'FORBIDDEN'), (404, 'NOT_FOUND')])
def test_resolve_failure_is_structured_without_raw_response(settings, status, code):
    response = invoke(settings, lambda _: httpx.Response(status, text=settings.token.get_secret_value()),
        'get_progress', {'project': 11})
    data = response.structured_content
    assert response.is_error and data['error']['code'] == code and data['scope']['project'] == 11
    assert not data['complete'] and data['progress_percent'] is None
    assert settings.token.get_secret_value() not in response.model_dump_json()
