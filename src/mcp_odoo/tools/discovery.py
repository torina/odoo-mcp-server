"""Discovery & metadata tools — list_models, describe_model, name_search."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import Context, FastMCP


def register(app: FastMCP) -> None:
    @app.tool()
    async def odoo_list_models(
        ctx: Context,
        filter: str | None = None,
    ) -> dict[str, Any]:
        """List available Odoo models with access-rights summary.

        Args:
            filter: Optional text filter on model technical name or description
                    (e.g. "sale", "account", "stock").
        """
        lc = ctx.request_context.lifespan_context
        rpc = lc["rpc"]
        cache = lc["cache"]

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
            # Fetch access rights for current user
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

        if filter:
            filter_lower = filter.lower()
            all_models = [
                m
                for m in all_models
                if filter_lower in m["model"].lower()
                or filter_lower in m["name"].lower()
                or filter_lower in m.get("description", "").lower()
            ]

        return {"models": all_models, "count": len(all_models)}

    @app.tool()
    async def odoo_describe_model(
        ctx: Context,
        model: str,
        refresh: bool = False,
    ) -> dict[str, Any]:
        """Describe an Odoo model's fields and structure.

        Returns field names, types, required/readonly flags, selection values,
        relation targets, help text, and whether the field is stored/computed.

        Args:
            model: Technical model name (e.g. "sale.order").
            refresh: If True, bypass cache and re-fetch from Odoo.
        """
        lc = ctx.request_context.lifespan_context
        rpc = lc["rpc"]
        cache = lc["cache"]

        cache_key = f"fields:{model}"
        if refresh:
            cache.invalidate(cache_key)

        async def _fetch() -> dict[str, Any]:
            fields_raw = await rpc.execute_kw(
                model,
                "fields_get",
                [],
                {
                    "attributes": [
                        "string",
                        "type",
                        "required",
                        "readonly",
                        "selection",
                        "relation",
                        "help",
                        "store",
                        "depends",
                    ]
                },
            )

            # Get model metadata
            model_info = await rpc.execute_kw(
                "ir.model",
                "search_read",
                [[("model", "=", model)]],
                {"fields": ["name", "info", "order"], "limit": 1},
            )
            meta = model_info[0] if model_info else {}

            fields_desc = {}
            for fname, fdata in sorted(fields_raw.items()):
                # Skip internal/system fields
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
                if fdata.get("help"):
                    desc["help"] = fdata["help"].strip()
                if fdata.get("depends"):
                    desc["computed"] = True
                fields_desc[fname] = desc

            return {
                "model": model,
                "name": meta.get("name", ""),
                "description": (meta.get("info") or "").strip()[:200],
                "order": meta.get("order", ""),
                "fields": fields_desc,
            }

        return await cache.get_or_fetch(cache_key, _fetch)

    @app.tool()
    async def odoo_name_search(
        ctx: Context,
        model: str,
        name: str,
        operator: str = "ilike",
        domain: list[Any] | None = None,
        limit: int = 10,
    ) -> dict[str, Any]:
        """Fast lookup by display name — ideal for finding partners, products, etc.

        Args:
            model: Target model (e.g. "res.partner", "product.product").
            name: Search text (e.g. "Acme", "Widget Pro").
            operator: Match operator (default "ilike" = case-insensitive contains).
            domain: Optional extra domain filter.
            limit: Max results (default 10).

        Returns list of {id, display_name} matches.
        """
        lc = ctx.request_context.lifespan_context
        rpc = lc["rpc"]

        results = await rpc.execute_kw(
            model,
            "name_search",
            [],
            {
                "name": name,
                "operator": operator,
                "args": domain or [],
                "limit": limit,
            },
        )

        return {
            "model": model,
            "matches": [{"id": r[0], "display_name": r[1]} for r in results],
            "count": len(results),
        }
