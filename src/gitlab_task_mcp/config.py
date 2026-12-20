"""Konfigurasi environment dan diagnostik yang tidak mengekspos credential."""

import logging
import os
import sys
from collections.abc import Mapping
from typing import Literal

import httpx
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError, ValidationInfo, field_validator

LogLevel = Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"]


class ConfigurationError(ValueError):
    """Pesan konfigurasi aman, tanpa nilai input."""


class Settings(BaseModel):
    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)

    allow_http: bool = False
    base_url: str
    token: SecretStr = Field(repr=False, exclude=True)
    timeout_seconds: float = Field(default=30, gt=0, allow_inf_nan=False)
    log_level: LogLevel = "INFO"

    @field_validator("base_url")
    @classmethod
    def validate_base_url(cls, value: str, info: ValidationInfo) -> str:
        if any(char.isspace() or ord(char) < 32 for char in value) or "\\" in value:
            raise ValueError("URL instance tidak valid.")
        try:
            url = httpx.URL(value)
        except httpx.InvalidURL:
            raise ValueError("URL instance tidak valid.") from None
        if (
            url.scheme not in ("https", "http")
            or not url.host
            or url.userinfo
            or "@" in value.partition("://")[2].partition("/")[0]
            or "?" in value
            or "#" in value
        ):
            raise ValueError("URL wajib tanpa credential, query, atau fragment.")
        if url.scheme == "http" and not info.data.get("allow_http", False):
            raise ValueError("HTTP memerlukan persetujuan dan GITLAB_ALLOW_HTTP=true.")
        return str(url).rstrip("/")

    @field_validator("token")
    @classmethod
    def validate_token(cls, value: SecretStr) -> SecretStr:
        secret = value.get_secret_value()
        if not secret or any(not 33 <= ord(char) <= 126 for char in secret):
            raise ValueError("Credential environment kosong atau tidak valid.")
        return value

    @classmethod
    def from_env(cls, environ: Mapping[str, str] | None = None) -> "Settings":
        env = os.environ if environ is None else environ
        try:
            return cls.model_validate(
                {
                    "allow_http": env.get("GITLAB_ALLOW_HTTP", "false"),
                    "base_url": env.get("GITLAB_BASE_URL", ""),
                    "token": env.get("GITLAB_TOKEN", ""),
                    "timeout_seconds": env.get("GITLAB_TIMEOUT_SECONDS", "30"),
                    "log_level": env.get("LOG_LEVEL", "INFO"),
                }
            )
        except ValidationError as exc:
            names = {
                "allow_http": "GITLAB_ALLOW_HTTP",
                "base_url": "GITLAB_BASE_URL",
                "token": "GITLAB_TOKEN",
                "timeout_seconds": "GITLAB_TIMEOUT_SECONDS",
                "log_level": "LOG_LEVEL",
            }
            fields = sorted({names[str(error["loc"][0])] for error in exc.errors()})
            raise ConfigurationError(
                "Konfigurasi environment tidak valid: " + ", ".join(fields) + "."
            ) from None


class _SecretFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        message = super().format(record)
        token = os.environ.get("GITLAB_TOKEN")
        return message.replace(token, "[REDACTED]") if token else message


def configure_logging() -> None:
    """stdout khusus MCP; redaksi juga mencakup traceback pada stderr."""
    level = os.environ.get("LOG_LEVEL", "INFO")
    if level not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
        level = "INFO"
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(_SecretFormatter("%(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=level, handlers=[handler], force=True)
    for name in ("httpx", "httpcore", "httpx2", "httpcore2"):
        logging.getLogger(name).setLevel(logging.WARNING)
