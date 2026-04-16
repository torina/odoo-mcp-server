"""Abstract base class for Odoo RPC communication."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any


class OdooRPC(ABC):
    """Protocol-agnostic interface to an Odoo instance."""

    uid: int | None = None

    @abstractmethod
    async def authenticate(self) -> int:
        """Authenticate and return the user id (uid)."""

    @abstractmethod
    async def execute_kw(
        self,
        model: str,
        method: str,
        args: list[Any],
        kwargs: dict[str, Any] | None = None,
    ) -> Any:
        """Call an ORM method via RPC.

        Equivalent to ``env[model].method(*args, **kwargs)``.
        """

    @abstractmethod
    async def version_info(self) -> dict[str, Any]:
        """Return Odoo server version information."""

    @abstractmethod
    async def resolve_database(self) -> str:
        """Auto-detect the database name when not configured."""

    @abstractmethod
    async def close(self) -> None:
        """Release connections and clean up."""
