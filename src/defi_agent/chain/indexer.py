"""Rulebook vector index over Qdrant.

The embedder is injected: ``VoyageEmbedder`` on the live path, ``FakeEmbedder``
(deterministic, offline) in tests. Qdrant runs in-memory in tests and on-disk for
the dev ``make index`` target, so neither tests nor CI need a Qdrant daemon.
"""

from __future__ import annotations

import hashlib
from typing import TYPE_CHECKING, Protocol

import numpy as np
from qdrant_client import QdrantClient
from qdrant_client.models import Distance, PointStruct, VectorParams

from defi_agent.chain.typology import Rule, load_rulebook
from defi_agent.logging import get_logger

if TYPE_CHECKING:
    from defi_agent.state import FiredHeuristic

log = get_logger(__name__)

DEFAULT_TOP_K = 5
CLEAN_QUERY = "clean provenance baseline no sanctioned mixer or structuring indicators"


class Embedder(Protocol):
    """Minimal embedding interface."""

    @property
    def dim(self) -> int: ...

    def embed(self, texts: list[str]) -> list[list[float]]: ...


class FakeEmbedder:
    """Deterministic offline embedder (hash-seeded unit vectors). For tests."""

    def __init__(self, dim: int = 256) -> None:
        self._dim = dim

    @property
    def dim(self) -> int:
        return self._dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def _vec(self, text: str) -> list[float]:
        seed = int.from_bytes(hashlib.sha256(text.encode("utf-8")).digest()[:8], "big")
        rng = np.random.default_rng(seed)
        vec = rng.standard_normal(self._dim)
        vec /= np.linalg.norm(vec) + 1e-9
        return [float(x) for x in vec]


class VoyageEmbedder:
    """Voyage embeddings (live path only; requires an API key)."""

    def __init__(self, api_key: str, model: str = "voyage-3-large", dim: int = 256) -> None:
        import voyageai

        self._client = voyageai.Client(api_key=api_key)  # type: ignore[attr-defined]
        self._model = model
        self._dim = dim

    @property
    def dim(self) -> int:
        return self._dim

    def embed(self, texts: list[str]) -> list[list[float]]:
        result = self._client.embed(texts, model=self._model, output_dimension=self._dim)
        return [[float(x) for x in vec] for vec in result.embeddings]


class RulebookIndexer:
    """Index and retrieve rulebook clauses for the determination step."""

    def __init__(self, embedder: Embedder, client: QdrantClient, collection: str) -> None:
        self._embedder = embedder
        self._client = client
        self._collection = collection

    @classmethod
    def in_memory(cls, embedder: Embedder, collection: str = "defi_rulebook") -> RulebookIndexer:
        return cls(embedder, QdrantClient(location=":memory:"), collection)

    def build(self, rules: list[Rule] | None = None) -> int:
        """(Re)create the collection and upsert every rule clause. Returns count."""
        catalogue = rules if rules is not None else list(load_rulebook().values())
        if self._client.collection_exists(self._collection):
            self._client.delete_collection(self._collection)
        self._client.create_collection(
            self._collection,
            vectors_config=VectorParams(size=self._embedder.dim, distance=Distance.COSINE),
        )
        vectors = self._embedder.embed([r.clause for r in catalogue])
        points = [
            PointStruct(id=i, vector=vec, payload=rule.model_dump())
            for i, (rule, vec) in enumerate(zip(catalogue, vectors, strict=True))
        ]
        self._client.upsert(self._collection, points=points)
        log.info("rulebook_indexed", collection=self._collection, rules=len(points))
        return len(points)

    def search(self, query: str, top_k: int = DEFAULT_TOP_K) -> list[Rule]:
        """Return the ``top_k`` most relevant rules to ``query``."""
        vector = self._embedder.embed([query])[0]
        response = self._client.query_points(
            self._collection, query=vector, limit=top_k, with_payload=True
        )
        return [Rule.model_validate(point.payload) for point in response.points]

    def relevant_rules(self, fired: list[FiredHeuristic], top_k: int = DEFAULT_TOP_K) -> list[Rule]:
        """Rules to present to the determination: the fired rules first (so their
        clauses are always cited), unioned with semantically-retrieved neighbours.
        """
        rulebook = load_rulebook()
        fired_rules = [rulebook[f.rule_id] for f in fired if f.rule_id in rulebook]
        query = " ".join(f"{f.category} {f.detail}" for f in fired) or CLEAN_QUERY
        retrieved = self.search(query, top_k)
        seen: set[str] = set()
        out: list[Rule] = []
        for rule in [*fired_rules, *retrieved]:
            if rule.rule_id not in seen:
                seen.add(rule.rule_id)
                out.append(rule)
        return out


def main() -> None:  # pragma: no cover
    """Build the rulebook index on disk (dev target)."""
    from defi_agent.config import get_settings

    settings = get_settings()
    embedder: Embedder = (
        VoyageEmbedder(settings.voyage_api_key, settings.voyage_model, settings.voyage_dim)
        if settings.voyage_api_key
        else FakeEmbedder(settings.voyage_dim)
    )
    path = settings.qdrant_path or "./qdrant_storage"
    indexer = RulebookIndexer(embedder, QdrantClient(path=path), settings.qdrant_collection)
    count = indexer.build()
    log.info("index_built", rules=count, path=path)


if __name__ == "__main__":  # pragma: no cover
    main()
