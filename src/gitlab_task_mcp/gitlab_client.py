"""Client GitLab bersama: retry read, write sekali, dan error tanpa credential."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from types import TracebackType
from typing import Any

import httpx
from pydantic import BaseModel

from gitlab_task_mcp.config import Settings
from gitlab_task_mcp.models import (
    Account, ConnectionError, ConnectionResult, ErrorCode, PageResult, Pagination,
)


class GitLabError(Exception):
    def __init__(self, code: ErrorCode, message: str, retry_after: float | None = None) -> None:
        self.detail = ConnectionError(code=code, message=message, retry_after_seconds=retry_after)
        super().__init__(message)


class GitLabClient:
    """Satu lifecycle HTTP per panggilan tool; tidak menyimpan project aktif."""

    def __init__(
        self, settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None,
        max_retries: int = 2, sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.settings = settings
        self._max_retries = max_retries
        self._sleep = sleep
        self._http = httpx.AsyncClient(
            base_url=f"{settings.base_url}/api/v4/",
            headers={"PRIVATE-TOKEN": settings.token.get_secret_value()},
            timeout=httpx.Timeout(settings.timeout_seconds), verify=True,
            follow_redirects=False, transport=transport,
        )

    async def __aenter__(self) -> "GitLabClient":
        return self

    async def __aexit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self._http.aclose()

    async def get(self, endpoint: str, params: dict[str, Any] | None = None) -> httpx.Response:
        self._validate_endpoint(endpoint, params)
        for attempt in range(self._max_retries + 1):
            try:
                response = await self._http.get(endpoint, params=params)
            except httpx.TimeoutException:
                error = GitLabError("TIMEOUT", "GitLab tidak merespons dalam batas waktu. Coba lagi nanti.")
            except httpx.RequestError:
                error = GitLabError("CONNECTION_FAILED", "Koneksi GitLab gagal. Periksa jaringan, DNS, dan sertifikat TLS.")
            else:
                if response.status_code == 200:
                    return response
                retry_after = _retry_after(response.headers.get("Retry-After"))
                error = _response_error(response, retry_after)
                if response.status_code not in (429, 502, 503, 504):
                    raise error
                # Jangan memotong Retry-After lalu mencoba terlalu dini.
                if retry_after is not None and retry_after > 5:
                    raise error
            if attempt == self._max_retries:
                raise error
            delay = error.detail.retry_after_seconds
            await self._sleep(delay if delay is not None else 0.5 * (2 ** attempt))
        raise AssertionError("Loop retry tidak terjangkau.")

    def _validate_endpoint(self, endpoint: str, params: dict[str, Any] | None = None) -> None:
        if endpoint.startswith("/") or "?" in endpoint or "#" in endpoint:
            raise GitLabError("INVALID_INPUT", "Target request di luar instance API terkonfigurasi.")
        request = self._http.build_request("GET", endpoint, params=params)
        base = self._http.base_url
        if (
            (request.url.scheme, request.url.host, request.url.port) != (base.scheme, base.host, base.port)
            or not request.url.path.startswith(base.path)
            or request.url.userinfo or request.url.fragment
        ):
            raise GitLabError("INVALID_INPUT", "Target request di luar instance API terkonfigurasi.")

    async def create_issue(self, project_id: int, payload: dict[str, Any]) -> httpx.Response:
        return await self._write("POST", f"projects/{project_id}/issues", payload, 201)

    async def update_issue(self, project_id: int, issue_iid: int, payload: dict[str, Any]) -> httpx.Response:
        return await self._write("PUT", f"projects/{project_id}/issues/{issue_iid}", payload, 200)

    async def delete_issue(self, project_id: int, issue_iid: int) -> httpx.Response:
        return await self._write("DELETE", f"projects/{project_id}/issues/{issue_iid}", None, 204)

    async def create_label(self, project_id: int, name: str, color: str) -> httpx.Response:
        return await self._write("POST", f"projects/{project_id}/labels", {"name": name, "color": color}, 201)

    async def _write(
        self, method: str, endpoint: str, payload: dict[str, Any] | None, expected_status: int,
    ) -> httpx.Response:
        self._validate_endpoint(endpoint)
        self.validate_write_payload(payload or {})
        try:
            response = await self._http.request(method, endpoint, json=payload)
        except httpx.RequestError:
            raise GitLabError("UNKNOWN_OUTCOME", "Hasil write belum pasti; jangan retry sebelum rekonsiliasi.") from None
        if response.status_code == expected_status:
            return response
        if response.status_code >= 500 or response.is_redirect or response.is_success or response.status_code == 408:
            raise GitLabError("UNKNOWN_OUTCOME", "Status write tidak memastikan hasil; redirect/retry tidak dilakukan.")
        raise _response_error(response, _retry_after(response.headers.get("Retry-After")))

    def validate_write_payload(self, payload: dict[str, Any]) -> None:
        if _contains_secret(payload, self.settings.token.get_secret_value()):
            raise GitLabError("INVALID_INPUT", "Credential environment tidak boleh disalin ke field issue.")

    def decode(self, response: httpx.Response) -> Any:
        try:
            return response.json()
        except ValueError:
            raise GitLabError("INVALID_RESPONSE", "Respons JSON GitLab tidak valid.") from None

    def parse[T: BaseModel](self, model: type[T], data: Any) -> T:
        try:
            result = model.model_validate(data)
        except ValueError:
            raise GitLabError("INVALID_RESPONSE", "Struktur respons GitLab tidak valid.") from None
        if _contains_secret(result.model_dump(mode="json"), self.settings.token.get_secret_value()):
            raise GitLabError("INVALID_RESPONSE", "Respons GitLab memuat credential dan tidak dapat diteruskan.")
        return result

    async def check_connection(self) -> ConnectionResult:
        response = await self.get("user")
        return ConnectionResult(authenticated=True, user=self.parse(Account, self.decode(response)))

    async def list_page[T: BaseModel](
        self, endpoint: str, model: type[T], *, page: int = 1, per_page: int = 20,
        params: dict[str, Any] | None = None,
    ) -> PageResult[T]:
        response = await self.get(endpoint, (params or {}) | {"page": page, "per_page": per_page})
        data = self.decode(response)
        if not isinstance(data, list) or len(data) > per_page:
            raise GitLabError("INVALID_RESPONSE", "Respons daftar GitLab tidak valid.")
        pagination = self._pagination(response, page, per_page, len(data))
        return PageResult[model](
            items=[self.parse(model, item) for item in data], pagination=pagination,
            complete=page == 1 and pagination.next_page is None,
        )

    async def list_all[T: BaseModel](
        self, endpoint: str, model: type[T], *, params: dict[str, Any] | None = None,
    ) -> PageResult[T]:
        items: list[T] = []
        page = 1
        pagination = None
        expected_total = None
        while True:
            try:
                result = await self.list_page(endpoint, model, page=page, per_page=100, params=params)
            except GitLabError as exc:
                return PageResult[model](items=items, pagination=pagination, complete=False, error=exc.detail)
            items.extend(result.items)
            pagination = result.pagination
            total = pagination.total
            if total is not None:
                if expected_total is not None and total != expected_total:
                    return PageResult[model](items=items, pagination=pagination, error=ConnectionError(
                        code='INCOMPLETE', message='Total pagination berubah saat pembacaan; ulangi read sebelum write.',
                    ))
                expected_total = total
            if pagination.next_page is None:
                if expected_total is not None and len(items) != expected_total:
                    return PageResult[model](items=items, pagination=pagination, error=ConnectionError(
                        code='INCOMPLETE', message='Jumlah hasil tidak sesuai total pagination; ulangi read sebelum write.',
                    ))
                return PageResult[model](items=items, pagination=pagination, complete=True)
            page = pagination.next_page

    def _pagination(self, response: httpx.Response, page: int, per_page: int, count: int) -> Pagination:
        headers = response.headers
        try:
            for name, expected in (("x-page", page), ("x-per-page", per_page)):
                if name in headers and int(headers[name]) != expected:
                    raise ValueError
            total = _optional_integer(headers.get("x-total"))
            total_pages = _optional_integer(headers.get("x-total-pages"))
            if "x-next-page" in headers:
                # Header numerik bersifat otoritatif. Link tidak dikonsumsi pada jalur ini;
                # GitLab di belakang proxy dapat mengiklankan origin external_url berbeda.
                next_page = _optional_integer(headers["x-next-page"])
            elif "link" in headers:
                next_page = None
                if headers["link"].strip() and not response.links:
                    raise ValueError
                for relation, link in response.links.items():
                    target = response.url.join(link["url"])
                    source = response.url
                    if (
                        (target.scheme, target.host, target.port) != (source.scheme, source.host, source.port)
                        or target.path != source.path or target.userinfo or target.fragment
                    ):
                        raise ValueError
                    if relation == "next":
                        next_page = int(target.params["page"])
                        if "per_page" in target.params and int(target.params["per_page"]) != per_page:
                            raise ValueError
            elif total_pages is not None:
                next_page = page + 1 if page < total_pages else None
            else:
                next_page = page + 1 if count == per_page else None
            if next_page is not None and next_page != page + 1:
                raise ValueError
            if next_page is None and (
                total_pages is not None and page < total_pages
                or total is not None and page * per_page < total
            ):
                raise ValueError
            return Pagination(page=page, per_page=per_page, next_page=next_page, total=total, total_pages=total_pages)
        except (ValueError, KeyError, httpx.InvalidURL):
            raise GitLabError("INVALID_RESPONSE", "Metadata pagination GitLab tidak valid atau tidak aman.") from None


def _optional_integer(value: str | None) -> int | None:
    if value is None or value == "":
        return None
    number = int(value)
    if number < 0:
        raise ValueError
    return number


def _retry_after(value: str | None) -> float | None:
    if value is None:
        return None
    try:
        if value.strip().isdigit():
            return float(int(value))
        moment = parsedate_to_datetime(value)
        if moment.tzinfo is None:
            moment = moment.replace(tzinfo=timezone.utc)
        return max(0, (moment - datetime.now(timezone.utc)).total_seconds())
    except (ValueError, TypeError, OverflowError):
        return None


def _response_error(response: httpx.Response, retry_after: float | None) -> GitLabError:
    errors: dict[int, tuple[ErrorCode, str]] = {
        400: ("INVALID_INPUT", "GitLab menolak parameter request. Periksa filter dan target."),
        401: ("AUTH_FAILED", "Autentikasi ditolak. Periksa credential lokal dan masa berlakunya."),
        403: ("FORBIDDEN", "Akses ditolak. Periksa izin credential GitLab."),
        404: ("NOT_FOUND", "Resource tidak ditemukan atau tidak dapat diakses. Periksa target."),
        409: ("CONFLICT", "GitLab menolak perubahan karena konflik. Baca ulang sebelum mencoba lagi."),
        422: ("INVALID_INPUT", "GitLab menolak parameter request. Periksa filter dan target."),
        429: ("RATE_LIMITED", "Batas request GitLab tercapai. Tunggu sebelum mencoba lagi."),
    }
    if response.status_code in errors:
        code, message = errors[response.status_code]
    elif response.is_redirect:
        code, message = "REDIRECT_REFUSED", "Redirect ditolak. Periksa URL instance terkonfigurasi."
    else:
        code, message = "GITLAB_ERROR", "GitLab mengembalikan status yang tidak diharapkan. Coba lagi nanti."
    return GitLabError(code, message, retry_after)


def _contains_secret(value: Any, secret: str) -> bool:
    if isinstance(value, dict):
        return any(_contains_secret(key, secret) or _contains_secret(item, secret) for key, item in value.items())
    if isinstance(value, list):
        return any(_contains_secret(item, secret) for item in value)
    return value is not None and secret in str(value)


async def check_connection(
    settings: Settings, *, transport: httpx.AsyncBaseTransport | None = None,
) -> ConnectionResult:
    """Kontrak Tahap 1 dipertahankan; request konektivitas tanpa retry otomatis."""
    try:
        async with GitLabClient(settings, transport=transport, max_retries=0) as client:
            return await client.check_connection()
    except GitLabError as exc:
        return ConnectionResult(authenticated=False, error=exc.detail)
