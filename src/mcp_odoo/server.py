"""FastMCP server setup, lifespan management, and tool registration."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

from mcp.server.fastmcp import FastMCP

from mcp_odoo.cache import MetadataCache
from mcp_odoo.config import OdooConfig
from mcp_odoo.rpc import create_rpc_client
from mcp_odoo.safety import SafetyGate

logger = logging.getLogger(__name__)


@asynccontextmanager
async def _lifespan(server: FastMCP) -> AsyncIterator[dict[str, Any]]:
    """Initialise shared state: RPC client, cache, safety gate."""
    config = OdooConfig()  # type: ignore[call-arg]
    logger.info(
        "Connecting to %s (protocol=%s, env=%s, scope=%s)",
        config.base_url,
        config.protocol,
        config.env_tag,
        config.write_scope,
    )

    rpc = await create_rpc_client(config)
    cache = MetadataCache(ttl=config.cache_ttl)
    safety = SafetyGate(config)

    logger.info("Connected — uid=%s, db=%s", rpc.uid, config.database)
    yield {
        "config": config,
        "rpc": rpc,
        "cache": cache,
        "safety": safety,
    }

    await rpc.close()
    logger.info("Connection closed")


def create_server() -> FastMCP:
    """Build and return the MCP server with all tools registered."""
    from mcp_odoo.tools import admin, discovery, mutation, query

    app = FastMCP(
        "odoo-mcp-server",
        instructions=(
            "MCP server for Odoo 17/18. "
            "Provides discovery, query, and mutation tools with onchange simulation, "
            "dry-run support, a simplified domain DSL, and safety controls."
        ),
        lifespan=_lifespan,
    )

    admin.register(app)
    discovery.register(app)
    query.register(app)
    mutation.register(app)

    return app
