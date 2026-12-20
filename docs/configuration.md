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

Any MCP client supporting stdio can launch the server. JSON clients commonly use the `mcpServers` configuration shown in the quick start; consult your client for its exact file location and format.

For clients that securely supply the environment directly, use the installed executable as the command, with no arguments. It must receive `GITLAB_BASE_URL` and `GITLAB_TOKEN`; GUI applications may not inherit your shell environment.

For Codex, the equivalent standalone entry in `config.toml` is:

```toml
[mcp_servers.gitlab_task_mcp]
command = "/Users/<username>/.local/bin/uv"
args = ["run", "--no-project", "--env-file", "/Users/<username>/.config/gitlab-task-mcp/gitlab-task-mcp.env", "/Users/<username>/.local/bin/gitlab-task-mcp"]
```

For a locked source checkout, replace the arguments with:

```toml
args = ["run", "--project", "/path/to/gitlab-task-mcp", "--locked", "--no-dev", "--python", "3.12", "--env-file", "/Users/<username>/.config/gitlab-task-mcp/gitlab-task-mcp.env", "gitlab-task-mcp"]
```

Reload the client after configuration or credential changes. Discover the tools and call `check_connection` to verify the configured target. Tool discovery alone does not authenticate to GitLab.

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

Use the paths printed by PowerShell in your client's configuration. This JSON example uses default executable and roaming profile locations; replace `<username>` and adjust paths if your printed locations differ. Forward slashes avoid JSON backslash escaping:

```json
{
  "mcpServers": {
    "gitlab-task-mcp": {
      "command": "C:/Users/<username>/.local/bin/uv.exe",
      "args": [
        "run", "--no-project",
        "--env-file", "C:/Users/<username>/AppData/Roaming/gitlab-task-mcp/gitlab-task-mcp.env",
        "C:/Users/<username>/.local/bin/gitlab-task-mcp.exe"
      ]
    }
  }
}
```

Use absolute paths with `.exe` filenames; do not put `%APPDATA%`, `$env:APPDATA`, or `~` in the JSON. If using backslashes instead, escape each one as `\\`. Reload the client and call `check_connection` after saving the configuration.

## Compatibility

The GitLab REST API [uses `/api/v4` on both GitLab.com and Self-Managed](https://docs.gitlab.com/api/rest/). This implementation accepts either base URL without source changes and sends the same access-token header and project endpoints.

Live integration has been verified on GitLab Self-Managed 19.2.0 for project selection, issue reads and writes, close/reopen, checklist import/reimport, and progress tracking. Nonempty milestone metadata and injected failure scenarios are covered by mocks rather than live verification. Other Self-Managed versions have not been verified.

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
