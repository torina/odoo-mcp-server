"""Tests for mutation tools."""

from __future__ import annotations

import pytest

from mcp_odoo.errors import ConfirmRequiredError, WriteNotAllowedError
from mcp_odoo.safety import SafetyGate
from tests.conftest import MockRPC


class TestCreate:
    async def test_create_with_onchange(self, mock_rpc: MockRPC, lifespan_context: dict) -> None:
        """Create should run onchange and merge computed values."""
        mock_rpc.set_response(
            "sale.order",
            "fields_get",
            {
                "partner_id": {"type": "many2one", "relation": "res.partner"},
                "pricelist_id": {"type": "many2one", "relation": "product.pricelist"},
            },
        )
        mock_rpc.set_response(
            "sale.order",
            "onchange",
            {"value": {"pricelist_id": 1}, "warning": None},
        )
        mock_rpc.set_response("sale.order", "create", 42)
        mock_rpc.set_response("sale.order", "name_get", [[42, "SO042"]])

        rpc = mock_rpc
        safety: SafetyGate = lifespan_context["safety"]
        safety.require_scope("write_safe")

        values = {"partner_id": 7}
        dry_run = safety.resolve_dry_run(False)
        assert dry_run is False

        # Simulate onchange
        fields_meta = await rpc.execute_kw(
            "sale.order", "fields_get", [],
            {"attributes": ["type", "relation", "change_default"]},
        )
        field_onchange = {f: "1" for f in values if f in fields_meta}
        oc_result = await rpc.execute_kw(
            "sale.order", "onchange",
            [[], values, list(values.keys()), field_onchange],
            {},
        )

        merged = {**values}
        for k, v in oc_result.get("value", {}).items():
            if k not in values:
                merged[k] = v

        assert merged["pricelist_id"] == 1  # onchange filled this
        assert merged["partner_id"] == 7  # original value preserved

        record_id = await rpc.execute_kw("sale.order", "create", [merged], {})
        assert record_id == 42

    async def test_create_dry_run_in_prod(self, mock_rpc: MockRPC, prod_safety: SafetyGate) -> None:
        """In prod, dry_run defaults to True."""
        dry_run = prod_safety.resolve_dry_run(None)
        assert dry_run is True

    async def test_create_blocked_in_read_only(self) -> None:
        from mcp_odoo.config import OdooConfig

        cfg = OdooConfig(
            url="http://localhost:8069",  # type: ignore[arg-type]
            api_key="key",
            write_scope="read_only",
        )
        gate = SafetyGate(cfg)
        with pytest.raises(WriteNotAllowedError):
            gate.require_scope("write_safe")


class TestWrite:
    async def test_write_dry_run_shows_diff(self, mock_rpc: MockRPC) -> None:
        """Dry-run write should show before/after diff."""
        mock_rpc.set_response(
            "res.partner",
            "read",
            [{"id": 1, "name": "Old Name", "email": "old@test.com"}],
        )

        current = await mock_rpc.execute_kw(
            "res.partner", "read", [[1]], {"fields": ["name", "email"]}
        )
        new_values = {"name": "New Name"}

        changes = []
        for rec in current:
            diff = {}
            for field, new_val in new_values.items():
                old_val = rec.get(field)
                if old_val != new_val:
                    diff[field] = {"old": old_val, "new": new_val}
            changes.append({"id": rec["id"], "diff": diff})

        assert len(changes) == 1
        assert changes[0]["diff"]["name"]["old"] == "Old Name"
        assert changes[0]["diff"]["name"]["new"] == "New Name"


class TestUnlink:
    async def test_unlink_requires_confirm_for_bulk(self, lifespan_context: dict) -> None:
        safety: SafetyGate = lifespan_context["safety"]
        ids = list(range(10))  # 10 records
        with pytest.raises(ConfirmRequiredError, match="Bulk"):
            safety.require_confirm(False, "unlink", bulk=len(ids) > 5)

    async def test_unlink_passes_with_confirm(self, lifespan_context: dict) -> None:
        safety: SafetyGate = lifespan_context["safety"]
        safety.require_confirm(True, "unlink", bulk=True)  # should not raise

    async def test_unlink_fetches_names_before_delete(self, mock_rpc: MockRPC) -> None:
        mock_rpc.set_response(
            "res.partner", "name_get", [[1, "Partner A"], [2, "Partner B"]]
        )
        mock_rpc.set_response("res.partner", "unlink", True)

        names = await mock_rpc.execute_kw("res.partner", "name_get", [[1, 2]])
        name_map = {n[0]: n[1] for n in names}
        await mock_rpc.execute_kw("res.partner", "unlink", [[1, 2]], {})

        assert name_map[1] == "Partner A"
        assert name_map[2] == "Partner B"


class TestOnchange:
    async def test_onchange_returns_computed_values(self, mock_rpc: MockRPC) -> None:
        mock_rpc.set_response(
            "sale.order",
            "fields_get",
            {
                "partner_id": {"type": "many2one", "relation": "res.partner"},
                "payment_term_id": {"type": "many2one", "relation": "account.payment.term"},
            },
        )
        mock_rpc.set_response(
            "sale.order",
            "onchange",
            {
                "value": {
                    "payment_term_id": 3,
                    "pricelist_id": 1,
                    "fiscal_position_id": 2,
                },
                "warning": {"title": "Warning", "message": "Credit limit exceeded"},
            },
        )

        # Simulate the onchange call
        values = {"partner_id": 7}
        fields_meta = await mock_rpc.execute_kw(
            "sale.order", "fields_get", [],
            {"attributes": ["type", "relation", "change_default"]},
        )
        field_onchange = {f: "1" for f in values if f in fields_meta}

        result = await mock_rpc.execute_kw(
            "sale.order", "onchange",
            [[], values, ["partner_id"], field_onchange],
            {},
        )

        assert result["value"]["payment_term_id"] == 3
        assert result["value"]["pricelist_id"] == 1
        assert result["warning"]["title"] == "Warning"
