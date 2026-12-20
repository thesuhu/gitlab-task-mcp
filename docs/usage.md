# Tools and workflows

Start with `check_connection`, then use `list_projects` and `get_project` to choose a target. Each project operation requires an explicit project ID or full `namespace/project` path; a project URL, short name, or manually URL-encoded path is not accepted. `issue_iid` means the issue's number within that project, not its global GitLab ID.

## Available tools

A `?` marks an optional parameter. Discovery through your MCP client provides the exact input and output schemas.

| Tool | Access | Parameters |
| --- | --- | --- |
| `check_connection` | Read | None. |
| `list_projects` | Read | `search?`, `page=1`, `per_page=20`. Lists membership projects. |
| `get_project` | Read | `project`. |
| `list_issues` | Read | `project`, `state=all`, `labels?`, `milestone?`, `search?`, `page=1`, `per_page=20`. |
| `get_issue` | Read | `project`, `issue_iid`. |
| `list_labels` | Read | `project`. |
| `list_milestones` | Read | `project`. |
| `list_project_members` | Read | `project`. Includes inherited members. |
| `create_issue` | Write | `project`, `title`, `description?`, `labels?`, `milestone_id?`, `assignee_ids?`, `due_date?`, `confirmed=false`. |
| `update_issue` | Write | `project`, `issue_iid`, `changes`, `confirmed=false`. |
| `delete_issue` | Write | `project`, `issue_iid`, `confirmed=false`. Deletes one issue. |
| `preview_checklist_import` | Read | `project`, `source_key`, `markdown_content`, `milestone_id?`, `category_labels?`. |
| `import_checklist` | Write | `plan_id`, `confirmed=false`, `approved_item_ids?`. Target is fixed by the preview. |
| `get_progress` | Read | `project`, `labels?`, `milestone_id?`, `source_key?`, `group_by=category`. |

Results are structured objects with relevant project identity, data, completeness/verification indicators, and safe error details. A reported MCP error can still contain partial results; inspect those before retrying.

## Reading issues and metadata

`state` accepts `all`, `opened`, or `closed`. Label names are combined with AND; `['None']` and `['Any']` are special filters that must be used alone. Label names containing commas are not accepted. `list_issues.milestone` is a milestone title; `get_progress.milestone_id` is a positive numeric ID.

`list_projects` and `list_issues` return one page at a time. `per_page` is 1–100. Follow `pagination.next_page` until it is absent; `total` and `total_pages` can be unavailable. A page result is `complete=true` only when it contains the entire collection, not merely because the current page is the last. Metadata tools collect all available pages automatically.

GET requests retry at most twice for transport failures, timeouts, and HTTP 429/502/503/504. Backoff is 0.5 and 1 second unless `Retry-After` is supplied. Waits exceeding five seconds are returned to the caller through `retry_after_seconds`. `check_connection` does not retry.

## Creating and updating issues

Review the project, issue, and requested changes before setting `confirmed=true`. The default is false and prevents writes. Client approval controls are still needed: the flag alone cannot prove human approval.

`create_issue` creates an opened issue. Use `update_issue` to close it or reopen an existing issue:

```json
{
  "project": "group/project",
  "issue_iid": 42,
  "changes": {"state": "closed"},
  "confirmed": true
}
```

`changes` accepts only `title`, `description`, `labels`, `milestone_id`, `assignee_ids`, `due_date`, and `state`. Fields omitted from `changes` are not sent. State is `opened` or `closed`; dates use `YYYY-MM-DD`.

- `labels` and `assignee_ids` replace the whole corresponding list; `[]` clears it.
- `milestone_id=null`, `due_date=null`, and `description=null` clear those fields on update.
- Title, state, labels, and assignee IDs cannot be null. An empty changes object is rejected.
- Labels, milestones, and assignees must already be available on the target project. The importer has a separate previewed label-creation option.

Writes are not automatically retried. The server reads back results and returns `outcome`, `verified`, `write_attempted`, `reconciled`, `unverified_fields`, and `unexpected_changes` as applicable. Outcomes include `created`, `updated`, `unchanged`, `failed`, `partial`, and `unknown`.

An uncertain create with no known IID must be investigated before another create. Updates may be reconciled by reading the same issue. There is no automatic rollback of independent changes or transaction against concurrent edits.

## Deleting an issue

Read `get_issue` first and obtain explicit approval for the exact project and IID before calling `delete_issue` with `confirmed=true`. Deletion is destructive; closing an issue with `update_issue` preserves it. The server does not back up or restore deleted issues and has no bulk-delete tool. GitLab enforces the account's [delete permissions](https://docs.gitlab.com/api/issues/#delete-an-issue); API scope alone does not grant permission.

```json
{"project": "group/project", "issue_iid": 42, "confirmed": true}
```

The server resolves the project, reads the issue's identity, sends one DELETE, and checks the result using read-only requests. Results include `project`, `issue_iid`, `outcome`, `verified`, `write_attempted`, `reconciled`, `issue_absent`, and `error`:

| Outcome | Meaning |
| --- | --- |
| `deleted` | DELETE returned 204, the issue read returned 404, and the same canonical project remained accessible. `verified=true`, `issue_absent=true`. |
| `failed` | Preflight failed or GitLab rejected DELETE. Check `write_attempted` and the error. A preflight 404 is not reported as a successful deletion. |
| `partial` | DELETE returned 204 but the issue was still readable. `verified=false`, `issue_absent=false`. |
| `unknown` | DELETE was not acknowledged, or read-back could not establish the result. `verified=false`; inspect GitLab before any further write. |

`issue_absent` is `true` or `false` only after read-back establishes visibility and, for absence, project access; otherwise it is `null`. Absence alone cannot distinguish deletion from lost access to an issue. `reconciled=true` means an uncertain DELETE triggered read-only reconciliation, not that deletion was proved. Timeouts, redirects, server errors, and an unacknowledged DELETE remain `unknown` even when reconciliation observes absence. DELETE is never retried automatically; its MCP idempotency annotation does not authorize another write.

Deleting an imported issue also removes its source/item marker. A fresh import preview may therefore propose creating that item again. The importer never deletes issues automatically.

## Importing Markdown checklists

Send Markdown text to `preview_checklist_import`, not a file path or URL. Your MCP client can read a file and supply its contents.

```markdown
# Release

## API

- [ ] Add pagination <!-- task-id: api-pagination -->
  Keep response links in the API documentation.
- [x] Document authentication <!-- task-id: auth-docs -->
```

`[ ]` creates an opened issue; `[x]` and `[X]` create closed issues. Closed items are created as opened and then closed and verified. Heading paths become categories in issue descriptions. Notes, links, and parent-task context are preserved; code examples and non-checklist list items are ignored. Assignees, deadlines, and priority are not inferred.

Use a stable `source_key`, such as `release-checklist`, on every import of the same checklist. Explicit `task-id` comments preserve identity through edits; otherwise identity is derived from the normalized heading path and task text. Changing the source key changes the import identity.

The preview returns a temporary `plan_id` and per-item actions: `create`, `skip`, or `conflict`. Review the target, tasks, states, labels, milestone, and conflicts before executing. `import_checklist` accepts only that plan and an optional subset of `approved_item_ids`; it does not accept a replacement target or Markdown input.

Preview plans expire after 15 minutes, are single use, and are invalid after restart. Input is limited to 1 MiB and 500 tasks. If a plan expires or fails, inspect the results and request a new preview.

### Categories and labels

Categories are always kept in issue descriptions. To also apply labels, provide an optional mapping from heading paths, separated by ` / `, to existing label names or proposed new labels:

```json
{
  "Release / API": ["backend", {"name": "release-api", "color": "#112233"}]
}
```

A heading-prefix mapping also applies to descendants. New labels require an explicit color and approval in the preview; only labels needed by selected items are created. Milestones must already exist.

### Reimport and recovery

GitLab issue descriptions store source/item identity markers. An identical reimport skips recognized items. Duplicate markers, changed imported content/state, duplicate input identities, missing source items, or ambiguous fallback changes produce conflicts. Titles alone are not used for deduplication, and unmarked existing issues are not assumed to match.

The importer does not overwrite existing issues, reverse GitLab task state, or delete issues when items disappear from Markdown. Review conflicts and use an explicitly approved `update_issue` operation when appropriate.

Each execution returns per-item statuses: `created`, `skipped`, `conflict`, `failed`, `partial`, or `unknown`. A timeout can occur after a write has succeeded. Inspect GitLab and reconcile uncertain results before retrying. Restarting is not proof that an unknown create failed. Avoid concurrent imports of the same project/source from separate processes.

## Tracking progress

`get_progress` reads all relevant opened and closed issues. Filters for labels, milestone ID, and import source are combined with AND.

The result includes `total`, `opened`, `closed`, `progress_percent`, `complete`, `categories`, `excluded_issues`, and an error when relevant. Progress is `closed / total × 100`, rounded to one decimal place; empty or incomplete results return `null` for the percentage. Partial counts are observations, not final totals.

- `group_by="category"` uses imported heading paths. Ordinary issues appear under `(tanpa heading)`.
- `group_by="labels"` groups by each label; unlabeled issues appear under `(tanpa label)`.

An issue with several labels appears in each matching group but counts once in the project total. Do not sum overlapping groups. Import source filtering uses recorded metadata rather than title searches. Some returned messages and fallback group names currently use Indonesian.

`complete=true` describes the data accessible to the token and the checks performed. It does not imply access to hidden issues or an atomic snapshot across pages.
