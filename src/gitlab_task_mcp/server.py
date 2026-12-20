"""Registrasi tools produksi dan entry point transport stdio."""

import logging
from collections.abc import Awaitable, Callable
from importlib.metadata import version
from typing import Annotated, Literal

import httpx
from mcp.server.mcpserver import MCPServer
from mcp.types import CallToolResult, TextContent, ToolAnnotations
from pydantic import BaseModel

from gitlab_task_mcp import gitlab_client
from gitlab_task_mcp.checklist_import import (
    CategoryLabels, HexId, ImportManager, ImportResult, PreviewResult, SourceKey,
)
from gitlab_task_mcp.config import ConfigurationError, Settings, configure_logging
from gitlab_task_mcp.issues import IssueService
from gitlab_task_mcp.progress import GroupBy, ProgressResult, ProgressScope, ProgressService
from gitlab_task_mcp.models import (
    Account, Confirmed, ConnectionError, ConnectionResult, DeleteResult, Description, DueDate,
    FilterText, Issue, IssueChanges, IssueResult, Label, LabelNames, LabelsFilter,
    Milestone, NewIssue, PageResult, PageSize, PositiveId, Project, ProjectPage,
    ProjectRef, ProjectResult, WriteResult,
)

logger = logging.getLogger(__name__)
READ_ONLY = ToolAnnotations(
    read_only_hint=True, destructive_hint=False, idempotent_hint=True, open_world_hint=True
)


def _tool_result(result: BaseModel) -> CallToolResult:
    error = getattr(result, "error", None)
    if error:
        logger.warning("Operasi GitLab: %s", error.code)
    return CallToolResult(
        content=[TextContent(type="text", text=result.model_dump_json())],
        structured_content=result.model_dump(mode="json"), is_error=error is not None,
    )


def create_server(
    settings: Settings | None = None, *, transport: httpx.AsyncBaseTransport | None = None
) -> MCPServer:
    server = MCPServer("gitlab-task-mcp", version=version("gitlab-task-mcp"), log_level=None)
    imports = ImportManager()

    async def execute[T: BaseModel](
        operation: Callable[[IssueService], Awaitable[T]], result_type: type[T],
    ) -> CallToolResult:
        try:
            config = settings if settings is not None else Settings.from_env()
            async with gitlab_client.GitLabClient(config, transport=transport) as client:
                result = await operation(IssueService(client))
        except ConfigurationError as exc:
            result = result_type(error=ConnectionError(code="CONFIG_ERROR", message=str(exc)))
        except gitlab_client.GitLabError as exc:
            result = result_type(error=exc.detail)
        except Exception:
            result = result_type(error=ConnectionError(
                code="INTERNAL_ERROR", message="Operasi GitLab gagal secara internal."
            ))
        return _tool_result(result)

    @server.tool(annotations=READ_ONLY)
    async def check_connection() -> Annotated[CallToolResult, ConnectionResult]:
        """Periksa autentikasi instance GitLab terkonfigurasi dan identitas akun terbatas."""
        try:
            config = settings if settings is not None else Settings.from_env()
            result = await gitlab_client.check_connection(config, transport=transport)
        except ConfigurationError as exc:
            result = ConnectionResult(
                authenticated=False, error=ConnectionError(code="CONFIG_ERROR", message=str(exc))
            )
        except Exception:
            # Jangan teruskan raw exception ke SDK: dapat memuat credential atau response.
            result = ConnectionResult(
                authenticated=False,
                error=ConnectionError(code="INTERNAL_ERROR", message="Pemeriksaan koneksi gagal secara internal."),
            )
        return _tool_result(result)

    @server.tool(annotations=READ_ONLY)
    async def list_projects(
        search: FilterText | None = None, page: PositiveId = 1, per_page: PageSize = 20,
    ) -> Annotated[CallToolResult, PageResult[Project]]:
        """Daftar project keanggotaan akun, dengan pencarian dan pagination eksplisit."""
        return await execute(lambda service: service.list_projects(search, page, per_page), PageResult[Project])

    @server.tool(annotations=READ_ONLY)
    async def get_project(project: ProjectRef) -> Annotated[CallToolResult, ProjectResult]:
        """Resolve ID positif atau namespace/path lengkap menjadi identitas project kanonik."""
        return await execute(lambda service: service.get_project(project), ProjectResult)

    @server.tool(annotations=READ_ONLY)
    async def list_issues(
        project: ProjectRef, state: Literal["all", "opened", "closed"] = "all",
        labels: LabelsFilter | None = None, milestone: FilterText | None = None,
        search: FilterText | None = None, page: PositiveId = 1, per_page: PageSize = 20,
    ) -> Annotated[CallToolResult, ProjectPage[Issue]]:
        """Daftar issue target eksplisit; milestone memakai judul, labels memakai semua nama (AND)."""
        return await execute(
            lambda service: service.list_issues(project, state, labels, milestone, search, page, per_page),
            ProjectPage[Issue],
        )

    @server.tool(annotations=READ_ONLY)
    async def get_progress(
        project: ProjectRef, labels: LabelsFilter | None = None,
        milestone_id: PositiveId | None = None, source_key: SourceKey | None = None,
        group_by: GroupBy = 'category',
    ) -> Annotated[CallToolResult, ProgressResult]:
        """Hitung seluruh issue opened/closed unik. Filter digabung AND; category memakai heading impor, labels dapat overlap. Persentase null bila kosong/tidak lengkap."""
        scope = ProgressScope(
            project=project, labels=labels, milestone_id=milestone_id,
            source_key=source_key, group_by=group_by,
        )
        return await execute(lambda service: ProgressService(service).get_progress(scope), ProgressResult)

    @server.tool(annotations=READ_ONLY)
    async def get_issue(
        project: ProjectRef, issue_iid: PositiveId,
    ) -> Annotated[CallToolResult, IssueResult]:
        """Baca detail issue menurut project dan IID lokal project, bukan ID global issue."""
        return await execute(lambda service: service.get_issue(project, issue_iid), IssueResult)

    @server.tool(annotations=READ_ONLY)
    async def list_labels(project: ProjectRef) -> Annotated[CallToolResult, ProjectPage[Label]]:
        """Baca seluruh halaman label yang tersedia pada target project eksplisit."""
        return await execute(lambda service: service.list_labels(project), ProjectPage[Label])

    @server.tool(annotations=READ_ONLY)
    async def list_milestones(project: ProjectRef) -> Annotated[CallToolResult, ProjectPage[Milestone]]:
        """Baca seluruh halaman milestone project tanpa membuat milestone."""
        return await execute(lambda service: service.list_milestones(project), ProjectPage[Milestone])

    @server.tool(annotations=READ_ONLY)
    async def list_project_members(project: ProjectRef) -> Annotated[CallToolResult, ProjectPage[Account]]:
        """Baca seluruh halaman anggota termasuk inherited; hanya ID, username, dan nama."""
        return await execute(lambda service: service.list_project_members(project), ProjectPage[Account])

    @server.tool(annotations=ToolAnnotations(
        read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=True,
    ))
    async def create_issue(
        project: ProjectRef, title: FilterText, description: Description | None = None,
        labels: LabelNames | None = None, milestone_id: PositiveId | None = None,
        assignee_ids: list[PositiveId] | None = None, due_date: DueDate | None = None,
        confirmed: Confirmed = False,
    ) -> Annotated[CallToolResult, WriteResult]:
        """Buat issue hanya setelah persetujuan eksplisit. Metadata harus existing; hasil dibaca ulang. Jangan retry create yang UNKNOWN_OUTCOME."""
        if not confirmed:
            return _tool_result(WriteResult(error=ConnectionError(
                code="CONFIRMATION_REQUIRED", message="Persetujuan eksplisit pengguna dan confirmed=true wajib sebelum write.",
            )))
        values = NewIssue(
            title=title, description=description, labels=labels, milestone_id=milestone_id,
            assignee_ids=assignee_ids, due_date=due_date,
        )
        return await execute(lambda service: service.create_issue(project, values, confirmed), WriteResult)

    @server.tool(annotations=ToolAnnotations(
        read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=True,
    ))
    async def update_issue(
        project: ProjectRef, issue_iid: PositiveId, changes: IssueChanges, confirmed: Confirmed = False,
    ) -> Annotated[CallToolResult, WriteResult]:
        """Ubah hanya field changes yang disetujui. labels/assignee_ids mengganti daftar secara eksplisit; state opened/closed membuka/menutup issue. Hasil diverifikasi lewat GET."""
        if not confirmed:
            return _tool_result(WriteResult(error=ConnectionError(
                code="CONFIRMATION_REQUIRED", message="Persetujuan eksplisit pengguna dan confirmed=true wajib sebelum write.",
            )))
        return await execute(lambda service: service.update_issue(project, issue_iid, changes, confirmed), WriteResult)

    @server.tool(annotations=ToolAnnotations(
        read_only_hint=False, destructive_hint=True, idempotent_hint=True, open_world_hint=True,
    ))
    async def delete_issue(
        project: ProjectRef, issue_iid: PositiveId, confirmed: Confirmed = False,
    ) -> Annotated[CallToolResult, DeleteResult]:
        """Delete one issue after explicit approval of its project and IID. Read get_issue before approving. This is destructive, not closing. Never retry an uncertain DELETE automatically; inspect outcome and issue_absent."""
        if not confirmed:
            return _tool_result(DeleteResult(issue_iid=issue_iid, error=ConnectionError(
                code="CONFIRMATION_REQUIRED", message="Explicit user approval and confirmed=true are required before deleting an issue.",
            )))
        return await execute(lambda service: service.delete_issue(project, issue_iid, confirmed), DeleteResult)

    @server.tool(annotations=READ_ONLY)
    async def preview_checklist_import(
        project: ProjectRef, source_key: SourceKey, markdown_content: Description,
        milestone_id: PositiveId | None = None, category_labels: CategoryLabels | None = None,
    ) -> Annotated[CallToolResult, PreviewResult]:
        """Preview checklist tanpa write. Terima isi Markdown, bukan path/URL. Kategori memakai heading path dipisahkan ' / '. Label baru wajib warna eksplisit. Plan mengikat target dan kedaluwarsa dalam 15 menit."""
        return await execute(
            lambda service: imports.preview(service, project, source_key, markdown_content, milestone_id, category_labels),
            PreviewResult,
        )

    @server.tool(annotations=ToolAnnotations(
        read_only_hint=False, destructive_hint=False, idempotent_hint=False, open_world_hint=True,
    ))
    async def import_checklist(
        plan_id: FilterText, confirmed: Confirmed = False, approved_item_ids: list[HexId] | None = None,
    ) -> Annotated[CallToolResult, ImportResult]:
        """Eksekusi hanya plan preview yang disetujui. confirmed=true memerlukan persetujuan manusia; subset ID membatasi item dan pembuatan label yang terkait. Tidak menimpa issue existing; plan sekali pakai dan write tidak retry buta."""
        if not confirmed:
            return _tool_result(ImportResult(error=ConnectionError(
                code='CONFIRMATION_REQUIRED', message='Preview dan persetujuan eksplisit wajib sebelum impor.',
            )))
        return await execute(lambda service: imports.execute(service, plan_id, confirmed, approved_item_ids), ImportResult)

    return server


def main() -> None:
    server = create_server()
    configure_logging()
    server.run(transport="stdio")
