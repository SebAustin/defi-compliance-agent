# Architecture

`defi-compliance-agent` is a LangGraph pipeline that screens a single on-chain
address for compliance risk. It traces fund flows across up to N hops in a
synthetic transaction graph, runs rule-based heuristics, calls Sonnet 4.6 with
Citations, abstains to human review when confidence is low, and gates every
high-risk freeze recommendation on an explicit human approval before writing to a
hash-chained audit log.

## Pipeline

```mermaid
flowchart LR
    IN[ingest] --> TR[trace]
    TR --> SC[screen]
    SC --> DET[determination]
    DET --> AB[abstain]
    AB -->|abstained=True| CL[close]
    AB -->|approval_required=True| AG[approval_gate]
    AB -->|clear or review, not abstained| CL
    AG --> CL
    CL --> END([END])
```

Routing is implemented in `_route` in [`src/defi_agent/graph.py`](src/defi_agent/graph.py).
It keys off `state["abstained"]` and `state["approval_required"]`; both are set by
the `abstain` node. There is no `risk_tier_high` field in the state — that path was
a defect in the original artifact (see [ASSUMPTIONS.md](ASSUMPTIONS.md)).

## Node responsibilities

| Node | File | Job |
|---|---|---|
| `ingest` | `nodes/ingest.py` | Look up the address's label in the graph store. Deterministic; no LLM call. |
| `trace` | `nodes/trace.py` | Run reverse-BFS (`trace_exposure`) up to `TRACE_DEPTH` hops; run `peel_chain` and `rapid_passthrough` heuristics. Write `TraceResult`. |
| `screen` | `nodes/screen.py` | Map `TraceResult` fields to `FiredHeuristic` list via `screen_trace` in `chain/typology.py`. Pure; no I/O. |
| `determination` | `nodes/determination.py` | Sonnet 4.6 + Citations API call. Parses `RiskDetermination` from a fenced JSON block; raises `CitationContractError` if a review/freeze has no citations. |
| `abstain` | `nodes/abstain.py` | Compares `1 - confidence` against calibrated threshold `tau`. Sets `abstained` and `approval_required`. |
| `approval_gate` | `nodes/approval_gate.py` | Awaits a human decision from the injected `DecisionSource`. Timeout leaves status `pending` (fail-safe, never auto-freeze). |
| `close` | `nodes/close.py` | Resolves `final_recommendation` (abstain → review, human override, pending → review, approved, or auto). Appends to the hash-chained audit log. |

## `AddressCase` state shape

The LangGraph state is [`AddressCase`](src/defi_agent/state.py), a `TypedDict` that
accumulates updates from every node:

```
case_id, address, tx_context          # required inputs
node_label                            # added by ingest
trace: TraceResult                    # added by trace
fired_rules: list[FiredHeuristic]     # added by screen
determination: RiskDetermination      # added by determination
abstained, approval_required          # added by abstain
approval_status, human_decision       # added by approval_gate
final_recommendation                  # added by close
```

Pydantic models (`TraceResult`, `RiskDetermination`, etc.) are stored as objects
inside the state dict, not serialized. LangGraph's serializer handles them; the MVP
uses no persistent checkpointer so objects are both ergonomic and safe.

## Dependency injection: `AgentDeps` and `build_graph`

All external dependencies are gathered in
[`AgentDeps`](src/defi_agent/graph.py):

```python
@dataclass
class AgentDeps:
    store: TxGraphStore        # networkx graph wrapper
    indexer: RulebookIndexer   # Qdrant-backed rulebook (in-memory or on-disk)
    client: AsyncAnthropic     # Anthropic API client
    audit: AuditLog            # hash-chained JSONL log
    decision_source: DecisionSource  # HITL approval registry
    threshold: float           # calibrated tau
    trace_depth: int
    model: str
    approval_timeout_s: float
    notifier: Callable | None  # optional Slack notifier
```

`build_graph(deps)` wires and compiles the graph. `build_live_deps(settings)` builds
real dependencies from environment settings. Tests and the eval harness inject
offline fakes (`OracleAnthropic`, `FakeEmbedder`, `AutoApproveSource`) to achieve
zero API spend.

`create_app()` in [`src/defi_agent/api/app.py`](src/defi_agent/api/app.py) calls
`build_live_deps()` once at startup and shares the same compiled graph across all
requests.

## Three hard contracts

### 1. Citation contract

Any `review` or `freeze` determination with zero cited rules raises
`CitationContractError` (never a silent `clear`). Parsing failures raise
`DeterminationParseError`. Both are defined in
[`src/defi_agent/exceptions.py`](src/defi_agent/exceptions.py).

### 2. Abstention contract

Nonconformity = `1 - confidence`. When nonconformity exceeds the calibrated threshold
`tau`, the case routes to human review. The threshold is loaded from
`config/conformal.json` (written by `make calibrate`). If that file is absent, the
system defaults to `tau = 0.5` and logs a WARNING. See
[`src/defi_agent/conformal.py`](src/defi_agent/conformal.py).

### 3. Audit contract

Every case writes one record to the hash-chained audit log at `close`. The chain
links each entry's `hash_self` to the next entry's `hash_prev` using SHA-256. Any
tampering or reordering breaks `AuditLog.verify()`, which is exposed at
`GET /audit/verify`. See [`src/defi_agent/audit/log.py`](src/defi_agent/audit/log.py).

## Never-auto-freeze property

A high-risk freeze recommendation (`risk_tier=high`, `recommendation=freeze`) sets
`approval_required=True` in the `abstain` node. The `_route` function sends such
cases to `approval_gate`, which awaits a human decision from the injected
`DecisionSource`. A timeout does not execute the freeze — `approval_status` stays
`pending` and `close` resolves the final recommendation to `review`. An abstained
case routes directly to `close` (not through the approval gate), also resolving to
`review`.

## API surface

The FastAPI app exposes five endpoints (defined in
[`src/defi_agent/api/app.py`](src/defi_agent/api/app.py)):

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/screen` | Screen one address; returns tier, recommendation, confidence, citations |
| `GET` | `/approvals` | List pending approval ids |
| `POST` | `/approvals/{id}` | Submit a human decision (approve / override / request_info) |
| `GET` | `/audit/verify` | Assert the audit chain is intact |
| `GET` | `/audit/case/{id}` | Return the full trail for one case |

## Key file map

```
src/defi_agent/
├── graph.py            AgentDeps, build_graph, build_live_deps, _route
├── state.py            AddressCase, RiskDetermination, TraceResult, FiredHeuristic …
├── config.py           Settings (pydantic-settings, env-driven)
├── conformal.py        compute_tau, load_tau, save_tau
├── exceptions.py       CitationContractError, DeterminationParseError …
├── audit/log.py        AuditLog (hash chain)
├── chain/
│   ├── graph_store.py  TxGraphStore, trace_exposure (reverse BFS)
│   ├── heuristics.py   peel_chain, rapid_passthrough, sanctioned_proximity, mixer_interaction
│   ├── typology.py     screen_trace, load_rulebook
│   ├── rulebook.jsonl  30 rules CHAIN-001..030
│   └── indexer.py      RulebookIndexer (Qdrant), Embedder, FakeEmbedder, VoyageEmbedder
├── nodes/
│   ├── ingest.py       make_ingest_node
│   ├── trace.py        make_trace_node
│   ├── screen.py       screen_node
│   ├── determination.py make_determination_node
│   ├── abstain.py      make_abstain_node
│   ├── approval_gate.py make_approval_gate_node, DecisionSource, InProcessDecisionSource
│   └── close.py        make_close_node
├── data/generate_graph.py  GraphBuilder, planted typologies, manifest
├── api/app.py          create_app (FastAPI routes)
├── api/server.py       uvicorn entrypoint
└── scripts/calibrate.py    run_calibration

evals/
├── run_eval.py         evaluate(), gate_ok(), build_eval_graph()
├── _oracle.py          OracleAnthropic, AutoApproveSource
├── cases.jsonl         80 labeled eval cases (co-generated)
└── calibration.jsonl   40 calibration cases (disjoint split)
```
