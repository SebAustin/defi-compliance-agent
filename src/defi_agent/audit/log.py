"""Hash-chained, append-only audit log — the artifact an examiner reads.

Each entry hashes its own body together with the previous entry's hash, forming a
tamper-evident chain: editing any field (or reordering entries) breaks
``verify()``. Storage is a JSONL file so the trail is human-readable.
"""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path

from pydantic import BaseModel, ConfigDict

GENESIS_HASH = "0" * 64
_BODY_FIELDS = (
    "timestamp",
    "case_id",
    "node",
    "decision",
    "rule_ids_cited",
    "confidence",
    "trace_depth",
    "hash_prev",
)


class AuditEntry(BaseModel):
    """One immutable audit record."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    timestamp: str
    case_id: str
    node: str
    decision: str
    rule_ids_cited: list[str]
    confidence: float
    trace_depth: int
    hash_prev: str
    hash_self: str


def _hash_body(body: dict[str, object]) -> str:
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode("utf-8")).hexdigest()


class AuditLog:
    """Append-only hash-chained log persisted as JSONL."""

    def __init__(self, path: str | Path) -> None:
        self._path = Path(path)

    def _read_raw(self) -> list[dict[str, object]]:
        if not self._path.exists():
            return []
        return [json.loads(line) for line in self._path.read_text().splitlines() if line.strip()]

    def append(
        self,
        *,
        case_id: str,
        node: str,
        decision: str,
        rule_ids_cited: list[str],
        confidence: float,
        trace_depth: int,
        timestamp: str | None = None,
    ) -> AuditEntry:
        """Append a record, linking it to the chain head."""
        existing = self._read_raw()
        hash_prev = str(existing[-1]["hash_self"]) if existing else GENESIS_HASH
        body: dict[str, object] = {
            "timestamp": timestamp or datetime.now(UTC).isoformat(),
            "case_id": case_id,
            "node": node,
            "decision": decision,
            "rule_ids_cited": rule_ids_cited,
            "confidence": confidence,
            "trace_depth": trace_depth,
            "hash_prev": hash_prev,
        }
        record = {**body, "hash_self": _hash_body(body)}
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, sort_keys=True) + "\n")
        return AuditEntry.model_validate(record)

    def verify(self) -> bool:
        """Return True iff the chain is intact (no entry tampered or reordered)."""
        prev = GENESIS_HASH
        for raw in self._read_raw():
            body = {field: raw[field] for field in _BODY_FIELDS}
            if body["hash_prev"] != prev:
                return False
            if _hash_body(body) != raw["hash_self"]:
                return False
            prev = str(raw["hash_self"])
        return True

    def entries(self) -> list[AuditEntry]:
        """All entries in order."""
        return [AuditEntry.model_validate(raw) for raw in self._read_raw()]

    def entries_for(self, case_id: str) -> list[AuditEntry]:
        """All entries for a single case, in order."""
        return [e for e in self.entries() if e.case_id == case_id]
