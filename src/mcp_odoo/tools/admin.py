"""Admin / health tools."""

from __future__ import annotations

from typing import Any

from mcp.server.fastmcp import Context, FastMCP


def register(app: FastMCP) -> None:
    @app.tool()
    async def odoo_health(ctx: Context) -> dict[str, Any]:
        """Check Odoo connection health.

        Returns server version, database name, current user, company,
        environment tag, and write scope.
        """
        lc = ctx.request_context.lifespan_context
        rpc = lc["rpc"]
        config = lc["config"]

        version = await rpc.version_info()

        user_data = await rpc.execute_kw(
            "res.users",
            "read",
            [[rpc.uid]],
            {"fields": ["name", "login", "company_id"]},
        )
        user = user_data[0] if user_data else {}

        return {
            "status": "connected",
            "odoo_version": version.get("server_version"),
            "database": config.database,
            "user": {
                "uid": rpc.uid,
                "name": user.get("name"),
                "login": user.get("login"),
            },
            "company": user.get("company_id"),
            "env_tag": config.env_tag,
            "write_scope": config.write_scope,
            "unsafe_bare": config.unsafe_bare,
        }
