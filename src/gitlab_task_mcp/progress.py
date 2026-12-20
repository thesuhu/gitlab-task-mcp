"""Agregasi read-only; seluruh halaman dan identitas issue berasal dari GitLab."""

from collections import defaultdict
import html
from typing import Literal

from pydantic import BaseModel, Field

from gitlab_task_mcp.checklist_import import MARKER, SourceKey
from gitlab_task_mcp.gitlab_client import GitLabError
from gitlab_task_mcp.issues import IssueService
from gitlab_task_mcp.markdown_parser import digest
from gitlab_task_mcp.models import (
    ConnectionError, Issue, LabelsFilter, PositiveId, Project, ProjectRef,
)

GroupBy = Literal['category', 'labels']


class ProgressScope(BaseModel):
    project: ProjectRef
    labels: LabelsFilter | None = None
    milestone_id: PositiveId | None = None
    source_key: SourceKey | None = None
    group_by: GroupBy = 'category'


class ProgressCounts(BaseModel):
    total: int = 0
    opened: int = 0
    closed: int = 0
    progress_percent: float | None = None
    complete: bool = False


class CategoryProgress(ProgressCounts):
    name: str


class ProgressResult(ProgressCounts):
    project: Project | None = None
    scope: ProgressScope | None = None
    categories: list[CategoryProgress] = Field(default_factory=list)
    excluded_issues: int = 0
    error: ConnectionError | None = None


def _counts(states: list[str], complete: bool) -> dict:
    total = len(states)
    closed = states.count('closed')
    return dict(
        total=total, opened=total - closed, closed=closed, complete=complete,
        progress_percent=round(closed / total * 100, 1) if total and complete else None,
    )


def _source(description: str) -> tuple[str, str, str] | None:
    """Validasi envelope Tahap 4, bukan mencari nama sumber pada judul/body."""
    matches = list(MARKER.finditer(description))
    if not matches and '<!-- gitlab-task-mcp:' not in description:
        return None
    if (
        len(matches) != 1 or description.count('<!-- gitlab-task-mcp:') != 1
        or description[matches[0].end():].strip()
    ):
        raise ValueError('Marker sumber tidak lengkap atau ambigu.')
    header = description.split('\n\n', 1)[0].split('\n')
    if (
        len(header) not in (2, 3) or not header[0].startswith('Sumber checklist: ')
        or not header[1].startswith('Kategori: ')
        or len(header) == 3 and not header[2].startswith('Task induk: ')
    ):
        raise ValueError('Metadata kategori sumber tidak lengkap.')
    source_key = html.unescape(header[0].removeprefix('Sumber checklist: '))
    category = html.unescape(header[1].removeprefix('Kategori: '))
    source, item = matches[0].groups()
    if not source_key.strip() or not category.strip() or digest(source_key) != source:
        raise ValueError('Metadata sumber tidak cocok dengan marker.')
    return source, item, category


def _labels_match(issue: Issue, labels: list[str] | None) -> bool:
    if not labels:
        return True
    if len(labels) == 1 and labels[0].lower() == 'none':
        return not issue.labels
    if len(labels) == 1 and labels[0].lower() == 'any':
        return bool(issue.labels)
    return set(labels).issubset(issue.labels)


def _snapshot(issue: Issue, fields: set[str]) -> dict:
    snapshot = issue.model_dump(include=fields)
    if 'labels' in snapshot:
        snapshot['labels'] = sorted(set(issue.labels))
    return snapshot


class ProgressService:
    def __init__(self, issues: IssueService) -> None:
        self.issues = issues

    async def get_progress(self, scope: ProgressScope) -> ProgressResult:
        result = ProgressResult(scope=scope)
        try:
            target = await self.issues.resolve_project(scope.project)
        except GitLabError as exc:
            result.error = exc.detail
            return result
        result.project = target
        result.scope = scope.model_copy(update={'project': target.id})
        params = {'scope': 'all', 'state': 'all', 'order_by': 'created_at', 'sort': 'asc'}
        if scope.labels:
            params['labels'] = ','.join(scope.labels)
        # Issues API memakai milestone *title* atau milestone_id timebox string.
        # Cocokkan ID numerik lokal, termasuk milestone group/inherited.
        page = await self.issues.client.list_all(
            f'projects/{target.id}/issues', Issue, params=params,
        )
        required = {'state'}
        if scope.labels or scope.group_by == 'labels':
            required.add('labels')
        if scope.source_key is not None or scope.group_by == 'category':
            required.add('description')
        if scope.milestone_id is not None:
            required.add('milestone')

        unique: dict[tuple[int, int], Issue] = {}
        excluded: set[tuple[int, int]] = set()
        for issue in page.items:
            key = (issue.project_id, issue.iid)
            if issue.project_id != target.id or not required.issubset(issue.model_fields_set):
                excluded.add(key)
            if key in unique:
                # Dua snapshot relevan yang berbeda tidak dipilih secara arbitrer.
                if _snapshot(issue, required) != _snapshot(unique[key], required):
                    excluded.add(key)
            else:
                unique[key] = issue

        states: list[str] = []
        groups: dict[str, list[str]] = defaultdict(list)
        for key, issue in unique.items():
            if key in excluded:
                continue
            if not _labels_match(issue, scope.labels):
                continue
            if scope.milestone_id is not None and (
                issue.milestone is None or issue.milestone.id != scope.milestone_id
            ):
                continue
            source = None
            if scope.source_key is not None or scope.group_by == 'category':
                try:
                    source = _source(issue.description or '')
                except ValueError:
                    excluded.add(key)
                    continue
            if scope.source_key is not None and (
                source is None or source[0] != digest(scope.source_key)
            ):
                continue
            states.append(issue.state)
            if scope.group_by == 'labels':
                categories = set(issue.labels) or {'(tanpa label)'}
            else:
                categories = {source[2] if source else '(tanpa heading)'}
            for category in categories:
                groups[category].append(issue.state)

        complete = page.complete and not excluded and (
            page.pagination is None or page.pagination.total is None
            or page.pagination.total == len(unique)
        )
        result.error = page.error
        if not complete and result.error is None:
            result.error = ConnectionError(
                code='INCOMPLETE',
                message='Data progres tidak lengkap atau snapshot issue ambigu; hitungan hanya mencakup issue terverifikasi.',
            )
        result.excluded_issues = len(excluded)
        for name, value in _counts(states, complete).items():
            setattr(result, name, value)
        result.categories = [
            CategoryProgress(name=name, **_counts(groups[name], complete)) for name in sorted(groups)
        ]
        return result
