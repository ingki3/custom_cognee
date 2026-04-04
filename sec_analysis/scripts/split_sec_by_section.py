"""Split SEC 10-Q text files into section-based chunks for cognee.

Instead of letting cognee chunk by fixed character size (~22K chars),
this splits by markdown headers so each chunk is a meaningful section.

Usage:
    python sec_analysis/scripts/split_sec_by_section.py

Input:  sec_filings/{TICKER}/10-Q/2025_10q_q1_text.txt
Output: sec_filings/{TICKER}/10-Q/sections/*.txt (one file per section)
"""

import os
import re

PROJECT_ROOT = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", ".."))
SEC_DIR = os.path.join(PROJECT_ROOT, "sec_filings")
TICKERS = ["AAPL", "NVDA", "TSLA", "MU", "GOOGL", "META"]

MAX_SECTION_CHARS = 8000  # ~2000 tokens max per section


def split_into_sections(text: str, ticker: str) -> list[dict]:
    """Split text by markdown headers into sections."""
    # Split by any markdown header
    parts = re.split(r"(?=^#{1,4}\s)", text, flags=re.MULTILINE)
    parts = [p for p in parts if p.strip()]

    sections = []
    for part in parts:
        lines = part.strip().split("\n")
        header = lines[0].strip().lstrip("#").strip()
        body = "\n".join(lines).strip()

        # Skip tiny sections (just headers)
        if len(body) < 50:
            continue

        # If section is too large, split by paragraphs
        if len(body) > MAX_SECTION_CHARS:
            paragraphs = re.split(r"\n{2,}", body)
            current = ""
            sub_idx = 0
            for para in paragraphs:
                if len(current) + len(para) > MAX_SECTION_CHARS and current:
                    sections.append({
                        "header": f"{header} (part {sub_idx + 1})",
                        "body": current.strip(),
                    })
                    current = para + "\n\n"
                    sub_idx += 1
                else:
                    current += para + "\n\n"
            if current.strip():
                if sub_idx > 0:
                    sections.append({
                        "header": f"{header} (part {sub_idx + 1})",
                        "body": current.strip(),
                    })
                else:
                    sections.append({"header": header, "body": current.strip()})
        else:
            sections.append({"header": header, "body": body})

    return sections


def main():
    print("=" * 60)
    print("SEC 10-Q 섹션별 분리")
    print("=" * 60)

    for ticker in TICKERS:
        text_path = os.path.join(SEC_DIR, ticker, "10-Q", "2025_10q_q1_text.txt")
        sections_dir = os.path.join(SEC_DIR, ticker, "10-Q", "sections")

        if not os.path.exists(text_path):
            print(f"  [{ticker}] 텍스트 파일 없음")
            continue

        with open(text_path, "r", encoding="utf-8") as f:
            text = f.read()

        sections = split_into_sections(text, ticker)

        # Create sections directory
        os.makedirs(sections_dir, exist_ok=True)

        # Remove old section files
        for old_file in os.listdir(sections_dir):
            os.remove(os.path.join(sections_dir, old_file))

        # Write each section as a separate file
        for i, section in enumerate(sections):
            filename = f"{i:02d}_{re.sub(r'[^a-zA-Z0-9]+', '_', section['header'])[:50]}.txt"
            filepath = os.path.join(sections_dir, filename)

            # Add ticker and section header for context
            content = f"[{ticker}] {section['header']}\n\n{section['body']}"

            with open(filepath, "w", encoding="utf-8") as f:
                f.write(content)

        total_chars = sum(len(s["body"]) for s in sections)
        avg_chars = total_chars // len(sections) if sections else 0
        max_chars = max(len(s["body"]) for s in sections) if sections else 0

        print(f"  [{ticker}] {len(sections)} sections, avg {avg_chars:,}자, max {max_chars:,}자")

    print("\n완료!")


if __name__ == "__main__":
    main()
