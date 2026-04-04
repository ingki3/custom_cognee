import asyncio
from typing import Any, Dict, List, Optional, Type, Union

from cognee.infrastructure.engine import DataPoint
from cognee.modules.graph.cognee_graph.CogneeGraphElements import Edge
from cognee.modules.retrieval.utils.validate_queries import validate_retriever_input
from cognee.modules.graph.utils import resolve_edges_to_text
from cognee.modules.graph.utils.convert_node_to_data_point import get_all_subclasses
from cognee.modules.retrieval.base_retriever import BaseRetriever
from cognee.modules.retrieval.utils.brute_force_triplet_search import brute_force_triplet_search
from cognee.modules.retrieval.utils.used_graph_elements import (
    is_edge_list,
    extract_from_edges,
)
from cognee.modules.retrieval.utils.completion import (
    generate_completion,
    generate_completion_batch,
)
from cognee.modules.retrieval.query_analyzer import (
    QueryStrategy,
    QueryAnalysis,
    analyze_query,
)
from cognee.infrastructure.llm.LLMGateway import LLMGateway
from cognee.infrastructure.llm.prompts import render_prompt, read_query_prompt
from cognee.infrastructure.session.get_session_manager import get_session_manager
from cognee.shared.logging_utils import get_logger
from cognee.infrastructure.databases.unified import get_unified_engine
from cognee.context_global_variables import session_user
from cognee.infrastructure.databases.cache.config import CacheConfig
from cognee.modules.retrieval.entity_registry import EntityRegistry

logger = get_logger("GraphCompletionRetriever")


class GraphCompletionRetriever(BaseRetriever):
    """
    Retriever for handling graph-based completion searches.

    This class implements the retrieval pipeline by searching for graph triplets (get_retrieved_objects function),
    resolving those triplets into human-readable text context (get_context_from_objects function), and generating
    LLM completions using the retrieved graph data (get_completion_from_context function).
    """

    # Class-level FAISS entity registry cache (built once, shared across instances)
    _shared_entity_registry: Optional[EntityRegistry] = None

    def __init__(
        self,
        user_prompt_path: str = "graph_context_for_question.txt",
        system_prompt_path: str = "answer_simple_question.txt",
        system_prompt: Optional[str] = None,
        top_k: Optional[int] = 5,
        node_type: Optional[Type] = None,
        node_name: Optional[List[str]] = None,
        wide_search_top_k: Optional[int] = 100,
        triplet_distance_penalty: Optional[float] = 3.5,
        session_id: Optional[str] = None,
        response_model: Type = str,
    ):
        """Initialize retriever with prompt paths and search parameters."""
        self.user_prompt_path = user_prompt_path
        self.system_prompt_path = system_prompt_path
        self.system_prompt = system_prompt
        self.top_k = top_k if top_k is not None else 5
        self.wide_search_top_k = wide_search_top_k
        self.node_type = node_type
        self.node_name = node_name
        self.triplet_distance_penalty = triplet_distance_penalty
        # session_id (Optional[str]): Identifier for managing conversation history.
        self.session_id = session_id
        # response_model (Type): The Pydantic model or type for the expected response.
        self.response_model = response_model

        # Query analysis state — populated by get_completion() before phase 1.
        # Used by each phase to branch behavior based on query type.
        self._query_analysis: Optional[QueryAnalysis] = None
        self._entity_triplets_map: Optional[Dict[str, List[Edge]]] = None
        self._entity_registry: Optional[EntityRegistry] = None
        self._financial_table_context: Optional[str] = None

    def _use_session_cache(self) -> bool:
        """Check if session caching is enabled for the current user."""
        user = session_user.get()
        user_id = getattr(user, "id", None)
        return bool(user_id and CacheConfig().caching)

    @staticmethod
    def _get_vector_index_collections() -> List[str]:
        """Collect vector index collection names from all DataPoint subclasses."""
        collections = []
        for subclass in get_all_subclasses(DataPoint):
            metadata = subclass.model_fields.get("metadata")
            if metadata is None:
                continue
            default = getattr(metadata, "default", None)
            if isinstance(default, dict):
                for field_name in default.get("index_fields", []):
                    collections.append(f"{subclass.__name__}_{field_name}")
        return collections

    async def get_retrieved_objects(
        self, query: Optional[str] = None, query_batch: Optional[List[str]] = None
    ) -> Union[List[Edge], List[List[Edge]]]:
        """
        Performs a brute-force triplet search on the graph and updates access timestamps.
        Automatically analyzes the query to determine the optimal retrieval strategy.
        When COMPARISON strategy is detected, performs per-entity parallel retrieval
        for better coverage of all compared entities.

        Args:
            query (str): The search query to find relevant graph triplets.
            query_batch (str): The batch of search queries to find relevant graph triplets.

        Returns:
            List[Edge]: A list of retrieved Edge objects (triplets).
                       Returns an empty list if the graph is empty or no results are found.
        """

        validate_retriever_input(query, query_batch, self._use_session_cache())

        # Reset state from any previous call and run query analysis
        self._reset_query_state()

        # Optimization: run query analysis and unified engine init in parallel
        if query and not query_batch:
            analysis_task = asyncio.create_task(analyze_query(query))
            engine_task = asyncio.create_task(get_unified_engine())
            self._query_analysis, self._unified_engine = await asyncio.gather(
                analysis_task, engine_task
            )
        else:
            self._unified_engine = await get_unified_engine()

        is_empty = await self._unified_engine.graph.is_empty()

        if is_empty:
            logger.warning("Search attempt on an empty knowledge graph")
            return []

        # COMPARISON strategy: per-entity parallel retrieval
        analysis = self._query_analysis
        if (
            analysis
            and analysis.strategy == QueryStrategy.COMPARISON
            and analysis.entities
        ):
            return await self._retrieve_for_comparison(analysis)

        # DEFAULT strategy: entity-focused sequential pipeline
        # Step 1: Extract entities from query (already done in analyze_query)
        # Step 2: Resolve entity names via FAISS registry (fuzzy match to graph nodes)
        # Step 3: Use resolved names as node_name filter for focused search
        # Step 4: Results go to get_context_from_objects for graph expansion
        if query and not query_batch:
            analysis = self._query_analysis
            query_entities = (
                analysis.entities if analysis and analysis.entities else None
            )

            requires_numeric = analysis.requires_numeric if analysis else False

            if requires_numeric and query_entities:
                # Numeric query: FAISS for entity name matching only, then FinancialTable
                resolved_entities = await self._resolve_entity_names(query_entities, query)
                ft_entities = resolved_entities or query_entities
                ft_context = await self._fetch_financial_context(ft_entities)
                if ft_context:
                    self._financial_table_context = ft_context
                    logger.info(
                        "Numeric query: fetched FinancialTable for %s",
                        ft_entities,
                    )

                triplets = await self.get_triplets(
                    query, None,
                    node_name_filter=ft_entities,
                    exclude_structural=True,
                )

                if len(triplets) == 0:
                    triplets = await self.get_triplets(
                        query, None, exclude_structural=True
                    )
            else:
                # Non-numeric query: full FAISS resolution + graph search
                resolved_entities = await self._resolve_entity_names(query_entities, query)

                if resolved_entities:
                    triplets = await self.get_triplets(
                        query, None,
                        node_name_filter=resolved_entities,
                        exclude_structural=True,
                    )

                    if len(triplets) == 0:
                        triplets = await self.get_triplets(
                            query, None, exclude_structural=True
                        )
                else:
                    triplets = await self.get_triplets(query, None, structural_edge_penalty=0.5)
                    if len(triplets) == 0:
                        triplets = await self.get_triplets(
                            query, None, structural_edge_penalty=0.0
                    )
        else:
            triplets = await self.get_triplets(query, query_batch)

        if query_batch and all(len(batched_triplets) == 0 for batched_triplets in triplets):
            logger.warning("Empty context was provided to the completion")
            return []

        if len(triplets) == 0:
            logger.warning("Empty context was provided to the completion")
            return []

        return triplets

    async def _retrieve_for_comparison(self, analysis: QueryAnalysis) -> List[Edge]:
        """Per-entity parallel retrieval for comparison queries."""
        # Resolve entity names via FAISS for better matching
        resolved = await self._resolve_entity_names(analysis.entities, " ".join(analysis.entities))
        search_entities = resolved if resolved else analysis.entities

        # Numeric comparison: fetch FinancialTable data
        if analysis.requires_numeric:
            ft_context = await self._fetch_financial_context(search_entities)
            if ft_context:
                self._financial_table_context = ft_context
                logger.info(
                    "Numeric comparison: fetched FinancialTable for %s",
                    search_entities,
                )

        triplets_batch = await self.get_triplets(query_batch=search_entities)

        self._entity_triplets_map = {}
        all_triplets = []
        for entity, triplets in zip(search_entities, triplets_batch):
            self._entity_triplets_map[entity] = triplets
            all_triplets.extend(triplets)

        if not all_triplets:
            logger.warning("No triplets found for any compared entity")
            return []

        return all_triplets

    async def _resolve_entity_names(
        self,
        query_entities: Optional[List[str]],
        query: str,
    ) -> Optional[List[str]]:
        """Resolve query entity names to actual graph node names via FAISS.

        Takes entity names extracted from the query (which may not match graph
        node names exactly) and finds the closest matching entity names that
        actually exist in the graph.

        Args:
            query_entities: Entity names from analyze_query (may be None).
            query: The original query text.

        Returns:
            List of resolved entity names from the graph, or None if no matches.
        """
        # Build registry once per dataset context (class-level cache)
        if (
            GraphCompletionRetriever._shared_entity_registry is None
            or not GraphCompletionRetriever._shared_entity_registry.is_built()
        ):
            GraphCompletionRetriever._shared_entity_registry = EntityRegistry()
            unified_engine = getattr(self, "_unified_engine", None)
            if unified_engine is None:
                unified_engine = await get_unified_engine()
            await GraphCompletionRetriever._shared_entity_registry.build_from_graph(
                unified_engine.graph
            )

        # Search with both explicit entities and the query itself
        search_texts = []
        if query_entities:
            search_texts.extend(query_entities)
        search_texts.append(query)

        results = await GraphCompletionRetriever._shared_entity_registry.search_batch(
            search_texts, top_k=5, threshold=0.45
        )

        # Collect unique entity names
        resolved = set()
        for matches in results:
            for name, sim in matches:
                resolved.add(name)

        if resolved:
            logger.info(
                "Entity resolution: %s → %s",
                query_entities,
                list(resolved),
            )
            return list(resolved)

        return None

    async def resolve_edges_to_text(self, retrieved_edges: list) -> str:
        """
        Converts retrieved graph edges into a human-readable string format.

        Parameters:
        -----------

            - retrieved_edges (list): A list of edges retrieved from the graph.

        Returns:
        --------

            - str: A formatted string representation of the nodes and their connections.
        """
        return await resolve_edges_to_text(retrieved_edges)

    async def get_triplets(
        self,
        query: Optional[str] = None,
        query_batch: Optional[List[str]] = None,
        structural_edge_penalty: Optional[float] = None,
        node_name_filter: Optional[List[str]] = None,
        exclude_structural: bool = False,
    ) -> Union[List[Edge], List[List[Edge]]]:
        """
        Retrieves relevant graph triplets based on a query string.

        Parameters:
        -----------

            - query (str): The query string used to search for relevant triplets in the graph.
            - structural_edge_penalty: Override for structural edge penalty (None = class default).
            - node_name_filter: Entity names to filter graph projection to their neighborhoods.
            - exclude_structural: If True, completely exclude structural edges from results.

        Returns:
        --------

            - list: A list of found triplets that match the query.
        """
        collections = self._get_vector_index_collections()
        unified_engine = getattr(self, "_unified_engine", None)
        return await brute_force_triplet_search(
            query,
            query_batch,
            top_k=self.top_k,
            collections=collections or None,
            node_type=self.node_type,
            node_name=node_name_filter or self.node_name,
            wide_search_top_k=self.wide_search_top_k,
            triplet_distance_penalty=self.triplet_distance_penalty,
            unified_engine=unified_engine,
            structural_edge_penalty=structural_edge_penalty,
            exclude_structural=exclude_structural,
        )

    async def get_context_from_objects(
        self,
        query: Optional[str] = None,
        query_batch: Optional[List[str]] = None,
        retrieved_objects=None,
    ) -> Union[str, List[str]]:
        """
        Transforms raw retrieved graph triplets into a textual context string.
        When COMPARISON strategy is active, formats context as per-entity sections.

        Args:
            query (str): The original search query.
            query_batch (List[str]): The batch of original search queries.
            retrieved_objects (List[Edge]): The raw triplets returned from the search.
                                            Output of the get_retrieved_objects method.

        Returns:
            str: A string representing the resolved graph context.
                 Returns an empty list (as string) if no triplets are provided.

        Note: To avoid duplicate retrievals, ensure that retrieved_objects
              are provided from get_retrieved_objects method call.
        """

        # COMPARISON strategy: per-entity structured context
        if self._entity_triplets_map is not None:
            return await self._build_comparison_context(query)

        triplets = retrieved_objects

        if query_batch:
            # Check if all triplets are empty, in case of batch queries
            if not triplets or all(len(batched_triplets) == 0 for batched_triplets in triplets):
                logger.warning("Empty context was provided to the completion")
                return ["" for _ in query_batch]

            return await asyncio.gather(
                *[self.resolve_edges_to_text(batched_triplets) for batched_triplets in triplets]
            )

        if not triplets:
            logger.warning("Empty context was provided to the completion")
            return ""

        base_context = await self.resolve_edges_to_text(triplets)

        # Add FinancialTable data if numeric query
        ft_context = getattr(self, "_financial_table_context", None)
        if ft_context:
            base_context += "\n\nFinancial data:\n" + ft_context

        # Graph expansion: extract Entity names from initial triplets,
        # then fetch their neighbor triplets from the graph to enrich context.
        # Skip expansion for numeric/financial queries where FinancialTable data suffices.
        requires_numeric = (
            self._query_analysis.requires_numeric if self._query_analysis else False
        )
        if not requires_numeric:
            expanded = await self._expand_context_from_graph(triplets, query=query)
            if expanded:
                return base_context + "\n\nAdditional related knowledge:\n" + expanded

        return base_context

    async def _build_comparison_context(self, query: Optional[str]) -> str:
        """Build structured per-entity context for comparison queries."""
        entity_names = list(self._entity_triplets_map.keys())
        entity_triplets_list = list(self._entity_triplets_map.values())

        resolved_texts = await asyncio.gather(
            *[self.resolve_edges_to_text(triplets) for triplets in entity_triplets_list]
        )

        entity_contexts = dict(zip(entity_names, resolved_texts))
        analysis = self._query_analysis
        comparison_aspects = analysis.comparison_aspects if analysis else None

        context = render_prompt(
            "comparison_context_for_question.txt",
            {
                "question": query,
                "entity_contexts": entity_contexts,
                "comparison_aspects": comparison_aspects,
            },
        )

        # Add FinancialTable data if numeric comparison
        ft_context = getattr(self, "_financial_table_context", None)
        if ft_context:
            context += "\n\nFinancial data:\n" + ft_context

        return context

    async def _fetch_financial_context(self, entity_names: List[str]) -> str:
        """Fetch FinancialTable descriptions for resolved entities.

        Called only when requires_numeric=True. Returns all FinancialTable
        edge descriptions for the given entities as context text.
        """
        unified_engine = getattr(self, "_unified_engine", None)
        if unified_engine is None:
            unified_engine = await get_unified_engine()
        graph_engine = unified_engine.graph

        lines = []
        for name in entity_names:
            safe_name = name.replace('"', "").replace("'", "")
            try:
                result = await graph_engine.query(
                    f'MATCH (c:Entity)-[r:has_financial_data]->(t:FinancialTable) '
                    f'WHERE c.name = "{safe_name}" '
                    f'RETURN c.name, t.name, r.description'
                )
                for row in result.result_set:
                    desc = row[2] or ""
                    if desc:
                        lines.append(f"[{row[0]}] {row[1]}: {desc}")
            except Exception as e:
                logger.warning("FinancialTable query failed for '%s': %s", name, e)

        return "\n".join(lines) if lines else ""

    async def _expand_context_from_graph(
        self, triplets: List[Edge], query: Optional[str] = None
    ) -> str:
        """Expand context by fetching neighbor triplets and filtering by relevance.

        1. Collect Entity names from initial triplets
        2. Query graph for their Entity↔Entity neighbors
        3. Embed the query and each candidate's description
        4. Keep only candidates with cosine similarity above threshold

        This avoids flooding the context with unrelated neighbor triplets.
        """
        from cognee.infrastructure.databases.vector.embeddings import get_embedding_engine
        import numpy as np

        # Collect unique entity names from initial triplets
        entity_names = set()
        for edge in triplets:
            for node in (edge.node1, edge.node2):
                attrs = node.attributes if hasattr(node, "attributes") else {}
                node_type = attrs.get("type", "")
                name = attrs.get("name")
                if name and node_type == "Entity":
                    entity_names.add(name)

        if not entity_names:
            return ""

        # Query graph for Entity↔Entity edges involving these entities
        unified_engine = getattr(self, "_unified_engine", None)
        if unified_engine is None:
            unified_engine = await get_unified_engine()
        graph_engine = unified_engine.graph

        candidates = []
        seen = set()

        for name in entity_names:
            safe_name = name.replace('"', "").replace("'", "")
            try:
                # Entity↔Entity relationships
                result = await graph_engine.query(
                    f'MATCH (a:Entity)-[r]->(b:Entity) '
                    f'WHERE a.name = "{safe_name}" OR b.name = "{safe_name}" '
                    f'RETURN a.name, r.relationship_name, r.description, b.name'
                )
                for row in result.result_set:
                    key = (row[0], row[1], row[3])
                    if key not in seen:
                        seen.add(key)
                        desc = row[2] or ""
                        text = f"{row[0]} {row[1]} {row[3]}: {desc}"
                        candidates.append({
                            "source": row[0],
                            "rel": row[1],
                            "desc": desc,
                            "target": row[3],
                            "text": text,
                        })

                # Entity→FinancialTable relationships
                result2 = await graph_engine.query(
                    f'MATCH (a:Entity)-[r]->(b:FinancialTable) '
                    f'WHERE a.name = "{safe_name}" '
                    f'RETURN a.name, r.relationship_name, r.description, b.name'
                )
                for row in result2.result_set:
                    key = (row[0], row[1], row[3])
                    if key not in seen:
                        seen.add(key)
                        desc = row[2] or ""
                        text = f"{row[0]} {row[1]} {row[3]}: {desc}"
                        candidates.append({
                            "source": row[0],
                            "rel": row[1],
                            "desc": desc,
                            "target": row[3],
                            "text": text,
                        })
            except Exception as e:
                logger.warning("Graph expansion query failed for '%s': %s", name, e)

        if not candidates or not query:
            return ""

        # Embed query and candidate texts, filter by cosine similarity
        embedding_engine = get_embedding_engine()
        texts_to_embed = [query] + [c["text"] for c in candidates]
        embeddings = await embedding_engine.embed_text(texts_to_embed)

        query_vec = np.array(embeddings[0])
        query_norm = np.linalg.norm(query_vec)
        if query_norm == 0:
            return ""

        SIMILARITY_THRESHOLD = 0.3
        relevant = []
        for i, candidate in enumerate(candidates):
            cand_vec = np.array(embeddings[i + 1])
            cand_norm = np.linalg.norm(cand_vec)
            if cand_norm == 0:
                continue
            similarity = float(np.dot(query_vec, cand_vec) / (query_norm * cand_norm))
            if similarity >= SIMILARITY_THRESHOLD:
                relevant.append((similarity, candidate))

        if not relevant:
            return ""

        # Sort by relevance, take top results
        relevant.sort(key=lambda x: x[0], reverse=True)
        top_relevant = relevant[:10]

        lines = []
        for sim, c in top_relevant:
            lines.append(f"({c['source']}) --[{c['rel']}]--> ({c['target']}): {c['desc']}")

        logger.info(
            "Graph expansion: %d candidates → %d relevant (threshold=%.1f) from %d entities",
            len(candidates),
            len(lines),
            SIMILARITY_THRESHOLD,
            len(entity_names),
        )
        return "\n".join(lines)

    def _extract_context_object_ids(self, retrieved_objects: Any) -> Optional[Dict[str, List[str]]]:
        """Extract node_ids and edge_ids from list of Edge. Only used for single-query session path."""
        if not isinstance(retrieved_objects, list) or not retrieved_objects:
            return None
        if not is_edge_list(retrieved_objects):
            return None
        return extract_from_edges(retrieved_objects)

    def _completion_kwargs(self, context: str) -> dict:
        """Common kwargs for completion calls (no session)."""
        return {
            "context": context,
            "user_prompt_path": self.user_prompt_path,
            "system_prompt_path": self.system_prompt_path,
            "system_prompt": self.system_prompt,
            "response_model": self.response_model,
        }

    async def _generate_completion_without_session(
        self,
        query: Optional[str],
        query_batch: Optional[List[str]],
        context: str,
    ) -> List[Any]:
        """Generate completion(s) without session; returns list of completions."""
        kwargs = self._completion_kwargs(context)
        if query_batch:
            return await generate_completion_batch(query_batch=query_batch, **kwargs)
        completion = await generate_completion(query=query, **kwargs)
        return [completion]

    async def get_completion_from_context(
        self,
        query: Optional[str] = None,
        query_batch: Optional[List[str]] = None,
        retrieved_objects: Optional[List[Edge]] = None,
        context: str = None,
    ) -> List[Any]:
        """
        Generates an LLM response based on the query, context, and conversation history.
        When COMPARISON strategy is active, uses comparison-specific system prompt and
        calls LLMGateway directly (context is already a fully rendered user prompt).

        Args:
            query (str): The user's question or prompt.
            query_batch (List[str]): The batch of user queries.
            retrieved_objects (Optional[List[Edge]]): Raw triplets used for interaction mapping.
                                                     Output of get_retrieved_objects method.
            context (str): The text-resolved graph context.
                           Output of the get_context_from_objects method.

        Returns:
            List[Any]: A list containing the generated response (completion).

        Note: To avoid duplicate retrievals, ensure that retrieved_objects and context
              are provided from previous method calls.
        """
        # COMPARISON strategy: context is already a rendered prompt with entity sections,
        # so we call LLMGateway directly with the comparison system prompt.
        if self._entity_triplets_map is not None:
            system_prompt = (
                self.system_prompt
                if self.system_prompt
                else read_query_prompt("answer_comparison_question.txt")
            )
            completion = await LLMGateway.acreate_structured_output(
                text_input=context,
                system_prompt=system_prompt,
                response_model=self.response_model,
            )
            return [completion]

        # DEFAULT strategy
        use_session = self._use_session_cache() and not query_batch
        if use_session:
            sm = get_session_manager()
            used_graph_element_ids = self._extract_context_object_ids(retrieved_objects)
            completion = await sm.generate_completion_with_session(
                session_id=self.session_id,
                query=query,
                context=context,
                user_prompt_path=self.user_prompt_path,
                system_prompt_path=self.system_prompt_path,
                system_prompt=self.system_prompt,
                response_model=self.response_model,
                summarize_context=False,
                used_graph_element_ids=used_graph_element_ids,
            )
            return [completion]
        return await self._generate_completion_without_session(query, query_batch, context)

    def _reset_query_state(self):
        """Reset per-query analysis state before each get_completion call."""
        self._query_analysis = None
        self._entity_triplets_map = None
        self._financial_table_context = None

    async def get_completion(
        self, query: Optional[str] = None, query_batch: Optional[List[str]] = None
    ) -> List[Any]:
        """
        Generates a final output or answer based on the query and retrieved context.

        Runs query analysis before the 3-phase pipeline to determine the optimal
        retrieval strategy (e.g., COMPARISON for multi-entity queries). The analysis
        result is stored in self._query_analysis and consulted by each phase.

        Args:
            query (str): The original user query.
            query_batch (List[str]): The batch of user queries.

        Returns:
            List[Any]: A list containing the generated completions or response objects.
        """
        validate_retriever_input(query, query_batch)

        # Query analysis is performed inside get_retrieved_objects()
        retrieved_objects = await self.get_retrieved_objects(query=query, query_batch=query_batch)
        context = await self.get_context_from_objects(
            query=query, query_batch=query_batch, retrieved_objects=retrieved_objects
        )
        completion = await self.get_completion_from_context(
            query=query,
            query_batch=query_batch,
            retrieved_objects=retrieved_objects,
            context=context,
        )

        return completion
