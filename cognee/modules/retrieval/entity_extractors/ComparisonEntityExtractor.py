from typing import List, Optional

from pydantic import BaseModel

from cognee.infrastructure.llm.LLMGateway import LLMGateway
from cognee.infrastructure.llm.prompts import read_query_prompt
from cognee.shared.logging_utils import get_logger

logger = get_logger("ComparisonEntityExtractor")


class ComparisonEntities(BaseModel):
    """Entities extracted from a comparison query."""

    entities: List[str]
    comparison_aspects: Optional[List[str]] = None
    is_comparison_query: bool = True


async def extract_comparison_entities(query: str) -> ComparisonEntities:
    """Extract entities and comparison aspects from a comparison query using LLM.

    Args:
        query: The user's comparison query.

    Returns:
        ComparisonEntities with extracted entity names, aspects, and whether
        the query is truly a comparison.
    """
    system_prompt = read_query_prompt("extract_comparison_entities.txt")

    result = await LLMGateway.acreate_structured_output(
        text_input=query,
        system_prompt=system_prompt,
        response_model=ComparisonEntities,
    )

    if len(result.entities) < 2:
        result.is_comparison_query = False

    return result
