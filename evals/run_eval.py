"""Eval for defi-compliance-agent.

Headline metric: false-negative rate (missed illicit flows). Also sanctioned-
exposure recall and citation coverage. Runs in MOCK mode by default (an offline
oracle — zero API spend; validates the pipeline + metric logic and the CI gate)
and in LIVE mode behind ``--live --yes`` (real Anthropic + Voyage; measures model
quality).

Usage:
  uv run python -m evals.run_eval --limit 80           # mocked
  uv run python -m evals.run_eval --limit 80 --live --yes  # live (needs keys)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
from collections import defaultdict
from pathlib import Path
from typing import Any

from defi_agent.audit.log import AuditLog
from defi_agent.chain.graph_store import TxGraphStore
from defi_agent.chain.indexer import Embedder, FakeEmbedder, RulebookIndexer, VoyageEmbedder
from defi_agent.config import get_settings
from defi_agent.conformal import load_tau
from defi_agent.graph import AgentDeps, build_graph
from evals._oracle import AutoApproveSource, OracleAnthropic

FLAG_LABELS = {"freeze", "review"}
SANCTION_RULES = {"CHAIN-001", "CHAIN-002"}
CASES_PATH = Path("evals/cases.jsonl")
RUNS_DIR = Path("evals/runs")
GATE = {
    "false_negative_rate": 0.03,
    "citation_coverage": 0.99,
    "sanctioned_exposure_recall": 0.95,
}
LIVE_COST_PER_CASE = 0.02


def _git_sha() -> str:
    try:
        out = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"])
        return out.decode().strip()
    except (subprocess.SubprocessError, OSError):
        return "nogit"


def load_cases(limit: int, path: Path = CASES_PATH) -> list[dict[str, Any]]:
    rows = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    return rows[:limit] if limit else rows


async def evaluate(graph: Any, cases: list[dict[str, Any]]) -> dict[str, Any]:
    fn = decided = cited = abstained = tier_correct = flag_correct = 0
    sanc_total = sanc_caught = 0
    by_typology: dict[str, dict[str, int]] = defaultdict(lambda: {"n": 0, "misses": 0})

    for case in cases:
        state = await graph.ainvoke(
            {
                "case_id": case["case_id"],
                "address": case["address"],
                "tx_context": case["tx_context"],
            }
        )
        typology = case["typology"]
        by_typology[typology]["n"] += 1
        if state.get("abstained"):
            abstained += 1
            continue
        determination = state.get("determination")
        if determination is None:
            continue
        decided += 1
        if determination.citations:
            cited += 1
        predicted = state.get("final_recommendation") or determination.recommendation
        should_flag = case["label"] in FLAG_LABELS
        predicted_flag = predicted in FLAG_LABELS
        if predicted == "clear" and should_flag:
            fn += 1
            by_typology[typology]["misses"] += 1
        if predicted_flag == should_flag:
            flag_correct += 1
        if determination.risk_tier == case["risk_tier"]:
            tier_correct += 1
        if case["expected_rule"] in SANCTION_RULES:
            sanc_total += 1
            if predicted_flag:
                sanc_caught += 1

    n = len(cases)
    return {
        "n": n,
        "false_negative_rate": round(fn / n, 3) if n else None,
        "risk_tier_accuracy": round(tier_correct / decided, 3) if decided else None,
        "conditional_accuracy": round(flag_correct / decided, 3) if decided else None,
        "citation_coverage": round(cited / decided, 3) if decided else None,
        "sanctioned_exposure_recall": round(sanc_caught / sanc_total, 3) if sanc_total else None,
        "abstention_rate": round(abstained / n, 3) if n else None,
        "by_typology": dict(sorted(by_typology.items())),
    }


def build_eval_graph(*, live: bool) -> Any:
    settings = get_settings()
    store = TxGraphStore.load()
    if live:
        from anthropic import AsyncAnthropic

        embedder: Embedder = (
            VoyageEmbedder(settings.voyage_api_key, settings.voyage_model, settings.voyage_dim)
            if settings.voyage_api_key
            else FakeEmbedder(settings.voyage_dim)
        )
        client: Any = AsyncAnthropic(api_key=settings.anthropic_api_key)
    else:
        embedder = FakeEmbedder(settings.voyage_dim)
        client = OracleAnthropic()
    indexer = RulebookIndexer.in_memory(embedder)
    indexer.build()
    deps = AgentDeps(
        store=store,
        indexer=indexer,
        client=client,
        audit=AuditLog(RUNS_DIR / "audit.jsonl"),
        decision_source=AutoApproveSource(),
        threshold=load_tau(settings.conformal_path),
        trace_depth=settings.trace_depth,
        model=settings.sonnet_model,
        approval_timeout_s=5.0,
    )
    return build_graph(deps)


def gate_ok(summary: dict[str, Any]) -> bool:
    fnr = summary["false_negative_rate"]
    return (
        fnr is not None
        and fnr <= GATE["false_negative_rate"]
        and (summary["citation_coverage"] or 0) >= GATE["citation_coverage"]
        and (summary["sanctioned_exposure_recall"] or 0) >= GATE["sanctioned_exposure_recall"]
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the defi-compliance eval.")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--live", action="store_true", help="use real models (needs API keys)")
    parser.add_argument("--yes", action="store_true", help="confirm live spend")
    args = parser.parse_args()

    cases = load_cases(args.limit)
    if args.live and not args.yes:
        cost = len(cases) * LIVE_COST_PER_CASE
        print(
            f"LIVE eval makes real Anthropic + Voyage calls "
            f"(~${cost:.2f} for {len(cases)} cases).\n"
            "Re-run with `--live --yes` and ANTHROPIC_API_KEY + VOYAGE_API_KEY set."
        )
        raise SystemExit(2)

    graph = build_eval_graph(live=args.live)
    summary = asyncio.run(evaluate(graph, cases))
    summary["mode"] = "live" if args.live else "mock(oracle)"
    summary["git_sha"] = _git_sha()

    out = RUNS_DIR / summary["git_sha"]
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    raise SystemExit(0 if gate_ok(summary) else 1)


if __name__ == "__main__":
    main()
