"""Mutation tools — create, write, unlink, onchange."""

from __future__ import annotations

import logging
from typing import Any

from mcp.server.fastmcp import Context, FastMCP

logger = logging.getLogger(__name__)


def register(app: FastMCP) -> None:
    @app.tool()
    async def odoo_create(
        ctx: Context,
        model: str,
        values: dict[str, Any],
        context: dict[str, Any] | None = None,
        dry_run: bool | None = None,
    ) -> dict[str, Any]:
        """Create a new Odoo record with automatic onchange simulation.

        Onchange is run before creation to populate computed defaults —
        e.g., setting partner_id on a sale.order will auto-fill pricelist,
        payment terms, fiscal position, etc.

        In production environments, dry_run defaults to True so you can
        preview what would be created before committing.

        Args:
            model: Odoo model name (e.g. "sale.order").
            values: Field values for the new record.
            context: Odoo context overrides (company_id, lang, etc.).
            dry_run: If True, preview the record without creating it.
                     Defaults to True in prod, False in dev/staging.
        """
        lc = ctx.request_context.lifespan_context
        rpc = lc["rpc"]
        safety = lc["safety"]

        safety.require_scope("write_safe")
        effective_dry_run = safety.resolve_dry_run(dry_run)

        # Simulate onchange to get computed defaults
        oc_result = await _simulate_onchange(rpc, model, values, context)
        merged_values = {**values}
        if oc_result.get("value"):
            # Only merge onchange values for fields not explicitly set
            for k, v in oc_result["value"].items():
                if k not in values:
                    merged_values[k] = v

        warnings = oc_result.get("warning")

        if effective_dry_run:
            return {
                "dry_run": True,
                "model": model,
                "values_that_would_be_created": merged_values,
                "onchange_warnings": warnings,
                "message": "Preview only — set dry_run=False to create this record.",
            }

        # Actually create
        kwargs: dict[str, Any] = {}
        if context:
            kwargs["context"] = context

        record_id = await rpc.execute_kw(model, "create", [merged_values], kwargs)

        # Fetch display name
        name_result = await rpc.execute_kw(model, "name_get", [[record_id]])
        display_name = name_result[0][1] if name_result else str(record_id)

        return {
            "id": record_id,
            "display_name": display_name,
            "model": model,
            "values_applied": merged_values,
            "onchange_warnings": warnings,
        }

    @app.tool()
    async def odoo_write(
        ctx: Context,
        model: str,
        ids: list[int],
        values: dict[str, Any],
        context: dict[str, Any] | None = None,
        dry_run: bool | None = None,
    ) -> dict[str, Any]:
        """Update existing Odoo records.

        In dry-run mode, shows the diff of what would change without applying.

        Args:
            model: Odoo model name.
            ids: Record IDs to update.
            values: Field values to write.
            context: Odoo context overrides.
            dry_run: Preview without writing. Defaults to True in prod.
        """
        lc = ctx.request_context.lifespan_context
        rpc = lc["rpc"]
        safety = lc["safety"]

        safety.require_scope("write_safe")
        effective_dry_run = safety.resolve_dry_run(dry_run)

        if effective_dry_run:
            # Read current values for the fields being updated
            current = await rpc.execute_kw(
                model, "read", [ids], {"fields": list(values.keys())}
            )
            changes = []
            for rec in current:
                diff = {}
                for field, new_val in values.items():
                    old_val = rec.get(field)
                    if old_val != new_val:
                        diff[field] = {"old": old_val, "new": new_val}
                changes.append({"id": rec["id"], "diff": diff})

            return {
                "dry_run": True,
                "model": model,
                "changes": changes,
                "message": "Preview only — set dry_run=False to apply these changes.",
            }

        kwargs: dict[str, Any] = {}
        if context:
            kwargs["context"] = context

        await rpc.execute_kw(model, "write", [ids, values], kwargs)

        # Re-read updated records
        updated = await rpc.execute_kw(
            model,
            "read",
            [ids],
            {"fields": list(values.keys()) + ["display_name"]},
        )

        return {
            "model": model,
            "updated": updated,
            "count": len(ids),
        }

    @app.tool()
    async def odoo_unlink(
        ctx: Context,
        model: str,
        ids: list[int],
        confirm: bool = False,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Delete Odoo records.

        Requires confirm=True when in production or deleting more than 5 records.

        Args:
            model: Odoo model name.
            ids: Record IDs to delete.
            confirm: Must be True for bulk or production deletes.
            context: Odoo context overrides.
        """
        lc = ctx.request_context.lifespan_context
        rpc = lc["rpc"]
        safety = lc["safety"]

        safety.require_scope("write_safe")
        safety.require_confirm(confirm, "unlink", bulk=len(ids) > 5)

        # Fetch names before deleting for the confirmation response
        names = await rpc.execute_kw(model, "name_get", [ids])
        name_map = {n[0]: n[1] for n in names}

        kwargs: dict[str, Any] = {}
        if context:
            kwargs["context"] = context

        await rpc.execute_kw(model, "unlink", [ids], kwargs)

        return {
            "model": model,
            "deleted": [
                {"id": rid, "display_name": name_map.get(rid, str(rid))} for rid in ids
            ],
            "count": len(ids),
        }

    @app.tool()
    async def odoo_onchange(
        ctx: Context,
        model: str,
        values: dict[str, Any],
        changed_field: str,
        context: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Simulate an onchange trigger for a specific field.

        Use this to see how changing one field affects others —
        for example, changing partner_id on a sale.order fills
        pricelist, payment terms, fiscal position, etc.

        This is the key tool for iteratively building a document
        before creating it: set fields one-by-one and call onchange
        to see how computed fields react.

        Args:
            model: Odoo model name.
            values: Current field values of the record being built.
            changed_field: The field that just changed.
            context: Odoo context overrides.
        """
        lc = ctx.request_context.lifespan_context
        rpc = lc["rpc"]

        result = await _simulate_onchange(rpc, model, values, context, changed_field)

        return {
            "model": model,
            "changed_field": changed_field,
            "computed_values": result.get("value", {}),
            "warnings": result.get("warning"),
            "domain_updates": result.get("domain"),
        }


async def _simulate_onchange(
    rpc: Any,
    model: str,
    values: dict[str, Any],
    context: dict[str, Any] | None = None,
    changed_field: str | None = None,
) -> dict[str, Any]:
    """Call Odoo's onchange to compute defaults and derived field values.

    In Odoo 17, the onchange signature is:
        Model.onchange(values, field_name, field_onchange)
    where field_onchange maps field names to "1" for fields we want updates on.
    """
    # Get field metadata to build the field_onchange spec
    fields_meta = await rpc.execute_kw(
        model,
        "fields_get",
        [],
        {"attributes": ["type", "relation", "change_default"]},
    )

    # Build field_onchange: include all fields in values
    field_onchange: dict[str, str] = {}
    for fname in values:
        if fname in fields_meta:
            field_onchange[fname] = "1"

    # Also include commonly auto-filled fields
    for fname, fmeta in fields_meta.items():
        ftype = fmeta.get("type", "")
        if ftype in ("many2one",) and fname not in field_onchange:
            # Include relational fields that might be targets of onchange
            if fmeta.get("change_default"):
                field_onchange[fname] = "1"

    field_names = [changed_field] if changed_field else list(values.keys())

    kwargs: dict[str, Any] = {}
    if context:
        kwargs["context"] = context

    try:
        result = await rpc.execute_kw(
            model,
            "onchange",
            [[], values, field_names, field_onchange],
            kwargs,
        )
        return result if isinstance(result, dict) else {}
    except Exception:
        logger.warning("Onchange simulation failed for %s", model, exc_info=True)
        return {}
