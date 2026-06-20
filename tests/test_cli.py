"""CLI: address parsing and an offline clean-address screen."""

from __future__ import annotations

from typing import Any

from typer.testing import CliRunner

from defi_agent.cli import _split_addr, app


def test_split_addr_with_and_without_context() -> None:
    assert _split_addr("0xSYNTH_A (direct sanctioned exposure)") == (
        "0xSYNTH_A",
        "direct sanctioned exposure",
    )
    assert _split_addr("0xSYNTH_B") == ("0xSYNTH_B", "")


def test_cli_screens_clean_address_offline(
    tmp_path: Any, eval_cases: list[dict[str, Any]], monkeypatch: Any
) -> None:
    case = next(c for c in eval_cases if c["typology"] == "clean")
    monkeypatch.chdir(tmp_path)  # route the audit log into the tmp dir
    result = CliRunner().invoke(app, ["screen", "--addr", case["address"]])
    assert result.exit_code == 0, result.output
    assert "clear" in result.output
    assert "CHAIN-029" in result.output
