from io import BytesIO
from pathlib import Path
import secrets
import shutil
import tarfile
import tomllib
import zipfile

import pytest

from verify_distribution import verify_distribution


@pytest.fixture
def distribution(tmp_path, monkeypatch):
    for name in ('GITLAB_TOKEN', 'GH_TOKEN', 'GITHUB_TOKEN'):
        monkeypatch.delenv(name, raising=False)
    original = Path(__file__).parent.parent
    root = tmp_path / 'project'
    root.mkdir()
    shutil.copytree(original / 'src', root / 'src', ignore=shutil.ignore_patterns('__pycache__'))
    for name in ('pyproject.toml', 'README.md', 'uv.lock', '.env.example'):
        shutil.copyfile(original / name, root / name)
    project = tomllib.loads((root / 'pyproject.toml').read_text())['project']
    version = project['version']
    prefix = f'gitlab_task_mcp-{version}'
    metadata = (f"Name: {project['name']}\nVersion: {version}\nRequires-Python: {project['requires-python']}\n\n").encode()
    modules = {str(path.relative_to(root / 'src')): path.read_bytes() for path in (root / 'src/gitlab_task_mcp').glob('*.py')}
    wheel_files = modules | {
        f'{prefix}.dist-info/METADATA': metadata,
        f'{prefix}.dist-info/entry_points.txt': b'[console_scripts]\ngitlab-task-mcp = gitlab_task_mcp.server:main\n',
    }
    source_files = {f'src/{name}': data for name, data in modules.items()} | {
        name: (root / name).read_bytes() for name in ('pyproject.toml', 'README.md', 'uv.lock', '.env.example')
    } | {'PKG-INFO': metadata}
    dist = root / 'dist'
    dist.mkdir()

    def write():
        with zipfile.ZipFile(dist / f'{prefix}-py3-none-any.whl', 'w') as archive:
            for name, data in wheel_files.items():
                archive.writestr(name, data)
        with tarfile.open(dist / f'{prefix}.tar.gz', 'w:gz') as archive:
            for name, data in source_files.items():
                info = tarfile.TarInfo(f'{prefix}/{name}')
                info.size = len(data)
                archive.addfile(info, BytesIO(data))
    write()
    return root, dist, version, wheel_files, source_files, write


@pytest.mark.parametrize('tagged', [False, True])
def test_valid_artifacts_match_package_and_optional_tag(distribution, tagged):
    root, dist, version, *_ = distribution
    wheel, source = verify_distribution(root, dist, f'v{version}' if tagged else None)
    assert wheel.is_file() and source.is_file()


@pytest.mark.parametrize('tag', ['v999.0.0', '0.1.0', 'v0.1.0; unwanted-command'])
def test_mismatched_tag_is_rejected_before_release(distribution, tag):
    root, dist, *_ = distribution
    with pytest.raises(ValueError, match='Tag wajib'):
        verify_distribution(root, dist, tag)


@pytest.mark.parametrize('kind', ['*.whl', '*.tar.gz'])
def test_missing_distribution_is_rejected(distribution, kind):
    root, dist, *_ = distribution
    next(dist.glob(kind)).unlink()
    with pytest.raises(ValueError, match='tepat satu'):
        verify_distribution(root, dist)


@pytest.mark.parametrize('kind', ['wheel', 'sdist'])
def test_artifact_metadata_must_match_project(distribution, kind):
    root, dist, version, wheel, source, write = distribution
    files = wheel if kind == 'wheel' else source
    key = f'gitlab_task_mcp-{version}.dist-info/METADATA' if kind == 'wheel' else 'PKG-INFO'
    files[key] = files[key].replace(f'Version: {version}'.encode(), b'Version: 999.0.0')
    write()
    with pytest.raises(ValueError, match='Metadata distribusi'):
        verify_distribution(root, dist)


@pytest.mark.parametrize('kind', ['wheel', 'sdist'])
@pytest.mark.parametrize('path', ['.env', '../outside', '.uv-cache/cache-file', '.aws/credentials', '.ssh/id_rsa', '.netrc', '.pypirc'])
def test_secret_cache_or_traversal_path_prevents_release(distribution, kind, path):
    root, dist, _, wheel, source, write = distribution
    (wheel if kind == 'wheel' else source)[path] = b'synthetic data'
    write()
    with pytest.raises(ValueError, match='Arsip memuat'):
        verify_distribution(root, dist)


def test_example_credential_must_be_empty(distribution):
    root, dist, _, _, source, write = distribution
    data = b'GITLAB_TOKEN=unexpected-value\n'
    (root / '.env.example').write_bytes(data)
    source['.env.example'] = data
    write()
    with pytest.raises(ValueError, match='wajib kosong'):
        verify_distribution(root, dist)


@pytest.mark.parametrize('kind', ['wheel', 'sdist'])
def test_runtime_content_must_match_checkout(distribution, kind):
    root, dist, _, wheel, source, write = distribution
    if kind == 'wheel':
        wheel['gitlab_task_mcp/server.py'] = b'# unexpected runtime'
    else:
        source['src/gitlab_task_mcp/server.py'] = b'# unexpected runtime'
    write()
    with pytest.raises(ValueError, match='runtime .* berbeda'):
        verify_distribution(root, dist)


@pytest.mark.parametrize('kind', ['wheel', 'sdist'])
@pytest.mark.parametrize('prefix,suffix', [
    (b'glpat-', b'a' * 24),
    (b'ghp_', b'b' * 36),
    (b'github_pat_', b'c' * 40),
    (b'AKIA', b'D' * 16),
    (b'-----BEGIN ', b'PRIVATE KEY-----'),
    (b'-----BEGIN RSA ', b'PRIVATE KEY-----'),
    (b'-----BEGIN OPENSSH ', b'PRIVATE KEY-----'),
])
def test_credential_content_in_arbitrary_archive_file_blocks_release(distribution, kind, prefix, suffix):
    root, dist, _, wheel, source, write = distribution
    payload = prefix + suffix
    (wheel if kind == 'wheel' else source)['notes.txt'] = payload
    write()
    with pytest.raises(ValueError, match='pola credential') as caught:
        verify_distribution(root, dist)
    assert payload.decode() not in str(caught.value)


@pytest.mark.parametrize('kind', ['wheel', 'sdist'])
@pytest.mark.parametrize('variable', ['GITLAB_TOKEN', 'GH_TOKEN', 'GITHUB_TOKEN'])
def test_environment_credential_value_blocks_release_without_exposure(distribution, kind, variable, monkeypatch):
    root, dist, _, wheel, source, write = distribution
    synthetic = secrets.token_urlsafe(32)
    monkeypatch.setenv(variable, synthetic)
    (wheel if kind == 'wheel' else source)['notes.txt'] = synthetic.encode()
    write()
    with pytest.raises(ValueError, match='credential environment') as caught:
        verify_distribution(root, dist)
    assert synthetic not in str(caught.value)


@pytest.mark.parametrize('kind', ['wheel', 'sdist'])
def test_credential_in_archive_filename_is_rejected_without_exposure(distribution, kind):
    root, dist, _, wheel, source, write = distribution
    synthetic = 'glpat-' + 'a' * 24
    (wheel if kind == 'wheel' else source)[synthetic + '.txt'] = b'synthetic notes'
    write()
    with pytest.raises(ValueError, match='pola credential') as caught:
        verify_distribution(root, dist)
    assert synthetic not in str(caught.value)
