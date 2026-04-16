"""JSON-RPC client for Odoo using httpx with connection pooling."""

from __future__ import annotations

import logging
from http.cookiejar import CookieJar
from typing import Any

import httpx

from mcp_odoo.errors import AuthenticationError, OdooRPCError
from mcp_odoo.rpc.base import OdooRPC

logger = logging.getLogger(__name__)


class JsonRpcClient(OdooRPC):
    """Async JSON-RPC client targeting Odoo's ``/web/`` endpoints."""

    def __init__(
        self,
        base_url: str,
        *,
        database: str | None = None,
        api_key: str | None = None,
        username: str | None = None,
        password: str | None = None,
        timeout: float = 30.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._database = database
        self._api_key = api_key
        self._username = username
        self._password = password

        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=timeout,
            limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
            cookies=CookieJar(),
        )
        self._request_id = 0
        self.uid: int | None = None

    # ------------------------------------------------------------------
    # Low-level JSON-RPC call
    # ------------------------------------------------------------------

    async def _call(self, url: str, params: dict[str, Any]) -> Any:
        """Execute a single JSON-RPC request and return the ``result``."""
        self._request_id += 1
        payload = {
            "jsonrpc": "2.0",
            "method": "call",
            "id": self._request_id,
            "params": params,
        }

        headers: dict[str, str] = {}
        if self._api_key:
            headers["X-Odoo-Api-Key"] = self._api_key

        logger.debug("JSON-RPC → %s params=%s", url, list(params.keys()))
        resp = await self._client.post(url, json=payload, headers=headers)
        resp.raise_for_status()
        body = resp.json()

        if "error" in body:
            raise OdooRPCError.from_response(body["error"])

        return body.get("result")

    # ------------------------------------------------------------------
    # OdooRPC interface
    # ------------------------------------------------------------------

    async def authenticate(self) -> int:
        params: dict[str, Any] = {
            "db": self._database or "",
            "login": self._username or "",
            "password": self._password or self._api_key or "",
        }
        result = await self._call("/web/session/authenticate", params)

        uid = result.get("uid") if isinstance(result, dict) else None
        if not uid:
            raise AuthenticationError("Authentication failed — check credentials and database name")
        self.uid = uid
        logger.info("Authenticated as uid=%d on db=%s", uid, self._database)
        return uid

    async def execute_kw(
        self,
        model: str,
        method: str,
        args: list[Any],
        kwargs: dict[str, Any] | None = None,
    ) -> Any:
        params = {
            "model": model,
            "method": method,
            "args": args,
            "kwargs": kwargs or {},
        }
        return await self._call(f"/web/dataset/call_kw/{model}/{method}", params)

    async def version_info(self) -> dict[str, Any]:
        result = await self._call("/web/session/get_session_info", {})
        if isinstance(result, dict):
            return {
                "server_version": result.get("server_version"),
                "server_version_info": result.get("server_version_info"),
            }
        return {}

    async def resolve_database(self) -> str:
        """Try to auto-detect the database from /web/database/list."""
        try:
            result = await self._call("/web/database/list", {})
            if isinstance(result, list) and len(result) == 1:
                return result[0]
            if isinstance(result, list) and len(result) > 1:
                raise AuthenticationError(
                    f"Multiple databases found: {result}. Set ODOO_DB explicitly."
                )
        except (httpx.HTTPStatusError, OdooRPCError):
            pass
        raise AuthenticationError(
            "Cannot auto-detect database. Set ODOO_DB explicitly."
        )

    async def close(self) -> None:
        await self._client.aclose()
