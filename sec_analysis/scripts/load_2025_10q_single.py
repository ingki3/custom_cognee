"""Load 2025 10-Q filings into cognee as a single dataset."""

import asyncio
import os

from cognee_community_hybrid_adapter_falkor.register import *  # noqa: F401, F403

import cognee
from cognee import SearchType

TICKERS = ["AAPL", "NVDA", "TSLA", "MU", "GOOGL", "META"]
SEC_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "sec_filings")
DATASET_NAME = "sec_filings"


async def main():
    # Reset previous data
    await cognee.prune.prune_data()
    await cognee.prune.prune_system(metadata=True)
    print("Pruned previous data.\n")

    # Add all 2025 10-Q files into a single dataset
    files = []
    for ticker in TICKERS:
        fpath = os.path.join(SEC_DIR, ticker, "10-Q", "2025_10q_q1.txt")
        if os.path.exists(fpath):
            files.append(fpath)
            print(f"Adding: {ticker} 2025 Q1 10-Q ({os.path.getsize(fpath) // 1024} KB)")

    await cognee.add(files, dataset_name=DATASET_NAME)
    print(f"\n{len(files)} files added to dataset '{DATASET_NAME}'")

    print("\nStarting cognify...")
    await cognee.cognify()
    print("\nCognify complete!")

    # Verify with cross-company question
    print("\n=== Verification ===")
    results = await cognee.search(
        query_type=SearchType.GRAPH_COMPLETION,
        query_text="Compare the revenue of Apple, NVIDIA, and Tesla in their latest quarter.",
    )
    print(f"Search returned {len(results)} results")
    for r in results:
        print(r)


asyncio.run(main())
