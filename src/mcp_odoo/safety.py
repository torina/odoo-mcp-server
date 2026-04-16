"""Safety gate — env tags, write scopes, dry-run resolution, confirmation."""

from __future__ import annotations

from mcp_odoo.config import OdooConfig
from mcp_odoo.errors import ConfirmRequiredError, WriteNotAllowedError

_SCOPE_ORDER = {"read_only": 0, "write_safe": 1, "full": 2}


class SafetyGate:
    """Centralised safety checks for all mutating operations."""

    def __init__(self, config: OdooConfig) -> None:
        self._config = config

    @property
    def env_tag(self) -> str:
        return self._config.env_tag

    @property
    def write_scope(self) -> str:
        return self._config.write_scope

    def require_scope(self, minimum: str) -> None:
        """Raise if the current write_scope is below *minimum*."""
        current = _SCOPE_ORDER.get(self._config.write_scope, 0)
        required = _SCOPE_ORDER.get(minimum, 0)
        if current < required:
            raise WriteNotAllowedError(
                f"Operation requires '{minimum}' scope, "
                f"but current scope is '{self._config.write_scope}'"
            )

    def resolve_dry_run(self, explicit: bool | None) -> bool:
        """Return effective dry-run flag.

        In *prod*, default is ``True`` (safe by default).
        In *dev*/*staging*, default is ``False``.
        An explicit flag always wins.
        """
        if explicit is not None:
            return explicit
        return self._config.env_tag == "prod"

    def require_confirm(self, confirm: bool, operation: str, *, bulk: bool = False) -> None:
        """Require ``confirm=True`` for destructive ops in prod or bulk deletes."""
        needs_confirm = self._config.env_tag == "prod" or bulk
        if needs_confirm and not confirm:
            reason = (
                f"In production, '{operation}' requires confirm=True"
                if self._config.env_tag == "prod"
                else f"Bulk '{operation}' (>5 records) requires confirm=True"
            )
            raise ConfirmRequiredError(reason)
