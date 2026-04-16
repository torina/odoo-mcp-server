"""XML-RPC fallback client for Odoo (uses stdlib xmlrpc.client)."""

from __future__ import annotations

import asyncio
import logging
import xmlrpc.client
from typing import Any

from mcp_odoo.errors import AuthenticationError, OdooRPCError
from mcp_odoo.rpc.base import OdooRPC

logger = logging.getLogger(__name__)


class XmlRpcClient(OdooRPC):
    """Async wrapper over stdlib ``xmlrpc.client`` for Odoo's XML-RPC endpoints."""

    def __init__(
        self,
        base_url: str,
        *,
        database: str | None = None,
        api_key: str | None = None,
        username: str | None = None,
        password: str | None = None,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._database = database
        self._api_key = api_key
        self._username = username
        self._password = password or api_key or ""

        self._common = xmlrpc.client.ServerProxy(f"{self._base_url}/xmlrpc/2/common")
        self._object = xmlrpc.client.ServerProxy(f"{self._base_url}/xmlrpc/2/object")
        self._db_proxy = xmlrpc.client.ServerProxy(f"{self._base_url}/xmlrpc/db")
        self.uid: int | None = None

    async def authenticate(self) -> int:
        uid = await asyncio.to_thread(
            self._common.authenticate,
            self._database or "",
            self._username or "",
            self._password,
            {},
        )
        if not uid:
            raise AuthenticationError("XML-RPC authentication failed")
        self.uid = uid
        logger.info("XML-RPC authenticated as uid=%d on db=%s", uid, self._database)
        return uid

    async def execute_kw(
        self,
        model: str,
        method: str,
        args: list[Any],
        kwargs: dict[str, Any] | None = None,
    ) -> Any:
        try:
            return await asyncio.to_thread(
                self._object.execute_kw,
                self._database or "",
                self.uid,
                self._password,
                model,
                method,
                args,
                kwargs or {},
            )
        except xmlrpc.client.Fault as exc:
            raise OdooRPCError(str(exc.faultString)) from exc

    async def version_info(self) -> dict[str, Any]:
        result = await asyncio.to_thread(self._common.version)
        return result if isinstance(result, dict) else {}

    async def resolve_database(self) -> str:
        try:
            dbs = await asyncio.to_thread(self._db_proxy.list)
            if isinstance(dbs, list) and len(dbs) == 1:
                return dbs[0]
            if isinstance(dbs, list) and len(dbs) > 1:
                raise AuthenticationError(
                    f"Multiple databases found: {dbs}. Set ODOO_DB explicitly."
                )
        except xmlrpc.client.Fault:
            pass
        raise AuthenticationError("Cannot auto-detect database. Set ODOO_DB explicitly.")

    async def close(self) -> None:
        pass  # stdlib proxies don't hold connections
