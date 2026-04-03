"""Tests for query analysis and comparison strategy in GraphCompletionRetriever."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from cognee.modules.retrieval.query_analyzer import (
    QueryStrategy,
    QueryAnalysis,
    analyze_query,
)
from cognee.modules.retrieval.graph_completion_retriever import GraphCompletionRetriever


class TestQueryAnalysis:
    """Tests for the QueryAnalysis model."""

    def test_default_strategy(self):
        analysis = QueryAnalysis(strategy=QueryStrategy.DEFAULT)
        assert analysis.strategy == QueryStrategy.DEFAULT
        assert analysis.entities is None

    def test_comparison_strategy(self):
        analysis = QueryAnalysis(
            strategy=QueryStrategy.COMPARISON,
            entities=["Samsung", "LG"],
            comparison_aspects=["revenue"],
        )
        assert analysis.strategy == QueryStrategy.COMPARISON
        assert len(analysis.entities) == 2

    def test_three_entities(self):
        analysis = QueryAnalysis(
            strategy=QueryStrategy.COMPARISON,
            entities=["Apple", "Google", "Microsoft"],
        )
        assert len(analysis.entities) == 3


class TestAnalyzeQuery:
    """Tests for the analyze_query function."""

    @pytest.mark.asyncio
    async def test_comparison_query(self):
        mock_result = QueryAnalysis(
            strategy=QueryStrategy.COMPARISON,
            entities=["Apple", "Microsoft"],
            comparison_aspects=["AI strategy"],
        )
        with patch(
            "cognee.modules.retrieval.query_analyzer.LLMGateway"
        ) as mock_gateway:
            mock_gateway.acreate_structured_output = AsyncMock(return_value=mock_result)
            result = await analyze_query("Compare Apple and Microsoft's AI strategy")
            assert result.strategy == QueryStrategy.COMPARISON
            assert result.entities == ["Apple", "Microsoft"]

    @pytest.mark.asyncio
    async def test_korean_comparison_query(self):
        mock_result = QueryAnalysis(
            strategy=QueryStrategy.COMPARISON,
            entities=["삼성", "LG"],
            comparison_aspects=["매출"],
        )
        with patch(
            "cognee.modules.retrieval.query_analyzer.LLMGateway"
        ) as mock_gateway:
            mock_gateway.acreate_structured_output = AsyncMock(return_value=mock_result)
            result = await analyze_query("삼성과 LG의 매출을 비교해줘")
            assert result.strategy == QueryStrategy.COMPARISON

    @pytest.mark.asyncio
    async def test_single_entity_falls_back_to_default(self):
        mock_result = QueryAnalysis(
            strategy=QueryStrategy.COMPARISON,
            entities=["Apple"],
        )
        with patch(
            "cognee.modules.retrieval.query_analyzer.LLMGateway"
        ) as mock_gateway:
            mock_gateway.acreate_structured_output = AsyncMock(return_value=mock_result)
            result = await analyze_query("Tell me about Apple")
            assert result.strategy == QueryStrategy.DEFAULT

    @pytest.mark.asyncio
    async def test_default_query(self):
        mock_result = QueryAnalysis(
            strategy=QueryStrategy.DEFAULT,
        )
        with patch(
            "cognee.modules.retrieval.query_analyzer.LLMGateway"
        ) as mock_gateway:
            mock_gateway.acreate_structured_output = AsyncMock(return_value=mock_result)
            result = await analyze_query("What is Apple's revenue?")
            assert result.strategy == QueryStrategy.DEFAULT
            assert result.entities is None


class TestGraphCompletionRetrieverComparison:
    """Tests for comparison strategy integrated into GraphCompletionRetriever."""

    def test_initialization_has_analysis_state(self):
        retriever = GraphCompletionRetriever()
        assert retriever._query_analysis is None
        assert retriever._entity_triplets_map is None

    def test_reset_query_state(self):
        retriever = GraphCompletionRetriever()
        retriever._query_analysis = QueryAnalysis(strategy=QueryStrategy.COMPARISON)
        retriever._entity_triplets_map = {"A": []}
        retriever._reset_query_state()
        assert retriever._query_analysis is None
        assert retriever._entity_triplets_map is None

    @pytest.mark.asyncio
    async def test_comparison_retrieval_uses_entity_batch(self):
        """Comparison analysis should trigger per-entity batch retrieval."""
        mock_edge_1 = MagicMock()
        mock_edge_2 = MagicMock()
        mock_triplets_batch = [[mock_edge_1], [mock_edge_2]]

        retriever = GraphCompletionRetriever()
        retriever._query_analysis = QueryAnalysis(
            strategy=QueryStrategy.COMPARISON,
            entities=["Samsung", "LG"],
        )

        mock_unified = MagicMock()
        mock_unified.graph.is_empty = AsyncMock(return_value=False)

        with (
            patch(
                "cognee.modules.retrieval.graph_completion_retriever.get_unified_engine",
                new_callable=AsyncMock,
                return_value=mock_unified,
            ),
            patch.object(
                retriever,
                "get_triplets",
                new_callable=AsyncMock,
                return_value=mock_triplets_batch,
            ) as mock_get_triplets,
        ):
            result = await retriever.get_retrieved_objects(query="Compare Samsung and LG")

            mock_get_triplets.assert_called_once_with(query_batch=["Samsung", "LG"])
            assert retriever._entity_triplets_map is not None
            assert "Samsung" in retriever._entity_triplets_map
            assert "LG" in retriever._entity_triplets_map
            assert len(result) == 2

    @pytest.mark.asyncio
    async def test_default_retrieval_when_no_analysis(self):
        """Without analysis, should use standard retrieval."""
        retriever = GraphCompletionRetriever()

        mock_unified = MagicMock()
        mock_unified.graph.is_empty = AsyncMock(return_value=False)

        with (
            patch(
                "cognee.modules.retrieval.graph_completion_retriever.get_unified_engine",
                new_callable=AsyncMock,
                return_value=mock_unified,
            ),
            patch.object(
                retriever,
                "get_triplets",
                new_callable=AsyncMock,
                return_value=[MagicMock()],
            ) as mock_get_triplets,
        ):
            result = await retriever.get_retrieved_objects(query="What is Apple revenue?")
            mock_get_triplets.assert_called_once_with("What is Apple revenue?", None)

    @pytest.mark.asyncio
    async def test_comparison_context_formatting(self):
        """Comparison context should contain per-entity sections."""
        retriever = GraphCompletionRetriever()
        retriever._query_analysis = QueryAnalysis(
            strategy=QueryStrategy.COMPARISON,
            entities=["Samsung", "LG"],
            comparison_aspects=["revenue"],
        )
        retriever._entity_triplets_map = {
            "Samsung": [MagicMock()],
            "LG": [MagicMock()],
        }

        with patch.object(
            retriever,
            "resolve_edges_to_text",
            new_callable=AsyncMock,
            side_effect=["Samsung context", "LG context"],
        ):
            context = await retriever.get_context_from_objects(
                query="Compare Samsung and LG revenue"
            )
            assert "Samsung" in context
            assert "LG" in context
            assert "revenue" in context
