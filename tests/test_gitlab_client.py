import asyncio
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime

import httpx
import pytest

from gitlab_task_mcp.gitlab_client import GitLabClient, GitLabError
from gitlab_task_mcp.models import Account


def account(number=1):
    return {'id': number, 'username': f'user{number}', 'name': f'User {number}'}


def run_client(settings, handler, operation, **kwargs):
    async def scenario():
        async with GitLabClient(settings, transport=httpx.MockTransport(handler), **kwargs) as client:
            return await operation(client)
    return asyncio.run(scenario())


@pytest.mark.parametrize('status', [429, 502, 503, 504])
def test_safe_get_retries_then_recovers(settings, status):
    calls, delays = [], []

    async def sleep(delay):
        delays.append(delay)

    def handler(request):
        assert request.method == 'GET'
        calls.append(request)
        return httpx.Response(status, headers={'Retry-After': '2'}) if len(calls) == 1 else httpx.Response(200, json=[])

    response = run_client(settings, handler, lambda client: client.get('projects'), sleep=sleep)
    assert response.status_code == 200
    assert len(calls) == 2
    assert delays == [2]


@pytest.mark.parametrize('exception', [httpx.ConnectTimeout, httpx.ReadTimeout, httpx.ConnectError])
def test_read_transport_retry_is_bounded(settings, exception):
    calls, delays = [], []

    async def sleep(delay):
        delays.append(delay)

    def handler(request):
        calls.append(request)
        raise exception('synthetic failure', request=request)

    with pytest.raises(GitLabError) as caught:
        run_client(settings, handler, lambda client: client.get('projects'), sleep=sleep)
    assert caught.value.detail.code in ('TIMEOUT', 'CONNECTION_FAILED')
    assert len(calls) == 3
    assert delays == [0.5, 1]


@pytest.mark.parametrize('status, code', [(400, 'INVALID_INPUT'), (401, 'AUTH_FAILED'), (403, 'FORBIDDEN'), (404, 'NOT_FOUND'), (422, 'INVALID_INPUT'), (500, 'GITLAB_ERROR')])
def test_terminal_errors_are_not_retried_or_echoed(settings, status, code):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(status, text=settings.token.get_secret_value())

    with pytest.raises(GitLabError) as caught:
        run_client(settings, handler, lambda client: client.get('projects'))
    assert caught.value.detail.code == code
    assert len(calls) == 1
    assert settings.token.get_secret_value() not in str(caught.value)


@pytest.mark.parametrize('header', ['30', format_datetime(datetime.now(timezone.utc) + timedelta(minutes=10), usegmt=True)])
def test_long_retry_after_is_returned_without_early_retry(settings, header):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(429, headers={'Retry-After': header})

    with pytest.raises(GitLabError) as caught:
        run_client(settings, handler, lambda client: client.get('projects'))
    assert caught.value.detail.retry_after_seconds > 5
    assert caught.value.detail.code == 'RATE_LIMITED'
    assert len(calls) == 1


def test_retry_after_http_date_and_invalid_header(settings):
    headers = [format_datetime(datetime.now(timezone.utc) - timedelta(seconds=1), usegmt=True), 'invalid']
    calls, delays = [], []

    async def sleep(delay):
        delays.append(delay)

    def handler(request):
        calls.append(request)
        return httpx.Response(503, headers={'Retry-After': headers[len(calls)-1]}) if len(calls) <= 2 else httpx.Response(200)

    run_client(settings, handler, lambda client: client.get('projects'), sleep=sleep)
    assert delays == [0, 1]


@pytest.mark.parametrize('endpoint', ['https://other.example.test/api/v4/projects', '../projects', '/outside', 'user#fragment'])
def test_client_never_leaves_configured_api(settings, endpoint):
    calls = []
    with pytest.raises(GitLabError, match='Target request'):
        run_client(settings, lambda request: calls.append(request), lambda client: client.get(endpoint))
    assert calls == []


@pytest.mark.parametrize('headers', [
    {'X-Next-Page': '2'},
    {'Link': '</prefix/api/v4/projects?page=2&per_page=2>; rel="next"'},
    {'X-Total-Pages': '2'},
    {},
])
def test_page_has_continuation_and_does_not_claim_full_dataset(settings, headers):
    def handler(request):
        return httpx.Response(200, json=[account(1), account(2)], headers=headers)

    result = run_client(settings, handler, lambda client: client.list_page('projects', Account, per_page=2))
    assert result.pagination.next_page == 2
    assert result.complete is False


@pytest.mark.parametrize('headers', [
    {'X-Next-Page': ''}, {'X-Total-Pages': '1', 'X-Total': '2'},
    {'Link': '</prefix/api/v4/projects?page=1&per_page=2>; rel="self"'},
])
def test_explicit_final_page_is_complete(settings, headers):
    result = run_client(settings, lambda _: httpx.Response(200, json=[account(1), account(2)], headers=headers),
                        lambda client: client.list_page('projects', Account, per_page=2))
    assert result.pagination.next_page is None
    assert result.complete is True


@pytest.mark.parametrize('headers', [
    {'Link': '<https://other.example.test/prefix/api/v4/projects?page=2>; rel="next"'},
    {'Link': '<http://gitlab.example.test/prefix/api/v4/projects?page=2>; rel="next"'},
    {'Link': '<https://user:password@gitlab.example.test/prefix/api/v4/projects?page=2>; rel="next"'},
    {'Link': '</prefix/api/v4/projects/2/issues?page=2>; rel="next"'},
    {'Link': '</prefix/api/v4/projects?page=1>; rel="next"'},
    {'Link': '</prefix/api/v4/projects?page=2&per_page=99>; rel="next"'},
    {'Link': '</prefix/api/v4/projects>; rel="next"'},
    {'X-Next-Page': '0'}, {'X-Next-Page': '-1'}, {'X-Next-Page': '1'},
    {'X-Next-Page': '3'}, {'X-Total': '-1'}, {'X-Page': '2'}, {'X-Per-Page': '1'},
    {'Link': 'malformed'}, {'X-Next-Page': '', 'X-Total': '21'},
    {'X-Next-Page': '', 'X-Total-Pages': '2'},
])
def test_unsafe_or_invalid_pagination_is_rejected(settings, headers):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=[account()], headers=headers)

    with pytest.raises(GitLabError) as caught:
        run_client(settings, handler, lambda client: client.list_page('projects', Account))
    assert caught.value.detail.code == 'INVALID_RESPONSE'
    assert len(calls) == 1


def test_continuation_retains_original_filters(settings):
    calls = []

    def handler(request):
        calls.append(request)
        assert request.url.params['scope'] == 'all'
        assert request.url.params['search'] == 'task'
        return httpx.Response(200, json=[account()], headers={'Link': '</prefix/api/v4/projects?page=2&search=changed>; rel="next"'})

    result = run_client(settings, handler, lambda client: client.list_page('projects', Account, params={'scope': 'all', 'search': 'task'}))
    assert result.pagination.next_page == 2
    assert len(calls) == 1


@pytest.mark.parametrize('link', [
    '<https://other.example.test/prefix/api/v4/projects?page=2>; rel="next"',
    '</prefix/api/v4/projects?page=99&search=changed>; rel="next"',
    '</outside?page=2>; rel="next"',
    'malformed',
])
def test_numeric_pagination_never_consumes_link_or_changes_target(settings, link):
    calls = []

    def handler(request):
        calls.append(request)
        assert request.method == 'GET'
        assert request.url.host == 'gitlab.example.test'
        assert request.url.path == '/prefix/api/v4/projects'
        assert request.url.params['search'] == 'original'
        number = int(request.url.params['page'])
        return httpx.Response(200, json=[account(number)], headers={
            'X-Next-Page': '2' if number == 1 else '', 'Link': link,
        })

    async def operation(client):
        first = await client.list_page('projects', Account, params={'search': 'original'})
        second = await client.list_page('projects', Account, page=first.pagination.next_page, params={'search': 'original'})
        return first, second

    first, second = run_client(settings, handler, operation)
    assert first.pagination.next_page == 2
    assert second.pagination.next_page is None
    assert [request.url.params['page'] for request in calls] == ['1', '2']


@pytest.mark.parametrize('failure', ['forbidden', 'malformed', 'unsafe_link'])
def test_all_pages_preserves_partial_items_on_failure(settings, failure):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(200, json=[account()], headers={'X-Next-Page': '2'})
        assert request.url.params['page'] == '2'
        if failure == 'forbidden':
            return httpx.Response(403)
        if failure == 'malformed':
            return httpx.Response(200, text='<html>not json</html>')
        return httpx.Response(200, json=[], headers={'Link': '<https://other.example.test/?page=3>; rel="next"'})

    result = run_client(settings, handler, lambda client: client.list_all('projects', Account))
    assert [item.id for item in result.items] == [1]
    assert result.complete is False
    assert result.error.code in ('FORBIDDEN', 'INVALID_RESPONSE')
    assert result.pagination.next_page == 2
    assert len(calls) == 2


def test_full_page_without_headers_fetches_empty_confirmation(settings):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(200, json=[account(i) for i in range(1, 101)] if len(calls) == 1 else [])

    result = run_client(settings, handler, lambda client: client.list_all('projects', Account))
    assert len(result.items) == 100
    assert len(calls) == 2
    assert result.complete is True


@pytest.mark.parametrize('payload', [{}, None, [None], [{'id': 0}], [account(), account()]])
def test_invalid_list_payload_is_rejected(settings, payload):
    with pytest.raises(GitLabError):
        run_client(settings, lambda _: httpx.Response(200, json=payload), lambda client: client.list_page('projects', Account, per_page=1))


@pytest.mark.parametrize('totals, records', [
    ([1], [[]]),
    ([1], [[account(1), account(2)]]),
    ([3, 2], [[account(1)], [account(2)]]),
    ([3, None], [[account(1)], [account(2)]]),
])
def test_inconsistent_collection_totals_never_claim_complete(settings, totals, records):
    def handler(request):
        page = int(request.url.params['page'])
        headers = {'X-Next-Page': str(page + 1) if page < len(records) else ''}
        if totals[page - 1] is not None:
            headers['X-Total'] = str(totals[page - 1])
        return httpx.Response(200, json=records[page - 1], headers=headers)
    result = run_client(settings, handler, lambda client: client.list_all('projects', Account))
    assert not result.complete and result.error.code == 'INCOMPLETE'
    assert len(result.items) == sum(map(len, records))


def test_consistent_collection_totals_are_complete(settings):
    def handler(request):
        page = int(request.url.params['page'])
        return httpx.Response(200, json=[account(page)], headers={
            'X-Next-Page': '2' if page == 1 else '', 'X-Total': '2',
        })
    result = run_client(settings, handler, lambda client: client.list_all('projects', Account))
    assert result.complete and result.error is None and len(result.items) == 2


def test_secret_in_mapping_key_is_rejected_without_request(settings):
    requests = []
    with pytest.raises(GitLabError) as caught:
        run_client(settings, lambda request: requests.append(request),
            lambda client: client.create_issue(11, {settings.token.get_secret_value(): 'Synthetic'}))
    assert caught.value.detail.code == 'INVALID_INPUT' and requests == []
    assert settings.token.get_secret_value() not in str(caught.value)
