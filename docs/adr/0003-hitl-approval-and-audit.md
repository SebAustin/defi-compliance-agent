# ADR 0003: HITL approval gate and hash-chained audit log

**Status:** Accepted

## Context

A compliance tool that could auto-execute a wallet freeze without human sign-off
carries serious legal and reputational risk. An exchange cannot freeze customer funds
on the basis of an unchecked model output. At the same time, the audit trail must be
examiner-grade: any regulator or internal audit function reading the log must be able
to verify that no record was retroactively altered.

Two separate design decisions follow from this context:

1. High-risk freeze recommendations must require human approval before becoming final.
2. Every decision must be recorded in a tamper-evident log.

## Decision: Never-auto-freeze

Any `RiskDetermination` with `risk_tier = "high"` and `recommendation = "freeze"`
causes the `abstain` node to set `approval_required = True`. The `_route` function in
`graph.py` sends such cases to the `approval_gate` node (unless they are also
`abstained`, which routes directly to `close` as `review`).

The `approval_gate` node awaits a human decision from an injected `DecisionSource`:

```python
class DecisionSource(Protocol):
    async def await_decision(self, approval_id: str, timeout_s: float) -> HumanDecision | None: ...
```

The production implementation is `InProcessDecisionSource`: an `asyncio.Event`
registry keyed by `approval_id` (= `case_id`). An approval is submitted via:
- `POST /approvals/{id}` with an `ApprovalAction` body, or
- A Slack callback (when `SLACK_BOT_TOKEN` and `SLACK_APPROVAL_CHANNEL` are set and
  a `notifier` callable is injected into `AgentDeps`).

**On timeout the gate returns `None`.** The `close` node interprets
`approval_status = "pending"` as `final_recommendation = "review"`. A freeze that
times out is never executed — the system fails safe toward human review.

Human decision actions (`HumanAction`):
- `approve` — the determination's recommendation stands.
- `override` — the human's `override_recommendation` replaces it.
- `request_info` — treated as `pending`; the case stays in review.

`InProcessDecisionSource` is single-process (asyncio events in memory). For
multi-replica deployments, a shared backend such as Redis pub/sub would be needed so
that a `POST /approvals/{id}` arriving at one replica wakes the waiter on another.
This is out of MVP scope.

## Decision: Hash-chained audit log

`AuditLog` in [`src/defi_agent/audit/log.py`](../../src/defi_agent/audit/log.py)
is an append-only JSONL file. Each record includes:

- `timestamp`, `case_id`, `node`, `decision`, `rule_ids_cited`, `confidence`,
  `trace_depth`
- `hash_prev` — the `hash_self` of the previous entry (or 64 zeros for the genesis
  entry)
- `hash_self` — SHA-256 of the sorted JSON of the eight body fields above

`AuditLog.verify()` replays the chain: for each entry it recomputes the body hash
and checks both that `hash_prev` matches the prior `hash_self` and that `hash_self`
matches the stored value. Any edit to any field, or any reordering of entries, breaks
the chain and `verify()` returns `False`.

The verification result is exposed at `GET /audit/verify`. Per-case trails are
available at `GET /audit/case/{id}`.

## Consequences

- **A single-process deployment is safe.** `InProcessDecisionSource` is correct for a
  single uvicorn process. Running multiple replicas without a shared backend means
  approvals can be lost (the waiter and the poster may be on different processes).
  Run one replica until Redis integration is added.
- **`APPROVAL_TIMEOUT_S` (default 3600 seconds) controls the window.** After that
  window, the freeze defaults to `review`. Operators should monitor `/approvals` for
  pending cases that might be expiring.
- **The audit log path (`AUDIT_LOG_PATH`) must be on durable storage.** The default
  `audit_log.jsonl` is a local file. In Docker or Kubernetes, mount a volume or ship
  entries to append-only storage.
- **`verify()` proves integrity, not completeness.** It cannot detect a truncated log
  (entries missing from the end). For completeness guarantees, cross-reference the
  entry count against case throughput metrics.
- **No encryption.** The log is human-readable JSONL. If the audit log contains
  sensitive information, apply file-system access controls and consider encryption at
  rest.
