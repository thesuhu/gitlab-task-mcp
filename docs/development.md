# Development and packaging

Use Python 3.12+ and [uv](https://docs.astral.sh/uv/getting-started/installation/). The repository's `.python-version` selects a contributor default; pass `--python` to choose another supported interpreter explicitly.

```sh
git clone https://github.com/thesuhu/gitlab-task-mcp.git
cd gitlab-task-mcp
uv sync --locked --python 3.12
uv run --locked --python 3.12 pytest -q
uv lock --check
uv pip check
```

Tests use synthetic data and HTTP mocks, including MCP discovery and stdio subprocesses. Automated tests do not need GitLab credentials or a live instance. Keep behavior changes covered by focused tests; do not add production demo tools for validation.

To verify another interpreter, use a separate environment or rerun synchronization with an explicit `--python` selection. The CI workflow defines the current Python matrix. A configured matrix is not evidence that a particular run passed.

## Build

```sh
uv build --no-sources
uv run --locked python tests/verify_distribution.py
```

The wheel contains runtime modules and package metadata. The source archive includes the lockfile, example configuration, public documentation, contributor instructions, and synthetic tests. Private configuration, caches, virtual environments, and Git data must stay out of both artifacts. Inspect artifact contents before publishing.

`verify_distribution.py` checks names, versions, `Requires-Python`, the console entry point, source contents, and lockfile consistency. It rejects forbidden archive paths, symlinks, and a nonempty example credential. These checks are not a substitute for reviewing document content and secrets before release.

Standalone installs resolve dependencies from package metadata; source development with `uv sync --locked` uses the lockfile. Updating only documentation or package descriptions does not require dependency upgrades.

## CI and releases

[CI](../.github/workflows/ci.yml) tests the configured Python versions, builds wheel/sdist artifacts, and checks MCP workflows after installing each artifact. It uses mock GitLab responses and read-only repository permissions.

[Release](../.github/workflows/release.yml) runs on `v*` tags and validates that the tag exactly matches the package version before publishing the tested artifacts to GitHub Releases. Only the publish job has repository write permission. There is no PyPI publishing step.

Before a release:

1. Update the version in `pyproject.toml` and synchronize `uv.lock`.
2. Run tests, build, and validate the intended tag locally:

   ```sh
   uv build --no-sources
   uv run --locked python tests/verify_distribution.py --tag 'v<version>'
   ```

3. Review package contents and CI results, then follow the maintainer's approval process for pushing the commit and tag. Pushing a release tag triggers publication.

Actions are pinned to commit SHAs. Both workflows install uv 0.14.0 with an explicit SHA-256 for `uv-x86_64-unknown-linux-gnu.tar.gz` from the [official release](https://github.com/astral-sh/uv/releases/tag/0.14.0), retaining `require-checksums: true`. Update the checksum if the uv version or runner architecture changes; do not bypass checksum verification to resolve an install error.

## Documentation and contributions

Keep the README focused on installation and first use. Put configuration details, tool behavior, design decisions, and contributor commands in the relevant public guides. Use English for public documentation and product descriptions. Describe compatibility according to evidence; distinguish mocks from authenticated live integration.

Use generic examples and reserved example domains. Do not publish personal filesystem paths, internal project identifiers, operational run IDs, approval transcripts, or work logs. Do not include secrets in issue reports or pull requests. Git history can retain removed content, so review changes before committing.
