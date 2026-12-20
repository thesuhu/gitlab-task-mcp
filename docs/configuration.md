# Installation and configuration

## Installation options

The standalone installation in the [quick start](../README.md#quick-start) uses uv's isolated tool environment. It does not require a persistent source checkout.

For a specific revision, replace `<revision>` with a reviewed commit SHA or an existing tag:

```sh
uv tool install --python 3.12 'git+https://github.com/thesuhu/gitlab-task-mcp.git@<revision>'
```

If a [GitHub Release](https://github.com/thesuhu/gitlab-task-mcp/releases) provides a wheel or source archive, download the selected artifact and install it by path:

```sh
uv tool install --python 3.12 '/path/to/gitlab_task_mcp-<version>-py3-none-any.whl'
```

A source archive (`.tar.gz`) can be installed in the same way. These commands do not assume that the package is published on PyPI. Follow [uv's tools documentation](https://docs.astral.sh/uv/guides/tools/) for replacement and upgrade options.

Tool installs resolve dependencies from package metadata. To use the exact versions in `uv.lock`, keep a checkout and run:

```sh
git clone https://github.com/thesuhu/gitlab-task-mcp.git
cd gitlab-task-mcp
uv sync --locked --no-dev --python 3.12
uv run --locked --no-dev --python 3.12 --env-file "$HOME/.config/gitlab-task-mcp/gitlab-task-mcp.env" gitlab-task-mcp
```

In this mode, the checkout must remain available to the MCP client. An entry point started in a terminal waits for MCP input; it does not display a web interface.

### Updating an existing installation

New tools require updating the package launched by your MCP configuration. Editing a separate checkout or restarting an old installation does not update that package.

After the reviewed changes are available at your installation source, update a Git-based tool install:

```sh
uv tool upgrade gitlab-task-mcp
```

A pinned revision stays pinned; reinstall from the intended revision to change it. To test a locally built wheel before publication, build with `uv build --no-sources` in the source checkout, then replace the standalone installation using its absolute artifact path:

```sh
uv tool install --reinstall --python 3.12 '/path/to/gitlab_task_mcp-<version>-py3-none-any.whl'
uv tool dir --bin
```

Use `--reinstall` when replacing a package with the same version. Keep the existing private environment file, confirm your MCP configuration launches the resulting executable, and restart/reload Codex or your client in a new session. Discover the tools again; this source version exposes 14, including `delete_issue`. No GitLab write is needed to verify discovery. Updating a package does not approve deletion or any other write.

## macOS paths and permissions

The [quick start](../README.md#quick-start) creates the private environment file at `~/.config/gitlab-task-mcp/gitlab-task-mcp.env`, outside any repository, without replacing an existing file. The directory is restricted to your account (`700`), and the file is readable and writable only by your account (`600`). To inspect permissions without displaying its contents:

```sh
ls -ld "$HOME/.config/gitlab-task-mcp"
ls -l "$HOME/.config/gitlab-task-mcp/gitlab-task-mcp.env"
```

The expected permission prefixes are `drwx------` and `-rw-------`. Edit the file with `nano "$HOME/.config/gitlab-task-mcp/gitlab-task-mcp.env"` or another trusted plain-text editor. Keep it outside version control.

Use `command -v uv` for the uv executable, `uv tool dir --bin` for the server's executable directory, and `printf '%s\n' "$HOME"` for your home directory. The default [uv executable directory](https://docs.astral.sh/uv/reference/storage/#executable-directory) is `~/.local/bin`; Homebrew and custom installations can differ. The server executable is named `gitlab-task-mcp`.

Examples below use `/Users/<username>` as a placeholder for the home directory printed above. Replace that entire prefix and use the discovered executable paths. MCP configurations launch a process directly, so do not rely on a shell to expand `~`, `$HOME`, or other environment variables inside JSON/TOML paths. Quote paths containing spaces in shell commands; the JSON/TOML strings already quote each path.

On Linux, the same shell commands and permission modes apply; substitute your actual home directory for the macOS `/Users/<username>` prefix.

## Environment

| Variable | Required | Default | Meaning |
| --- | --- | --- | --- |
| `GITLAB_BASE_URL` | Yes | — | GitLab root URL, such as `https://gitlab.com` or `https://gitlab.example.com`. An instance path prefix is supported. |
| `GITLAB_TOKEN` | Yes | — | Access token supplied through the process environment or a private environment file. |
| `GITLAB_ALLOW_HTTP` | No | `false` | Explicit opt-in for an HTTP instance. HTTP exposes credentials in transit; prefer HTTPS. |
| `GITLAB_TIMEOUT_SECONDS` | No | `30` | Positive, finite connect/read/write/pool timeout in seconds. |
| `LOG_LEVEL` | No | `INFO` | `DEBUG`, `INFO`, `WARNING`, `ERROR`, or `CRITICAL`. |

Do not include a project path, `/api/v4`, URL credentials, query, or fragment in the base URL. The server appends `/api/v4` and uses the `PRIVATE-TOKEN` header.

The application reads process environment variables; it does not load `.env` itself. The uv `--env-file` wrapper in the quick start loads the file before starting the executable. Existing process variables take precedence over file values.

Use `read_api` for read-only access or `api` for writes, plus the project permissions needed by the requested operation. Personal access tokens are the simplest starting point. Project and group access tokens have narrower reach and depend on GitLab offering/subscription availability. Deploy tokens and repository-only scopes are not substitutes for REST API access. See [authentication](https://docs.gitlab.com/api/rest/authentication/) and [token scopes](https://docs.gitlab.com/security/tokens/access_token_scopes/).

Keep credentials out of MCP configuration examples, issue content, command-line arguments, screenshots, and version control. Use the private file from the quick start or the Windows setup below. HTTPS certificate verification remains enabled; for a private CA, configure the approved CA trust environment according to [HTTPX SSL documentation](https://www.python-httpx.org/advanced/ssl/).

## MCP clients and transport

Choose the example for your client and configuration scope. **User/global** configuration applies across that client's projects on the same host. **Workspace/project** configuration applies to the selected project; it does not select a GitLab project for tool calls. Global setup needs no repository checkout.

Merge the server entry into an existing configuration instead of replacing other settings or servers. Keep the environment file outside the workspace and leave credentials out of JSON/TOML. The common launch command uses uv to read that private file and start the installed server over stdio; the surrounding configuration is client-specific.

All examples use `gitlab_task_mcp` as the configuration ID and `gitlab-task-mcp` as the executable name.

### Shared launch paths

The client examples use macOS paths. Replace `<username>` and use the executable locations discovered during installation. For Windows or Linux, replace **all three** launch paths using the appropriate row:

| OS | uv executable | Private environment file | Server executable |
| --- | --- | --- | --- |
| macOS | `/Users/<username>/.local/bin/uv` | `/Users/<username>/.config/gitlab-task-mcp/gitlab-task-mcp.env` | `/Users/<username>/.local/bin/gitlab-task-mcp` |
| Windows | `C:/Users/<username>/.local/bin/uv.exe` | `C:/Users/<username>/AppData/Roaming/gitlab-task-mcp/gitlab-task-mcp.env` | `C:/Users/<username>/.local/bin/gitlab-task-mcp.exe` |
| Linux | `/home/<username>/.local/bin/uv` | `/home/<username>/.config/gitlab-task-mcp/gitlab-task-mcp.env` | `/home/<username>/.local/bin/gitlab-task-mcp` |

These are default examples, not assumptions about your account's actual home or installation directory. Use absolute paths in configuration values; expand `~`, `$HOME`, and `%APPDATA%` yourself. Forward slashes work in Windows JSON/TOML paths and avoid backslash escaping. For WSL, SSH, or containers, install and configure the server in the environment where the client launches it, using that environment's paths.

The file locations below are defaults for the named clients. Custom home directories, profiles, portable installations, and client-specific overrides can change them; use the client's configuration UI to identify the active file.

### Codex

The CLI and IDE extension share TOML configuration. In the **Codex IDE extension**, select the top-right gear → **Codex Settings → Open config.toml** to open the user configuration. Terminal-only users can edit the same file in a text editor. See the official [configuration guide](https://developers.openai.com/codex/config-basic/) and [MCP reference](https://developers.openai.com/codex/mcp/).

| OS | User/global file | Project file |
| --- | --- | --- |
| macOS | `~/.codex/config.toml` | `<project>/.codex/config.toml` |
| Windows, native | `%USERPROFILE%\.codex\config.toml` | `<project>\.codex\config.toml` |
| Linux / WSL | `~/.codex/config.toml` | `<project>/.codex/config.toml` |

[`CODEX_HOME`](https://developers.openai.com/codex/config-advanced/#config-and-state-locations) overrides the user configuration directory. Project configuration is loaded only for trusted projects. To scope a server to a project, open that project's `.codex/config.toml` in the IDE editor instead of the global file. Native Windows is supported; WSL uses its Linux home and executables, not the native Windows paths. See [Codex on Windows](https://developers.openai.com/codex/windows/).

```toml
[mcp_servers.gitlab_task_mcp]
command = "/Users/<username>/.local/bin/uv"
args = [
  "run", "--no-project",
  "--env-file", "/Users/<username>/.config/gitlab-task-mcp/gitlab-task-mcp.env",
  "/Users/<username>/.local/bin/gitlab-task-mcp"
]
```

Save and restart/reload the Codex session. In the CLI, use `codex mcp list` to inspect configuration and `/mcp` in an interactive session to inspect connected servers. Then call `check_connection`.

### Claude Desktop

Open the app's **Settings → Developer → Edit Config**. On macOS, start from **Claude → Settings…** in the system menu bar, rather than account settings in the chat window. **Edit Config** opens or creates the user-wide JSON file documented in the official [local-server setup guide](https://modelcontextprotocol.io/docs/develop/connect-local-servers).

| OS | User/global file |
| --- | --- |
| macOS | `~/Library/Application Support/Claude/claude_desktop_config.json` |
| Windows | `%APPDATA%\Claude\claude_desktop_config.json` |
| Linux, beta | `~/.config/Claude/claude_desktop_config.json` |

This manual Desktop setup is user-wide, with no workspace configuration file to create. It is separate from Claude Code configuration. The official [Desktop installation page](https://support.claude.com/en/articles/10065433-install-claude-desktop) lists macOS, Windows, and supported Linux beta distributions.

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

Save, fully quit and reopen Claude Desktop, then ask it to call `check_connection`. The same launch-path substitutions apply on Windows and Linux.

### VS Code

#### Current GitHub Copilot configuration

In a Copilot chat session, open the Command Palette (**Cmd+Shift+P** on macOS; **Ctrl+Shift+P** on Windows/Linux), run **Chat: Open Customizations**, and select **MCP Servers → Add Server → Command (stdio)**. Choose **Global → Copilot Global** for personal configuration. Use the uv executable and arguments below. For an existing server, its form's **Other Properties** opens the complete JSON entry. See the official [connection walkthrough](https://code.visualstudio.com/docs/agent-customization/mcp-servers) and [configuration reference](https://code.visualstudio.com/docs/agents/reference/mcp-configuration).

| OS | User/global file |
| --- | --- |
| macOS | `~/.copilot/mcp-config.json` |
| Windows | `%USERPROFILE%\.copilot\mcp-config.json` |
| Linux | `~/.copilot/mcp-config.json` |

`COPILOT_HOME` overrides the user directory. For workspace scope, use `<workspace>/.mcp.json` on macOS/Linux or `<workspace>\.mcp.json` on Windows. The guided workspace destination requires `chat.mcp.workspaceRootConfig.enabled`; existing workspace-root files remain readable when that setting is off. Open the exact file through **File → Open File… / Open…** to edit the full configuration directly.

The current Copilot format uses `mcpServers`, including `type` and the selected `tools`:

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

Keep client trust/tool approvals enabled as appropriate. The `tools` selection exposes tools; it does not approve writes. Verify a `check_connection` call in the intended Copilot session.

#### Existing editor-managed Local configurations

VS Code documents the older Local harness as deprecated. Its editor-managed `servers` format is distinct from the current Copilot configuration above. Use this only when maintaining an existing Local setup; see the [compatibility reference](https://code.visualstudio.com/docs/agents/reference/mcp-configuration#editor-managed-configuration-for-local-harness-compatibility).

| OS | User file, Stable default profile |
| --- | --- |
| macOS | `~/Library/Application Support/Code/User/mcp.json` |
| Windows | `%APPDATA%\Code\User\mcp.json` |
| Linux | `~/.config/Code/User/mcp.json` |

Workspace scope uses `<workspace>/.vscode/mcp.json` (Windows: `<workspace>\.vscode\mcp.json`). In the Command Palette, **MCP: Open User Configuration** opens the active profile file; **MCP: Open Workspace Folder MCP Configuration** opens the workspace file. These commands do not open the native Copilot files. Named profiles have their own user files; use the command rather than assuming a default-profile path. See also [VS Code profile locations](https://code.visualstudio.com/docs/configure/settings#profile-settings).

```json
{
  "servers": {
    "gitlab_task_mcp": {
      "type": "stdio",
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

Use the configuration editor's server controls to start/restart the server, then verify a tool call. Do not interchange `servers` and `mcpServers` or paste either format into `settings.json`.

### Cursor

These instructions cover the Cursor IDE/editor configuration documented in Cursor's official [MCP guide](https://cursor.com/guides/coding-agent-mcp) and [MCP reference](https://cursor.com/docs/context/mcp). The JSON file uses `mcpServers`.

| OS | User/global file | Project file |
| --- | --- | --- |
| macOS | `~/.cursor/mcp.json` | `<project>/.cursor/mcp.json` |
| Windows | `%USERPROFILE%\.cursor\mcp.json` | `<project>\.cursor\mcp.json` |
| Linux | `~/.cursor/mcp.json` | `<project>/.cursor/mcp.json` |

In the editor, use **File → Open File… / Open…** to open the user file from this table, or open the project's `.cursor/mcp.json` from Explorer. If it does not exist, create the parent folder and save a new JSON file there. In layouts with a **Customize** page, that page also manages MCP servers; UI labels vary by version, so the file paths provide a direct editing route. Choose user scope for all projects or project scope for that workspace; avoid adding the same server to both.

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
      ]
    }
  }
}
```

Save and reload/restart the server or editor. Check that its tools appear in the intended project, then call `check_connection`.

### Advanced: launching from a checkout

The examples above use a standalone installation. For a locked source checkout, replace the launch arguments with the following, keeping the client's own outer format and the same private environment file:

```toml
args = ["run", "--project", "/path/to/gitlab-task-mcp", "--locked", "--no-dev", "--python", "3.12", "--env-file", "/Users/<username>/.config/gitlab-task-mcp/gitlab-task-mcp.env", "gitlab-task-mcp"]
```

For clients that securely provide the environment directly, launch the installed server executable without the uv wrapper. It must receive `GITLAB_BASE_URL` and `GITLAB_TOKEN`; GUI apps may not inherit shell variables. After changes to configuration or credentials, restart the server. Tool discovery alone does not authenticate to GitLab.

## Windows (PowerShell)

Install [uv for Windows](https://docs.astral.sh/uv/getting-started/installation/) and [Git for Windows](https://gitforwindows.org/), then open a new PowerShell window. No checkout or preinstalled Python is required:

```powershell
uv tool install --python 3.12 git+https://github.com/thesuhu/gitlab-task-mcp.git
(Get-Command uv).Source
uv tool dir --bin
$env:APPDATA
```

Use `%APPDATA%\gitlab-task-mcp\gitlab-task-mcp.env` for the private environment file. Windows uses ACLs rather than `chmod`. For a new configuration directory, run the following before adding a token:

```powershell
$taskConfigDir = Join-Path $env:APPDATA 'gitlab-task-mcp'
$taskEnvFile = Join-Path $taskConfigDir 'gitlab-task-mcp.env'
$taskUserSid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User.Value
New-Item -ItemType Directory -Force -Path $taskConfigDir | Out-Null
icacls $taskConfigDir /inheritance:r /grant:r "*${taskUserSid}:(OI)(CI)F"
if ($LASTEXITCODE -ne 0) { throw 'Could not restrict the configuration directory.' }
if (-not (Test-Path -LiteralPath $taskEnvFile)) {
    @'
GITLAB_BASE_URL=https://gitlab.com
GITLAB_TOKEN=
'@ | Set-Content -LiteralPath $taskEnvFile -Encoding ascii
}
icacls $taskEnvFile /inheritance:r /grant:r "*${taskUserSid}:F"
if ($LASTEXITCODE -ne 0) { throw 'Could not restrict the environment file.' }
notepad $taskEnvFile
```

Set the token in the editor and save as plain text. These commands preserve an existing file's contents. They remove inherited ACL entries and grant your account full control; existing explicit entries for other accounts are not removed. Inspect existing permissions with `icacls $taskConfigDir` and `icacls $taskEnvFile`, and remove unwanted grants in **Properties → Security → Advanced** before adding credentials. See [Microsoft's icacls reference](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/icacls).

Use the Windows row in [shared launch paths](#shared-launch-paths) to adapt the example for your [specific client](#mcp-clients-and-transport). Keep that client's outer format: Codex TOML, Claude/Cursor JSON, or the appropriate VS Code format. Use the actual uv path, tool directory, and `%APPDATA%` value printed above.

Use absolute paths with `.exe` filenames; do not put `%APPDATA%`, `$env:APPDATA`, or `~` into configuration values. Forward slashes avoid escaping in JSON/TOML; if using JSON backslashes, escape each one as `\\`. Reload the client and call `check_connection` after saving.

## Compatibility

The GitLab REST API [uses `/api/v4` on both GitLab.com and Self-Managed](https://docs.gitlab.com/api/rest/). This implementation accepts either base URL without source changes and sends the same access-token header and project endpoints.

Live integration has been verified on GitLab Self-Managed 19.2.0 for project selection, issue reads, create/update, close/reopen, checklist import/reimport, and progress tracking. `delete_issue`, nonempty milestone metadata, and injected failure scenarios are covered by mocks rather than live verification. No live deletion has been verified on either service. Other Self-Managed versions have not been verified.

GitLab.com URL configuration, request construction, and tool workflows have been checked using synthetic responses. Authenticated live GitLab.com operations have not been verified. Permissions, service rate limits, subscription restrictions, and server versions can affect available operations. Do not interpret mock verification as certification of all GitLab.com behavior.

The package requires Python 3.12+. Choose an interpreter explicitly for standalone installs; the repository's `.python-version` is a contributor default. No claim of full OS or GitLab-version coverage is made.

## Troubleshooting

| Error or symptom | What to check |
| --- | --- |
| Server does not appear | Executable paths, client configuration format, and permission to launch the process. Reload the client. |
| `CONFIG_ERROR` | The named environment variables and whether the client or uv loaded the private environment file. |
| `AUTH_FAILED` / `FORBIDDEN` | Token expiration, API scope, target project permissions, and token reach. |
| `NOT_FOUND` | Project ID/path and issue IID. GitLab can also return 404 when access is denied. |
| `REDIRECT_REFUSED` | Configure the final canonical GitLab URL; redirects are not followed. |
| `TIMEOUT` / `CONNECTION_FAILED` | Network access, DNS, proxy settings, certificate trust, and timeout. |
| `RATE_LIMITED` | Respect `retry_after_seconds` before retrying. |
| `CONFIRMATION_REQUIRED` | Review the target and requested changes, then approve the operation in your client. |
| `CONFLICT` | Read the existing issue or import preview and resolve the disagreement before writing. |
| `PARTIAL` / `UNKNOWN_OUTCOME` | Inspect the returned result and current GitLab state before retrying a write. |
| `INCOMPLETE` | Treat counts as partial and retry the read after fixing the reported cause. |

Do not print credential files for diagnostics. Logs use stderr; stdout must remain reserved for MCP messages.
