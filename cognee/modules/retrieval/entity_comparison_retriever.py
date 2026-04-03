import asyncio
from typing import Any, Dict, List, Optional, Type, Union

from cognee.modules.graph.cognee_graph.CogneeGraphElements import Edge
from cognee.modules.retrieval.utils.validate_queries import validate_retriever_input
from cognee.modules.retrieval.graph_completion_retriever import GraphCompletionRetriever
from cognee.modules.retrieval.entity_extractors.ComparisonEntityExtractor import (
    extract_comparison_entities,
    ComparisonEntities,
)
from cognee.infrastructure.llm.LLMGateway import LLMGateway
from cognee.infrastructure.llm.prompts import render_prompt, read_query_prompt
from cognee.infrastructure.databases.unified import get_unified_engine
from cognee.shared.logging_utils import get_logger

logger = get_logger("EntityComparisonRetriever")


class EntityComparisonRetriever(GraphCompletionRetriever):
    """Retriever optimized for entity comparison queries.

    Detects comparison queries, extracts entity names, performs per-entity
    parallel retrieval, and formats context for side-by-side comparison.
    Falls back to standard GraphCompletionRetriever for non-comparison queries.
    """

    def __init__(
        self,
        user_prompt_path: str = "comparison_context_for_question.txt",
        system_prompt_path: str = "answer_comparison_question.txt",
        system_prompt: Optional[str] = None,
        top_k: Optional[int] = 5,
        node_type: Optional[Type] = None,
        node_name: Optional[List[str]] = None,
        wide_search_top_k: Optional[int] = 100,
        triplet_distance_penalty: Optional[float] = 3.5,
        session_id: Optional[str] = None,
        response_model: Type = str,
    ):
        super().__init__(
            user_prompt_path=user_prompt_path,
            system_prompt_path=system_prompt_path,
            system_prompt=system_prompt,
            top_k=top_k,
            node_type=node_type,
            node_name=node_name,
            wide_search_top_k=wide_search_top_k,
            triplet_distance_penalty=triplet_distance_penalty,
            session_id=session_id,
            response_model=response_model,
        )
        self._entity_triplets_map: Optional[Dict[str, List[Edge]]] = None
        self._extracted_entities: Optional[ComparisonEntities] = None

    async def get_retrieved_objects(
        self, query: Optional[str] = None, query_batch: Optional[List[str]] = None
    ) -> Union[List[Edge], List[List[Edge]]]:
        """Extract entities from query and perform per-entity parallel retrieval.

        Falls back to standard retrieval if the query is not a comparison.
        """
        validate_retriever_input(query, query_batch, self._use_session_cache())

        if query_batch:
            return await super().get_retrieved_objects(query_batch=query_batch)

        extracted = await extract_comparison_entities(query)

        if not extracted.is_comparison_query:
            logger.info("Query is not a comparison, falling back to standard retrieval")
            return await super().get_retrieved_objects(query=query)

        self._extracted_entities = extracted
        logger.info(
            "Comparison query detected: entities=%s, aspects=%s",
            extracted.entities,
            extracted.comparison_aspects,
        )

        self._unified_engine = await get_unified_engine()
        is_empty = await self._unified_engine.graph.is_empty()
        if is_empty:
            logger.warning("Search attempt on an empty knowledge graph")
            return []

        triplets_batch = await self.get_triplets(query_batch=extracted.entities)

        self._entity_triplets_map = {}
        all_triplets = []
        for entity, triplets in zip(extracted.entities, triplets_batch):
            self._entity_triplets_map[entity] = triplets
            all_triplets.extend(triplets)

        if not all_triplets:
            logger.warning("No triplets found for any compared entity")
            return []

        return all_triplets

    async def get_context_from_objects(
        self,
        query: Optional[str] = None,
        query_batch: Optional[List[str]] = None,
        retrieved_objects=None,
    ) -> Union[str, List[str]]:
        """Format per-entity contexts into a structured comparison context.

        Uses render_prompt with entity_contexts dict so each entity's graph data
        appears in its own section. The rendered string is passed directly to
        the LLM in get_completion_from_context (bypassing generate_completion's
        re-rendering which would lose the entity_contexts variable).
        """
        if self._entity_triplets_map is None:
            return await super().get_context_from_objects(
                query=query, query_batch=query_batch, retrieved_objects=retrieved_objects
            )

        entity_names = list(self._entity_triplets_map.keys())
        entity_triplets_list = list(self._entity_triplets_map.values())

        resolved_texts = await asyncio.gather(
            *[self.resolve_edges_to_text(triplets) for triplets in entity_triplets_list]
        )

        entity_contexts = dict(zip(entity_names, resolved_texts))

        comparison_aspects = (
            self._extracted_entities.comparison_aspects if self._extracted_entities else None
        )

        context = render_prompt(
            self.user_prompt_path,
            {
                "question": query,
                "entity_contexts": entity_contexts,
                "comparison_aspects": comparison_aspects,
            },
        )

        return context

    async def get_completion_from_context(
        self,
        query: Optional[str] = None,
        query_batch: Optional[List[str]] = None,
        retrieved_objects: Optional[List[Edge]] = None,
        context: str = None,
    ) -> List[Any]:
        """Generate comparison completion using comparison-specific prompts.

        Calls LLMGateway directly instead of generate_completion because
        generate_completion re-renders the user prompt with only {question, context},
        losing our structured entity_contexts template. Here, `context` is already
        the fully rendered user prompt from get_context_from_objects.
        """
        if self._entity_triplets_map is None:
            return await super().get_completion_from_context(
                query=query,
                query_batch=query_batch,
                retrieved_objects=retrieved_objects,
                context=context,
            )

        system_prompt = (
            self.system_prompt
            if self.system_prompt
            else read_query_prompt(self.system_prompt_path)
        )

        completion = await LLMGateway.acreate_structured_output(
            text_input=context,
            system_prompt=system_prompt,
            response_model=self.response_model,
        )

        return [completion]
