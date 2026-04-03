"""Load downloaded SEC filings into cognee with FalkorDB backend."""

import asyncio
import os

# Register FalkorDB adapter before importing cognee
from cognee_community_hybrid_adapter_falkor.register import *  # noqa: F401, F403

import cognee
from cognee import SearchType


TICKERS = ["AAPL", "NVDA", "TSLA", "MU", "GOOGL", "META"]
SEC_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "sec_filings")


async def load_filings():
    """Load all SEC filings into cognee, one dataset per company."""
    for ticker in TICKERS:
        ticker_dir = os.path.join(SEC_DIR, ticker)
        if not os.path.exists(ticker_dir):
            print(f"Skip {ticker}: directory not found")
            continue

        # Collect all filing files for this ticker
        files = []
        for form_type in ["10-K", "10-Q"]:
            form_dir = os.path.join(ticker_dir, form_type)
            if os.path.exists(form_dir):
                for fname in sorted(os.listdir(form_dir)):
                    if fname.endswith(".txt"):
                        files.append(os.path.join(form_dir, fname))

        print(f"\n=== {ticker}: {len(files)} files ===")
        dataset_name = f"sec_{ticker.lower()}"

        # Add files to cognee
        for fpath in files:
            abs_path = os.path.abspath(fpath)
            print(f"  Adding: {os.path.basename(fpath)}")
            await cognee.add(abs_path, dataset_name=dataset_name)

    print("\n=== All files added. Starting cognify... ===")
    await cognee.cognify()
    print("\n=== Cognify complete! ===")


async def verify():
    """Run a quick search to verify data was loaded."""
    print("\n=== Verification search ===")
    results = await cognee.search(
        query_type=SearchType.GRAPH_COMPLETION,
        query_text="What was Apple's total revenue?",
    )
    print(f"Search returned {len(results)} results")
    for r in results:
        print(r)


async def main():
    await load_filings()
    await verify()


if __name__ == "__main__":
    asyncio.run(main())
