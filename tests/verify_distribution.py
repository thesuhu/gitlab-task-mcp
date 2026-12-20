"""Pemeriksaan artefak CI/release dengan standard library, tanpa akses GitLab."""

import argparse
import configparser
from email.parser import BytesParser
import os
from pathlib import Path, PurePosixPath
import re
import stat
import tarfile
import tomllib
import zipfile


_CREDENTIAL_PATTERN = re.compile(
    rb'\b(?:glpat-[A-Za-z0-9_-]{16,}|gh[pousr]_[A-Za-z0-9]{20,}|'
    rb'github_pat_[A-Za-z0-9_]{20,}|(?:AKIA|ASIA)[A-Z0-9]{16})\b|'
    rb'-----BEGIN (?:[A-Z0-9]+ )*PRIVATE KEY-----'
)


def _safe_content(data: bytes) -> None:
    known_secrets = (
        value.encode() for name in ('GITLAB_TOKEN', 'GH_TOKEN', 'GITHUB_TOKEN')
        if (value := os.environ.get(name))
    )
    if _CREDENTIAL_PATTERN.search(data) or any(value in data for value in known_secrets):
        raise ValueError('Arsip memuat pola credential atau nilai credential environment.')


def _safe_paths(names: list[str]) -> None:
    if len(names) != len(set(names)):
        raise ValueError('Arsip memuat path duplikat.')
    forbidden = {'.git', '.venv', '.tools', '.uv-cache', '__pycache__', 'dist', '.aws', '.ssh', '.netrc', '.pypirc'}
    for name in names:
        _safe_content(name.encode())
        path = PurePosixPath(name)
        if path.is_absolute() or '..' in path.parts or forbidden.intersection(path.parts):
            raise ValueError('Arsip memuat path terlarang.')
        if any(part.startswith('.env') and part != '.env.example' for part in path.parts):
            raise ValueError('Arsip memuat file environment rahasia.')


def _metadata(data: bytes, project: dict) -> None:
    headers = BytesParser().parsebytes(data, headersonly=True)
    normalize = lambda name: re.sub(r'[-_.]+', '-', name).lower()
    if (
        normalize(headers.get('Name', '')) != normalize(project['name'])
        or headers.get('Version') != project['version']
        or headers.get('Requires-Python') != project['requires-python']
    ):
        raise ValueError('Metadata distribusi tidak sesuai pyproject.toml.')


def verify_distribution(root: Path, dist: Path, tag: str | None = None) -> tuple[Path, Path]:
    project = tomllib.loads((root / 'pyproject.toml').read_text())['project']
    version = project['version']
    if tag is not None and tag != f'v{version}':
        raise ValueError(f'Tag wajib v{version}, sesuai versi package.')
    wheels, sources = sorted(dist.glob('*.whl')), sorted(dist.glob('*.tar.gz'))
    if len(wheels) != 1 or len(sources) != 1:
        raise ValueError('Diperlukan tepat satu wheel dan satu sdist.')
    name = re.sub(r'[-_.]+', '_', project['name']).lower()
    wheel, source = wheels[0], sources[0]
    if wheel.name != f'{name}-{version}-py3-none-any.whl' or source.name != f'{name}-{version}.tar.gz':
        raise ValueError('Nama/versi file distribusi tidak sesuai package.')
    modules = sorted((root / 'src' / name).glob('*.py'))
    if not modules:
        raise ValueError('Source runtime tidak ditemukan.')
    with zipfile.ZipFile(wheel) as archive:
        _safe_paths(archive.namelist())
        if any(stat.S_ISLNK(item.external_attr >> 16) for item in archive.infolist()):
            raise ValueError('Symlink pada wheel tidak diizinkan.')
        for item in archive.infolist():
            if not item.is_dir():
                _safe_content(archive.read(item))
        info = f'{name}-{version}.dist-info'
        _metadata(archive.read(f'{info}/METADATA'), project)
        entrypoints = configparser.ConfigParser()
        entrypoints.read_string(archive.read(f'{info}/entry_points.txt').decode())
        if entrypoints['console_scripts'].get('gitlab-task-mcp') != 'gitlab_task_mcp.server:main':
            raise ValueError('Entry point MCP tidak sesuai.')
        for module in modules:
            if archive.read(f'{name}/{module.name}') != module.read_bytes():
                raise ValueError('Isi runtime wheel berbeda dari source.')
    with tarfile.open(source) as archive:
        _safe_paths(archive.getnames())
        if any(not (item.isfile() or item.isdir()) for item in archive.getmembers()):
            raise ValueError('Tipe file sdist tidak diizinkan.')
        for item in archive.getmembers():
            if item.isfile():
                file = archive.extractfile(item)
                if file is None:
                    raise ValueError('File arsip tidak dapat diperiksa.')
                _safe_content(file.read())
        prefix = f'{name}-{version}'

        def read(relative: str) -> bytes:
            file = archive.extractfile(f'{prefix}/{relative}')
            if file is None:
                raise ValueError('File wajib pada sdist tidak tersedia.')
            return file.read()

        _metadata(read('PKG-INFO'), project)
        if tomllib.loads(read('pyproject.toml').decode())['project'] != project:
            raise ValueError('Metadata project sdist berbeda dari source.')
        for required in ('README.md', 'uv.lock', '.env.example'):
            if read(required) != (root / required).read_bytes():
                raise ValueError('File wajib sdist berbeda dari source.')
        token_lines = [line for line in read('.env.example').decode().splitlines() if line.startswith('GITLAB_TOKEN=')]
        if token_lines != ['GITLAB_TOKEN=']:
            raise ValueError('Credential pada .env.example wajib kosong.')
        for module in modules:
            if read(f'src/{name}/{module.name}') != module.read_bytes():
                raise ValueError('Isi runtime sdist berbeda dari source.')
    return wheel, source


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--tag', help='Tag release harus v diikuti versi package persis.')
    arguments = parser.parse_args()
    root = Path(__file__).resolve().parent.parent
    try:
        wheel, source = verify_distribution(root, root / 'dist', arguments.tag)
    except (ValueError, OSError, KeyError, tarfile.TarError, zipfile.BadZipFile) as exc:
        raise SystemExit(f'Verifikasi distribusi gagal: {exc}') from None
    print(f'Distribusi terverifikasi: {wheel.name}, {source.name}')


if __name__ == '__main__':
    main()
