"""Load downloaded news into cognee as a separate 'tech_news' dataset."""

import asyncio
import glob
import os

from cognee_community_hybrid_adapter_falkor.register import *  # noqa: F401, F403

import cognee
from cognee import SearchType

PROJECT_ROOT = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", ".."))
NEWS_DIR = os.path.join(PROJECT_ROOT, "news_data")
DATASET_NAME = "tech_news"


async def main():
    # Collect news text files
    news_files = sorted(glob.glob(os.path.join(NEWS_DIR, "*_news.txt")))
    if not news_files:
        print(f"No news files found in {NEWS_DIR}/")
        print("Run download_news.py first.")
        return

    print("=" * 60)
    print(f"뉴스 데이터 cognee 적재 (dataset: {DATASET_NAME})")
    print("=" * 60)
    print(f"파일: {len(news_files)}개")
    for f in news_files:
        print(f"  - {os.path.basename(f)}")
    print()

    # Add to cognee as separate dataset
    print("Adding news files to cognee...")
    await cognee.add(news_files, dataset_name=DATASET_NAME)
    print("  Done.\n")

    # Build knowledge graph
    print("Running cognify...")
    await cognee.cognify()
    print("  Done.\n")

    # Quick test search
    print("Test search (tech_news only)...")
    results = await cognee.search(
        query_type=SearchType.GRAPH_COMPLETION,
        query_text="What are the latest news about NVIDIA?",
        datasets=[DATASET_NAME],
    )

    if results:
        first = results[0]
        sr = first.get("search_result", "") if isinstance(first, dict) else str(first)
        preview = str(sr)[:200] if sr else "(empty)"
        print(f"  Result: {preview}...")
    else:
        print("  No results.")

    print(f"\n'{DATASET_NAME}' 데이터셋 적재 완료.")


if __name__ == "__main__":
    asyncio.run(main())
