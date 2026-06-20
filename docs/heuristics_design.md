# Heuristics Design

All heuristics operate on the synthetic transaction graph only. They detect
suspicious patterns — they never advise on evasion. The canonically referenced public
typology framework is FATF (2021) for virtual-asset risk; no FATF data is used here.

## Graph model

An edge `src -> dst` in the `networkx` DiGraph means value flowed from `src` to
`dst`. Labels on nodes: `sanctioned`, `mixer`, `exchange`, `unknown`. Background
nodes carry `unknown`.

## Reverse-BFS provenance trace

[`TxGraphStore.trace_exposure`](../src/defi_agent/chain/graph_store.py) answers the
compliance question "where did this address's funds come from?" It walks
**predecessors** (incoming edges), not successors. This is the provenance direction:
the thing the screened address received money from.

The BFS is bounded by `max_depth` (default 3, set via `TRACE_DEPTH`). For each node
popped from the frontier, every predecessor is enqueued at `depth + 1` (unless
already visited). The first time a `sanctioned` or `mixer` node is seen its hop
distance is recorded and not overwritten — so the result always reflects the nearest
flagged entity of each type. The `exposure_path` reconstructed via parent-pointer
links is the shortest path from the screened address to that entity.

## Sanctioned proximity (CHAIN-001, CHAIN-002)

Implemented in [`chain/typology.py:screen_trace`](../src/defi_agent/chain/typology.py).

| Hop distance | Rule fired | Category |
|---|---|---|
| 1 | CHAIN-001 — Direct Sanctioned Exposure | sanctions |
| 2 or 3 | CHAIN-002 — Indirect Sanctioned Exposure | sanctions |
| None within depth | — | — |

Distance 1 and distances 2–3 are mutually exclusive in `screen_trace`: only the
nearest hop fires. Distance 1 maps to `high / freeze` in the determination prompt.
Distances 2–3 map to `medium / review`. Distances 4+ (beyond the default 3-hop
trace) are not detected by design; see CHAIN-030 for the process rule about
inconclusive traces.

## Mixer interaction (CHAIN-003)

Fires when `trace.mixer_hop is not None` — i.e. any mixer reached within the trace
depth. No distance discrimination: a mixer at hop 1 and a mixer at hop 3 both fire
CHAIN-003. The hop distance is included in the `FiredHeuristic.detail` for the
determination prompt. Maps to `medium / review`.

## Peel-chain detection (CHAIN-004)

Implemented in [`chain/heuristics.py:peel_chain`](../src/defi_agent/chain/heuristics.py).

A peel chain is a run of sequential upstream hops where each hop forwards most of
the prior hop's value onward while peeling off a small amount — a canonical layering
technique. The detection algorithm:

1. Walk the **dominant-inflow chain** upstream from the screened address: at each
   step choose the predecessor with the largest `value` on its inbound edge. Walk up
   to `PEEL_MAX_HOPS = 6` hops or until no inbound edges remain.
2. Collect the edge values along this chain as `chain_values`.
3. Count the longest run of consecutive pairs `(downstream, upstream)` where:
   `ratio * upstream <= downstream <= upstream * PEEL_MAX_INCREASE`
   - `ratio = PEEL_FORWARD_RATIO = 0.9` (each hop forwards at least 90%)
   - `PEEL_MAX_INCREASE = 1.05` (value must not grow materially toward the anchor —
     growth would indicate consolidation, not peeling)
4. If the best run is `>= min_len = PEEL_MIN_LEN = 3`, the pattern fires.

In the synthetic graph, peel-chain anchors are planted with `PEEL_FORWARD = 0.95`
(95% forward at each of 3 hops), so the planted structure reliably exceeds the 90%
threshold over a run of 3. This is why the eval achieves the target recall.

## Rapid pass-through (CHAIN-005)

Implemented in [`chain/heuristics.py:rapid_passthrough`](../src/defi_agent/chain/heuristics.py).

An address is a rapid pass-through when:
- It has at least one inbound and one outbound edge.
- Neither in-degree nor out-degree exceeds `PASSTHROUGH_MAX_DEGREE = 3`
  ("no other activity").
- `min(max_in_value, max_out_value) >= 0.9 * max(max_in_value, max_out_value)` —
  i.e. the largest inbound value and the largest outbound value differ by no more
  than 10%.

The 10% tolerance (`PASSTHROUGH_RATIO = 0.9`) accommodates transaction fees. Maps to
`medium / review`.

## Per-typology table

| Typology (planted) | Rule(s) fired | Expected tier | Expected recommendation |
|---|---|---|---|
| `direct_sanctioned` (1 hop) | CHAIN-001 | high | freeze |
| `indirect_sanctioned_2hop` | CHAIN-002 | medium | review |
| `indirect_sanctioned_3hop` | CHAIN-002 | medium | review |
| `mixer_1hop` | CHAIN-003 | medium | review |
| `peel_chain` | CHAIN-004 | high | freeze |
| `rapid_passthrough` | CHAIN-005 | medium | review |
| `clean` | none (CHAIN-029 baseline) | low | clear |

Rules CHAIN-006 through CHAIN-028 and CHAIN-030 are in the rulebook index and can be
cited by the determination model when a retrieved rule is relevant, but no
corresponding heuristic fires them automatically in the `screen` node — only
CHAIN-001 through CHAIN-005 are wired there.

## Defensive posture

The heuristics are detection-only. The module docstring in
[`chain/heuristics.py`](../src/defi_agent/chain/heuristics.py) states explicitly:
"They detect; they never advise on evasion." Thresholds, hop counts, and rule
mappings are all chosen to be consistent with published public typologies (FATF 2021)
without reproducing proprietary or non-public detection logic.
