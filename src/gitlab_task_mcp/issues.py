"""Layanan project/issue dengan target eksplisit dan verifikasi operasi tulis."""

from typing import Any, Literal
from urllib.parse import quote

from pydantic import BaseModel

from gitlab_task_mcp.gitlab_client import GitLabClient, GitLabError
from gitlab_task_mcp.models import (
    Account, ConnectionError, DeleteResult, Issue, IssueChanges, IssueResult, Label, Milestone,
    NewIssue, PageResult, Project, ProjectPage, ProjectRef, ProjectResult, WriteResult,
)


class IssueService:
    def __init__(self, client: GitLabClient) -> None:
        self.client = client

    async def resolve_project(self, project: ProjectRef) -> Project:
        response = await self.client.get(f"projects/{quote(str(project), safe='')}")
        result = self.client.parse(Project, self.client.decode(response))
        if (
            isinstance(project, int) and result.id != project
            or isinstance(project, str) and result.path_with_namespace.casefold() != project.casefold()
        ):
            raise GitLabError("INVALID_RESPONSE", "Identitas project pada respons tidak sesuai target.")
        return result

    async def get_project(self, project: ProjectRef) -> ProjectResult:
        return ProjectResult(project=await self.resolve_project(project))

    async def list_projects(
        self, search: str | None = None, page: int = 1, per_page: int = 20,
    ) -> PageResult[Project]:
        params = {"membership": "true"}
        if search is not None:
            params["search"] = search
        return await self.client.list_page("projects", Project, page=page, per_page=per_page, params=params)

    async def list_issues(
        self, project: ProjectRef, state: Literal["all", "opened", "closed"] = "all",
        labels: list[str] | None = None, milestone: str | None = None,
        search: str | None = None, page: int = 1, per_page: int = 20,
    ) -> ProjectPage[Issue]:
        target = await self.resolve_project(project)
        params = {"scope": "all", "state": state}
        if labels:
            params["labels"] = ",".join(labels)
        if milestone is not None:
            params["milestone"] = milestone
        if search is not None:
            params["search"] = search
        try:
            result = await self.client.list_page(
                f"projects/{target.id}/issues", Issue, page=page, per_page=per_page, params=params,
            )
            if any(issue.project_id != target.id for issue in result.items):
                raise GitLabError("INVALID_RESPONSE", "Respons issue memuat project yang tidak sesuai target.")
        except GitLabError as exc:
            return ProjectPage[Issue](project=target, error=exc.detail)
        return ProjectPage[Issue](project=target, **result.model_dump())

    async def get_issue(self, project: ProjectRef, issue_iid: int) -> IssueResult:
        target = await self.resolve_project(project)
        try:
            issue = await self._read_issue(target, issue_iid)
        except GitLabError as exc:
            return IssueResult(project=target, error=exc.detail)
        return IssueResult(project=target, issue=issue)

    async def list_labels(self, project: ProjectRef) -> ProjectPage[Label]:
        return await self._metadata(project, "labels", Label)

    async def list_milestones(self, project: ProjectRef) -> ProjectPage[Milestone]:
        return await self._metadata(project, "milestones", Milestone)

    async def list_project_members(self, project: ProjectRef) -> ProjectPage[Account]:
        return await self._metadata(project, "members/all", Account)

    async def _metadata[T: BaseModel](
        self, project: ProjectRef, resource: str, model: type[T],
    ) -> ProjectPage[T]:
        target = await self.resolve_project(project)
        result = await self.client.list_all(f"projects/{target.id}/{resource}", model)
        return ProjectPage[model](project=target, **result.model_dump())

    async def _read_issue(self, target: Project, issue_iid: int, *, require_complete: bool = False) -> Issue:
        response = await self.client.get(f"projects/{target.id}/issues/{issue_iid}")
        issue = self.client.parse(Issue, self.client.decode(response))
        if issue.project_id != target.id or issue.iid != issue_iid:
            raise GitLabError("INVALID_RESPONSE", "Identitas issue pada respons tidak sesuai target.")
        if require_complete and not {
            "title", "description", "labels", "milestone", "assignees", "due_date", "state",
        }.issubset(issue.model_fields_set):
            raise GitLabError("INVALID_RESPONSE", "Snapshot issue belum lengkap untuk memverifikasi write.")
        return issue

    async def create_issue(self, project: ProjectRef, values: NewIssue, confirmed: bool) -> WriteResult:
        _require_confirmation(confirmed)
        target = await self.resolve_project(project)
        fields = values.model_dump(exclude_none=True)
        try:
            await self._validate_metadata(target, fields)
        except GitLabError as exc:
            return WriteResult(project=target, error=exc.detail)
        return await self._write_and_verify(target, fields, before=None)

    async def update_issue(
        self, project: ProjectRef, issue_iid: int, changes: IssueChanges, confirmed: bool,
    ) -> WriteResult:
        _require_confirmation(confirmed)
        target = await self.resolve_project(project)
        fields = changes.model_dump(exclude_unset=True)
        try:
            before = await self._read_issue(target, issue_iid, require_complete=True)
            await self._validate_metadata(target, fields)
        except GitLabError as exc:
            return WriteResult(project=target, issue_iid=issue_iid, error=exc.detail)
        expected = _expected(fields)
        snapshot = _snapshot(before)
        if all(snapshot[name] == value for name, value in expected.items()):
            return WriteResult(project=target, issue=before, issue_iid=issue_iid, outcome="unchanged", verified=True)
        return await self._write_and_verify(target, fields, before=before)

    async def delete_issue(
        self, project: ProjectRef, issue_iid: int, confirmed: bool,
    ) -> DeleteResult:
        _require_confirmation(confirmed)
        result = DeleteResult(issue_iid=issue_iid)
        try:
            target = await self.resolve_project(project)
            result.project = target
            await self._read_issue(target, issue_iid)
        except GitLabError as exc:
            result.error = exc.detail
            return result

        result.write_attempted = True
        try:
            await self.client.delete_issue(target.id, issue_iid)
        except GitLabError as exc:
            if exc.detail.code not in ("UNKNOWN_OUTCOME", "NOT_FOUND"):
                result.error = exc.detail
                return result
            result.reconciled = True
        except Exception:
            # An unexpected failure after dispatch cannot establish that DELETE failed.
            result.reconciled = True

        try:
            try:
                await self._read_issue(target, issue_iid)
            except GitLabError as exc:
                if exc.detail.code != "NOT_FOUND":
                    raise
                # A 404 can also mean lost access. Recheck the canonical project.
                current = await self.resolve_project(target.id)
                if current.path_with_namespace != target.path_with_namespace:
                    raise GitLabError("CONFLICT", "Project identity changed during delete verification.")
                result.issue_absent = True
            else:
                result.issue_absent = False
        except Exception as exc:
            result.outcome = "unknown"
            detail = exc.detail if isinstance(exc, GitLabError) else None
            result.error = ConnectionError(
                code="UNKNOWN_OUTCOME",
                message="Deletion could not be verified. Inspect project access and issue state before any further write.",
                retry_after_seconds=detail.retry_after_seconds if detail else None,
            )
            return result

        if result.issue_absent and not result.reconciled:
            result.outcome = "deleted"
            result.verified = True
        elif result.reconciled:
            result.outcome = "unknown"
            result.error = ConnectionError(
                code="UNKNOWN_OUTCOME",
                message="DELETE was not acknowledged. Read-only reconciliation is reported in issue_absent; absence does not prove deletion. Do not retry automatically.",
            )
        else:
            result.outcome = "partial"
            result.error = ConnectionError(
                code="PARTIAL", message="DELETE returned success but the issue is still readable. Inspect its state before any further write.",
            )
        return result

    async def _validate_metadata(self, target: Project, fields: dict[str, Any]) -> None:
        for name, endpoint, model, identity in (
            ("labels", "labels", Label, "name"),
            ("milestone_id", "milestones", Milestone, "id"),
            ("assignee_ids", "members/all", Account, "id"),
        ):
            requested = fields.get(name)
            if not requested:
                continue
            result = await self.client.list_all(f"projects/{target.id}/{endpoint}", model)
            if result.error:
                raise GitLabError(result.error.code, "Validasi metadata gagal; write tidak dilakukan.", result.error.retry_after_seconds)
            if not result.complete:
                raise GitLabError("INCOMPLETE", "Metadata belum lengkap; write tidak dilakukan.")
            allowed = {getattr(item, identity) for item in result.items}
            wanted = set(requested) if isinstance(requested, list) else {requested}
            if not wanted.issubset(allowed):
                raise GitLabError("INVALID_INPUT", "Label, milestone, atau assignee tidak tersedia pada target project.")

    async def _write_and_verify(
        self, target: Project, fields: dict[str, Any], before: Issue | None,
    ) -> WriteResult:
        issue_iid = before.iid if before else None
        expected = _expected(fields)
        if before is None:
            expected["state"] = "opened"
        payload = _payload(fields)
        try:
            self.client.validate_write_payload(payload)
        except GitLabError as exc:
            return WriteResult(project=target, issue_iid=issue_iid, error=exc.detail)
        uncertain = False
        try:
            try:
                if before is None:
                    response = await self.client.create_issue(target.id, payload)
                    data = self.client.decode(response)
                    if (
                        not isinstance(data, dict) or type(data.get("iid")) is not int
                        or data["iid"] <= 0 or type(data.get("project_id")) is not int
                        or data["project_id"] != target.id
                    ):
                        raise GitLabError("UNKNOWN_OUTCOME", "Identitas issue baru belum pasti; jangan ulangi create.")
                    issue_iid = data["iid"]
                else:
                    await self.client.update_issue(target.id, before.iid, payload)
            except GitLabError as exc:
                if exc.detail.code != "UNKNOWN_OUTCOME":
                    # JSON create yang rusak datang sesudah POST berhasil, bukan kegagalan write.
                    if before is None and exc.detail.code == "INVALID_RESPONSE":
                        return _unknown(target, issue_iid, expected)
                    return WriteResult(project=target, issue_iid=issue_iid, write_attempted=True, error=exc.detail)
                uncertain = True
                if issue_iid is None:
                    return _unknown(target, None, expected)
            if issue_iid is None:
                return _unknown(target, None, expected)
            actual = await self._read_issue(target, issue_iid, require_complete=True)
            snapshot = _snapshot(actual)
            unverified = sorted(name for name, value in expected.items() if snapshot[name] != value)
            unexpected = sorted(
                name for name, value in (_snapshot(before).items() if before else [])
                if name not in expected and snapshot[name] != value
            )
            if unverified or unexpected:
                return WriteResult(
                    project=target, issue=actual, issue_iid=issue_iid, write_attempted=True,
                    reconciled=uncertain, outcome="unknown" if uncertain else "partial",
                    unverified_fields=unverified, unexpected_changes=unexpected,
                    error=ConnectionError(
                        code="UNKNOWN_OUTCOME" if uncertain else "PARTIAL",
                        message="Hasil belum sesuai seluruh perubahan atau field lain berubah. Periksa issue aktual; tidak ada retry/rollback otomatis.",
                    ),
                )
            return WriteResult(
                project=target, issue=actual, issue_iid=issue_iid, verified=True,
                write_attempted=True, reconciled=uncertain, outcome="updated" if before else "created",
            )
        except Exception:
            # Setelah dispatch, kegagalan parsing, read-back, dan error tak terduga tidak
            # boleh dilaporkan sebagai write gagal yang aman diulang.
            return _unknown(target, issue_iid, expected)


def _require_confirmation(confirmed: bool) -> None:
    if confirmed is not True:
        raise GitLabError("CONFIRMATION_REQUIRED", "Persetujuan eksplisit pengguna dan confirmed=true wajib sebelum write.")


def _snapshot(issue: Issue) -> dict[str, Any]:
    return {
        "title": issue.title, "description": issue.description or "",
        "labels": sorted(set(issue.labels)),
        "milestone_id": issue.milestone.id if issue.milestone else None,
        "assignee_ids": sorted({account.id for account in issue.assignees}),
        "due_date": issue.due_date, "state": issue.state,
    }


def _expected(fields: dict[str, Any]) -> dict[str, Any]:
    expected = fields.copy()
    for name in ("labels", "assignee_ids"):
        if name in expected:
            expected[name] = sorted(set(expected[name]))
    if "description" in expected:
        expected["description"] = expected["description"] or ""
    return expected


def _payload(fields: dict[str, Any]) -> dict[str, Any]:
    payload = fields.copy()
    if "state" in payload:
        payload["state_event"] = "close" if payload.pop("state") == "closed" else "reopen"
    if "labels" in payload:
        payload["labels"] = ",".join(payload["labels"])
    if "milestone_id" in payload and payload["milestone_id"] is None:
        payload["milestone_id"] = 0
    if "assignee_ids" in payload and not payload["assignee_ids"]:
        payload["assignee_ids"] = [0]
    if "due_date" in payload:
        payload["due_date"] = payload["due_date"].isoformat() if payload["due_date"] else ""
    if "description" in payload and payload["description"] is None:
        payload["description"] = ""
    return payload


def _unknown(target: Project, issue_iid: int | None, expected: dict[str, Any]) -> WriteResult:
    return WriteResult(
        project=target, issue_iid=issue_iid, outcome="unknown", write_attempted=True,
        unverified_fields=sorted(expected),
        error=ConnectionError(
            code="UNKNOWN_OUTCOME",
            message="Write mungkin telah diterapkan, tetapi hasil belum terverifikasi. Rekonsiliasi secara read-only sebelum retry; jangan membuat ulang berdasarkan judul saja.",
        ),
    )
