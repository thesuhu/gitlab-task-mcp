import secrets

import pytest

from gitlab_task_mcp.config import Settings


@pytest.fixture
def settings() -> Settings:
    # Nilai acak hanya hidup di memori pengujian; bukan credential GitLab.
    return Settings(base_url="https://gitlab.example.test/prefix", token=secrets.token_urlsafe(32))
