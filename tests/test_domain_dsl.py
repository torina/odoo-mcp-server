"""Tests for the domain DSL compiler."""

from __future__ import annotations

import pytest

from mcp_odoo.domain_dsl import parse_filter
from mcp_odoo.errors import ValidationError


class TestParseFilter:
    def test_none_returns_empty(self) -> None:
        assert parse_filter(None) == []

    def test_empty_string_returns_empty(self) -> None:
        assert parse_filter("") == []

    def test_empty_list_returns_empty(self) -> None:
        assert parse_filter([]) == []

    def test_native_domain_passthrough(self) -> None:
        domain = [["state", "=", "draft"], ["active", "=", True]]
        result = parse_filter(domain)
        assert result == [("state", "=", "draft"), ("active", "=", True)]

    def test_native_domain_with_operators(self) -> None:
        domain = ["|", ["state", "=", "draft"], ["state", "=", "sent"]]
        result = parse_filter(domain)
        assert result == ["|", ("state", "=", "draft"), ("state", "=", "sent")]

    def test_simple_dsl_equality(self) -> None:
        result = parse_filter({"state": "draft"})
        assert result == [("state", "=", "draft")]

    def test_dsl_with_operators(self) -> None:
        result = parse_filter({"amount_total": {"$gt": 1000}})
        assert result == [("amount_total", ">", 1000)]

    def test_dsl_multiple_conditions(self) -> None:
        result = parse_filter({"state": "sale", "amount_total": {"$gte": 500}})
        assert ("state", "=", "sale") in result
        assert ("amount_total", ">=", 500) in result

    def test_dsl_ilike(self) -> None:
        result = parse_filter({"name": {"$ilike": "Acme"}})
        assert result == [("name", "ilike", "Acme")]

    def test_dsl_in_operator(self) -> None:
        result = parse_filter({"state": {"$in": ["draft", "sent"]}})
        assert result == [("state", "in", ["draft", "sent"])]

    def test_dsl_not_in(self) -> None:
        result = parse_filter({"state": {"$nin": ["cancel"]}})
        assert result == [("state", "not in", ["cancel"])]

    def test_dsl_or(self) -> None:
        result = parse_filter({"$or": [{"state": "draft"}, {"state": "sent"}]})
        assert result == ["|", ("state", "=", "draft"), ("state", "=", "sent")]

    def test_dsl_and(self) -> None:
        result = parse_filter({"$and": [{"state": "sale"}, {"active": True}]})
        assert result == ["&", ("state", "=", "sale"), ("active", "=", True)]

    def test_dsl_not(self) -> None:
        result = parse_filter({"$not": {"active": False}})
        assert result == ["!", ("active", "=", False)]

    def test_dsl_nested_or_three_operands(self) -> None:
        result = parse_filter(
            {"$or": [{"state": "draft"}, {"state": "sent"}, {"state": "sale"}]}
        )
        # Odoo prefix notation: n-1 operators for n operands
        assert result == [
            "|",
            "|",
            ("state", "=", "draft"),
            ("state", "=", "sent"),
            ("state", "=", "sale"),
        ]

    def test_json_string_input(self) -> None:
        result = parse_filter('{"state": "draft"}')
        assert result == [("state", "=", "draft")]

    def test_json_string_native_domain(self) -> None:
        result = parse_filter('[["state", "=", "draft"]]')
        assert result == [("state", "=", "draft")]

    def test_invalid_json_raises(self) -> None:
        with pytest.raises(ValidationError, match="Invalid filter JSON"):
            parse_filter("{bad json")

    def test_unknown_operator_raises(self) -> None:
        with pytest.raises(ValidationError, match="Unknown DSL operator"):
            parse_filter({"state": {"$regex": "draft"}})

    def test_invalid_domain_element_raises(self) -> None:
        with pytest.raises(ValidationError, match="Invalid domain element"):
            parse_filter([42])

    def test_or_with_less_than_two_operands_raises(self) -> None:
        with pytest.raises(ValidationError, match="expects a list of 2"):
            parse_filter({"$or": [{"state": "draft"}]})

    def test_not_with_non_dict_raises(self) -> None:
        with pytest.raises(ValidationError, match="expects a single condition"):
            parse_filter({"$not": [{"state": "draft"}]})

    def test_unsupported_type_raises(self) -> None:
        with pytest.raises(ValidationError, match="Unsupported filter type"):
            parse_filter(42)  # type: ignore[arg-type]

    def test_all_operators(self) -> None:
        """Every operator in the map should compile correctly."""
        from mcp_odoo.domain_dsl import OPERATOR_MAP

        for dsl_op, odoo_op in OPERATOR_MAP.items():
            result = parse_filter({"field": {dsl_op: "val"}})
            assert result == [("field", odoo_op, "val")], f"Failed for {dsl_op}"

    def test_complex_real_world_query(self) -> None:
        """Revenue > 1000, partner ilike Azure, state in sale/done."""
        dsl = {
            "$and": [
                {"amount_total": {"$gt": 1000}},
                {"partner_id.name": {"$ilike": "Azure"}},
                {"state": {"$in": ["sale", "done"]}},
            ]
        }
        result = parse_filter(dsl)
        assert len(result) == 5  # 2 &'s + 3 conditions
        assert result[0] == "&"
        assert result[1] == "&"
