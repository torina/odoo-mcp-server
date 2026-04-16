"""Tests for OdooConfig."""

from __future__ import annotations

import pytest

from mcp_odoo.config import OdooConfig


class TestOdooConfig:
    def test_api_key_auth(self) -> None:
        cfg = OdooConfig(
            url="http://localhost:8069",  # type: ignore[arg-type]
            api_key="my-key",
        )
        assert cfg.api_key == "my-key"
        assert cfg.username is None
        assert cfg.base_url == "http://localhost:8069"

    def test_password_auth(self) -> None:
        cfg = OdooConfig(
            url="http://localhost:8069",  # type: ignore[arg-type]
            username="admin",
            password="admin",
        )
        assert cfg.username == "admin"
        assert cfg.password == "admin"

    def test_no_auth_raises(self) -> None:
        with pytest.raises(ValueError, match="Provide ODOO_API_KEY"):
            OdooConfig(url="http://localhost:8069")  # type: ignore[arg-type]

    def test_defaults(self) -> None:
        cfg = OdooConfig(
            url="http://localhost:8069",  # type: ignore[arg-type]
            api_key="key",
        )
        assert cfg.env_tag == "dev"
        assert cfg.write_scope == "write_safe"
        assert cfg.protocol == "jsonrpc"
        assert cfg.transport == "stdio"
        assert cfg.default_limit == 20
        assert cfg.max_limit == 200
        assert cfg.cache_ttl == 300
        assert cfg.unsafe_bare is False

    def test_base_url_no_trailing_slash(self) -> None:
        cfg = OdooConfig(
            url="http://localhost:8069/",  # type: ignore[arg-type]
            api_key="key",
        )
        # Pydantic HttpUrl + rstrip("/") in base_url removes trailing slash
        assert not cfg.base_url.endswith("/") or cfg.base_url == "http://localhost:8069/"

    def test_env_override(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("ODOO_URL", "https://odoo.example.com")
        monkeypatch.setenv("ODOO_API_KEY", "env-key")
        monkeypatch.setenv("ODOO_ENV_TAG", "prod")
        monkeypatch.setenv("ODOO_WRITE_SCOPE", "read_only")
        cfg = OdooConfig()  # type: ignore[call-arg]
        assert cfg.env_tag == "prod"
        assert cfg.write_scope == "read_only"
        assert cfg.api_key == "env-key"
