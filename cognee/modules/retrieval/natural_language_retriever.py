from typing import Any, Optional
from cognee.shared.logging_utils import get_logger
from cognee.infrastructure.databases.graph import get_graph_engine
from cognee.infrastructure.llm.LLMGateway import LLMGateway
from cognee.infrastructure.llm.prompts import render_prompt
from cognee.modules.retrieval.base_retriever import BaseRetriever
from cognee.modules.retrieval.utils.completion import generate_completion
from cognee.infrastructure.databases.graph.graph_db_interface import GraphDBInterface

logger = get_logger("NaturalLanguageRetriever")


class NaturalLanguageRetriever(BaseRetriever):
    """
    Retriever for handling natural language search.

    Public methods include:

    - get_context: Retrieves relevant context using a natural language query converted to
    Cypher.
    - get_completion: Returns a completion based on the query and context.
    """

    def __init__(
        self,
        system_prompt_path: str = "natural_language_retriever_system.txt",
        max_attempts: int = 3,
        session_id: Optional[str] = None,
    ):
        """Initialize retriever with optional custom prompt paths."""
        self.system_prompt_path = system_prompt_path
        self.max_attempts = max_attempts
        self.session_id = session_id

    async def _get_graph_schema(self, graph_engine) -> tuple:
        """Retrieve the node and edge schemas from the graph database."""
        try:
            node_schemas = await graph_engine.query(
                "MATCH (n) RETURN DISTINCT labels(n) AS NodeLabels, count(n) AS cnt"
            )
        except Exception as e:
            logger.warning(f"Failed to get node schema: {e}")
            node_schemas = None

        try:
            edge_schemas = await graph_engine.query(
                "MATCH ()-[r]->() RETURN DISTINCT type(r) AS rel_type, count(r) AS cnt"
            )
        except Exception as e:
            logger.warning(f"Failed to get edge schema: {e}")
            edge_schemas = None

        return node_schemas, edge_schemas

    async def _generate_cypher_query(self, query: str, edge_schemas, previous_attempts=None) -> str:
        """Generate a Cypher query using LLM based on natural language query and schema information."""
        # Format edge schemas for the prompt
        edge_schema_str = "No edge schema available"
        if edge_schemas and hasattr(edge_schemas, "result_set"):
            edge_schema_str = "\n".join(
                [f"- {row[0]} (count: {row[1]})" for row in edge_schemas.result_set]
            )
        elif isinstance(edge_schemas, str):
            edge_schema_str = edge_schemas

        system_prompt = render_prompt(
            self.system_prompt_path,
            context={
                "edge_schemas": edge_schema_str,
                "previous_attempts": previous_attempts or "No attempts yet",
            },
        )

        raw = await LLMGateway.acreate_structured_output(
            text_input=query,
            system_prompt=system_prompt,
            response_model=str,
        )
        # Clean up LLM output: remove markdown fences, semicolons, extra whitespace
        cypher = raw.strip()
        if cypher.startswith("```"):
            cypher = cypher.split("\n", 1)[-1]  # remove first line
        if cypher.endswith("```"):
            cypher = cypher.rsplit("```", 1)[0]
        cypher = cypher.strip().rstrip(";")
        logger.info(f"Generated Cypher: {cypher}")
        return cypher

    async def _execute_cypher_query(self, query: str, graph_engine: GraphDBInterface) -> Any:
        """Execute the natural language query with multiple attempts."""
        _, edge_schemas = await self._get_graph_schema(graph_engine)
        previous_attempts = ""
        cypher_query = ""

        for attempt in range(self.max_attempts):
            logger.info(f"Starting attempt {attempt + 1}/{self.max_attempts} for query generation")
            try:
                cypher_query = await self._generate_cypher_query(
                    query, edge_schemas, previous_attempts
                )

                logger.info(
                    f"Executing generated Cypher query (attempt {attempt + 1}): {cypher_query[:100]}..."
                    if len(cypher_query) > 100
                    else cypher_query
                )
                context = await graph_engine.query(cypher_query)

                # Check if result has data (handle FalkorDB QueryResult)
                has_results = False
                if hasattr(context, "result_set"):
                    has_results = len(context.result_set) > 0
                elif isinstance(context, list):
                    has_results = len(context) > 0
                else:
                    has_results = bool(context)

                if has_results:
                    result_count = len(context.result_set) if hasattr(context, "result_set") else len(context) if isinstance(context, list) else 1
                    logger.info(
                        f"Successfully executed query (attempt {attempt + 1}): returned {result_count} result(s)"
                    )
                    return context

                previous_attempts += f"Query: {cypher_query} -> Result: empty (0 rows)\n"

            except Exception as e:
                previous_attempts += f"Query: {cypher_query if 'cypher_query' in locals() else 'Not generated'} -> Executed with error: {e}\n"
                logger.error(f"Error executing query: {str(e)}")

        logger.warning(
            f"Failed to get results after {self.max_attempts} attempts for query: '{query[:50]}...'"
        )
        return []

    async def get_retrieved_objects(self, query: str) -> Any:
        graph_engine = await get_graph_engine()
        is_empty = await graph_engine.is_empty()

        if is_empty:
            logger.warning("Search attempt on an empty knowledge graph")
            return []

        return await self._execute_cypher_query(query, graph_engine)

    async def get_context_from_objects(self, query: str, retrieved_objects: Any) -> Optional[Any]:
        """Convert Cypher query results into a human-readable context string."""
        if not retrieved_objects:
            return ""

        # Handle FalkorDB QueryResult objects
        if hasattr(retrieved_objects, "result_set"):
            if not retrieved_objects.result_set:
                return ""
            lines = []
            # Include header if available
            if hasattr(retrieved_objects, "header"):
                header = retrieved_objects.header
                for row in retrieved_objects.result_set:
                    parts = []
                    for i, val in enumerate(row):
                        col_name = header[i][1] if i < len(header) else f"col{i}"
                        parts.append(f"{col_name}: {val}")
                    lines.append(", ".join(parts))
            else:
                lines = [str(row) for row in retrieved_objects.result_set]
            return "\n".join(lines)

        if isinstance(retrieved_objects, list):
            return "\n".join([str(row) for row in retrieved_objects])

        return str(retrieved_objects)

    async def get_completion_from_context(
        self, query: str, retrieved_objects: Any, context: Optional[Any] = None
    ) -> Any:
        """Generate an LLM completion from the Cypher query results context."""
        if not context:
            return ["No results found from the knowledge graph query."]

        completion = await generate_completion(
            query=query,
            context=str(context),
            user_prompt_path="context_for_question.txt",
            system_prompt_path="answer_simple_question.txt",
            response_model=str,
        )
        return [completion]
