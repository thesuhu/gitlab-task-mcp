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
uv run --locked --no-dev --python 3.12 --env-file /path/to/gitlab-task-mcp.env gitlab-task-mcp
```

In this mode, the checkout must remain available to the MCP client. An entry point started in a terminal waits for MCP input; it does not display a web interface.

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

Keep credentials out of MCP configuration examples, issue content, command-line arguments, screenshots, and version control. On macOS/Linux, restrict private environment files with `chmod 600`. HTTPS certificate verification remains enabled; for a private CA, configure the approved CA trust environment according to [HTTPX SSL documentation](https://www.python-httpx.org/advanced/ssl/).

## MCP clients and transport

Any MCP client supporting stdio can launch the server. JSON clients commonly use the `mcpServers` configuration shown in the quick start; consult your client for its exact file location and format.

For clients that securely supply the environment directly, use the installed executable as the command, with no arguments. It must receive `GITLAB_BASE_URL` and `GITLAB_TOKEN`; GUI applications may not inherit your shell environment.

For Codex, the equivalent standalone entry in `config.toml` is:

```toml
[mcp_servers.gitlab_task_mcp]
command = "/path/to/uv"
args = ["run", "--no-project", "--env-file", "/path/to/gitlab-task-mcp.env", "/path/to/bin/gitlab-task-mcp"]
```

For a locked source checkout, replace the arguments with:

```toml
args = ["run", "--project", "/path/to/gitlab-task-mcp", "--locked", "--no-dev", "--python", "3.12", "--env-file", "/path/to/gitlab-task-mcp.env", "gitlab-task-mcp"]
```

Reload the client after configuration or credential changes. Discover the tools and call `check_connection` to verify the configured target. Tool discovery alone does not authenticate to GitLab.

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
