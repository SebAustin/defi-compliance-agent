# Acceptance — defi-compliance-agent v0.1.0

LangGraph on-chain compliance-screening agent. MVP, **all data synthetic**, defensive
screening only. Independently verified **SOLID (97/100)** by the solution-verifier.

## Success criteria

| # | Criterion | Target | Result | Evidence |
|---|---|---|---|---|
| 1 | Lint | clean | ✅ | `ruff check .` + `ruff format --check .` pass |
| 2 | Types | `mypy --strict` clean | ✅ | 0 issues in 30 source files |
| 3 | Test coverage | ≥ 85% | ✅ **92.19%** | 64 tests pass (`--cov-fail-under=85`) |
| 4 | Data determinism | reproducible | ✅ | `make verify-data` content-hash manifest matches |
| 5 | **False-negative rate** | ≤ 0.03 | ✅ **0.00** (mocked oracle) | `make eval` (80 cases), per-typology misses 0 |
| 6 | Citation coverage | = 1.00 | ✅ **1.00** | hard invariant via `CitationContractError` |
| 7 | Sanctioned-exposure recall | ≥ 0.95 | ✅ **1.00** (mocked oracle) | planted ground truth, recall by construction |
| 8 | Risk-tier accuracy | ≥ 0.85 | ✅ **1.00** (mocked oracle) | eval summary |
| 9 | Citation contract | enforced in code | ✅ | `test_determination.py` (uncited freeze raises) |
| 10 | Never auto-freeze | enforced | ✅ | `test_approval_gate.py` + `test_close.py` (timeout → review) |
| 11 | Audit tamper-evidence | detected | ✅ | `test_audit.py` (edit/reorder → `verify() False`) |
| 12 | Security | 0 CRITICAL / 0 HIGH | ✅ | `SECURITY.md` (4 MEDIUM, 3 LOW, all "before production") |
| 13 | CI | configured & green-locally | ✅ | `.github/workflows/ci.yml` reproduced locally |
| 14 | Synthetic data only | no real keys/addresses | ✅ | secrets scan clean; `0xSYNTH_`-prefixed |

> **Headline-metric provenance (read this).** The reported 0.00 / 1.00 figures are from
> the **mocked-oracle** eval (`"mode": "mock(oracle)"`). It proves the full pipeline is
> consistent with the planted ground truth and that the gate logic works — with **zero API
> spend**. The *live* model-quality numbers require `uv run python -m evals.run_eval --live
> --yes` with `ANTHROPIC_API_KEY` + `VOYAGE_API_KEY`; that run was **prepared but not
> executed** (user choice — see [ASSUMPTIONS.md](ASSUMPTIONS.md)). The README eval table is
> framed as targets, not as live results.

## Four corrections to the build spec (validated, not assumed)

1. **Citations ⊕ structured output are mutually exclusive** (HTTP 400) → single citations
   call + fenced-block verdict parse. Also: `anthropic` bumped 0.40.0 → 0.111.0 (0.40
   predates the Citations API) and unused `langchain-anthropic` dropped (version conflict).
2. **Graph + cases co-generated** — planted typology subgraphs + total background isolation,
   so every labeled case screens to its expected rule and clean controls fire zero rules.
3. **`_route` fixed** — keys off real state (`abstained` / `approval_required`), not the
   never-set `risk_tier_high`.
4. **`pyproject.toml` valid TOML**, scoped mypy overrides, `ANN101/102` removed (ruff 0.8).

## Built

End-to-end LangGraph pipeline (ingest → trace → screen → cited determination → conformal
abstain → Slack/in-process approval gate → close); reverse-BFS provenance trace + four
heuristics over a 5,000-node / 20k-edge synthetic graph; 30-rule rulebook + Qdrant index;
hash-chained audit log; FastAPI (`/screen`, `/approvals`, `/audit/*`) + Typer CLI;
mocked + live eval harness with the FN-rate gate; CI, Dockerfile/compose, full docs
(ARCHITECTURE, heuristics, synthetic-data notes, 3 ADRs, runbook), SECURITY.md.

## Deferred (scope / by choice)

- **Live eval run** — prepared, gated behind `--live --yes` + keys (user choice).
- **Pre-production API hardening** — authN/Z, rate limiting, CORS/CSP, request-body cap
  (SECURITY.md MEDIUM items).
- **Multi-replica approval registry** — in-process today; Redis pub/sub for horizontal scale.
- The three follow-up GitHub issues below.

## Next (filed as issues)

1. `fix(trace)`: adaptive trace-depth extension when intermediate exposure is detected.
2. `feat(audit)`: render the fund-flow exposure path in the per-case examiner report.
3. `feat(eval)`: gate/report metrics stratified by typology (sanctions / mixer / peel / passthrough).
