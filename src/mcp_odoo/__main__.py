"""CLI entry point for the Odoo MCP server."""

from __future__ import annotations

import argparse
import logging
import sys


def main() -> None:
    parser = argparse.ArgumentParser(description="Odoo MCP Server — next generation")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http"],
        default=None,
        help="MCP transport (overrides ODOO_TRANSPORT env var)",
    )
    parser.add_argument("--host", default=None, help="Host for HTTP transport")
    parser.add_argument("--port", type=int, default=None, help="Port for HTTP transport")
    parser.add_argument(
        "--unsafe-bare",
        action="store_true",
        help="Skip companion module check (for quick demos)",
    )
    parser.add_argument(
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
        stream=sys.stderr,
    )

    # Inject CLI overrides into environment before config loads
    import os

    if args.transport:
        os.environ["ODOO_TRANSPORT"] = args.transport
    if args.host:
        os.environ["ODOO_HOST"] = args.host
    if args.port:
        os.environ["ODOO_PORT"] = str(args.port)
    if args.unsafe_bare:
        os.environ["ODOO_UNSAFE_BARE"] = "true"

    from mcp_odoo.server import create_server

    server = create_server()

    transport = args.transport or os.environ.get("ODOO_TRANSPORT", "stdio")
    if transport == "streamable-http":
        host = args.host or os.environ.get("ODOO_HOST", "localhost")
        port = args.port or int(os.environ.get("ODOO_PORT", "8000"))
        server.run(transport="streamable-http", host=host, port=port)
    else:
        server.run(transport="stdio")


if __name__ == "__main__":
    main()
