# gitlab-task-mcp

[![CI](https://github.com/thesuhu/gitlab-task-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/thesuhu/gitlab-task-mcp/actions/workflows/ci.yml)

A lightweight MCP server for GitLab issue management, Markdown checklist imports, and project progress tracking.

Connect your MCP client to GitLab to browse projects, manage issues, import checklists while preserving task status, and track progress across projects. No database, frontend, or GitLab administrator access is required.

## Quick start

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), Python 3.12+, Git, and an MCP client that supports stdio. uv can install Python if needed.

### 1. Install standalone

Install into an isolated tool environment without cloning the repository:

```sh
uv tool install --python 3.12 git+https://github.com/thesuhu/gitlab-task-mcp.git
uv tool dir --bin
```

Use the executable directory printed by the second command when configuring your client. Once a release is published, you can also download its wheel or sdist from [GitHub Releases](https://github.com/thesuhu/gitlab-task-mcp/releases) and install it directly:

```sh
uv tool install --python 3.12 /path/to/gitlab_task_mcp-0.1.0-py3-none-any.whl
```

For a source archive, use the corresponding `.tar.gz` path. See [installation options](docs/configuration.md#installation-options) for pinned revisions and locked source installs.

### 2. Configure GitLab

Create a private environment file, for example `gitlab-task-mcp.env`:

```dotenv
GITLAB_BASE_URL=https://gitlab.com
GITLAB_TOKEN=
```

Set `GITLAB_TOKEN` in that file using your editor or secret manager. Use an access token with `read_api` for read-only access or `api` for issue creation, updates, and imports, plus the appropriate project permissions. See [GitLab token scopes](https://docs.gitlab.com/security/tokens/access_token_scopes/).

For Self-Managed, replace the base URL with your instance URL, such as `https://gitlab.example.com`. Do not append a project path or `/api/v4`. Keep the file outside version control and restrict its permissions (`chmod 600 gitlab-task-mcp.env` on macOS/Linux).

### 3. Connect your MCP client

Add a server entry to your client's MCP configuration. This example uses the common `mcpServers` JSON format:

```json
{
  "mcpServers": {
    "gitlab-task-mcp": {
      "command": "/path/to/uv",
      "args": [
        "run", "--no-project",
        "--env-file", "/path/to/gitlab-task-mcp.env",
        "/path/to/bin/gitlab-task-mcp"
      ]
    }
  }
}
```

Replace the paths with your uv executable, environment file, and installed server executable. The client starts the server over stdio; no listening port is required. The uv wrapper loads the environment file without requiring a source checkout. Client-specific formats and environment-based setup are covered in [configuration](docs/configuration.md).

Restart or reload the client, then ask it to call `check_connection` and list your projects.

## What you can do

- **Manage issues:** find projects, filter issues, inspect labels, milestones and members, create or update issues, and close or reopen tasks.
- **Import Markdown checklists:** preview changes, preserve `[ ]` / `[x]` status, keep heading context, and detect previously imported items or conflicts.
- **Track project progress:** count open and closed issues, filter by label, milestone or import source, and group by category or label.

Example requests:

> List open issues in `group/project`.
>
> Preview this Markdown checklist for `group/project`, using `release-checklist` as the source key.
>
> Show completion progress for `group/project`, grouped by label.

Every project operation uses an explicit project ID or full namespace/path. Writes require confirmation; checklist imports require a preview first. See the [tool and workflow guide](docs/usage.md) for parameters and limitations.

## GitLab compatibility

| Service | Status |
| --- | --- |
| GitLab Self-Managed | Live integration verified on 19.2.0 for issue management, checklist import/reimport, and progress tracking. Other versions are not yet verified. |
| GitLab.com | Configurable without source changes using `https://gitlab.com`. Request routing and tool workflows checked with mocks; live integration is not yet verified. |

The server uses GitLab REST API v4 and access-token authentication. Available features depend on your GitLab version, subscription, and project permissions. See [compatibility details](docs/configuration.md#compatibility).

## Documentation

- [Configuration and troubleshooting](docs/configuration.md)
- [Tools, checklist imports, and progress](docs/usage.md)
- [Product scope](docs/01-requirements.md)
- [Architecture](docs/02-architecture.md)
- [Development and packaging](docs/development.md)

## License

[MIT](LICENSE) © 2026 thesuhu.
