"""Simplified JSON DSL → Odoo domain compiler.

Accepts three input formats and normalises to an Odoo domain list:

1. **Native domain** (list of tuples/lists):
   ``[["state", "=", "draft"]]`` → passed through.

2. **Simplified JSON DSL** (dict):
   ``{"state": "draft", "amount_total": {"$gt": 1000}}``
   → ``[("state", "=", "draft"), ("amount_total", ">", 1000)]``

3. **Logical operators** in DSL:
   ``{"$or": [{"state": "draft"}, {"state": "sent"}]}``
   → ``["|", ("state", "=", "draft"), ("state", "=", "sent")]``

The compiled Odoo domain is always returned alongside query results
so the LLM can learn the native syntax over time.
"""

from __future__ import annotations

import json
from typing import Any

from mcp_odoo.errors import ValidationError

# Map DSL operators to Odoo domain operators
OPERATOR_MAP: dict[str, str] = {
    "$eq": "=",
    "$ne": "!=",
    "$gt": ">",
    "$gte": ">=",
    "$lt": "<",
    "$lte": "<=",
    "$like": "like",
    "$ilike": "ilike",
    "$not_like": "not like",
    "$not_ilike": "not ilike",
    "$in": "in",
    "$nin": "not in",
    "$child_of": "child_of",
    "$parent_of": "parent_of",
}

LOGICAL_OPS = {"$and", "$or", "$not"}


def parse_filter(filter_input: list[Any] | dict[str, Any] | str | None) -> list[Any]:
    """Convert any supported filter format to an Odoo domain list.

    Returns an empty domain ``[]`` for ``None`` or empty inputs.
    """
    if filter_input is None:
        return []
    if isinstance(filter_input, str):
        filter_input = filter_input.strip()
        if not filter_input:
            return []
        try:
            parsed = json.loads(filter_input)
        except json.JSONDecodeError as exc:
            raise ValidationError(f"Invalid filter JSON: {exc}") from exc
        return parse_filter(parsed)
    if isinstance(filter_input, list):
        return _validate_domain(filter_input)
    if isinstance(filter_input, dict):
        return _dsl_to_domain(filter_input)
    raise ValidationError(f"Unsupported filter type: {type(filter_input).__name__}")


def _validate_domain(domain: list[Any]) -> list[Any]:
    """Light validation of a native Odoo domain list."""
    result: list[Any] = []
    for item in domain:
        if isinstance(item, str) and item in ("&", "|", "!"):
            result.append(item)
        elif isinstance(item, (list, tuple)) and len(item) == 3:
            result.append(tuple(item))
        else:
            raise ValidationError(
                f"Invalid domain element: {item!r}. "
                "Expected a logical operator ('&', '|', '!') or a 3-tuple (field, op, value)."
            )
    return result


def _dsl_to_domain(dsl: dict[str, Any]) -> list[Any]:
    """Compile a simplified DSL dict to an Odoo domain."""
    domain: list[Any] = []

    for key, condition in dsl.items():
        if key in LOGICAL_OPS:
            domain.extend(_compile_logical(key, condition))
        elif isinstance(condition, dict):
            for op_key, val in condition.items():
                odoo_op = OPERATOR_MAP.get(op_key)
                if odoo_op is None:
                    raise ValidationError(
                        f"Unknown DSL operator '{op_key}'. "
                        f"Valid operators: {', '.join(sorted(OPERATOR_MAP))}"
                    )
                domain.append((key, odoo_op, val))
        else:
            # Shorthand: {"field": value} means {"field": {"$eq": value}}
            domain.append((key, "=", condition))

    return domain


def _compile_logical(op: str, operands: Any) -> list[Any]:
    """Compile ``$and`` / ``$or`` / ``$not`` to prefix-notation domain."""
    if op == "$not":
        if not isinstance(operands, dict):
            raise ValidationError("$not expects a single condition dict")
        inner = _dsl_to_domain(operands)
        return ["!"] + inner

    if not isinstance(operands, list) or len(operands) < 2:
        raise ValidationError(f"{op} expects a list of 2+ conditions")

    # Compile each operand
    compiled = [_dsl_to_domain(cond) if isinstance(cond, dict) else [cond] for cond in operands]

    # Flatten with prefix operators
    # Odoo uses Polish notation: n-1 operators for n operands
    odoo_op = "|" if op == "$or" else "&"
    result: list[Any] = []
    for _ in range(len(compiled) - 1):
        result.append(odoo_op)
    for part in compiled:
        result.extend(part)
    return result
