# gitlab-task-mcp

[![CI](https://github.com/thesuhu/gitlab-task-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/thesuhu/gitlab-task-mcp/actions/workflows/ci.yml)

A lightweight MCP server for GitLab issue management, Markdown checklist imports, and project progress tracking.

Connect your MCP client to GitLab to browse projects, manage issues, import checklists while preserving task status, and track progress across projects. No database, frontend, or GitLab administrator access is required.

## Quick start

These steps use macOS Terminal and a standalone installation. For Windows, follow the [PowerShell setup](docs/configuration.md#windows-powershell).

### 1. Prerequisites

You need an MCP client with stdio support, Git, and [uv](https://docs.astral.sh/uv/getting-started/installation/). If uv is not installed:

```sh
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Follow the installer's PATH instructions or open a new Terminal, then verify:

```sh
uv --version
git --version
```

If Git is unavailable, install Apple's Command Line Tools with `xcode-select --install` and wait for installation to finish. A separate Python installation is unnecessary; uv downloads Python 3.12 if needed.

### 2. Install standalone

Install into an isolated tool environment without cloning the repository:

```sh
uv tool install --python 3.12 git+https://github.com/thesuhu/gitlab-task-mcp.git
command -v uv
uv tool dir --bin
printf '%s\n' "$HOME"
```

`uv tool dir --bin` locates the directory containing the `gitlab-task-mcp` executable. Keep that directory, the uv path, and your home directory for step 4. **No manual clone or persistent repository checkout is required.** [Release packages and pinned installs](docs/configuration.md#installation-options) are alternatives.

### 3. Configure GitLab

Create a private environment file outside any repository. These commands preserve an existing file, restrict the directory to `700`, and the file to `600` (only your account can read/write it):

```sh
mkdir -p "$HOME/.config/gitlab-task-mcp"
chmod 700 "$HOME/.config/gitlab-task-mcp"
(umask 077; touch "$HOME/.config/gitlab-task-mcp/gitlab-task-mcp.env")
chmod 600 "$HOME/.config/gitlab-task-mcp/gitlab-task-mcp.env"
nano "$HOME/.config/gitlab-task-mcp/gitlab-task-mcp.env"
```

For a new file, enter:

```dotenv
GITLAB_BASE_URL=https://gitlab.com
GITLAB_TOKEN=
GITLAB_ALLOW_HTTP=false
```

Fill in `GITLAB_TOKEN` locally in the editor. In nano, save with **Ctrl+O**, **Enter**, then exit with **Ctrl+X**. Do not paste tokens into chat, shell commands, or MCP configuration.

- **`GITLAB_BASE_URL` is required:** use `https://gitlab.com` or an instance root such as `https://gitlab.example.com`. Keep any installation prefix; omit project paths, `.git`, `/api/v4`, URL credentials, query strings, and fragments.
- **`GITLAB_TOKEN` is required:** use `read_api` for read-only access or `api` for writes, plus the appropriate project permissions. See [token scopes](https://docs.gitlab.com/security/tokens/access_token_scopes/).
- **`GITLAB_ALLOW_HTTP` is optional and defaults to `false`.** For an HTTP-only instance, explicitly change these settings in the same private file:

  ```dotenv
  GITLAB_BASE_URL=http://gitlab.example.com:8080
  GITLAB_ALLOW_HTTP=true
  ```

  **Security warning:** HTTP sends the access token without encryption. Enable it only if you explicitly accept that risk; prefer HTTPS. HTTPS certificate verification remains enabled.

The server reads process environment variables. The uv wrapper below loads the private file; inherited variables override file values. [Timeout and logging settings](docs/configuration.md#environment) are optional.

### 4. Connect your MCP client

Use the matching **user/global** file below to make the server available across projects. Create the file and parent directory if needed. Merge the entry into any existing configuration; do not replace other servers or settings.

| Client | macOS user/global configuration |
| --- | --- |
| [Codex CLI / IDE extension](docs/configuration.md#codex) | `~/.codex/config.toml` (TOML) |
| [Claude Desktop](docs/configuration.md#claude-desktop) | `~/Library/Application Support/Claude/claude_desktop_config.json` (JSON) |
| [Cursor IDE](docs/configuration.md#cursor) | `~/.cursor/mcp.json` (JSON) |
| [VS Code, current GitHub Copilot](docs/configuration.md#vs-code) | `~/.copilot/mcp-config.json` (JSON) |

All examples use server ID **`gitlab_task_mcp`**. Replace `/Users/<username>` with your home directory from step 2, and use your discovered uv and server executable paths. Use absolute paths in JSON/TOML; do not rely on `~` or `$HOME` expansion inside configuration values. These launches work without a repository checkout.

**Codex:** open **Codex Settings → Open config.toml**, or edit the file above:

```toml
[mcp_servers.gitlab_task_mcp]
command = "/Users/<username>/.local/bin/uv"
args = [
  "run", "--no-project",
  "--env-file", "/Users/<username>/.config/gitlab-task-mcp/gitlab-task-mcp.env",
  "/Users/<username>/.local/bin/gitlab-task-mcp"
]
```

**Claude Desktop and Cursor:** use this JSON in the corresponding file. Claude Desktop opens its file through **Settings → Developer → Edit Config**.

```json
{
  "mcpServers": {
    "gitlab_task_mcp": {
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

**VS Code, current GitHub Copilot:** choose **Chat: Open Customizations → MCP Servers → Add Server → Command (stdio) → Global → Copilot Global**, or edit its JSON file:

```json
{
  "mcpServers": {
    "gitlab_task_mcp": {
      "type": "stdio",
      "command": "/Users/<username>/.local/bin/uv",
      "args": [
        "run", "--no-project",
        "--env-file", "/Users/<username>/.config/gitlab-task-mcp/gitlab-task-mcp.env",
        "/Users/<username>/.local/bin/gitlab-task-mcp"
      ],
      "tools": ["*"]
    }
  }
}
```

Older editor-managed VS Code configurations use a different `servers` format; follow the [legacy configuration guide](docs/configuration.md#existing-editor-managed-local-configurations) instead of mixing formats. See the [full client guide](docs/configuration.md#mcp-clients-and-transport) for other OS paths, profiles, and overrides.

**Save and restart Codex CLI or reload the Codex IDE extension, then start a new session.** For other clients, restart/reload the server or app. Repeat this after changing the environment file; an existing process keeps its old environment.

### 5. Verify the installation

Ask your MCP client, in order:

> Check whether the gitlab_task_mcp MCP server is available and list its tools. Do not modify GitLab.

Expect 14 tools, including `check_connection`, `list_projects`, and `delete_issue`. Discovery alone does not verify GitLab authentication. An older standalone installation needs a [package update](docs/configuration.md#updating-an-existing-installation) before newly added tools appear.

> Call check_connection on gitlab_task_mcp and report whether authentication succeeds.

A successful response includes `authenticated=true`, a `user` object, and `error=null`, with no MCP tool error. If this fails, use the error code below; do not share your token.

> Use list_projects on gitlab_task_mcp to list my accessible GitLab projects, including IDs and namespace paths. Follow pagination if needed.

The tool lists account-membership projects; results depend on token reach and project permissions. An empty list is possible even when authentication succeeds.

### 6. Basic troubleshooting

| Symptom | Check |
| --- | --- |
| MCP server or tool unavailable | Confirm the client-specific file/format, server ID, and absolute executable paths. Recheck `uv tool dir --bin`, enable/trust the server when prompted, then restart/reload Codex or your client. If only a new tool is missing, [update the installed package](docs/configuration.md#updating-an-existing-installation). Codex CLI users can inspect `codex mcp list` and `/mcp`. |
| `CONFIG_ERROR` naming `GITLAB_BASE_URL` | Confirm `--env-file` points to your private file and the URL includes its scheme and instance root. HTTP requires `GITLAB_ALLOW_HTTP=true`; check inherited variables and restart the server after edits. |
| `AUTH_FAILED` or `FORBIDDEN` | Check token expiration, API scope, project permissions, and token reach. Correct the private file locally and restart the server; do not paste the token into chat. |

See [detailed troubleshooting](docs/configuration.md#troubleshooting) for connection, certificate, redirect, rate-limit, and other errors. Inspect server logs without printing the environment file.

## What you can do

- **Manage issues:** find projects, filter issues, inspect metadata, create or update issues, close or reopen tasks, and delete individual issues after explicit approval.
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
| GitLab Self-Managed | Live integration verified on 19.2.0 for issue reads, create/update and close/reopen, checklist import/reimport, and progress tracking. Other versions are not yet verified. |
| GitLab.com | Configurable without source changes using `https://gitlab.com`. Request routing and tool workflows checked with mocks; live integration is not yet verified. |

The server uses GitLab REST API v4 and access-token authentication. `delete_issue` is verified with mocks only; live deletion has not been verified. Available features depend on your GitLab version, subscription, and project permissions. See [compatibility details](docs/configuration.md#compatibility).

## Documentation

- [Configuration and troubleshooting](docs/configuration.md)
- [Tools, checklist imports, and progress](docs/usage.md)
- [Product scope](docs/01-requirements.md)
- [Architecture](docs/02-architecture.md)
- [Development and packaging](docs/development.md)

## License

[MIT](LICENSE).
