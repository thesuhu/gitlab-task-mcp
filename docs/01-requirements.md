# Product scope

`gitlab-task-mcp` is a lightweight MCP server for GitLab issue management, Markdown checklist imports, and project progress tracking.

GitLab Issues hold task state. Existing GitLab Issue Boards can display that state; the server does not create a separate dashboard or database.

## Capabilities

| Area | Behavior |
| --- | --- |
| Connection | Authenticate against the configured GitLab REST API and return limited account information. |
| Projects | Search membership projects and resolve an explicit project ID or namespace/path. |
| Issues | List and read issues; create, update, close, reopen, and delete individual issues with confirmation. |
| Metadata | Read available labels, project milestones, and members, including inherited membership. |
| Checklist preview | Parse Markdown text, preserve checkbox state and heading context, and identify candidates and conflicts without writing. |
| Checklist import | Execute an approved preview, retain source/item identity, and report each item's result. |
| Progress | Count unique issues across pages, with filters and category or label grouping. |

GitLab.com and Self-Managed use the same configurable REST client. Configuration support does not imply live verification on every service or version; see [compatibility](configuration.md#compatibility).

## Data and operational requirements

- All project operations require an explicit target. There is no implicit active project.
- Credentials come from the server process environment. Tools do not accept credentials as arguments.
- Reads respect GitLab access controls, pagination, timeouts, and rate limits.
- Issue writes require confirmation. Imports also require a preview bound to the target and planned actions.
- Deleting an issue requires explicit approval of its project and IID. There is no bulk deletion or automatic import cleanup.
- Imports preserve `[x]` as closed and `[ ]` as opened. They do not infer assignees, deadlines, or priority.
- Reimport recognizes recorded source/item identities. Conflicts and existing task state are not overwritten automatically.
- Partial or uncertain writes are reported explicitly. Unknown writes must be reconciled before retrying.
- Progress is `closed / total × 100`, rounded to one decimal place. Empty or incomplete results have no percentage.
- Tokens must not appear in issue fields, logs, error details, fixtures, or tracked configuration.

## Boundaries

The server does not manage repository code, merge requests, pipelines, or deployments. It does not provide a frontend, shared multi-user service, HTTP MCP transport, or automatic two-way synchronization.

Checklist input is Markdown text supplied by the MCP client; the server does not open arbitrary files or URLs. Import plans are temporary and held in memory. Concurrent imports from separate server processes do not guarantee exactly-once creation.

See [usage](usage.md) for the public tool contract and [architecture](02-architecture.md) for implementation details.
