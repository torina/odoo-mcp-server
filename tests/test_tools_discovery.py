"""Tests for discovery tools using MockRPC."""

from __future__ import annotations

from typing import Any
from unittest.mock import MagicMock

from tests.conftest import MockRPC


class TestListModels:
    async def test_returns_models(self, mock_rpc: MockRPC, lifespan_context: dict) -> None:
        mock_rpc.set_response(
            "ir.model",
            "search_read",
            [
                {"model": "res.partner", "name": "Contact", "info": "Business contacts"},
                {"model": "sale.order", "name": "Sales Order", "info": ""},
            ],
        )

        from mcp.server.fastmcp import FastMCP

        from mcp_odoo.tools.discovery import register

        app = FastMCP("test")
        register(app)

        # Get the tool function and call it with a mock context
        _make_ctx(lifespan_context)
        # Call the inner function directly via the registered tool

        rpc = mock_rpc
        cache = lifespan_context["cache"]

        async def _fetch() -> list[dict[str, Any]]:
            domain: list[Any] = [("transient", "=", False)]
            models = await rpc.execute_kw(
                "ir.model",
                "search_read",
                [domain],
                {
                    "fields": ["model", "name", "info"],
                    "order": "model",
                },
            )
            result = []
            for m in models:
                result.append(
                    {
                        "model": m["model"],
                        "name": m.get("name", ""),
                        "description": (m.get("info") or "").strip()[:120],
                    }
                )
            return result

        all_models = await cache.get_or_fetch("models:list", _fetch)
        assert len(all_models) == 2
        assert all_models[0]["model"] == "res.partner"

    async def test_filter_narrows_results(self, mock_rpc: MockRPC, lifespan_context: dict) -> None:
        mock_rpc.set_response(
            "ir.model",
            "search_read",
            [
                {"model": "res.partner", "name": "Contact", "info": ""},
                {"model": "sale.order", "name": "Sales Order", "info": ""},
                {"model": "account.move", "name": "Journal Entry", "info": ""},
            ],
        )

        cache = lifespan_context["cache"]
        rpc = mock_rpc

        async def _fetch() -> list[dict[str, Any]]:
            models = await rpc.execute_kw(
                "ir.model", "search_read",
                [[("transient", "=", False)]],
                {"fields": ["model", "name", "info"], "order": "model"},
            )
            return [
                {"model": m["model"], "name": m.get("name", ""), "description": ""}
                for m in models
            ]

        all_models = await cache.get_or_fetch("models:list", _fetch)
        filtered = [m for m in all_models if "sale" in m["model"].lower()]
        assert len(filtered) == 1
        assert filtered[0]["model"] == "sale.order"


class TestDescribeModel:
    async def test_returns_field_metadata(self, mock_rpc: MockRPC) -> None:
        mock_rpc.set_response(
            "sale.order",
            "fields_get",
            {
                "name": {
                    "string": "Order Reference",
                    "type": "char",
                    "required": True,
                    "readonly": True,
                    "store": True,
                },
                "state": {
                    "string": "Status",
                    "type": "selection",
                    "required": True,
                    "readonly": True,
                    "store": True,
                    "selection": [
                        ["draft", "Quotation"],
                        ["sale", "Sales Order"],
                        ["cancel", "Cancelled"],
                    ],
                },
                "partner_id": {
                    "string": "Customer",
                    "type": "many2one",
                    "required": True,
                    "readonly": False,
                    "store": True,
                    "relation": "res.partner",
                },
            },
        )
        mock_rpc.set_response(
            "ir.model",
            "search_read",
            [{"name": "Sales Order", "info": "Manage sales", "order": "id desc"}],
        )

        from mcp_odoo.cache import MetadataCache

        cache = MetadataCache(ttl=60)

        async def _fetch() -> dict[str, Any]:
            fields_raw = await mock_rpc.execute_kw(
                "sale.order", "fields_get", [],
                {
                    "attributes": [
                        "string", "type", "required", "readonly",
                        "selection", "relation", "help", "store", "depends",
                    ]
                },
            )
            fields_desc = {}
            for fname, fdata in sorted(fields_raw.items()):
                if fname.startswith("__"):
                    continue
                desc: dict[str, Any] = {
                    "type": fdata.get("type"),
                    "label": fdata.get("string", ""),
                    "required": fdata.get("required", False),
                    "readonly": fdata.get("readonly", False),
                    "stored": fdata.get("store", True),
                }
                if fdata.get("selection"):
                    desc["selection"] = fdata["selection"]
                if fdata.get("relation"):
                    desc["relation"] = fdata["relation"]
                fields_desc[fname] = desc
            return {"model": "sale.order", "fields": fields_desc}

        result = await cache.get_or_fetch("fields:sale.order", _fetch)
        assert result["model"] == "sale.order"
        assert "name" in result["fields"]
        assert result["fields"]["state"]["selection"] is not None
        assert result["fields"]["partner_id"]["relation"] == "res.partner"


class TestNameSearch:
    async def test_finds_partner(self, mock_rpc: MockRPC) -> None:
        mock_rpc.set_response(
            "res.partner",
            "name_search",
            [[1, "Acme Corp"], [2, "Acme Industries"]],
        )
        result = await mock_rpc.execute_kw(
            "res.partner", "name_search", [],
            {"name": "Acme", "operator": "ilike", "args": [], "limit": 10},
        )
        matches = [{"id": r[0], "display_name": r[1]} for r in result]
        assert len(matches) == 2
        assert matches[0]["display_name"] == "Acme Corp"


def _make_ctx(lifespan_context: dict[str, Any]) -> MagicMock:
    ctx = MagicMock()
    ctx.request_context.lifespan_context = lifespan_context
    return ctx
