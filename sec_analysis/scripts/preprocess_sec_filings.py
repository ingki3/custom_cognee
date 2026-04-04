"""Preprocess SEC 10-Q filings: remove HTML tags, boilerplate, and noise.

Usage:
    python sec_analysis/scripts/preprocess_sec_filings.py

Reads from sec_filings/{TICKER}/10-Q/2025_10q_q1.txt
Writes to sec_filings/{TICKER}/10-Q/2025_10q_q1_clean.txt
"""

import os
import re
import sys

PROJECT_ROOT = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", ".."))
SEC_DIR = os.path.join(PROJECT_ROOT, "sec_filings")
TICKERS = ["AAPL", "NVDA", "TSLA", "MU", "GOOGL", "META"]


def clean_sec_filing(text: str) -> str:
    """Clean a SEC 10-Q filing text aggressively."""

    # Process pipe tables BEFORE removing HTML (tables are line-by-line)
    lines = text.split("\n")
    processed = []
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("|") and stripped.endswith("|"):
            parts = [p.strip() for p in stripped.split("|")]
            parts = [p for p in parts if p and not re.match(r"^[-:]+$", p)]
            # Skip separator rows
            if not parts:
                continue
            # Skip empty data rows
            if all(p in ("", "$") for p in parts):
                continue
            # Extract label and numeric values
            label_parts = [p for p in parts if re.search(r"[a-zA-Z]", p) and p != "$"]
            num_parts = [p for p in parts if re.search(r"\d", p) and not re.search(r"[a-zA-Z]", p.replace(",", "").replace(".", "").replace("-", ""))]
            if label_parts and num_parts:
                label = label_parts[0].strip()
                nums = ", ".join(n.strip() for n in num_parts)
                processed.append(f"  {label}: {nums}")
            elif label_parts:
                processed.append(f"  {label_parts[0].strip()}")
            else:
                processed.append("  " + "  ".join(parts))
        else:
            processed.append(line)
    text = "\n".join(processed)

    # Remove HTML tags
    text = re.sub(r"<[^>]+>", "", text)

    # Remove unicode garbage characters
    text = re.sub(r"[^\x00-\x7F]+", " ", text)

    # Remove URLs
    text = re.sub(r"https?://\S+", "", text)

    # Remove repeated dashes/pipes/colons (table borders)
    text = re.sub(r"[-]{3,}", "", text)
    text = re.sub(r"[|]\s*[|]", "|", text)
    text = re.sub(r"^[|:|\s]+$", "", text, flags=re.MULTILINE)

    # Remove lines that are only pipes and spaces
    text = re.sub(r"^\s*\|[\s|]*\|\s*$", "", text, flags=re.MULTILINE)

    # Remove Notes due lines (bond listings)
    text = re.sub(r"^.*Notes due \d{4}.*$", "", text, flags=re.MULTILINE)

    # Remove page footers (e.g., "Apple Inc. | Q1 2025 Form 10-Q | 3")
    text = re.sub(r"^.*Form 10-[QK]\s*\|\s*\d+\s*$", "", text, flags=re.MULTILINE)

    # Remove "See accompanying Notes" lines
    text = re.sub(r"^See accompanying.*$", "", text, flags=re.MULTILINE)

    # Remove cover page boilerplate (everything before PART I)
    match = re.search(r"(?i)^#+ PART I", text, flags=re.MULTILINE)
    if match:
        # Keep company name from header
        company_match = re.search(r"^####?\s+(.+(?:Inc\.|Corp|Corporation|Technology|Platforms).*)$",
                                   text[:match.start()], flags=re.MULTILINE)
        company_name = company_match.group(1).strip() if company_match else ""
        period_match = re.search(r"(?i)(?:quarter|period)\s+ended\s+(.+?)$",
                                  text[:match.start()], flags=re.MULTILINE)
        period = period_match.group(1).strip() if period_match else ""

        header = f"# {company_name} 10-Q\nPeriod: {period}\n\n" if company_name else ""
        text = header + text[match.start():]

    # Remove signature/exhibit sections at the end
    text = re.sub(r"(?i)^#+ SIGNATURE.*$", "", text, flags=re.DOTALL | re.MULTILINE)

    # Clean markdown table format: convert pipe-separated to readable lines
    def clean_table_block(lines):
        """Convert pipe-separated table lines into one-item-per-line format."""
        result = []
        for line in lines:
            if "|" not in line:
                result.append(line)
                continue
            parts = [p.strip() for p in line.split("|") if p.strip()]
            if not parts:
                continue
            # Skip lines that are just column separators (---|---|---)
            if all(re.match(r"^[-:]+$", p) for p in parts):
                continue
            # Check if this is a data row with label + numbers
            # Try to pair: label, $, number, $, number
            cleaned_parts = [p for p in parts if p not in (":", ":--")]
            if not cleaned_parts:
                continue
            # If first part looks like a label (contains letters)
            if re.search(r"[a-zA-Z]", cleaned_parts[0]):
                label = cleaned_parts[0]
                values = [p for p in cleaned_parts[1:] if p != "$" and re.search(r"\d", p)]
                if values:
                    result.append(f"  {label}: {', '.join(values)}")
                else:
                    result.append(f"  {label}")
            else:
                result.append("  ".join(cleaned_parts))
        return result

    lines = text.split("\n")
    cleaned_lines = clean_table_block(lines)
    text = "\n".join(cleaned_lines)

    # Remove empty markdown headers
    text = re.sub(r"^#+\s*$", "", text, flags=re.MULTILINE)

    # Remove lines with only $ signs and numbers (orphaned table values)
    text = re.sub(r"^\s*\$?\s*$", "", text, flags=re.MULTILINE)

    # Clean up excessive blank lines
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = re.sub(r"^\s+$", "", text, flags=re.MULTILINE)

    lines = [line.strip() for line in text.split("\n")]
    text = "\n".join(lines)
    text = re.sub(r"\n{3,}", "\n\n", text)

    return text.strip()


def main():
    print("=" * 60)
    print("SEC 10-Q 전처리")
    print("=" * 60)

    for ticker in TICKERS:
        input_path = os.path.join(SEC_DIR, ticker, "10-Q", "2025_10q_q1.txt")
        output_path = os.path.join(SEC_DIR, ticker, "10-Q", "2025_10q_q1_clean.txt")

        if not os.path.exists(input_path):
            print(f"  [{ticker}] 파일 없음: {input_path}")
            continue

        with open(input_path, "r", encoding="utf-8", errors="replace") as f:
            original = f.read()

        cleaned = clean_sec_filing(original)

        with open(output_path, "w", encoding="utf-8") as f:
            f.write(cleaned)

        orig_tokens = len(original) // 4
        clean_tokens = len(cleaned) // 4
        reduction = (1 - len(cleaned) / len(original)) * 100

        print(f"  [{ticker}] {orig_tokens:,} → {clean_tokens:,} tokens ({reduction:.0f}% 감소)")

    print("\n완료!")


if __name__ == "__main__":
    main()
