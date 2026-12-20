# gitlab-task-mcp

[![CI](https://github.com/thesuhu/gitlab-task-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/thesuhu/gitlab-task-mcp/actions/workflows/ci.yml)

A lightweight MCP server for GitLab issue management, Markdown checklist imports, and project progress tracking.

Connect your MCP client to GitLab to browse projects, manage issues, import checklists while preserving task status, and track progress across projects. No database, frontend, or GitLab administrator access is required.

## Quick start

These steps use macOS Terminal. Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and Git (`xcode-select --install` on macOS if needed), then open a new Terminal window. You also need an MCP client that supports stdio; uv installs Python 3.12 if needed. For Windows, follow the [PowerShell setup](docs/configuration.md#windows-powershell).

### 1. Install standalone

Install into an isolated tool environment without cloning the repository:

```sh
uv tool install --python 3.12 git+https://github.com/thesuhu/gitlab-task-mcp.git
command -v uv
uv tool dir --bin
printf '%s\n' "$HOME"
```

Keep the printed uv path, tool executable directory, and home directory for step 3. No source checkout is needed. [Release packages and pinned installs](docs/configuration.md#installation-options) are alternatives.

### 2. Configure GitLab

Create `~/.config/gitlab-task-mcp/gitlab-task-mcp.env` with a blank token. This keeps an existing file intact and sets directory permissions to `700` and file permissions to `600`:

```sh
(
  umask 077
  mkdir -p "$HOME/.config/gitlab-task-mcp"
  chmod 700 "$HOME/.config/gitlab-task-mcp"
  if [ ! -e "$HOME/.config/gitlab-task-mcp/gitlab-task-mcp.env" ]; then
    cat > "$HOME/.config/gitlab-task-mcp/gitlab-task-mcp.env" <<'EOF'
GITLAB_BASE_URL=https://gitlab.com
GITLAB_TOKEN=
EOF
  fi
  chmod 600 "$HOME/.config/gitlab-task-mcp/gitlab-task-mcp.env"
)
nano "$HOME/.config/gitlab-task-mcp/gitlab-task-mcp.env"
```

Set `GITLAB_TOKEN` in the editor. In nano, save with **Ctrl+O**, **Enter**, then exit with **Ctrl+X**. Use `read_api` for read-only access or `api` for writes, plus the appropriate project permissions. See [GitLab token scopes](https://docs.gitlab.com/security/tokens/access_token_scopes/). Keep the file private and outside version control.

For Self-Managed, use your instance URL, such as `https://gitlab.example.com`, without a project path or `/api/v4`. [Optional environment settings](docs/configuration.md#environment) belong in the same file.

### 3. Connect your MCP client

Add a server entry to your client's MCP configuration. This JSON example uses default macOS executable locations; replace `/Users/<username>` with the home directory from step 1. If the printed executable locations differ, use those instead:

```json
{
  "mcpServers": {
    "gitlab-task-mcp": {
      "command": "/Users/<username>/.local/bin/uv",
      "args": [
        "run", "--no-project",
        "--env-file", "/Users/<username>/.config/gitlab-task-mcp/gitlab-task-mcp.env",
        "/Users/<username>/.local/bin/gitlab-task-mcp"
      ]
    }
  }
}
```

Use absolute paths; do not put `~` or `$HOME` in the JSON paths. The client starts the server over stdio, and uv loads the private environment file. No listening port or checkout is required. See [client-specific configuration](docs/configuration.md#mcp-clients-and-transport), including Codex TOML.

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
