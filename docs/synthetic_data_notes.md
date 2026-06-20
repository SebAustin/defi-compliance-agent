# Synthetic Data Notes

**All data in this repository is synthetic.** No real wallet addresses, real
transactions, real on-chain data, or real sanctions lists are present anywhere in the
codebase. This section explains exactly how the synthetic data is generated and why
the resulting eval metrics are real rather than hand-set.

## Co-generation principle

The transaction graph and the labeled eval/calibration cases are generated together
in a single deterministic pass by
[`src/defi_agent/data/generate_graph.py`](../src/defi_agent/data/generate_graph.py).
This is the key design choice: cases are not written by hand against a pre-existing
graph. Instead, each case is *derived from a planted subgraph structure*. The ground
truth is therefore structurally guaranteed by construction.

## Address minting

The `_Minter` class produces addresses of the form `0xSYNTH_<NS>_<n>` where `<NS>`
is a namespace and `<n>` is a zero-padded five-digit counter. Namespaces used:

| Namespace | Meaning |
|---|---|
| `SANC` | Sanctioned entity (labelled `sanctioned`) |
| `MIX` | Mixing service (labelled `mixer`) |
| `EXCH` | Exchange (labelled `exchange`) |
| `CASE` | Case anchor — the address being screened |
| `HOP` | Intermediate hop node in a planted chain |
| `BG` | Background filler (labelled `unknown`) |

Counters are global across namespaces and strictly increasing, making every address
unique and reproducible under a fixed seed.

## Graph sizing

| Parameter | Value |
|---|---|
| Total addresses | 5 000 |
| Background edges | 20 000 |
| Sanctioned entities (`SANC`) | 50 |
| Mixer entities (`MIX`) | 30 |
| Exchange entities (`EXCH`) | 100 |

## Planted typology subgraphs

`GraphBuilder._plant_entities()` adds the labelled entities first. Then
`_build_cases()` iterates the plan and plants a subgraph per case:

- **`direct_sanctioned`**: one edge from a random `SANC` node to the `CASE` anchor.
- **`indirect_sanctioned_2hop`/`3hop`**: a chain of 1 or 2 `HOP` nodes between a
  `SANC` node and the `CASE` anchor.
- **`mixer_1hop`**: one edge from a random `MIX` node to the `CASE` anchor.
- **`peel_chain`**: 3 `HOP` nodes chained together, each forwarding `PEEL_FORWARD =
  0.95` of the prior value, ending at the `CASE` anchor.
- **`rapid_passthrough`**: one upstream `HOP` sends value to the `CASE` anchor, which
  forwards `0.97` of it to a downstream `HOP`. Degree is 1 in, 1 out.
- **`clean`**: 1–2 predecessor `HOP` nodes labelled `exchange` or `unknown`, no
  exposure to `SANC` or `MIX` within any trace depth.

## TOTAL-ISOLATION rule

`_fill_background()` adds random background edges **only between `BG` nodes**, never
involving `SANC`, `MIX`, `EXCH`, `CASE`, or `HOP` nodes. This is the total-isolation
invariant: background noise can never contaminate a case anchor's neighbourhood.
Every `CASE` anchor's inbound path is exactly the planted structure for its typology
— no accidental indirect sanctioned or mixer exposure from background traffic. Clean
controls therefore provably fire zero rules.

## Eval plan (80 cases) and calibration plan (40 cases)

The eval and calibration splits are derived from **disjoint sets of `CASE` anchors**,
generated sequentially by the same builder under the same seed. The calibration split
is never included in the 80 eval cases, preventing leakage.

### Eval plan

| Typology | Count |
|---|---|
| `direct_sanctioned` | 12 |
| `indirect_sanctioned_2hop` | 12 |
| `indirect_sanctioned_3hop` | 8 |
| `mixer_1hop` | 12 |
| `peel_chain` | 10 |
| `rapid_passthrough` | 6 |
| `clean` | 20 |
| **Total** | **80** |

### Calibration plan

| Typology | Count |
|---|---|
| `direct_sanctioned` | 6 |
| `indirect_sanctioned_2hop` | 6 |
| `indirect_sanctioned_3hop` | 4 |
| `mixer_1hop` | 6 |
| `peel_chain` | 5 |
| `rapid_passthrough` | 3 |
| `clean` | 10 |
| **Total** | **40** |

## Committed artifacts

`write()` produces four files and a content-hash manifest:

| Artifact | Location |
|---|---|
| `tx_graph.json` | `src/defi_agent/data/tx_graph.json` (node-link JSON, read by `TxGraphStore.load()`) |
| `sanctions.jsonl` | `src/defi_agent/data/sanctions.jsonl` (50 synthetic sanctioned addresses) |
| `cases.jsonl` | `evals/cases.jsonl` (80 labeled eval cases) |
| `calibration.jsonl` | `evals/calibration.jsonl` (40 calibration cases) |
| `manifest.sha256` | `src/defi_agent/data/manifest.sha256` (SHA-256 hashes of the above four) |

## Determinism guard (`make verify-data`)

`verify(seed=42)` re-runs `generate(42)`, recomputes the content hashes, and asserts
they match the committed manifest. It also checks that the files on disk match the
manifest. This catches any accidental hand-edits to committed artifacts as well as
any non-determinism introduced into the generator. `make verify-data` calls this path
and exits non-zero on any mismatch.

## What this is not

- No real wallet addresses.
- No real transaction hashes or amounts.
- No real OFAC SDN list or any other official sanctions database.
- No real on-chain data from any network (Ethereum, Bitcoin, or otherwise).

The `sanctions.jsonl` file contains only `0xSYNTH_SANC_*` addresses with the note
`"SYNTHETIC sanctioned entity (test data only)"`.
