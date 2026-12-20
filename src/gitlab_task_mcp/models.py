"""Kontrak input/output produksi; field respons GitLab dibatasi secara eksplisit."""

from datetime import date
import re
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, model_validator

PositiveId = Annotated[int, Field(gt=0, strict=True)]
PageSize = Annotated[int, Field(ge=1, le=100, strict=True)]


def validate_project(value: object) -> int | str:
    if type(value) is int and value > 0:
        return value
    if isinstance(value, str):
        if value.isascii() and value.isdigit() and int(value) > 0:
            return int(value)
        parts = value.split("/")
        if (
            len(parts) >= 2
            and all(part and part not in (".", "..") for part in parts)
            and not any(char.isspace() or ord(char) < 32 or char in ":?#%\\@" for char in value)
        ):
            return value
    raise ValueError("Project wajib berupa ID positif atau namespace/path lengkap, bukan URL.")


ProjectRef = Annotated[int | str, BeforeValidator(validate_project)]


def validate_text(value: object) -> str:
    if not isinstance(value, str) or not value.strip() or any(ord(char) < 32 for char in value):
        raise ValueError("Teks wajib terisi tanpa karakter kontrol.")
    return value


FilterText = Annotated[str, BeforeValidator(validate_text)]


def validate_label_names(value: object) -> list[str]:
    if not isinstance(value, list) or any(
        not isinstance(item, str) or not item.strip() or "," in item
        or any(ord(c) < 32 for c in item) for item in value
    ):
        raise ValueError("Label wajib berupa daftar nama terisi tanpa koma atau karakter kontrol.")
    return value


def validate_labels(value: object) -> list[str]:
    names = validate_label_names(value)
    if len(names) > 1 and any(item.lower() in ("none", "any") for item in names):
        raise ValueError("Filter label None/Any tidak dapat digabung dengan label lain.")
    return names


LabelsFilter = Annotated[list[str], BeforeValidator(validate_labels)]
LabelNames = Annotated[list[str], BeforeValidator(validate_label_names)]
Confirmed = Annotated[bool, Field(strict=True)]
Description = Annotated[str, Field(strict=True, max_length=1_048_576)]


def validate_due_date(value: object) -> date:
    if type(value) is date:
        return value
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        try:
            return date.fromisoformat(value)
        except ValueError:
            pass
    raise ValueError("Due date wajib berupa tanggal valid dengan format YYYY-MM-DD.")


DueDate = Annotated[date, BeforeValidator(validate_due_date)]


class Account(BaseModel):
    id: int = Field(gt=0, strict=True)
    username: str = Field(min_length=1, strict=True)
    name: str = Field(min_length=1, strict=True)


ErrorCode = Literal[
    "CONFIG_ERROR", "AUTH_FAILED", "FORBIDDEN", "NOT_FOUND", "TIMEOUT",
    "RATE_LIMITED", "CONNECTION_FAILED", "REDIRECT_REFUSED", "GITLAB_ERROR",
    "INVALID_RESPONSE", "INTERNAL_ERROR", "INVALID_INPUT", "INCOMPLETE",
    "CONFIRMATION_REQUIRED", "CONFLICT", "PARTIAL", "UNKNOWN_OUTCOME",
]


class ConnectionError(BaseModel):
    code: ErrorCode
    message: str
    retry_after_seconds: float | None = None


class ConnectionResult(BaseModel):
    authenticated: bool
    user: Account | None = None
    error: ConnectionError | None = None


class Project(BaseModel):
    id: PositiveId
    path_with_namespace: str = Field(min_length=1)
    web_url: str = Field(min_length=1)


class Label(BaseModel):
    id: PositiveId
    name: str = Field(min_length=1)
    color: str = Field(min_length=1)
    description: str | None = None


class Milestone(BaseModel):
    id: PositiveId
    title: str = Field(min_length=1)
    state: Literal["active", "closed"]
    description: str | None = None
    due_date: date | None = None
    start_date: date | None = None
    web_url: str | None = None


class Issue(BaseModel):
    iid: PositiveId
    project_id: PositiveId
    title: str = Field(min_length=1)
    state: Literal["opened", "closed"]
    web_url: str = Field(min_length=1)
    description: str | None = None
    labels: list[str] = Field(default_factory=list)
    milestone: Milestone | None = None
    assignees: list[Account] = Field(default_factory=list)
    due_date: date | None = None


class Pagination(BaseModel):
    page: PositiveId
    per_page: PageSize
    next_page: PositiveId | None = None
    total: int | None = Field(default=None, ge=0)
    total_pages: int | None = Field(default=None, ge=0)


class PageResult[T](BaseModel):
    items: list[T] = Field(default_factory=list)
    pagination: Pagination | None = None
    complete: bool = False
    error: ConnectionError | None = None


class ProjectPage[T](PageResult[T]):
    project: Project | None = None


class ProjectResult(BaseModel):
    project: Project | None = None
    error: ConnectionError | None = None


class IssueResult(BaseModel):
    project: Project | None = None
    issue: Issue | None = None
    error: ConnectionError | None = None


class IssueValues(BaseModel):
    model_config = ConfigDict(extra="forbid", hide_input_in_errors=True)

    title: FilterText | None = None
    description: Description | None = None
    labels: LabelNames | None = None
    milestone_id: PositiveId | None = None
    assignee_ids: list[PositiveId] | None = None
    due_date: DueDate | None = None


class NewIssue(IssueValues):
    title: FilterText


class IssueChanges(IssueValues):
    state: Literal["opened", "closed"] | None = None

    @model_validator(mode="after")
    def validate_changes(self) -> "IssueChanges":
        if not self.model_fields_set:
            raise ValueError("changes wajib memuat sedikitnya satu field yang akan diubah.")
        for name in ("title", "labels", "assignee_ids", "state"):
            if name in self.model_fields_set and getattr(self, name) is None:
                raise ValueError("Title/state tidak boleh null; gunakan daftar kosong untuk menghapus label/assignee.")
        return self


class WriteResult(IssueResult):
    outcome: Literal["created", "updated", "unchanged", "failed", "partial", "unknown"] = "failed"
    issue_iid: PositiveId | None = None
    verified: bool = False
    write_attempted: bool = False
    reconciled: bool = False
    unverified_fields: list[str] = Field(default_factory=list)
    unexpected_changes: list[str] = Field(default_factory=list)


class DeleteResult(ProjectResult):
    issue_iid: PositiveId | None = None
    outcome: Literal["deleted", "failed", "partial", "unknown"] = "failed"
    verified: bool = False
    write_attempted: bool = False
    reconciled: bool = False
    issue_absent: bool | None = None
