"""Query tools — search, read, read_group."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import Context, FastMCP

from mcp_odoo.domain_dsl import parse_filter


def register(app: FastMCP) -> None:
    @app.tool()
    async def odoo_search(
        ctx: Context,
        model: str,
        filter: list[Any] | dict[str, Any] | str | None = None,
        fields: list[str] | None = None,
        order: str | None = None,
        limit: int | None = None,
        offset: int = 0,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Search records with native Odoo domain OR simplified JSON DSL.

        Filter examples:
          Native:  [["state", "=", "sale"], ["amount_total", ">", 1000]]
          DSL:     {"state": "sale", "amount_total": {"$gt": 1000}}
          Logical: {"$or": [{"state": "draft"}, {"state": "sent"}]}

        Returns records, total count, pagination info, and the compiled domain
        (so you can learn the native syntax).

        Args:
            model: Odoo model name (e.g. "sale.order").
            filter: Search filter — Odoo domain list, JSON DSL dict, or JSON string.
            fields: Fields to return. Omit for default set.
            order: Sort order (e.g. "create_date desc").
            limit: Max records (default from config, max capped).
            offset: Records to skip for pagination.
            context: Odoo context overrides (company_id, lang, etc.).
        """
        lc = ctx.request_context.lifespan_context
        rpc = lc["rpc"]
        config = lc["config"]

        domain = parse_filter(filter)
        effective_limit = min(limit or config.default_limit, config.max_limit)

        kwargs: dict[str, Any] = {
            "fields": fields or [],
            "limit": effective_limit,
            "offset": offset,
        }
        if order:
            kwargs["order"] = order
        if context:
            kwargs["context"] = context

        total = await rpc.execute_kw(model, "search_count", [domain])
        records = await rpc.execute_kw(model, "search_read", [domain], kwargs)

        return {
            "records": records,
            "total": total,
            "limit": effective_limit,
            "offset": offset,
            "has_more": offset + effective_limit < total,
            "compiled_domain": [
                list(t) if isinstance(t, tuple) else t for t in domain
            ],
        }

    @app.tool()
    async def odoo_read(
        ctx: Context,
        model: str,
        ids: list[int],
        fields: list[str] | None = None,
        resolve_x2many: bool = False,
    ) -> dict[str, Any]:
        """Read specific records by ID.

        Args:
            model: Odoo model name.
            ids: Record IDs to fetch.
            fields: Fields to return. Omit for all stored fields.
            resolve_x2many: If True, Many2one returns {id, display_name}
                and One2many/Many2many return [{id, display_name}, ...].
        """
        lc = ctx.request_context.lifespan_context
        rpc = lc["rpc"]

        kwargs: dict[str, Any] = {}
        if fields:
            kwargs["fields"] = fields

        records = await rpc.execute_kw(model, "read", [ids], kwargs)

        if resolve_x2many and records:
            records = await _resolve_relations(rpc, model, records, fields)

        return {
            "model": model,
            "records": records,
            "count": len(records),
        }

    @app.tool()
    async def odoo_read_group(
        ctx: Context,
        model: str,
        filter: list[Any] | dict[str, Any] | str | None = None,
        group_by: list[str] | str = "",
        aggregates: list[str] | None = None,
        order: str | None = None,
        limit: int | None = None,
    ) -> dict[str, Any]:
        """Aggregate records — sums, counts, averages grouped by fields.

        Much more efficient than fetching all records and aggregating client-side.

        Examples:
          - Revenue by sales team:
            model="sale.order", filter={"state": "sale"},
            group_by=["team_id"], aggregates=["amount_total"]

          - Invoice count by month:
            model="account.move", filter={"move_type": "out_invoice"},
            group_by=["invoice_date:month"]

        Args:
            model: Odoo model name.
            filter: Search filter (native domain or JSON DSL).
            group_by: Field(s) to group by. Supports date granularity
                      (e.g. "date:month", "date:quarter").
            aggregates: Fields to aggregate (returned as sum by default).
            order: Sort order for groups.
            limit: Max groups to return.
        """
        lc = ctx.request_context.lifespan_context
        rpc = lc["rpc"]
        config = lc["config"]

        domain = parse_filter(filter)
        if isinstance(group_by, str):
            group_by = [group_by] if group_by else []
        agg_fields = aggregates or []

        kwargs: dict[str, Any] = {
            "groupby": group_by,
            "fields": agg_fields,
            "lazy": False,
        }
        if order:
            kwargs["orderby"] = order
        if limit:
            kwargs["limit"] = min(limit, config.max_limit)

        raw_groups = await rpc.execute_kw(model, "read_group", [domain], kwargs)

        # Normalise Odoo's read_group output
        groups = []
        for g in raw_groups:
            group: dict[str, Any] = {
                "__count": g.get("__count", g.get(f"{group_by[0]}_count", 0)) if group_by else 0,
            }
            for gb in group_by:
                key = gb.split(":")[0]
                group[key] = g.get(gb) or g.get(key)
            for agg in agg_fields:
                group[agg] = g.get(agg)
            groups.append(group)

        return {
            "model": model,
            "groups": groups,
            "group_count": len(groups),
            "compiled_domain": [
                list(t) if isinstance(t, tuple) else t for t in domain
            ],
        }


async def _resolve_relations(
    rpc: Any,
    model: str,
    records: list[dict[str, Any]],
    fields: list[str] | None,
) -> list[dict[str, Any]]:
    """Resolve Many2one to {id, display_name} and x2many to [{id, display_name}]."""
    # Get field types
    field_list = fields or (list(records[0].keys()) if records else [])
    field_meta = await rpc.execute_kw(
        model,
        "fields_get",
        [field_list],
        {"attributes": ["type", "relation"]},
    )

    for record in records:
        for fname, fmeta in field_meta.items():
            if fname not in record:
                continue
            ftype = fmeta.get("type")
            val = record[fname]

            if ftype == "many2one" and isinstance(val, list) and len(val) == 2:
                record[fname] = {"id": val[0], "display_name": val[1]}

            elif ftype in ("one2many", "many2many") and isinstance(val, list) and val:
                relation = fmeta.get("relation")
                if relation:
                    names = await rpc.execute_kw(relation, "name_get", [val[:20]])
                    record[fname] = [
                        {"id": n[0], "display_name": n[1]} for n in names
                    ]

    return records
