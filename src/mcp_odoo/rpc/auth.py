"""RPC client factory — picks protocol, resolves DB, authenticates."""

from __future__ import annotations

import logging

from mcp_odoo.config import OdooConfig
from mcp_odoo.rpc.base import OdooRPC
from mcp_odoo.rpc.jsonrpc import JsonRpcClient
from mcp_odoo.rpc.xmlrpc import XmlRpcClient

logger = logging.getLogger(__name__)


async def create_rpc_client(config: OdooConfig) -> OdooRPC:
    """Create, connect, and authenticate an RPC client based on config."""

    if config.protocol == "jsonrpc":
        client: OdooRPC = JsonRpcClient(
            config.base_url,
            database=config.database,
            api_key=config.api_key,
            username=config.username,
            password=config.password,
        )
    else:
        client = XmlRpcClient(
            config.base_url,
            database=config.database,
            api_key=config.api_key,
            username=config.username,
            password=config.password,
        )

    # Resolve database if not set
    if not config.database:
        config.database = await client.resolve_database()
        logger.info("Auto-detected database: %s", config.database)
        # Re-create client with database set (needed for XML-RPC)
        if config.protocol == "xmlrpc":
            client = XmlRpcClient(
                config.base_url,
                database=config.database,
                api_key=config.api_key,
                username=config.username,
                password=config.password,
            )
        elif isinstance(client, JsonRpcClient):
            client._database = config.database

    await client.authenticate()
    return client
