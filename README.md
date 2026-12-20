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

Choose your client below: configuration formats and file locations differ. Use **user/global configuration** to make the server available across projects; **workspace configuration** applies only to that project.

| Client | Open the configuration in the client | Setup guide |
| --- | --- | --- |
| Codex CLI / IDE extension | IDE gear → **Codex Settings → Open config.toml** | [Codex: TOML, paths, and scopes](docs/configuration.md#codex) |
| Claude Desktop | **Settings → Developer → Edit Config** | [Claude Desktop: JSON and OS paths](docs/configuration.md#claude-desktop) |
| VS Code with GitHub Copilot | Command Palette → **Chat: Open Customizations → MCP Servers** | [VS Code: current and legacy formats](docs/configuration.md#vs-code) |
| Cursor IDE | **File → Open File…** / **Open…**, then open the user/global MCP file | [Cursor: JSON, paths, and scopes](docs/configuration.md#cursor) |

Follow the matching guide for the exact macOS, Windows, or Linux configuration file and a client-specific example. Use the executable paths from step 1 and the private environment file from step 2; keep tokens out of the client configuration. All examples launch this server over stdio through uv's environment-file wrapper.

Save, restart or reload the client/server, then ask it to call `check_connection` and list your projects. Discovering tools alone does not verify GitLab authentication.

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
