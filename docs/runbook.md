# Runbook

Operator reference for running, operating, monitoring, and troubleshooting
`defi-compliance-agent`.

## Prerequisites

| Requirement | Purpose |
|---|---|
| Python 3.12 + `uv` | Run the service and CLI |
| `ANTHROPIC_API_KEY` | Live determinations (Sonnet) and live eval judge (Opus) |
| `VOYAGE_API_KEY` | Live rulebook embeddings (falls back to `FakeEmbedder` if absent) |

Copy `.env.example` to `.env` before the first run. The service starts without any
keys; keys are only required when a rule fires and the determination node is invoked.

## Initial setup and data verification

```bash
git clone <repo> && cd defi-compliance-agent
uv sync --all-extras
make verify-data      # confirm committed synthetic data matches the manifest
make test             # fully mocked test suite, 85% coverage gate, zero spend
make index            # build the in-memory rulebook Qdrant index
```

If `make verify-data` fails, the committed artifacts have drifted from the generator.
Re-run `make gen-data` to regenerate them, or investigate whether the generator was
changed.

## Calibrate the abstention threshold (live, needs keys)

```bash
make calibrate
```

This runs the agent over the 40-case calibration split (`evals/calibration.jsonl`)
with live Anthropic calls, computes the conformal threshold `tau`, and writes it to
`config/conformal.json`. Until this file exists, the agent uses the conservative
default `tau = 0.5` and logs a WARNING on every startup.

Check the calibration result:

```bash
cat config/conformal.json
# {"tau": 0.35, "alpha": 0.05, "n_calibration": 38}
```

A small `tau` means the model is generally confident; a high abstention rate in
production may indicate `tau` is too low or the model is uncertain on production
inputs.

## Run the service

```bash
defi-agent           # http://127.0.0.1:8000  (uvicorn, single process)
# or:
docker compose up --build
```

## Screen an address

### Via CLI

```bash
make screen ADDR="0xSYNTH_CASE_00000"
```

### Via HTTP

```bash
curl -X POST http://localhost:8000/screen \
  -H 'Content-Type: application/json' \
  -d '{"case_id": "manual-001", "address": "0xSYNTH_CASE_00000", "tx_context": ""}'
```

Response fields:

| Field | Meaning |
|---|---|
| `risk_tier` | `low` / `medium` / `high` |
| `recommendation` | `clear` / `review` / `freeze` |
| `final_recommendation` | As resolved by the close node (may differ if abstained or human-overridden) |
| `confidence` | Model's calibrated confidence [0.0, 1.0] |
| `abstained` | `true` if routed to human review due to low confidence |
| `approval_status` | `not_required` / `pending` / `approved` / `overridden` |
| `citations` | List of rule clauses cited by the model |

## Manage approvals

High-risk freeze cases (`risk_tier=high`, `recommendation=freeze`) are routed to the
approval gate and will not auto-execute.

List pending approvals:

```bash
curl http://localhost:8000/approvals
# {"pending": ["manual-001"]}
```

Submit a decision:

```bash
# Approve the freeze
curl -X POST http://localhost:8000/approvals/manual-001 \
  -H 'Content-Type: application/json' \
  -d '{"action": "approve", "actor": "analyst@example.com", "note": "confirmed via OFAC list"}'

# Override to review instead
curl -X POST http://localhost:8000/approvals/manual-001 \
  -H 'Content-Type: application/json' \
  -d '{"action": "override", "actor": "analyst@example.com", "override_recommendation": "review"}'
```

If no decision is submitted within `APPROVAL_TIMEOUT_S` (default 3600 s), the case
closes as `review` (never as `freeze`). Monitor pending approvals to catch cases
approaching timeout.

## Verify audit-log integrity

```bash
curl http://localhost:8000/audit/verify
# {"valid": true}
```

If `valid` is `false`, the chain is broken: an entry was tampered with or reordered.

Retrieve the full trail for a single case:

```bash
curl http://localhost:8000/audit/case/manual-001
```

## Run the evaluation

```bash
make eval              # mocked oracle — zero spend, validates pipeline + CI gate
make eval LIVE=1       # requires --yes flag; calls Anthropic + Voyage (~$1.60 for 80 cases)

# or directly:
uv run python -m evals.run_eval --limit 80
uv run python -m evals.run_eval --limit 80 --live --yes
```

Results are written to `evals/runs/<git-sha>/summary.json`. The CI gate checks:
- `false_negative_rate <= 0.03`
- `citation_coverage >= 0.99`
- `sanctioned_exposure_recall >= 0.95`

## Common failures

### WARNING: uncalibrated_default_tau

```
WARNING uncalibrated_default_tau path=config/conformal.json default=0.5
```

`config/conformal.json` does not exist. Run `make calibrate` (needs
`ANTHROPIC_API_KEY`). Until calibrated, the agent abstains whenever confidence < 0.5.
This is conservative but functional.

### CitationContractError

```
CitationContractError: review determination produced with no cited rule basis
```

The determination model recommended `review` or `freeze` but produced no citations.
This is a hard contract violation, not a degraded result. Causes:

- The model ignored the system prompt instruction to cite rule clauses.
- The rulebook documents were not included in the API call (check `indexer.relevant_rules`).
- A model version change altered citation behavior.

The case will surface as an unhandled exception. Check the determination node logs for
the raw model response. If it is a transient model issue, retry. If it is systematic,
verify the `ANTHROPIC_API_KEY` is valid and the `model` setting matches the expected
Sonnet version.

### DeterminationParseError

```
DeterminationParseError: no determination JSON block found in model output
```

The model output did not contain the expected fenced `determination` block. Same
debugging steps as `CitationContractError`. Never defaults to `clear`.

### GraphDataError: transaction graph not found

```
GraphDataError: transaction graph not found at .../tx_graph.json — run `make gen-data` first
```

The committed synthetic data is missing. Run:

```bash
make gen-data
make verify-data
```

### audit/verify returns false

`GET /audit/verify` returning `{"valid": false}` means the audit log hash chain is
broken. Possible causes:

- A log entry was edited by hand.
- Entries were reordered (e.g. by a `sort` command).
- The file was partially overwritten.
- A bug in `AuditLog.append` (the record must be appended, never inserted).

Steps:
1. Do not delete or overwrite the log file — preserve it for forensic review.
2. Identify the first broken entry by scanning the chain manually: compare each
   entry's `hash_self` against `sha256(sorted_json(body_fields))`.
3. Restore from a backup or archive if available.
4. If no backup exists, quarantine the broken log, start a fresh file, and document
   the incident in the incident register.

### Approval timeout with no decision

A case stuck in `pending` means no human decision arrived within `APPROVAL_TIMEOUT_S`.
The case resolves to `final_recommendation = review`. The address is not frozen.

Operator actions:
- Check `GET /approvals` regularly (or set up alerting on the pending list).
- Submit a decision before the timeout if the case is time-sensitive.
- Increase `APPROVAL_TIMEOUT_S` if reviewers consistently miss the window.

### Missing API keys on live path

If `ANTHROPIC_API_KEY` is absent, the `AsyncAnthropic` client is initialised with
`api_key="offline"`. The determination node will fail with an Anthropic authentication
error when a rule fires. Clean addresses (no fired rules) screen successfully with no
keys because they take the `_clean_determination()` path.

Set the key in `.env` or as an environment variable before running with live traffic.

## Operational notes

- **Single process only.** `InProcessDecisionSource` uses in-memory `asyncio.Event`
  objects. Running multiple uvicorn workers or replicas will silently lose approvals.
  Run one replica. See [ADR 0003](adr/0003-hitl-approval-and-audit.md).
- **Audit log is a local file.** Mount a persistent volume in Docker/Kubernetes.
  Default path: `audit_log.jsonl` (controlled by `AUDIT_LOG_PATH`).
- **Rulebook index is in-memory.** Built at startup from 30 rules (~instant). If the
  rulebook grows large, point `QDRANT_URL` or `QDRANT_PATH` at a managed Qdrant
  instance.
- **`make verify-data` in CI.** This runs automatically on every push to confirm the
  committed artifacts are byte-stable. A failure here means the generator or the
  committed data changed inconsistently.
