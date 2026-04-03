"""Load only 2025 10-Q filings into cognee."""

import asyncio
import os

from cognee_community_hybrid_adapter_falkor.register import *  # noqa: F401, F403

import cognee
from cognee import SearchType

TICKERS = ["AAPL", "NVDA", "TSLA", "MU", "GOOGL", "META"]
SEC_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "sec_filings")


async def main():
    # Reset previous data
    await cognee.prune.prune_data()
    await cognee.prune.prune_system(metadata=True)
    print("Pruned previous data.\n")

    # Add 2025 10-Q files
    for ticker in TICKERS:
        fpath = os.path.join(SEC_DIR, ticker, "10-Q", "2025_10q_q1.txt")
        if os.path.exists(fpath):
            print(f"Adding: {ticker} 2025 Q1 10-Q ({os.path.getsize(fpath) // 1024} KB)")
            await cognee.add(fpath, dataset_name=f"sec_{ticker.lower()}")

    print("\nStarting cognify...")
    await cognee.cognify()
    print("\nCognify complete!")

    # Verify
    results = await cognee.search(
        query_type=SearchType.GRAPH_COMPLETION,
        query_text="What was Apple's revenue?",
    )
    print(f"\nSearch returned {len(results)} results")
    for r in results:
        print(r)


asyncio.run(main())
