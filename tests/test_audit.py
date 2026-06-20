"""Audit log: the hash chain verifies, and any tamper is detected."""

from __future__ import annotations

import json
from pathlib import Path

from defi_agent.audit.log import AuditLog


def _seed(log: AuditLog, n: int = 3) -> None:
    for i in range(n):
        log.append(
            case_id=f"c{i}",
            node="close",
            decision="freeze",
            rule_ids_cited=["CHAIN-001"],
            confidence=0.9,
            trace_depth=3,
            timestamp=f"2026-01-0{i + 1}T00:00:00+00:00",
        )


def test_empty_log_verifies(tmp_path: Path) -> None:
    assert AuditLog(tmp_path / "audit.jsonl").verify() is True


def test_intact_chain_verifies(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "audit.jsonl")
    _seed(log)
    assert log.verify() is True
    assert len(log.entries()) == 3


def test_tampered_middle_entry_breaks_verify(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    _seed(log, 3)
    lines = path.read_text().splitlines()
    record = json.loads(lines[1])
    record["decision"] = "clear"  # tamper: flip a freeze to a clear
    lines[1] = json.dumps(record, sort_keys=True)
    path.write_text("\n".join(lines) + "\n")
    assert log.verify() is False


def test_reordering_breaks_verify(tmp_path: Path) -> None:
    path = tmp_path / "audit.jsonl"
    log = AuditLog(path)
    _seed(log, 3)
    lines = path.read_text().splitlines()
    lines[0], lines[1] = lines[1], lines[0]
    path.write_text("\n".join(lines) + "\n")
    assert log.verify() is False


def test_entries_for_filters_by_case(tmp_path: Path) -> None:
    log = AuditLog(tmp_path / "audit.jsonl")
    _seed(log, 3)
    assert len(log.entries_for("c1")) == 1
    assert log.entries_for("c1")[0].case_id == "c1"
