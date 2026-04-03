"""Semantic relationship name normalizer using FAISS + LLM."""

import json
import numpy as np
import faiss
from typing import Optional

from cognee.infrastructure.databases.vector.embeddings.EmbeddingEngine import EmbeddingEngine
from cognee.infrastructure.llm.LLMGateway import LLMGateway
from cognee.modules.engine.utils.generate_edge_name import generate_edge_name
from cognee.shared.logging_utils import get_logger

logger = get_logger("RelationshipNormalizer")


class RelationshipNormalizer:
    """Normalizes LLM-generated relationship names to canonical ontology terms.

    Uses FAISS similarity search to find top-k candidates, then LLM to select the best match.
    Results are cached to avoid redundant LLM calls.
    """

    def __init__(
        self,
        canonical_names: dict[str, str],
        index: faiss.IndexFlatIP,
        name_list: list[str],
        embedding_engine: EmbeddingEngine,
        similarity_threshold: float = 0.5,
    ):
        self.canonical_names = canonical_names  # {name: description}
        self.index = index
        self.name_list = name_list  # ordered list matching FAISS index
        self.embedding_engine = embedding_engine
        self.similarity_threshold = similarity_threshold
        self._cache: dict[str, str] = {}

    @classmethod
    async def create(
        cls,
        canonical_path: str,
        embedding_engine: EmbeddingEngine,
        similarity_threshold: float = 0.5,
    ) -> "RelationshipNormalizer":
        """Factory method: load canonical names, embed them, build FAISS index."""
        with open(canonical_path) as f:
            canonical_names = json.load(f)

        name_list = list(canonical_names.keys())
        # Embed using description for richer semantics
        texts_to_embed = [
            f"{name}: {desc}" for name, desc in canonical_names.items()
        ]

        logger.info(f"Embedding {len(texts_to_embed)} canonical relationship names...")
        # Batch embed to avoid API limits
        batch_size = embedding_engine.get_batch_size() or 20
        all_embeddings = []
        for i in range(0, len(texts_to_embed), batch_size):
            batch = texts_to_embed[i : i + batch_size]
            batch_embeddings = await embedding_engine.embed_text(batch)
            all_embeddings.extend(batch_embeddings)
        embeddings_np = np.array(all_embeddings, dtype=np.float32)

        # Normalize for cosine similarity (inner product on normalized vectors)
        faiss.normalize_L2(embeddings_np)

        dim = embeddings_np.shape[1]
        index = faiss.IndexFlatIP(dim)
        index.add(embeddings_np)

        logger.info(f"FAISS index built: {index.ntotal} vectors, dim={dim}")

        return cls(
            canonical_names=canonical_names,
            index=index,
            name_list=name_list,
            embedding_engine=embedding_engine,
            similarity_threshold=similarity_threshold,
        )

    async def normalize(self, raw_name: str, top_k: int = 3) -> str:
        """Normalize a relationship name to a canonical term.

        1. Check cache
        2. Embed raw name
        3. FAISS top-k search
        4. LLM selects best match
        5. Cache and return
        """
        # Normalize basic formatting first
        basic_normalized = generate_edge_name(raw_name)

        # Check cache
        if basic_normalized in self._cache:
            return self._cache[basic_normalized]

        # Embed
        query_text = basic_normalized.replace("_", " ")
        query_embedding = await self.embedding_engine.embed_text([query_text])
        query_np = np.array(query_embedding, dtype=np.float32)
        faiss.normalize_L2(query_np)

        # Search
        distances, indices = self.index.search(query_np, top_k)

        candidates = []
        for i, (dist, idx) in enumerate(zip(distances[0], indices[0])):
            if idx >= 0 and dist >= self.similarity_threshold:
                name = self.name_list[idx]
                desc = self.canonical_names[name]
                candidates.append({"name": name, "description": desc, "score": float(dist)})

        if not candidates:
            logger.info(f"No candidates above threshold for '{raw_name}', keeping as-is")
            self._cache[basic_normalized] = basic_normalized
            return basic_normalized

        # If top candidate is very high confidence, skip LLM
        if candidates[0]["score"] > 0.85:
            result = generate_edge_name(candidates[0]["name"])
            logger.info(f"High-confidence match: '{raw_name}' → '{result}' (score={candidates[0]['score']:.3f})")
            self._cache[basic_normalized] = result
            return result

        # LLM selection
        try:
            result = await self._llm_select(raw_name, candidates)
        except Exception as e:
            logger.warning(f"LLM selection failed for '{raw_name}': {e}, using top candidate")
            result = generate_edge_name(candidates[0]["name"])

        self._cache[basic_normalized] = result
        return result

    async def _llm_select(self, raw_name: str, candidates: list[dict]) -> str:
        """Ask LLM to select the best canonical relationship name."""
        candidates_text = "\n".join(
            [f"{i+1}. {c['name']}: {c['description']} (similarity: {c['score']:.2f})"
             for i, c in enumerate(candidates)]
        )

        prompt = f"""Given the relationship name "{raw_name}" extracted from an SEC filing,
select the most semantically appropriate canonical relationship name from the candidates below.
If none of the candidates are a good match, respond with "NONE".

Candidates:
{candidates_text}

Respond with ONLY the canonical name (e.g., "reportsRevenue") or "NONE"."""

        response = await LLMGateway.acreate_structured_output(
            text_input=prompt,
            system_prompt="You are a financial ontology expert. Select the best matching canonical relationship name.",
            response_model=str,
        )

        response = response.strip().strip('"').strip("'")

        if response == "NONE" or response not in self.canonical_names:
            logger.info(f"LLM chose no match for '{raw_name}', keeping as-is")
            return generate_edge_name(raw_name)

        result = generate_edge_name(response)
        logger.info(f"LLM normalized: '{raw_name}' → '{result}'")
        return result

    async def normalize_batch(self, names: list[str], top_k: int = 3) -> dict[str, str]:
        """Normalize a batch of relationship names. Returns mapping of original → normalized."""
        unique_names = list(set(names))
        mapping = {}
        for name in unique_names:
            mapping[name] = await self.normalize(name, top_k)
        return mapping
