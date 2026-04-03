import asyncio
from cognee_community_hybrid_adapter_falkor.register import *  # 어댑터 등록
from cognee import add, cognify, search, SearchType


async def test():
    await add("FalkorDB is a high-performance hybrid graph database.")
    await cognify()
    results = await search(
        query_type=SearchType.GRAPH_COMPLETION,
        query_text="What is FalkorDB?",
    )
    print(f"Search returned {len(results)} results")
    for r in results:
        print(r)


asyncio.run(test())
