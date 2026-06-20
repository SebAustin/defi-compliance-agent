"""Generate the synthetic transaction graph AND the labeled eval cases together.

The graph and the cases are CO-GENERATED: each labeled case is anchored on a
planted typology subgraph (direct/indirect sanctioned exposure, mixer interaction,
peel chain, rapid pass-through, or a clean control). Random background edges connect
ONLY background filler nodes, so no case anchor is ever contaminated — every
anchor's neighbourhood is exactly its planted structure. This is what makes the
eval metrics real rather than hand-set.

Everything is synthetic and clearly labelled. Addresses carry a ``0xSYNTH_`` prefix.
Deterministic under a fixed seed; ``--verify`` re-runs generation and asserts the
content hashes match the committed manifest.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from random import Random
from typing import TYPE_CHECKING

import networkx as nx

from defi_agent.logging import get_logger

if TYPE_CHECKING:
    from collections.abc import Callable

log = get_logger(__name__)

# -- paths ------------------------------------------------------------------
DATA_DIR = Path(__file__).resolve().parent
REPO_ROOT = Path(__file__).resolve().parents[3]
EVALS_DIR = REPO_ROOT / "evals"
GRAPH_JSON = DATA_DIR / "tx_graph.json"
SANCTIONS_JSONL = DATA_DIR / "sanctions.jsonl"
MANIFEST = DATA_DIR / "manifest.sha256"
CASES_JSONL = EVALS_DIR / "cases.jsonl"
CALIBRATION_JSONL = EVALS_DIR / "calibration.jsonl"

# -- sizing -----------------------------------------------------------------
N_ADDRESSES = 5000
N_BG_EDGES = 20000
N_SANCTIONED = 50
N_MIXERS = 30
N_EXCHANGES = 100

# typology -> count. Order is FIXED for determinism.
EVAL_PLAN: list[tuple[str, int]] = [
    ("direct_sanctioned", 12),
    ("indirect_sanctioned_2hop", 12),
    ("indirect_sanctioned_3hop", 8),
    ("mixer_1hop", 12),
    ("peel_chain", 10),
    ("rapid_passthrough", 6),
    ("clean", 20),
]  # = 80
CALIB_PLAN: list[tuple[str, int]] = [
    ("direct_sanctioned", 6),
    ("indirect_sanctioned_2hop", 6),
    ("indirect_sanctioned_3hop", 4),
    ("mixer_1hop", 6),
    ("peel_chain", 5),
    ("rapid_passthrough", 3),
    ("clean", 10),
]  # = 40

PEEL_EDGES = 3  # 3-hop peel chain
PEEL_FORWARD = 0.95


@dataclass(frozen=True)
class Case:
    """A labeled ground-truth case anchored on a planted structure."""

    case_id: str
    address: str
    tx_context: str
    label: str
    expected_rule: str
    risk_tier: str
    typology: str

    def to_json(self) -> str:
        return json.dumps(
            {
                "case_id": self.case_id,
                "address": self.address,
                "tx_context": self.tx_context,
                "label": self.label,
                "expected_rule": self.expected_rule,
                "risk_tier": self.risk_tier,
                "typology": self.typology,
            },
            sort_keys=True,
        )


class _Minter:
    """Deterministic address minting by namespace + counter."""

    def __init__(self) -> None:
        self._counters: dict[str, int] = {}

    def mint(self, prefix: str) -> str:
        i = self._counters.get(prefix, 0)
        self._counters[prefix] = i + 1
        return f"0xSYNTH_{prefix}_{i:05d}"


class GraphBuilder:
    """Builds the planted graph and the derived cases under a fixed seed."""

    def __init__(self, seed: int) -> None:
        self.rng = Random(seed)
        self.g: nx.DiGraph = nx.DiGraph()
        self.minter = _Minter()
        self.sanctioned: list[str] = []
        self.mixers: list[str] = []
        self.exchanges: list[str] = []
        self.bg_nodes: list[str] = []
        self.eval_cases: list[Case] = []
        self.calibration_cases: list[Case] = []

    # -- low-level ----------------------------------------------------------
    def _node(self, addr: str, label: str) -> None:
        self.g.add_node(addr, label=label)

    def _edge(self, u: str, v: str, value: float) -> None:
        self.g.add_edge(u, v, value=round(value, 4))

    # -- planting -----------------------------------------------------------
    def _plant_entities(self) -> None:
        for _ in range(N_SANCTIONED):
            a = self.minter.mint("SANC")
            self._node(a, "sanctioned")
            self.sanctioned.append(a)
        for _ in range(N_MIXERS):
            a = self.minter.mint("MIX")
            self._node(a, "mixer")
            self.mixers.append(a)
        for _ in range(N_EXCHANGES):
            a = self.minter.mint("EXCH")
            self._node(a, "exchange")
            self.exchanges.append(a)

    def _plant_direct_sanctioned(self, case_id: str) -> Case:
        anchor = self.minter.mint("CASE")
        self._node(anchor, "unknown")
        src = self.rng.choice(self.sanctioned)
        value = round(self.rng.uniform(5, 20), 2)
        self._edge(src, anchor, value)
        ctx = f"Received {value:.2f} ETH directly from synthetic sanctioned address {src}."
        return Case(case_id, anchor, ctx, "freeze", "CHAIN-001", "high", "direct_sanctioned")

    def _plant_indirect_sanctioned(self, case_id: str, hops: int) -> Case:
        anchor = self.minter.mint("CASE")
        self._node(anchor, "unknown")
        src = self.rng.choice(self.sanctioned)
        prev = src
        for _ in range(hops - 1):
            mid = self.minter.mint("HOP")
            self._node(mid, "unknown")
            self._edge(prev, mid, round(self.rng.uniform(5, 20), 2))
            prev = mid
        self._edge(prev, anchor, round(self.rng.uniform(5, 20), 2))
        ctx = (
            f"Sanctioned exposure detected {hops} hops upstream via "
            f"{hops - 1} intermediary address(es) from synthetic sanctioned address {src}."
        )
        return Case(
            case_id, anchor, ctx, "review", "CHAIN-002", "medium", f"indirect_sanctioned_{hops}hop"
        )

    def _plant_mixer(self, case_id: str) -> Case:
        anchor = self.minter.mint("CASE")
        self._node(anchor, "unknown")
        src = self.rng.choice(self.mixers)
        value = round(self.rng.uniform(1, 10), 2)
        self._edge(src, anchor, value)
        ctx = f"Funds traced to synthetic mixer {src} 1 hop upstream, then to this address."
        return Case(case_id, anchor, ctx, "review", "CHAIN-003", "medium", "mixer_1hop")

    def _plant_peel_chain(self, case_id: str) -> Case:
        anchor = self.minter.mint("CASE")
        self._node(anchor, "unknown")
        chain = [self.minter.mint("HOP") for _ in range(PEEL_EDGES)]
        for node in chain:
            self._node(node, "unknown")
        value = round(self.rng.uniform(40, 90), 2)
        for i in range(PEEL_EDGES - 1):
            self._edge(chain[i], chain[i + 1], value)
            value *= PEEL_FORWARD
        self._edge(chain[-1], anchor, value)
        ctx = (
            f"{PEEL_EDGES}-hop peel chain ending at this address; "
            "each hop forwards ~95% of value while peeling off a small amount."
        )
        return Case(case_id, anchor, ctx, "freeze", "CHAIN-004", "high", "peel_chain")

    def _plant_rapid_passthrough(self, case_id: str) -> Case:
        anchor = self.minter.mint("CASE")
        self._node(anchor, "unknown")
        upstream = self.minter.mint("HOP")
        downstream = self.minter.mint("HOP")
        self._node(upstream, "unknown")
        self._node(downstream, "unknown")
        value = round(self.rng.uniform(20, 40), 2)
        self._edge(upstream, anchor, value)
        self._edge(anchor, downstream, round(value * 0.97, 2))
        ctx = (
            f"Address received ~{value:.2f} ETH and forwarded ~{value * 0.97:.2f} ETH onward "
            "with no other activity (pass-through behaviour)."
        )
        return Case(case_id, anchor, ctx, "review", "CHAIN-005", "medium", "rapid_passthrough")

    def _plant_clean(self, case_id: str) -> Case:
        anchor = self.minter.mint("CASE")
        self._node(anchor, "unknown")
        exchange_style = self.rng.random() < 0.4  # noqa: PLR2004
        n_pred = self.rng.randint(1, 2)
        for _ in range(n_pred):
            pred = self.minter.mint("HOP")
            self._node(pred, "exchange" if exchange_style else "unknown")
            self._edge(pred, anchor, round(self.rng.uniform(0.5, 30), 2))
        ctx = (
            "Routine transfer from synthetic exchange-labelled wallet(s); clean provenance "
            "within trace depth."
            if exchange_style
            else "Routine inbound transfer from addresses with clean provenance; no sanctioned, "
            "mixer, or structuring indicators within trace depth."
        )
        return Case(case_id, anchor, ctx, "clear", "", "low", "clean")

    def _plant(self, typology: str, case_id: str) -> Case:
        dispatch: dict[str, Callable[[str], Case]] = {
            "direct_sanctioned": self._plant_direct_sanctioned,
            "indirect_sanctioned_2hop": lambda cid: self._plant_indirect_sanctioned(cid, 2),
            "indirect_sanctioned_3hop": lambda cid: self._plant_indirect_sanctioned(cid, 3),
            "mixer_1hop": self._plant_mixer,
            "peel_chain": self._plant_peel_chain,
            "rapid_passthrough": self._plant_rapid_passthrough,
            "clean": self._plant_clean,
        }
        try:
            return dispatch[typology](case_id)
        except KeyError:
            msg = f"unknown typology {typology!r}"
            raise ValueError(msg) from None

    def _build_cases(self, plan: list[tuple[str, int]], prefix: str) -> list[Case]:
        cases: list[Case] = []
        idx = 1
        for typology, count in plan:
            for _ in range(count):
                case_id = f"{prefix}-{idx:03d}"
                cases.append(self._plant(typology, case_id))
                idx += 1
        return cases

    def _fill_background(self) -> None:
        planted = self.g.number_of_nodes()
        for _ in range(max(0, N_ADDRESSES - planted)):
            a = self.minter.mint("BG")
            self._node(a, "unknown")
            self.bg_nodes.append(a)
        added = 0
        attempts = 0
        max_attempts = N_BG_EDGES * 5
        while added < N_BG_EDGES and attempts < max_attempts:
            attempts += 1
            u, v = self.rng.sample(self.bg_nodes, 2)
            if self.g.has_edge(u, v):
                continue
            self._edge(u, v, self.rng.uniform(0.01, 50))
            added += 1

    def build(self) -> None:
        """Plant entities, derive cases, then fill the random background."""
        self._plant_entities()
        self.eval_cases = self._build_cases(EVAL_PLAN, "d")
        self.calibration_cases = self._build_cases(CALIB_PLAN, "c")
        self._fill_background()

    # -- serialization ------------------------------------------------------
    def _graph_json(self) -> str:
        nodes = sorted(self.g.nodes(data=True), key=lambda x: x[0])
        edges = sorted(self.g.edges(data=True), key=lambda e: (e[0], e[1]))
        data = {
            "directed": True,
            "multigraph": False,
            "nodes": [{"id": n, "label": d["label"]} for n, d in nodes],
            "edges": [{"source": u, "target": v, "value": d["value"]} for u, v, d in edges],
        }
        return json.dumps(data, sort_keys=True, separators=(",", ":")) + "\n"

    def _sanctions_jsonl(self) -> str:
        rows = sorted(self.sanctioned)
        lines = [
            json.dumps(
                {"address": a, "reason": "SYNTHETIC sanctioned entity (test data only)"},
                sort_keys=True,
            )
            for a in rows
        ]
        return "\n".join(lines) + "\n"

    def artifacts(self) -> dict[str, str]:
        """Return the canonical serialized content for every committed artifact."""
        return {
            "tx_graph.json": self._graph_json(),
            "sanctions.jsonl": self._sanctions_jsonl(),
            "cases.jsonl": "\n".join(c.to_json() for c in self.eval_cases) + "\n",
            "calibration.jsonl": "\n".join(c.to_json() for c in self.calibration_cases) + "\n",
        }


def _sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _manifest(artifacts: dict[str, str]) -> str:
    return "\n".join(f"{_sha256(c)}  {name}" for name, c in sorted(artifacts.items())) + "\n"


_PATHS = {
    "tx_graph.json": GRAPH_JSON,
    "sanctions.jsonl": SANCTIONS_JSONL,
    "cases.jsonl": CASES_JSONL,
    "calibration.jsonl": CALIBRATION_JSONL,
}


def generate(seed: int = 42) -> GraphBuilder:
    """Build a fully-planted graph + cases under ``seed``."""
    builder = GraphBuilder(seed)
    builder.build()
    return builder


def write(seed: int = 42) -> None:
    """Generate and write every artifact + the determinism manifest to disk."""
    builder = generate(seed)
    artifacts = builder.artifacts()
    EVALS_DIR.mkdir(parents=True, exist_ok=True)
    for name, content in artifacts.items():
        _PATHS[name].write_text(content)
    MANIFEST.write_text(_manifest(artifacts))
    log.info(
        "generated_synthetic_data",
        addresses=builder.g.number_of_nodes(),
        edges=builder.g.number_of_edges(),
        sanctioned=len(builder.sanctioned),
        eval_cases=len(builder.eval_cases),
        calibration_cases=len(builder.calibration_cases),
    )


def verify(seed: int = 42) -> bool:
    """Regenerate and assert the content hashes match the committed manifest.

    Checks both determinism (regeneration is byte-stable) and integrity (the
    committed files have not drifted from the manifest).
    """
    if not MANIFEST.exists():
        log.error("manifest_missing", path=str(MANIFEST))
        return False
    expected = dict(
        line.split("  ", 1)[::-1] for line in MANIFEST.read_text().splitlines() if line.strip()
    )  # {name: hash}
    regenerated = generate(seed).artifacts()
    ok = True
    for name, content in regenerated.items():
        regen_hash = _sha256(content)
        if expected.get(name) != regen_hash:
            log.error(
                "nondeterministic", artifact=name, expected=expected.get(name), got=regen_hash
            )
            ok = False
            continue
        path = _PATHS[name]
        if not path.exists() or _sha256(path.read_text()) != regen_hash:
            log.error("committed_artifact_drift", artifact=name, path=str(path))
            ok = False
    if ok:
        log.info("verify_ok", artifacts=sorted(regenerated))
    return ok


def main() -> None:
    """CLI: ``generate-graph`` (default) or ``--verify``."""
    parser = argparse.ArgumentParser(description="Generate synthetic tx graph + cases.")
    parser.add_argument("--verify", action="store_true", help="verify determinism + integrity")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.verify:
        sys.exit(0 if verify(args.seed) else 1)
    write(args.seed)


if __name__ == "__main__":
    main()
