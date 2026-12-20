"""Preview/eksekusi impor terikat plan; GitLab menyimpan identitas item."""

import asyncio
from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
import html
import re
from time import monotonic
from typing import Annotated, Callable, Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field

from gitlab_task_mcp.gitlab_client import GitLabError
from gitlab_task_mcp.issues import IssueService
from gitlab_task_mcp.markdown_parser import ParsedTask, digest, parse_checklist
from gitlab_task_mcp.models import (
    ConnectionError, FilterText, Issue, IssueChanges, Label, Milestone, NewIssue,
    Project, validate_label_names,
)

HexId = Annotated[str, Field(pattern=r'^[a-f0-9]{64}$')]
SourceKey = Annotated[FilterText, Field(max_length=200)]
MARKER = re.compile(r'<!-- gitlab-task-mcp:v1 source=([a-f0-9]{64}) item=([a-f0-9]{64}) -->')
PLAN_TTL = 900
MAX_PLANS = 10
MAX_UNCERTAIN = 5000


class CategoryLabel(BaseModel):
    model_config = ConfigDict(extra='forbid', hide_input_in_errors=True)
    name: FilterText
    color: Annotated[str, Field(pattern=r'^#[0-9a-fA-F]{6}$')] | None = None


CategoryLabels = dict[str, list[FilterText | CategoryLabel]]


class LabelAction(BaseModel):
    name: str
    color: str
    action: Literal['existing', 'create']
    existing_id: int | None = None


class Candidate(ParsedTask):
    action: Literal['create', 'skip', 'conflict'] = 'create'
    labels: list[str] = Field(default_factory=list)
    milestone_id: int | None = None
    description: str = ''
    issue_iids: list[int] = Field(default_factory=list)


class PreviewResult(BaseModel):
    project: Project | None = None
    source_key: str | None = None
    source_digest: str | None = None
    plan_id: str | None = None
    expires_at: datetime | None = None
    items: list[Candidate] = Field(default_factory=list)
    label_actions: list[LabelAction] = Field(default_factory=list)
    conflicts: list[str] = Field(default_factory=list)
    opened: int = 0
    closed: int = 0
    complete: bool = False
    error: ConnectionError | None = None


class ItemResult(BaseModel):
    item_id: str
    status: Literal['created', 'skipped', 'conflict', 'failed', 'partial', 'unknown']
    issue_iid: int | None = None
    web_url: str | None = None
    state: str | None = None
    reason: str | None = None
    reconciled: bool = False


class ImportResult(BaseModel):
    project: Project | None = None
    plan_id: str | None = None
    items: list[ItemResult] = Field(default_factory=list)
    label_results: dict[str, str] = Field(default_factory=dict)
    conflicts: list[str] = Field(default_factory=list)
    complete: bool = False
    error: ConnectionError | None = None


@dataclass
class _Plan:
    preview: PreviewResult
    instance: str
    deadline: float
    milestone_id: int | None
    used: bool = False


@dataclass
class _Index:
    issues: dict[str, list[Issue]]
    malformed: set[str]


def marker(source: str, item: str) -> str:
    return f'<!-- gitlab-task-mcp:v1 source={source} item={item} -->'


def _description(task: ParsedTask, source_key: str, source: str) -> str:
    category = ' / '.join(html.escape(part) for part in task.categories) or '(tanpa heading)'
    parent = '\nTask induk: ' + ' / '.join(html.escape(part) for part in task.parent_titles) if task.parent_titles else ''
    return (
        f'Sumber checklist: {html.escape(source_key)}\nKategori: {category}{parent}\n\n'
        + task.body + '\n\n' + marker(source, task.item_id)
    )


def _matches(issue: Issue, item: Candidate, *, ignore_state: bool = False) -> bool:
    return (
        issue.title == item.title and (issue.description or '').rstrip() == item.description.rstrip()
        and (ignore_state or issue.state == item.state)
        and sorted(set(issue.labels)) == sorted(set(item.labels))
        and (issue.milestone.id if issue.milestone else None) == item.milestone_id
    )


def _result(item: Candidate, status: str, issue: Issue | None = None, reason: str | None = None, reconciled: bool = False) -> ItemResult:
    return ItemResult.model_validate({
        'item_id': item.item_id, 'status': status, 'issue_iid': issue.iid if issue else None,
        'web_url': issue.web_url if issue else None, 'state': issue.state if issue else None,
        'reason': reason, 'reconciled': reconciled,
    })


class ImportManager:
    """State sementara per proses; lock menserialkan impor, bukan transaksi GitLab."""

    def __init__(self, *, clock: Callable[[], float] = monotonic) -> None:
        self._plans: dict[str, _Plan] = {}
        self._clock = clock
        self._lock = asyncio.Lock()
        # Outcome create yang masih tidak pasti tidak boleh menjadi create baru secara buta.
        self._uncertain: set[tuple[str, int, str, str]] = set()

    def _key(self, service: IssueService, project: Project, source: str, item_id: str) -> tuple[str, int, str, str]:
        return (service.client.settings.base_url, project.id, source, item_id)

    async def _index(self, service: IssueService, project: Project, source: str) -> _Index:
        result = await service.client.list_all(
            f'projects/{project.id}/issues', Issue, params={'scope': 'all', 'state': 'all'},
        )
        if result.error:
            raise GitLabError(result.error.code, 'Pembacaan issue belum lengkap; tidak ada write.', result.error.retry_after_seconds)
        if not result.complete:
            raise GitLabError('INCOMPLETE', 'Seluruh halaman issue wajib tersedia sebelum impor.')
        by_id: dict[str, list[Issue]] = defaultdict(list)
        malformed: set[str] = set()
        seen = set()
        for issue in result.items:
            if issue.project_id != project.id or issue.iid in seen or not {
                'description', 'state', 'title', 'labels', 'milestone',
            }.issubset(issue.model_fields_set):
                raise GitLabError('INCOMPLETE', 'Identitas atau snapshot halaman issue tidak konsisten.')
            seen.add(issue.iid)
            description = issue.description or ''
            found = MARKER.findall(description)
            relevant = [(src, item_id) for src, item_id in found if src == source]
            if f'source={source}' in description and not relevant:
                malformed.add('INVALID_SOURCE_MARKER')
            for _, item_id in relevant:
                by_id[item_id].append(issue)
                if len(found) != 1:
                    malformed.add(item_id)
        return _Index(dict(by_id), malformed)

    async def _labels(self, service: IssueService, project: Project) -> dict[str, Label]:
        result = await service.client.list_all(f'projects/{project.id}/labels', Label)
        if result.error:
            raise GitLabError(result.error.code, 'Pembacaan label belum lengkap; write tidak dilakukan.')
        if not result.complete or len({label.name for label in result.items}) != len(result.items):
            raise GitLabError('INCOMPLETE', 'Metadata label belum lengkap atau ambigu.')
        return {label.name: label for label in result.items}

    async def _validate_milestone(self, service: IssueService, project: Project, milestone_id: int | None) -> None:
        if milestone_id is None:
            return
        result = await service.client.list_all(f'projects/{project.id}/milestones', Milestone)
        if result.error:
            raise GitLabError(result.error.code, 'Pembacaan milestone belum lengkap; write tidak dilakukan.')
        if not result.complete or milestone_id not in {milestone.id for milestone in result.items}:
            raise GitLabError('INVALID_INPUT', 'Milestone existing tidak tersedia pada target.')

    async def preview(
        self, service: IssueService, project_ref: int | str, source_key: str,
        markdown_content: str, milestone_id: int | None = None, category_labels: CategoryLabels | None = None,
    ) -> PreviewResult:
        service.client.validate_write_payload({'source': source_key, 'markdown': markdown_content, 'labels': category_labels})
        try:
            tasks = parse_checklist(markdown_content)
        except ValueError as exc:
            raise GitLabError('INVALID_INPUT', str(exc)) from None
        if not tasks:
            raise GitLabError('INVALID_INPUT', 'Markdown tidak memuat task checklist.')
        async with self._lock:
            self._plans = {key: plan for key, plan in self._plans.items() if not plan.used and plan.deadline > self._clock()}
            if len(self._plans) >= MAX_PLANS:
                raise GitLabError('CONFLICT', 'Batas plan aktif tercapai; gunakan atau tunggu plan kedaluwarsa.')
            project = await service.resolve_project(project_ref)
            await self._validate_milestone(service, project, milestone_id)
            source = digest(source_key)
            index = await self._index(service, project, source)
            available = await self._labels(service, project) if category_labels else {}
            actions: dict[str, LabelAction] = {}
            invalid_labels: set[str] = set()
            task_ids = Counter(task.item_id for task in tasks)
            missing = set(index.issues) - set(task_ids)
            global_conflicts = [f'SOURCE_ITEM_MISSING:{item_id}' for item_id in sorted(missing)]
            if 'INVALID_SOURCE_MARKER' in index.malformed:
                global_conflicts.append('INVALID_SOURCE_MARKER')
            items = []
            used_categories = set()
            for task in tasks:
                item = Candidate(**task.model_dump(), milestone_id=milestone_id)
                item.description = _description(task, source_key, source)
                for length in range(1, len(task.categories) + 1):
                    category = ' / '.join(task.categories[:length])
                    if category in (category_labels or {}):
                        used_categories.add(category)
                    for definition in (category_labels or {}).get(category, []):
                        spec = CategoryLabel(name=definition) if isinstance(definition, str) else definition
                        try:
                            validate_label_names([spec.name])
                        except ValueError:
                            raise GitLabError('INVALID_INPUT', 'Nama label tidak valid; koma/karakter kontrol tidak diizinkan.') from None
                        existing = available.get(spec.name)
                        color = spec.color or (existing.color if existing else None)
                        if not color:
                            item.conflicts.append('NEW_LABEL_REQUIRES_EXPLICIT_COLOR')
                            continue
                        action = LabelAction(name=spec.name, color=color.lower(), action='existing' if existing else 'create', existing_id=existing.id if existing else None)
                        if spec.name in actions and actions[spec.name] != action:
                            item.conflicts.append('LABEL_DEFINITION_CONFLICT')
                            invalid_labels.add(spec.name)
                        if existing and spec.color and existing.color.lower() != spec.color.lower():
                            item.conflicts.append('LABEL_COLOR_CONFLICT')
                        actions[spec.name] = action
                        item.labels.append(spec.name)
                item.labels = sorted(set(item.labels))
                if len(item.description) > 1_048_576:
                    item.conflicts.append('DESCRIPTION_TOO_LONG')
                if task_ids[item.item_id] > 1:
                    item.conflicts.append('DUPLICATE_SOURCE_ID')
                matches = index.issues.get(item.item_id, [])
                item.issue_iids = sorted(issue.iid for issue in matches)
                if item.item_id in index.malformed or len(matches) > 1:
                    item.conflicts.append('DUPLICATE_OR_INVALID_MARKER')
                elif matches:
                    self._uncertain.discard(self._key(service, project, source, item.item_id))
                    if _matches(matches[0], item):
                        item.action = 'skip'
                    else:
                        item.conflicts.append('EXISTING_ITEM_CHANGED')
                elif self._key(service, project, source, item.item_id) in self._uncertain:
                    item.conflicts.append('PREVIOUS_WRITE_UNKNOWN')
                elif missing and item.explicit_id is None:
                    item.conflicts.append('AMBIGUOUS_FALLBACK_CHANGE')
                if 'INVALID_SOURCE_MARKER' in index.malformed:
                    item.conflicts.append('INVALID_SOURCE_MARKER')
                if item.conflicts:
                    item.action = 'conflict'
                items.append(item)
            for item in items:
                if invalid_labels.intersection(item.labels):
                    item.conflicts.append('LABEL_DEFINITION_CONFLICT')
                    item.action = 'conflict'
            unused = set(category_labels or {}) - used_categories
            if unused:
                raise GitLabError('INVALID_INPUT', 'Mapping kategori tidak cocok dengan heading path checklist.')
            if len(actions) > 500:
                raise GitLabError('INVALID_INPUT', 'Mapping label melebihi batas 500 label.')
            plan_id = uuid4().hex
            preview = PreviewResult(
                project=project, source_key=source_key, source_digest=digest(markdown_content),
                plan_id=plan_id, expires_at=datetime.now(timezone.utc) + timedelta(seconds=PLAN_TTL),
                items=items, label_actions=list(actions.values()), conflicts=global_conflicts,
                opened=sum(task.state == 'opened' for task in tasks),
                closed=sum(task.state == 'closed' for task in tasks), complete=True,
            )
            self._plans[plan_id] = _Plan(preview.model_copy(deep=True), service.client.settings.base_url, self._clock() + PLAN_TTL, milestone_id)
            return preview

    async def execute(
        self, service: IssueService, plan_id: str, confirmed: bool,
        approved_item_ids: list[str] | None = None,
    ) -> ImportResult:
        if confirmed is not True:
            raise GitLabError('CONFIRMATION_REQUIRED', 'Preview dan persetujuan eksplisit dengan confirmed=true wajib sebelum impor.')
        async with self._lock:
            plan = self._plans.get(plan_id)
            if plan is None or plan.used or plan.deadline <= self._clock():
                raise GitLabError('CONFLICT', 'Plan tidak tersedia, terpakai, atau kedaluwarsa. Ulangi preview.')
            preview = plan.preview
            valid_ids = {item.item_id for item in preview.items}
            selected = set(approved_item_ids) if approved_item_ids is not None else valid_ids
            if not selected.issubset(valid_ids) or approved_item_ids is not None and len(selected) != len(approved_item_ids):
                raise GitLabError('INVALID_INPUT', 'approved_item_ids wajib unik dan berasal dari preview yang sama.')
            plan.used = True
            project = preview.project
            source = digest(preview.source_key)
            result = ImportResult(project=project, plan_id=plan_id, conflicts=preview.conflicts)
            if plan.instance != service.client.settings.base_url:
                raise GitLabError('CONFLICT', 'Instance berbeda dari preview; impor tidak dilakukan.')
            canonical = await service.resolve_project(project.id)
            if canonical.path_with_namespace != project.path_with_namespace:
                raise GitLabError('CONFLICT', 'Identitas project berubah sejak preview; ulangi preview.')
            await self._validate_milestone(service, project, plan.milestone_id)
            index = await self._index(service, project, source)
            labels = await self._labels(service, project) if preview.label_actions else {}
            label_actions = {action.name: action for action in preview.label_actions}
            label_errors: dict[str, str] = {}
            for item in preview.items:
                if item.item_id not in selected:
                    result.items.append(_result(item, 'skipped', reason='NOT_APPROVED'))
                    continue
                if item.action == 'conflict':
                    result.items.append(_result(item, 'conflict', reason=';'.join(item.conflicts)))
                    continue
                try:
                    index = await self._index(service, project, source)
                    matches = index.issues.get(item.item_id, [])
                    if item.item_id in index.malformed or 'INVALID_SOURCE_MARKER' in index.malformed or len(matches) > 1:
                        result.items.append(_result(item, 'conflict', reason='DUPLICATE_OR_INVALID_MARKER'))
                        continue
                    if matches:
                        self._uncertain.discard(self._key(service, project, source, item.item_id))
                        result.items.append(_result(item, 'skipped' if _matches(matches[0], item) else 'conflict', matches[0], reason='EXISTING_MATCH' if _matches(matches[0], item) else 'EXISTING_ITEM_CHANGED'))
                        continue
                    if item.action == 'skip':
                        result.items.append(_result(item, 'conflict', reason='EXISTING_ITEM_MISSING'))
                        continue
                    if self._key(service, project, source, item.item_id) in self._uncertain:
                        result.items.append(_result(item, 'conflict', reason='PREVIOUS_WRITE_UNKNOWN'))
                        continue
                    if any(item_id not in valid_ids for item_id in index.issues) and item.explicit_id is None:
                        result.items.append(_result(item, 'conflict', reason='AMBIGUOUS_FALLBACK_CHANGE'))
                        continue
                    blocked = False
                    for name in item.labels:
                        if name in label_errors:
                            result.items.append(_result(item, 'unknown' if label_errors[name] == 'UNKNOWN_OUTCOME' else 'failed', reason=label_errors[name]))
                            blocked = True
                            break
                        action = label_actions[name]
                        current = (await self._labels(service, project)).get(name)
                        if name in result.label_results:
                            if not current or current.id != labels[name].id:
                                raise GitLabError('CONFLICT', 'Label berubah saat impor.')
                            continue
                        if action.action == 'existing':
                            if not current or current.id != action.existing_id or current.color.lower() != action.color.lower():
                                raise GitLabError('CONFLICT', 'Metadata label berubah sejak preview.')
                            labels[name] = current
                            result.label_results[name] = 'existing'
                        else:
                            if current:
                                raise GitLabError('CONFLICT', 'Label baru sudah muncul sejak preview; ulangi preview.')
                            label_errors[name] = 'UNKNOWN_OUTCOME'
                            result.label_results[name] = 'unknown'
                            try:
                                await service.client.create_label(project.id, name, action.color)
                            except GitLabError as exc:
                                if exc.detail.code != 'UNKNOWN_OUTCOME':
                                    label_errors[name] = exc.detail.code
                                    raise
                            try:
                                current = (await self._labels(service, project)).get(name)
                            except GitLabError:
                                raise GitLabError('UNKNOWN_OUTCOME', 'Label mungkin telah dibuat; read-back belum lengkap.') from None
                            if not current or current.color.lower() != action.color.lower():
                                label_errors[name] = 'UNKNOWN_OUTCOME'
                                raise GitLabError('UNKNOWN_OUTCOME', 'Hasil pembuatan label belum terverifikasi.')
                            labels[name] = current
                            label_errors.pop(name, None)
                            result.label_results[name] = 'available'
                    if blocked:
                        continue
                    result.items.append(await self._create_item(service, project, source, item))
                except GitLabError as exc:
                    result.items.append(_result(item, 'unknown' if exc.detail.code == 'UNKNOWN_OUTCOME' else 'conflict' if exc.detail.code == 'CONFLICT' else 'failed', reason=exc.detail.code))
                    if exc.detail.code in ('AUTH_FAILED', 'FORBIDDEN', 'RATE_LIMITED', 'INCOMPLETE', 'TIMEOUT', 'CONNECTION_FAILED'):
                        # Hentikan mutasi berikutnya; tetap laporkan item yang belum dicoba.
                        remaining = preview.items[len(result.items):]
                        result.items.extend(_result(rest, 'skipped', reason='STOPPED_AFTER_READ_OR_ACCESS_FAILURE') for rest in remaining)
                        break
                except Exception:
                    # Error setelah dispatch tidak boleh menghilangkan hasil sebelumnya.
                    key = self._key(service, project, source, item.item_id)
                    if len(self._uncertain) < MAX_UNCERTAIN:
                        self._uncertain.add(key)
                    result.items.append(_result(item, 'unknown', reason='UNEXPECTED_OUTCOME'))
            result.complete = not result.conflicts and all(item.status in ('created', 'skipped') for item in result.items)
            if not result.complete:
                result.error = ConnectionError(code='PARTIAL', message='Tidak semua item selesai; tinjau hasil per item sebelum preview ulang.')
            return result

    async def _create_item(self, service: IssueService, project: Project, source: str, item: Candidate) -> ItemResult:
        values = NewIssue(title=item.title, description=item.description, labels=item.labels, milestone_id=item.milestone_id)
        key = self._key(service, project, source, item.item_id)
        if key not in self._uncertain and len(self._uncertain) >= MAX_UNCERTAIN:
            raise GitLabError('CONFLICT', 'Batas outcome tidak pasti tercapai; create baru diblokir sampai rekonsiliasi.')
        self._uncertain.add(key)
        try:
            written = await service.create_issue(project.id, values, True)
        except GitLabError:
            self._uncertain.discard(key)
            raise
        reconciled = not written.verified
        if written.error and written.outcome == 'failed':
            self._uncertain.discard(key)
            if written.error.code in ('AUTH_FAILED', 'FORBIDDEN', 'RATE_LIMITED', 'TIMEOUT', 'CONNECTION_FAILED', 'INCOMPLETE'):
                raise GitLabError(written.error.code, 'Impor dihentikan setelah kegagalan izin/koneksi/rate limit.')
            return _result(item, 'failed', reason=written.error.code)
        # Baca ulang seluruh marker juga setelah timeout; tidak pernah retry POST secara buta.
        self._uncertain.add(self._key(service, project, source, item.item_id))
        try:
            index = await self._index(service, project, source)
        except GitLabError:
            return _result(item, 'unknown', written.issue, reason='RECONCILIATION_INCOMPLETE')
        matches = index.issues.get(item.item_id, [])
        if len(matches) != 1 or item.item_id in index.malformed:
            return _result(item, 'conflict' if len(matches) > 1 else 'unknown', reason='DUPLICATE_MARKER' if len(matches) > 1 else 'MARKER_NOT_VERIFIED')
        actual = matches[0]
        if written.issue_iid is not None and actual.iid != written.issue_iid:
            return _result(item, 'conflict', actual, reason='RECONCILIATION_IDENTITY_CHANGED')
        if not _matches(actual, item, ignore_state=True):
            return _result(item, 'partial', actual, reason='CREATED_CONTENT_CHANGED')
        self._uncertain.discard(self._key(service, project, source, item.item_id))
        if actual.state != item.state:
            if item.state != 'closed' or actual.state != 'opened':
                return _result(item, 'conflict', actual, reason='UNEXPECTED_CREATED_STATE')
            closed = await service.update_issue(project.id, actual.iid, IssueChanges(state='closed'), True)
            if not closed.verified:
                return _result(item, 'partial', closed.issue or actual, reason='CLOSE_NOT_VERIFIED', reconciled=reconciled or closed.reconciled)
            reconciled = reconciled or closed.reconciled
            actual = closed.issue
            if not _matches(actual, item):
                return _result(item, 'partial', actual, reason='MARKER_OR_CONTENT_CHANGED_AFTER_CLOSE')
        return _result(item, 'created', actual, reconciled=reconciled)
