"""Configuration via environment variables and .env files."""

from __future__ import annotations

from typing import Literal

from pydantic import HttpUrl, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class OdooConfig(BaseSettings):
    """Odoo MCP server configuration.

    All values can be set via environment variables prefixed with ``ODOO_``
    or in a ``.env`` file.
    """

    model_config = SettingsConfigDict(
        env_prefix="ODOO_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Connection
    url: HttpUrl
    database: str | None = None

    # Auth — API key OR username+password (no OAuth2)
    api_key: str | None = None
    username: str | None = None
    password: str | None = None

    # Safety
    env_tag: Literal["dev", "staging", "prod"] = "dev"
    write_scope: Literal["read_only", "write_safe", "full"] = "write_safe"
    unsafe_bare: bool = False

    # Protocol
    protocol: Literal["jsonrpc", "xmlrpc"] = "jsonrpc"

    # MCP transport
    transport: Literal["stdio", "streamable-http"] = "stdio"
    host: str = "localhost"
    port: int = 8000

    # Limits
    default_limit: int = 20
    max_limit: int = 200
    cache_ttl: int = 300  # seconds

    @model_validator(mode="after")
    def _validate_auth(self) -> OdooConfig:
        if not self.api_key and not (self.username and self.password):
            raise ValueError(
                "Provide ODOO_API_KEY or both ODOO_USERNAME and ODOO_PASSWORD"
            )
        return self

    @property
    def base_url(self) -> str:
        return str(self.url).rstrip("/")
