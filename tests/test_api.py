"""FastAPI surface: screen, audit verify/trail, approvals."""

from __future__ import annotations

from typing import Any

from fastapi.testclient import TestClient

from defi_agent.api.app import create_app


def _clean(cases: list[dict[str, Any]]) -> dict[str, Any]:
    return next(c for c in cases if c["typology"] == "clean")


def test_screen_clean_then_audit(
    tmp_path: Any, eval_cases: list[dict[str, Any]], fake_anthropic_factory: Any, build_deps: Any
) -> None:
    case = _clean(eval_cases)
    deps = build_deps(client=fake_anthropic_factory("unused"), audit_path=tmp_path / "a.jsonl")
    client = TestClient(create_app(deps))

    resp = client.post(
        "/screen",
        json={
            "case_id": case["case_id"],
            "address": case["address"],
            "tx_context": case["tx_context"],
        },
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["final_recommendation"] == "clear"
    assert body["citations"][0]["rule_id"] == "CHAIN-029"

    assert client.get("/audit/verify").json()["valid"] is True
    trail = client.get(f"/audit/case/{case['case_id']}").json()["trail"]
    assert len(trail) == 1


def test_approvals_endpoints(tmp_path: Any, fake_anthropic_factory: Any, build_deps: Any) -> None:
    deps = build_deps(client=fake_anthropic_factory("unused"), audit_path=tmp_path / "a.jsonl")
    client = TestClient(create_app(deps))

    assert client.get("/approvals").json() == {"pending": []}
    resp = client.post("/approvals/case-x", json={"action": "approve", "actor": "officer"})
    assert resp.status_code == 200
    assert resp.json()["status"] == "resolved"
