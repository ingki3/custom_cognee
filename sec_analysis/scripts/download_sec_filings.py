"""Download SEC 10-K and 10-Q filings from HuggingFace datasets."""

import os
from huggingface_hub import hf_hub_download, list_repo_tree

BASE_DIR = os.path.join(os.path.dirname(__file__), "..", "..", "sec_filings")

# CIK mapping and folder locations in the 10-K dataset
COMPANIES = {
    "AAPL": {"cik": "0000320193", "folder": "top-tech-ai"},
    "NVDA": {"cik": "0001045810", "folder": "top-tech-ai"},
    "TSLA": {"cik": "0001318605", "folder": "top-tech-ai"},
    "MU": {"cik": "0000723125", "folder": "ai"},
    "GOOGL": {"cik": "0001652044", "folder": "top-tech-ai"},
    "META": {"cik": "0001326801", "folder": "top-tech-ai"},
}

# Only download filings from 2023 onwards (accession numbers starting with CIK-23, CIK-24, CIK-25)
YEAR_PREFIXES = ("-23-", "-24-", "-25-")


def download_10k_filings():
    """Download 10-K filings from juand-r/ai-sec-10k-filings-since-2020."""
    repo_id = "juand-r/ai-sec-10k-filings-since-2020"
    print("=== Downloading 10-K filings ===\n")

    for ticker, info in COMPANIES.items():
        cik = info["cik"]
        folder = info["folder"]
        path = f"{folder}/{cik}/10-K"

        print(f"\n--- {ticker} (CIK: {cik}) ---")

        try:
            entries = list(list_repo_tree(repo_id, repo_type="dataset", path_in_repo=path))
        except Exception as e:
            print(f"  Error listing: {e}")
            continue

        for entry in entries:
            accession = entry.path.split("/")[-1]
            # Filter for 2023-2025
            if not any(prefix in accession for prefix in YEAR_PREFIXES):
                continue

            # Download full-submission.txt
            file_path = f"{entry.path}/full-submission.txt"
            out_dir = os.path.join(BASE_DIR, ticker, "10-K")
            os.makedirs(out_dir, exist_ok=True)
            out_file = os.path.join(out_dir, f"{accession}.txt")

            if os.path.exists(out_file):
                print(f"  Skip (exists): {accession}")
                continue

            try:
                downloaded = hf_hub_download(
                    repo_id=repo_id,
                    filename=file_path,
                    repo_type="dataset",
                    local_dir="/tmp/hf_sec_cache",
                )
                # Copy to our structure
                with open(downloaded, "r", errors="replace") as src:
                    content = src.read()
                with open(out_file, "w") as dst:
                    dst.write(content)
                print(f"  Downloaded: {accession} ({len(content) // 1024} KB)")
            except Exception as e:
                print(f"  Error: {accession}: {e}")


def download_10q_filings():
    """Download 10-Q filings from hfmlsoc/sp500_dataset_sec_10q."""
    print("\n\n=== Downloading 10-Q filings ===\n")

    from datasets import load_dataset

    print("Loading 10-Q dataset (this may take a moment)...")
    ds = load_dataset("hfmlsoc/sp500_dataset_sec_10q", split="train")

    # Map tickers to dataset
    ticker_col = "ticker" if "ticker" in ds.column_names else "Symbol" if "Symbol" in ds.column_names else "symbol" if "symbol" in ds.column_names else None

    if ticker_col is None:
        print(f"  Available columns: {ds.column_names}")
        # Try to find the right column
        for col in ds.column_names:
            sample = ds[0][col]
            if isinstance(sample, str) and len(sample) < 10:
                print(f"  Possible ticker column: {col} = {sample}")

    # Find quarter columns (containing 10q text)
    quarter_cols = [c for c in ds.column_names if "10q" in c.lower() and (c.startswith("2023") or c.startswith("2024") or c.startswith("2025"))]
    print(f"  Quarter columns: {quarter_cols}")

    target_tickers = set(COMPANIES.keys())

    for row in ds:
        ticker_value = row.get(ticker_col) if ticker_col else None
        if ticker_value and ticker_value.upper() in target_tickers:
            ticker = ticker_value.upper()
            print(f"\n--- {ticker} ---")
            out_dir = os.path.join(BASE_DIR, ticker, "10-Q")
            os.makedirs(out_dir, exist_ok=True)

            for col in quarter_cols:
                text = row.get(col, "")
                if text and len(str(text)) > 100:
                    out_file = os.path.join(out_dir, f"{col}.txt")
                    if os.path.exists(out_file):
                        print(f"  Skip (exists): {col}")
                        continue
                    with open(out_file, "w") as f:
                        f.write(str(text))
                    print(f"  Saved: {col} ({len(str(text)) // 1024} KB)")
                else:
                    print(f"  Skip (empty): {col}")


if __name__ == "__main__":
    download_10k_filings()
    download_10q_filings()

    # Summary
    total = 0
    for ticker in COMPANIES:
        ticker_dir = os.path.join(BASE_DIR, ticker)
        if os.path.exists(ticker_dir):
            for form_type in ["10-K", "10-Q"]:
                form_dir = os.path.join(ticker_dir, form_type)
                if os.path.exists(form_dir):
                    count = len(os.listdir(form_dir))
                    total += count
                    print(f"  {ticker}/{form_type}: {count} files")

    print(f"\nTotal files: {total}")
