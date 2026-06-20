"""Typer CLI: screen a single address through the graph (``make screen``)."""

from __future__ import annotations

import asyncio

import typer

from defi_agent.graph import build_graph

app = typer.Typer(help="defi-compliance-agent — on-chain compliance screening (synthetic data).")


@app.callback()
def _root() -> None:
    """Force multi-command mode so ``screen`` is an explicit subcommand."""


def _split_addr(addr: str) -> tuple[str, str]:
    """Split ``0xSYNTH_... (context)`` into (address, context)."""
    if "(" in addr and addr.rstrip().endswith(")"):
        address, _, rest = addr.partition("(")
        return address.strip(), rest.rstrip(")").strip()
    return addr.strip(), ""


@app.command()
def screen(
    addr: str = typer.Option(..., "--addr", help="address, optionally '0x.. (context)'"),
    case_id: str = typer.Option("cli-001", "--case-id"),
) -> None:
    """Screen one address and print the determination."""
    address, context = _split_addr(addr)
    graph = build_graph()
    state = asyncio.run(
        graph.ainvoke({"case_id": case_id, "address": address, "tx_context": context})
    )
    determination = state.get("determination")
    if determination is None:
        typer.echo("No determination produced.")
        raise typer.Exit(code=1)
    typer.echo(f"address:            {address}")
    typer.echo(f"risk_tier:          {determination.risk_tier}")
    typer.echo(f"recommendation:     {determination.recommendation}")
    typer.echo(
        f"final:              {state.get('final_recommendation', determination.recommendation)}"
    )
    typer.echo(f"confidence:         {determination.confidence:.2f}")
    typer.echo(f"abstained:          {state.get('abstained', False)}")
    typer.echo(f"approval_status:    {state.get('approval_status', 'not_required')}")
    typer.echo("citations:")
    for citation in determination.citations:
        typer.echo(f"  - {citation.rule_id}: {citation.cited_text[:80]}")


if __name__ == "__main__":  # pragma: no cover
    app()
