"""Shared test fixtures."""

from __future__ import annotations

from typing import Any

import pytest

from mcp_odoo.cache import MetadataCache
from mcp_odoo.config import OdooConfig
from mcp_odoo.rpc.base import OdooRPC
from mcp_odoo.safety import SafetyGate


class MockRPC(OdooRPC):
    """In-memory mock of the Odoo RPC layer for unit tests."""

    def __init__(self) -> None:
        self.uid = 2
        self.calls: list[tuple[str, str, list[Any], dict[str, Any] | None]] = []
        self._responses: dict[str, Any] = {}

    def set_response(self, model: str, method: str, response: Any) -> None:
        self._responses[f"{model}.{method}"] = response

    async def authenticate(self) -> int:
        return self.uid

    async def execute_kw(
        self,
        model: str,
        method: str,
        args: list[Any],
        kwargs: dict[str, Any] | None = None,
    ) -> Any:
        self.calls.append((model, method, args, kwargs))
        key = f"{model}.{method}"
        if key in self._responses:
            val = self._responses[key]
            if callable(val):
                return val(args, kwargs)
            return val
        return []

    async def version_info(self) -> dict[str, Any]:
        return {"server_version": "17.0"}

    async def resolve_database(self) -> str:
        return "testdb"

    async def close(self) -> None:
        pass


@pytest.fixture
def mock_rpc() -> MockRPC:
    return MockRPC()


@pytest.fixture
def config() -> OdooConfig:
    return OdooConfig(
        url="http://localhost:8069",  # type: ignore[arg-type]
        api_key="test-key-12345",
        database="testdb",
        env_tag="dev",
        write_scope="write_safe",
    )


@pytest.fixture
def prod_config() -> OdooConfig:
    return OdooConfig(
        url="http://localhost:8069",  # type: ignore[arg-type]
        api_key="test-key-12345",
        database="testdb",
        env_tag="prod",
        write_scope="write_safe",
    )


@pytest.fixture
def cache() -> MetadataCache:
    return MetadataCache(ttl=10, max_size=16)


@pytest.fixture
def safety(config: OdooConfig) -> SafetyGate:
    return SafetyGate(config)


@pytest.fixture
def prod_safety(prod_config: OdooConfig) -> SafetyGate:
    return SafetyGate(prod_config)


@pytest.fixture
def lifespan_context(
    config: OdooConfig,
    mock_rpc: MockRPC,
    cache: MetadataCache,
    safety: SafetyGate,
) -> dict[str, Any]:
    """Build a lifespan context dict matching what server.py yields."""
    return {
        "config": config,
        "rpc": mock_rpc,
        "cache": cache,
        "safety": safety,
    }
