"""Query analyzer for GraphCompletionRetriever.

Analyzes a query before retrieval to determine the optimal strategy.
Designed to be extensible — new query types can be added by extending
the QueryStrategy enum and the QueryAnalysis model.
"""

from enum import Enum
from typing import List, Optional

from pydantic import BaseModel, Field

from cognee.infrastructure.llm.LLMGateway import LLMGateway
from cognee.infrastructure.llm.prompts import read_query_prompt
from cognee.shared.logging_utils import get_logger

logger = get_logger("QueryAnalyzer")


class QueryStrategy(str, Enum):
    """Strategy to use for retrieval. Extend this enum for new query types."""

    DEFAULT = "DEFAULT"
    COMPARISON = "COMPARISON"


class QueryAnalysis(BaseModel):
    """Result of query analysis. The LLM populates this to guide retrieval."""

    strategy: QueryStrategy = Field(
        description="The retrieval strategy to use. "
        "COMPARISON: query compares 2+ entities side by side. "
        "DEFAULT: all other queries.",
    )
    entities: Optional[List[str]] = Field(
        default=None,
        description="Key entity names mentioned in the query. "
        "Always extract these regardless of strategy.",
    )
    comparison_aspects: Optional[List[str]] = Field(
        default=None,
        description="Specific aspects to compare (e.g., revenue, market share). "
        "Only set when strategy is COMPARISON.",
    )
    requires_numeric: bool = Field(
        default=False,
        description="True if the query asks for specific financial numbers, metrics, "
        "or quantitative data (revenue, profit, assets, shares, ratios, etc.). "
        "False if the query asks for qualitative information (strategy, plans, issues, events).",
    )


async def analyze_query(query: str) -> QueryAnalysis:
    """Analyze a query to determine the optimal retrieval strategy.

    Uses a single LLM call to classify the query type and extract
    relevant metadata (entities, aspects) in one shot.
    """
    system_prompt = read_query_prompt("analyze_query.txt")

    result = await LLMGateway.acreate_structured_output(
        text_input=query,
        system_prompt=system_prompt,
        response_model=QueryAnalysis,
    )

    # Validate: COMPARISON requires at least 2 entities
    if result.strategy == QueryStrategy.COMPARISON:
        if not result.entities or len(result.entities) < 2:
            logger.info(
                "Query classified as COMPARISON but fewer than 2 entities found, "
                "falling back to DEFAULT"
            )
            result.strategy = QueryStrategy.DEFAULT

    logger.info(
        "Query analysis: strategy=%s, entities=%s, aspects=%s",
        result.strategy,
        result.entities,
        result.comparison_aspects,
    )

    return result
