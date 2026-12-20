# Architecture

The server connects an MCP client to GitLab REST API v4. It runs as a Python process using the official MCP Python SDK and stdio transport. The MCP client manages the process; stdout is reserved for MCP messages and diagnostics go to stderr.

```mermaid
flowchart LR
    Client["MCP client"] <-->|stdio| Server["MCP tools"]
    Server --> Issues["Issue service"]
    Server --> Imports["Import service"]
    Server --> Progress["Progress service"]
    Imports --> Parser["Markdown parser"]
    Imports --> Issues
    Progress --> Issues
    Issues --> API["GitLab API client"]
    API <-->|REST API v4| GitLab["GitLab.com or Self-Managed"]
```

## Components

| Module | Responsibility |
| --- | --- |
| `config.py` | Environment validation, URL policy, timeouts, and logging. |
| `server.py` | MCP tool registration, input validation, structured results, and stdio entry point. |
| `gitlab_client.py` | Authentication, target restrictions, requests, pagination, retries, and safe errors. |
| `models.py` | Shared Pydantic models and input constraints. |
| `issues.py` | Project resolution, metadata validation, issue operations, and write verification. |
| `markdown_parser.py` | Parse Markdown text into checklist tasks without filesystem or network access. |
| `checklist_import.py` | Import plans, source/item identity, conflict detection, execution, and reconciliation. |
| `progress.py` | Issue deduplication, filtering, grouping, and progress calculation. |

Runtime dependencies are the MCP Python SDK, HTTPX, Pydantic, and markdown-it-py. uv manages the lockfile and builds distributions through uv_build; pytest is a development dependency.

## Requests and state

One server configuration targets one GitLab base URL. Each project tool resolves its explicit ID or namespace/path to a canonical project; switching workspaces does not change the target. No hostname is restricted to a particular GitLab offering.

An HTTP client is created for each tool call. Requests stay within the configured API origin and path prefix. Authentication uses the `PRIVATE-TOKEN` header. TLS verification is enabled and redirects are refused. GET requests have bounded retries; POST, PUT, and DELETE requests are sent once and checked by subsequent reads where possible.

GitLab issue descriptions hold import identity markers. The server needs no database. Preview plans live in process memory, expire after 15 minutes, and are single use; restarting the process invalidates them. At most 10 active plans are retained.

## Consistency limits

GitLab reads across pages are not an atomic snapshot. Known pagination totals and relevant issue fields are checked for consistency; incomplete data suppresses progress percentages and prevents an import preview from being treated as complete.

Write verification compares returned state with the requested fields and, on updates, the previous editable fields. It cannot provide a transaction against concurrent edits. An uncertain write is not proof that nothing changed.

Deletion first resolves the project and reads the target issue, then sends one DELETE. It is verified only after HTTP 204, an issue read returning 404, and a successful read of the same canonical project. An unacknowledged DELETE is reconciled using reads and remains `unknown`, even if the issue is absent: a 404 can also reflect lost issue access. Verification is an observation through the configured token, not a guarantee about retention or concurrent changes. There is no automatic retry, backup, or restoration.

Import execution is serialized within one process. GitLab does not enforce unique import markers across processes, so separate server instances can race. Avoid concurrent imports for the same project/source pair.

The `confirmed` flag is a workflow guard, not authentication or proof of human approval. Configure your MCP client's approval controls and protect its access to credentials.

See [configuration](configuration.md), [usage](usage.md), and [development](development.md) for operational details.
