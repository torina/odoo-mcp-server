"""Tests for SafetyGate."""

from __future__ import annotations

import pytest

from mcp_odoo.config import OdooConfig
from mcp_odoo.errors import ConfirmRequiredError, WriteNotAllowedError
from mcp_odoo.safety import SafetyGate


class TestSafetyGate:
    def test_read_only_blocks_write(self) -> None:
        cfg = OdooConfig(
            url="http://localhost:8069",  # type: ignore[arg-type]
            api_key="key",
            write_scope="read_only",
        )
        gate = SafetyGate(cfg)
        with pytest.raises(WriteNotAllowedError, match="write_safe"):
            gate.require_scope("write_safe")

    def test_write_safe_allows_write_safe(self) -> None:
        cfg = OdooConfig(
            url="http://localhost:8069",  # type: ignore[arg-type]
            api_key="key",
            write_scope="write_safe",
        )
        gate = SafetyGate(cfg)
        gate.require_scope("write_safe")  # should not raise

    def test_write_safe_blocks_full(self) -> None:
        cfg = OdooConfig(
            url="http://localhost:8069",  # type: ignore[arg-type]
            api_key="key",
            write_scope="write_safe",
        )
        gate = SafetyGate(cfg)
        with pytest.raises(WriteNotAllowedError, match="full"):
            gate.require_scope("full")

    def test_full_allows_everything(self) -> None:
        cfg = OdooConfig(
            url="http://localhost:8069",  # type: ignore[arg-type]
            api_key="key",
            write_scope="full",
        )
        gate = SafetyGate(cfg)
        gate.require_scope("read_only")
        gate.require_scope("write_safe")
        gate.require_scope("full")

    def test_dry_run_defaults_true_in_prod(self) -> None:
        cfg = OdooConfig(
            url="http://localhost:8069",  # type: ignore[arg-type]
            api_key="key",
            env_tag="prod",
        )
        gate = SafetyGate(cfg)
        assert gate.resolve_dry_run(None) is True

    def test_dry_run_defaults_false_in_dev(self) -> None:
        cfg = OdooConfig(
            url="http://localhost:8069",  # type: ignore[arg-type]
            api_key="key",
            env_tag="dev",
        )
        gate = SafetyGate(cfg)
        assert gate.resolve_dry_run(None) is False

    def test_dry_run_explicit_overrides(self) -> None:
        cfg = OdooConfig(
            url="http://localhost:8069",  # type: ignore[arg-type]
            api_key="key",
            env_tag="prod",
        )
        gate = SafetyGate(cfg)
        assert gate.resolve_dry_run(False) is False
        assert gate.resolve_dry_run(True) is True

    def test_confirm_required_in_prod(self) -> None:
        cfg = OdooConfig(
            url="http://localhost:8069",  # type: ignore[arg-type]
            api_key="key",
            env_tag="prod",
        )
        gate = SafetyGate(cfg)
        with pytest.raises(ConfirmRequiredError, match="production"):
            gate.require_confirm(False, "unlink")

    def test_confirm_not_required_in_dev(self) -> None:
        cfg = OdooConfig(
            url="http://localhost:8069",  # type: ignore[arg-type]
            api_key="key",
            env_tag="dev",
        )
        gate = SafetyGate(cfg)
        gate.require_confirm(False, "unlink")  # should not raise

    def test_confirm_required_for_bulk(self) -> None:
        cfg = OdooConfig(
            url="http://localhost:8069",  # type: ignore[arg-type]
            api_key="key",
            env_tag="dev",
        )
        gate = SafetyGate(cfg)
        with pytest.raises(ConfirmRequiredError, match="Bulk"):
            gate.require_confirm(False, "unlink", bulk=True)

    def test_confirm_with_true_passes_in_prod(self) -> None:
        cfg = OdooConfig(
            url="http://localhost:8069",  # type: ignore[arg-type]
            api_key="key",
            env_tag="prod",
        )
        gate = SafetyGate(cfg)
        gate.require_confirm(True, "unlink")  # should not raise
