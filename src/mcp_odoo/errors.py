"""Typed error hierarchy for Odoo MCP operations."""

from __future__ import annotations

import uuid
from typing import Any


class OdooMCPError(Exception):
    """Base error for all Odoo MCP operations."""

    error_code: str = "odoo.error"

    def __init__(
        self,
        message: str,
        *,
        model: str | None = None,
        ids: list[int] | None = None,
        request_id: str | None = None,
    ) -> None:
        self.model = model
        self.ids = ids
        self.request_id = request_id or uuid.uuid4().hex[:12]
        super().__init__(message)

    def to_dict(self) -> dict[str, Any]:
        return {
            "error_code": self.error_code,
            "message": str(self),
            "model": self.model,
            "ids": self.ids,
            "request_id": self.request_id,
        }


class AuthenticationError(OdooMCPError):
    error_code = "odoo.authentication_error"


class AccessError(OdooMCPError):
    error_code = "odoo.access_error"


class ValidationError(OdooMCPError):
    error_code = "odoo.validation_error"


class UserError(OdooMCPError):
    error_code = "odoo.user_error"


class RecordNotFoundError(OdooMCPError):
    error_code = "odoo.missing_record"

    def __init__(self, model: str, ids: list[int] | int) -> None:
        id_list = ids if isinstance(ids, list) else [ids]
        super().__init__(
            f"Record(s) not found: {model} {id_list}",
            model=model,
            ids=id_list,
        )


class ConcurrencyError(OdooMCPError):
    error_code = "odoo.concurrency_error"


class MethodNotAllowedError(OdooMCPError):
    error_code = "odoo.method_not_allowed"


class WriteNotAllowedError(OdooMCPError):
    error_code = "odoo.write_not_allowed"


class ConfirmRequiredError(OdooMCPError):
    error_code = "odoo.confirm_required"


class RateLimitError(OdooMCPError):
    error_code = "odoo.rate_limit"


class OdooRPCError(OdooMCPError):
    """Error returned by the Odoo JSON-RPC / XML-RPC layer."""

    error_code = "odoo.rpc_error"

    def __init__(self, message: str, *, odoo_error: dict[str, Any] | None = None) -> None:
        self.odoo_error = odoo_error or {}
        super().__init__(message)

    @classmethod
    def from_response(cls, error: dict[str, Any]) -> OdooMCPError:
        """Map an Odoo JSON-RPC error response to a typed exception."""
        data = error.get("data", {})
        message = data.get("message") or error.get("message", "Unknown Odoo error")
        exc_type = data.get("exception_type", "")
        name = data.get("name", "")

        if "AccessError" in name or "access_error" in exc_type:
            return AccessError(message)
        if "AccessDenied" in name:
            return AuthenticationError(message)
        if "ValidationError" in name or "validation_error" in exc_type:
            return ValidationError(message)
        if "UserError" in name or "warning" in exc_type:
            return UserError(message)
        if "MissingError" in name:
            return RecordNotFoundError.__new__(RecordNotFoundError)
        if "CacheMiss" in name or "concurrency" in message.lower():
            return ConcurrencyError(message)

        return cls(message, odoo_error=error)
