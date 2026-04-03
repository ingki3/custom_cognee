"""Entity Vector Registry — FAISS-based entity name index.

Provides two capabilities:
1. Deduplication at ingestion: find existing entities with similar names
2. Resolution at query time: map query terms to actual graph entity names

Uses FAISS for fast cosine similarity search over entity name embeddings.
The index is built from the graph DB on first use and cached in memory.
"""

import os
import pickle
from typing import List, Optional, Tuple

import faiss
import numpy as np

from cognee.infrastructure.databases.vector.embeddings import get_embedding_engine
from cognee.shared.logging_utils import get_logger

logger = get_logger("EntityRegistry")


class EntityRegistry:
    """FAISS-based entity name vector index."""

    def __init__(self):
        self._index: Optional[faiss.IndexFlatIP] = None  # inner product (cosine on normalized)
        self._names: List[str] = []
        self._embedding_engine = None

    async def _get_embedding_engine(self):
        if self._embedding_engine is None:
            self._embedding_engine = get_embedding_engine()
        return self._embedding_engine

    async def _embed(self, texts: List[str], batch_size: int = 20) -> np.ndarray:
        engine = await self._get_embedding_engine()
        all_vectors = []
        for i in range(0, len(texts), batch_size):
            batch = texts[i : i + batch_size]
            vectors = await engine.embed_text(batch)
            all_vectors.extend(vectors)
        arr = np.array(all_vectors, dtype="float32")
        # L2 normalize for cosine similarity via inner product
        faiss.normalize_L2(arr)
        return arr

    async def build_from_graph(self, graph_engine) -> None:
        """Build FAISS index from all Entity nodes in the graph."""
        result = await graph_engine.query(
            'MATCH (n:Entity) RETURN DISTINCT n.name'
        )
        names = [row[0] for row in result.result_set if row[0]]
        if not names:
            logger.warning("No entities found in graph, registry is empty")
            self._index = faiss.IndexFlatIP(1)
            self._names = []
            return

        vectors = await self._embed(names)
        dim = vectors.shape[1]
        self._index = faiss.IndexFlatIP(dim)
        self._index.add(vectors)
        self._names = names

        logger.info("Entity registry built: %d entities, dim=%d", len(names), dim)

    def is_built(self) -> bool:
        return self._index is not None

    async def search(
        self, query: str, top_k: int = 5, threshold: float = 0.5
    ) -> List[Tuple[str, float]]:
        """Search for similar entity names.

        Returns list of (entity_name, similarity_score) where score >= threshold.
        Similarity is cosine similarity (0-1, higher is better).
        """
        if not self.is_built() or len(self._names) == 0:
            return []

        vec = await self._embed([query])
        scores, indices = self._index.search(vec, min(top_k, len(self._names)))

        results = []
        for score, idx in zip(scores[0], indices[0]):
            if idx < 0:
                continue
            sim = float(score)
            if sim >= threshold:
                results.append((self._names[idx], sim))

        return results

    async def search_batch(
        self, queries: List[str], top_k: int = 5, threshold: float = 0.5
    ) -> List[List[Tuple[str, float]]]:
        """Search for similar entities for multiple queries at once."""
        if not self.is_built() or len(self._names) == 0:
            return [[] for _ in queries]

        vecs = await self._embed(queries)
        scores, indices = self._index.search(vecs, min(top_k, len(self._names)))

        all_results = []
        for q_scores, q_indices in zip(scores, indices):
            results = []
            for score, idx in zip(q_scores, q_indices):
                if idx < 0:
                    continue
                sim = float(score)
                if sim >= threshold:
                    results.append((self._names[idx], sim))
            all_results.append(results)

        return all_results

    async def find_duplicates(
        self, entity_name: str, threshold: float = 0.85
    ) -> Optional[str]:
        """Find existing entity with similar name (for deduplication).

        Returns existing entity name if found above threshold, None otherwise.
        """
        results = await self.search(entity_name, top_k=3, threshold=threshold)
        # Exclude exact match (self)
        for name, sim in results:
            if name.lower() != entity_name.lower():
                return name
        return None
