"""Tests for JSON-RPC client using respx to mock httpx."""

from __future__ import annotations

import pytest
import respx
from httpx import Response

from mcp_odoo.errors import AuthenticationError, UserError
from mcp_odoo.rpc.jsonrpc import JsonRpcClient


@pytest.fixture
def client() -> JsonRpcClient:
    return JsonRpcClient(
        "http://odoo.test",
        database="testdb",
        username="admin",
        password="admin",
    )


class TestJsonRpcClient:
    @respx.mock
    async def test_authenticate_success(self, client: JsonRpcClient) -> None:
        respx.post("http://odoo.test/web/session/authenticate").mock(
            return_value=Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "result": {"uid": 2, "username": "admin"},
                },
            )
        )
        uid = await client.authenticate()
        assert uid == 2
        assert client.uid == 2

    @respx.mock
    async def test_authenticate_failure(self, client: JsonRpcClient) -> None:
        respx.post("http://odoo.test/web/session/authenticate").mock(
            return_value=Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "result": {"uid": False},
                },
            )
        )
        with pytest.raises(AuthenticationError, match="Authentication failed"):
            await client.authenticate()

    @respx.mock
    async def test_execute_kw(self, client: JsonRpcClient) -> None:
        respx.post("http://odoo.test/web/dataset/call_kw/res.partner/read").mock(
            return_value=Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "result": [{"id": 1, "name": "Test Partner"}],
                },
            )
        )
        result = await client.execute_kw("res.partner", "read", [[1]], {"fields": ["name"]})
        assert result == [{"id": 1, "name": "Test Partner"}]

    @respx.mock
    async def test_rpc_error_mapped_to_typed_exception(self, client: JsonRpcClient) -> None:
        respx.post("http://odoo.test/web/dataset/call_kw/sale.order/write").mock(
            return_value=Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "error": {
                        "code": 200,
                        "message": "Odoo Server Error",
                        "data": {
                            "name": "odoo.exceptions.UserError",
                            "message": "Cannot modify confirmed order",
                            "exception_type": "warning",
                        },
                    },
                },
            )
        )
        with pytest.raises(UserError, match="Cannot modify confirmed order"):
            await client.execute_kw("sale.order", "write", [[1], {"state": "draft"}])

    @respx.mock
    async def test_version_info(self, client: JsonRpcClient) -> None:
        respx.post("http://odoo.test/web/session/get_session_info").mock(
            return_value=Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "result": {
                        "server_version": "17.0",
                        "server_version_info": [17, 0, 0, "final", 0],
                    },
                },
            )
        )
        info = await client.version_info()
        assert info["server_version"] == "17.0"

    @respx.mock
    async def test_resolve_database_single(self, client: JsonRpcClient) -> None:
        respx.post("http://odoo.test/web/database/list").mock(
            return_value=Response(
                200,
                json={"jsonrpc": "2.0", "id": 1, "result": ["mydb"]},
            )
        )
        db = await client.resolve_database()
        assert db == "mydb"

    @respx.mock
    async def test_resolve_database_multiple_raises(self, client: JsonRpcClient) -> None:
        respx.post("http://odoo.test/web/database/list").mock(
            return_value=Response(
                200,
                json={"jsonrpc": "2.0", "id": 1, "result": ["db1", "db2"]},
            )
        )
        with pytest.raises(AuthenticationError, match="Multiple databases"):
            await client.resolve_database()

    @respx.mock
    async def test_api_key_header(self) -> None:
        client = JsonRpcClient(
            "http://odoo.test",
            database="testdb",
            api_key="my-api-key",
        )
        route = respx.post("http://odoo.test/web/dataset/call_kw/res.partner/read").mock(
            return_value=Response(
                200,
                json={"jsonrpc": "2.0", "id": 1, "result": []},
            )
        )
        await client.execute_kw("res.partner", "read", [[1]])
        assert route.calls[0].request.headers.get("x-odoo-api-key") == "my-api-key"

    async def test_close(self, client: JsonRpcClient) -> None:
        await client.close()  # should not raise
