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

The acceptance workflow discovers and exercises all 14 production tools over in-memory and subprocess stdio connections, using two synthetic projects. Delete tests cover approval, target isolation, API permissions, read-back, uncertain outcomes, and credential redaction. Live write tests, including deletion, require separate approval on a sandbox; mock coverage is not live integration evidence.

To verify another interpreter, use a separate environment or rerun synchronization with an explicit `--python` selection. The CI workflow defines the current Python matrix. A configured matrix is not evidence that a particular run passed.

## Build

```sh
uv build --no-sources
uv run --locked python tests/verify_distribution.py
```

The wheel contains runtime modules, package metadata, and the MIT license. The source archive includes the license, lockfile, example configuration, public documentation, contributor instructions, and synthetic tests. Private configuration, caches, virtual environments, and Git data must stay out of both artifacts. Inspect artifact contents before publishing.

`verify_distribution.py` checks names, versions, `Requires-Python`, the console entry point, source contents, and lockfile consistency. It rejects forbidden archive paths (including `.env`, `.aws`, `.ssh`, `.netrc`, and `.pypirc`), symlinks, and a nonempty example credential. It also scans archived filenames and every file's contents for known GitLab/GitHub token and AWS access-key patterns, private-key headers, and nonempty values of `GITLAB_TOKEN`, `GH_TOKEN`, or `GITHUB_TOKEN` from the verifier's environment. Rejections do not print matched credential values. Pattern checks cannot recognize every possible secret format; review package content before release.

Standalone installs resolve dependencies from package metadata; source development with `uv sync --locked` uses the lockfile. Updating only documentation or package descriptions does not require dependency upgrades.

## CI and releases

[CI](../.github/workflows/ci.yml) tests the configured Python versions, builds wheel/sdist artifacts, and checks MCP workflows after installing each artifact. It uses mock GitLab responses and read-only repository permissions.

| Event | Test and build behavior |
| --- | --- |
| Branch push or pull request changing only `README.md`, `AGENTS.md`, or `docs/**` | CI is skipped. |
| Branch push or pull request changing any other file | The full Python matrix runs, including tests and package builds. |
| Manual **Run workflow** on CI | The full matrix runs regardless of changed paths. |
| Push of a `v*` tag | The release workflow verifies, builds, and publishes artifacts. |

A merge is not required to build: a code push, a pull request, or a manual CI run is sufficient. CI does not run on tag pushes; the release workflow handles release tags. Markdown fixtures under `tests/` and changes to `LICENSE`, package metadata, or workflows still trigger CI. Mixed documentation/code changes also trigger CI.

Path filters skip the entire CI workflow. If CI checks are required by branch protection, documentation-only pull requests can remain pending; use conditional jobs with a completion check in that setup. See [GitHub's path-filter documentation](https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#onpushpull_requestpull_request_targetpathspaths-ignore). Published artifacts are not refreshed by documentation-only pushes; a later build or release includes the current documentation.

[Release](../.github/workflows/release.yml) runs on `v*` tags and validates that the tag exactly matches the package version before publishing the tested artifacts to GitHub Releases. Only the publish job has repository write permission. There is no PyPI publishing step.

The initial package version is `0.1.0`, corresponding to tag `v0.1.0`. All tests run on Python 3.12, 3.13, and 3.14 before publication. Each job builds and inspects wheel/sdist artifacts, then checks MCP workflows after installing each package. Only after every matrix job succeeds does the publish job attach the verified Python 3.14 artifacts to a GitHub Release with generated release notes. A mismatched tag or failed verification prevents publication.

Build/test jobs do not use GitLab credentials and do not load environment files. Checkout credentials are not persisted. The publish job does not check out or execute application source; its automatic GitHub token is exposed only to the release command. No additional PAT is needed. The release command requires the tag to exist and does not overwrite an existing release automatically.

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
