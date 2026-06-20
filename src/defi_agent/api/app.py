"""FastAPI surface: screen an address, manage approvals, read the audit trail."""

from __future__ import annotations

from typing import TYPE_CHECKING

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from defi_agent.nodes.approval_gate import InProcessDecisionSource
from defi_agent.state import HumanAction, HumanDecision, Recommendation

if TYPE_CHECKING:
    from defi_agent.graph import AgentDeps


class ScreenRequest(BaseModel):
    """Request body for ``POST /screen``."""

    case_id: str
    address: str
    tx_context: str = ""


class ApprovalAction(BaseModel):
    """Request body for ``POST /approvals/{id}``."""

    action: HumanAction
    actor: str
    override_recommendation: Recommendation | None = None
    note: str = ""


def create_app(deps: AgentDeps | None = None) -> FastAPI:
    """Build the FastAPI app. ``deps`` is injected in tests; built live otherwise."""
    from defi_agent.graph import build_graph, build_live_deps

    resolved = deps or build_live_deps()
    graph = build_graph(resolved)
    app = FastAPI(title="defi-compliance-agent", version="0.1.0")

    @app.post("/screen")
    async def screen(req: ScreenRequest) -> dict[str, object]:
        state = await graph.ainvoke(
            {"case_id": req.case_id, "address": req.address, "tx_context": req.tx_context}
        )
        determination = state.get("determination")
        return {
            "case_id": req.case_id,
            "risk_tier": determination.risk_tier if determination else None,
            "recommendation": determination.recommendation if determination else None,
            "final_recommendation": state.get("final_recommendation"),
            "confidence": determination.confidence if determination else None,
            "abstained": state.get("abstained", False),
            "approval_status": state.get("approval_status"),
            "citations": [c.model_dump() for c in determination.citations] if determination else [],
        }

    @app.get("/approvals")
    def approvals() -> dict[str, object]:
        source = resolved.decision_source
        pending = source.pending() if isinstance(source, InProcessDecisionSource) else []
        return {"pending": pending}

    @app.post("/approvals/{approval_id}")
    def resolve_approval(approval_id: str, action: ApprovalAction) -> dict[str, object]:
        source = resolved.decision_source
        if not isinstance(source, InProcessDecisionSource):
            raise HTTPException(status_code=400, detail="decision source is not resolvable here")
        source.resolve(
            approval_id,
            HumanDecision(
                action=action.action,
                actor=action.actor,
                override_recommendation=action.override_recommendation,
                note=action.note,
            ),
        )
        return {"approval_id": approval_id, "status": "resolved"}

    @app.get("/audit/verify")
    def audit_verify() -> dict[str, object]:
        return {"valid": resolved.audit.verify()}

    @app.get("/audit/case/{case_id}")
    def audit_case(case_id: str) -> dict[str, object]:
        return {
            "case_id": case_id,
            "trail": [e.model_dump() for e in resolved.audit.entries_for(case_id)],
        }

    return app
