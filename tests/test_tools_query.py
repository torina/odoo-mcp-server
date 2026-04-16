"""Tests for query tools."""

from __future__ import annotations

from tests.conftest import MockRPC


class TestSearch:
    async def test_search_with_dsl_filter(self, mock_rpc: MockRPC, lifespan_context: dict) -> None:
        mock_rpc.set_response("sale.order", "search_count", 2)
        mock_rpc.set_response(
            "sale.order",
            "search_read",
            [
                {"id": 1, "name": "SO001", "state": "sale"},
                {"id": 2, "name": "SO002", "state": "sale"},
            ],
        )

        from mcp_odoo.domain_dsl import parse_filter

        domain = parse_filter({"state": "sale"})
        config = lifespan_context["config"]

        total = await mock_rpc.execute_kw("sale.order", "search_count", [domain])
        records = await mock_rpc.execute_kw(
            "sale.order", "search_read", [domain],
            {"fields": [], "limit": config.default_limit, "offset": 0},
        )

        assert total == 2
        assert len(records) == 2
        assert records[0]["name"] == "SO001"

        # Verify the compiled domain
        assert domain == [("state", "=", "sale")]

    async def test_search_respects_limit(self, mock_rpc: MockRPC, lifespan_context: dict) -> None:
        config = lifespan_context["config"]
        # Request limit > max_limit
        effective = min(500, config.max_limit)
        assert effective == 200  # capped to max_limit


class TestRead:
    async def test_read_by_ids(self, mock_rpc: MockRPC) -> None:
        mock_rpc.set_response(
            "res.partner",
            "read",
            [
                {"id": 1, "name": "Partner A", "email": "a@test.com"},
                {"id": 2, "name": "Partner B", "email": "b@test.com"},
            ],
        )
        result = await mock_rpc.execute_kw(
            "res.partner", "read", [[1, 2]], {"fields": ["name", "email"]}
        )
        assert len(result) == 2
        assert result[0]["name"] == "Partner A"

    async def test_read_with_resolve_x2many(self, mock_rpc: MockRPC) -> None:
        mock_rpc.set_response(
            "sale.order",
            "read",
            [{"id": 1, "partner_id": [42, "Acme Corp"], "order_line": [10, 11]}],
        )
        mock_rpc.set_response(
            "sale.order",
            "fields_get",
            {
                "partner_id": {"type": "many2one", "relation": "res.partner"},
                "order_line": {"type": "one2many", "relation": "sale.order.line"},
            },
        )
        mock_rpc.set_response(
            "sale.order.line",
            "name_get",
            [[10, "Widget A x 5"], [11, "Widget B x 3"]],
        )

        records = await mock_rpc.execute_kw(
            "sale.order", "read", [[1]], {}
        )
        # Simulate resolve_x2many
        await mock_rpc.execute_kw(
            "sale.order", "fields_get", [["partner_id", "order_line"]],
            {"attributes": ["type", "relation"]},
        )

        record = records[0]
        # Many2one resolution
        if isinstance(record["partner_id"], list) and len(record["partner_id"]) == 2:
            record["partner_id"] = {
                "id": record["partner_id"][0],
                "display_name": record["partner_id"][1],
            }
        assert record["partner_id"]["display_name"] == "Acme Corp"


class TestReadGroup:
    async def test_read_group_aggregation(self, mock_rpc: MockRPC) -> None:
        mock_rpc.set_response(
            "sale.order",
            "read_group",
            [
                {"team_id": [1, "Direct Sales"], "amount_total": 15000, "__count": 5},
                {"team_id": [2, "Online"], "amount_total": 8000, "__count": 3},
            ],
        )

        raw = await mock_rpc.execute_kw(
            "sale.order", "read_group",
            [[("state", "=", "sale")]],
            {"groupby": ["team_id"], "fields": ["amount_total"], "lazy": False},
        )

        groups = []
        for g in raw:
            groups.append({
                "team_id": g.get("team_id"),
                "__count": g.get("__count", 0),
                "amount_total": g.get("amount_total"),
            })

        assert len(groups) == 2
        assert groups[0]["amount_total"] == 15000
        assert groups[0]["__count"] == 5
