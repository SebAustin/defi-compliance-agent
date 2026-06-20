# Deployment

`defi-compliance-agent` is a stateless FastAPI service plus a Typer CLI. All
synthetic data is committed and deterministic, so a clone runs without any data
pipeline. The only external dependencies on the **live** path are the Anthropic
and Voyage APIs.

## Prerequisites

| Need | For |
|---|---|
| Python 3.12 + `uv` (or Docker) | running the service |
| `ANTHROPIC_API_KEY` | live determinations (Sonnet) + live eval judge (Opus) |
| `VOYAGE_API_KEY` | live rulebook embeddings (else a deterministic offline embedder is used) |

Clean addresses (no fired rules) screen with **no keys** — the determination is a
deterministic, cited clear. Keys are needed only when a rule fires.

## Configuration (environment)

Copy `.env.example` → `.env`. Secrets come only from the environment; nothing is
hard-coded. Key settings: `TRACE_DEPTH` (3), `ABSTENTION_ALPHA` (0.05),
`APPROVAL_TIMEOUT_S` (3600), `SLACK_BOT_TOKEN`/`SLACK_APPROVAL_CHANNEL`,
`AUDIT_LOG_PATH`. The abstention threshold is read from `config/conformal.json`
(written by `make calibrate`); absent that, a conservative default (`τ = 0.5`) is
used and a warning is logged.

## Run locally

```bash
uv sync --all-extras
make verify-data            # confirm the committed synthetic data is intact
make test                   # fully mocked, zero spend
defi-agent                  # serve on http://127.0.0.1:8000
# or one address via CLI:
make screen ADDR="0xSYNTH_CASE_00000"
```

## Run with Docker

```bash
docker compose up --build      # http://localhost:8000, in-memory rulebook index
```

Endpoints: `POST /screen`, `GET /approvals`, `POST /approvals/{id}`,
`GET /audit/verify`, `GET /audit/case/{id}`.

## Calibrate + measure (live, spends money)

```bash
make calibrate                              # fit τ on the 40-case calibration split
uv run python -m evals.run_eval --limit 80 --live --yes   # headline metrics (~$1.60)
```

`make eval` (no `--live`) runs the **mocked oracle** eval: zero spend, validates
the pipeline and the CI gate.

## Gated production deploy

Production deploy is reduced to **one command**, prepared but intentionally NOT
run here (push/spend requires an explicit go):

```bash
# build, tag, push to your registry, then roll out (example targets):
docker build -t <registry>/defi-compliance-agent:0.1.0 .
docker push   <registry>/defi-compliance-agent:0.1.0
# kubectl set image deploy/defi-agent agent=<registry>/defi-compliance-agent:0.1.0
```

Pre-rollout checklist: CI green (lint + types + mocked tests + mocked eval gate),
`make verify-data` passes, secrets present in the target's secret manager (never in
the image), a live eval run reviewed for false-negative rate.

## Hardening before real traffic

- **CORS / headers** — add a CSP and restrict CORS origins (none configured in the MVP).
- **AuthN/Z + rate limiting** on `/screen` and `/approvals/{id}` (state-changing).
- **Approval registry is single-process** (`InProcessDecisionSource`, asyncio events).
  Horizontal scaling needs a shared backend (Redis pub/sub) so an approval posted to
  one replica wakes the waiter on another. Run a single replica until then.
- **Audit log** is a local JSONL file (`AUDIT_LOG_PATH`). For durability, mount a
  volume or ship entries to append-only storage; `GET /audit/verify` proves integrity.
- **Persistent rulebook index** — the MVP builds an in-memory Qdrant at startup
  (30 rules, instant). Point `QDRANT_URL`/`QDRANT_PATH` at a managed Qdrant only if
  the rulebook grows large.

## Rollback

The image is immutable and versioned (`:0.1.0`). Roll back by redeploying the prior
tag. State is the audit log file/volume; no schema migrations are involved.
