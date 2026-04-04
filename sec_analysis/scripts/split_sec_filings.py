"""Split SEC 10-Q filings into text (for cognify) and tables (for XBRL-style storage).

Usage:
    python sec_analysis/scripts/split_sec_filings.py

Input:  sec_filings/{TICKER}/10-Q/2025_10q_q1.txt
Output: sec_filings/{TICKER}/10-Q/2025_10q_q1_text.txt   (narrative → cognify)
        sec_filings/{TICKER}/10-Q/2025_10q_q1_tables.json (financial tables → direct graph insertion)
"""

import json
import os
import re
import sys

PROJECT_ROOT = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", ".."))
SEC_DIR = os.path.join(PROJECT_ROOT, "sec_filings")
TICKERS = ["AAPL", "NVDA", "TSLA", "MU", "GOOGL", "META"]

COMPANY_NAMES = {
    "AAPL": "Apple Inc.",
    "NVDA": "NVIDIA Corporation",
    "TSLA": "Tesla, Inc.",
    "MU": "Micron Technology, Inc.",
    "GOOGL": "Alphabet Inc.",
    "META": "Meta Platforms, Inc.",
}


def parse_table_row(line: str) -> list[str]:
    """Parse a pipe-separated table row into clean values."""
    parts = [p.strip() for p in line.split("|")]
    # Remove empty first/last from leading/trailing pipes
    if parts and parts[0] == "":
        parts = parts[1:]
    if parts and parts[-1] == "":
        parts = parts[:-1]
    return parts


def is_separator_row(parts: list[str]) -> bool:
    """Check if row is a markdown table separator (---|---|---)."""
    return all(re.match(r"^[-:]+$", p.strip()) for p in parts if p.strip())


def extract_table_data(table_lines: list[str], header_text: str) -> dict:
    """Extract structured data from a markdown table block.

    Returns dict with header, column names, and rows of {label: values}.
    """
    rows = []
    for line in table_lines:
        parts = parse_table_row(line)
        if is_separator_row(parts):
            continue
        # Clean parts: remove $, empty strings
        cleaned = []
        for p in parts:
            p = p.strip()
            if p == "$" or p == "":
                continue
            cleaned.append(p)
        if cleaned:
            rows.append(cleaned)

    if not rows:
        return None

    # First row might be column headers (contains period dates)
    # Data rows: first element is label, rest are numeric values
    data_rows = []
    for row in rows:
        if not row:
            continue
        label = row[0]
        # Skip if label is purely numeric (orphan value)
        if re.match(r"^[\d,.\-\s()]+$", label.replace("$", "")):
            continue
        # Extract numeric values
        values = []
        for v in row[1:]:
            v_clean = v.replace(",", "").replace("$", "").replace(" ", "")
            try:
                num = float(v_clean)
                values.append(num)
            except ValueError:
                # Non-numeric, might be a period label
                pass
        if values:
            data_rows.append({"label": label, "values": values})

    if not data_rows:
        return None

    return {
        "header": header_text.strip(),
        "rows": data_rows,
    }


def split_filing(filepath: str, ticker: str) -> tuple[str, list[dict]]:
    """Split a 10-Q filing into narrative text and structured tables.

    Returns:
        (text_content, tables_list)
    """
    with open(filepath, "r", encoding="utf-8", errors="replace") as f:
        lines = f.readlines()

    text_parts = []
    tables = []
    current_table_lines = []
    current_table_header = ""
    in_table = False

    # Skip cover page (before PART I)
    start_idx = 0
    for i, line in enumerate(lines):
        if re.match(r"^#+ PART I", line.strip(), re.IGNORECASE):
            start_idx = i
            break

    # Add company header
    company = COMPANY_NAMES.get(ticker, ticker)
    period_match = None
    for line in lines[:start_idx]:
        m = re.search(r"(?i)(?:quarter|period)\s+ended\s+(.+?)$", line.strip())
        if m:
            period_match = m.group(1).strip()
            break
    text_parts.append(f"# {company} 10-Q")
    if period_match:
        text_parts.append(f"Period: {period_match}")
    text_parts.append("")

    for i in range(start_idx, len(lines)):
        line = lines[i]
        stripped = line.strip()

        is_table_line = stripped.startswith("|") and stripped.endswith("|")

        if is_table_line:
            if not in_table:
                # Table starting - capture header from preceding non-table, non-HTML lines
                header_candidates = []
                for j in range(i - 1, max(0, i - 8), -1):
                    prev = lines[j].strip()
                    prev_clean = re.sub(r"<[^>]+>", "", prev).strip()
                    if not prev_clean:
                        continue
                    if prev_clean.startswith("|"):
                        continue
                    # Look for meaningful header (contains letters, not just formatting)
                    if re.search(r"[A-Z]{2,}", prev_clean):
                        header_candidates.insert(0, prev_clean)
                        if re.match(r"^#{1,4}\s", prev_clean) or "STATEMENT" in prev_clean.upper() or "BALANCE" in prev_clean.upper():
                            break
                current_table_header = " - ".join(header_candidates) if header_candidates else f"Table at line {i}"
                in_table = True
            current_table_lines.append(stripped)
        else:
            if in_table:
                # Table ended - process it
                table_data = extract_table_data(current_table_lines, current_table_header)
                if table_data and len(table_data["rows"]) >= 2:
                    tables.append(table_data)
                    # Add reference in text
                    text_parts.append(f"[Financial Table: {current_table_header}]")
                    text_parts.append("")
                current_table_lines = []
                current_table_header = ""
                in_table = False

            # Process text line - skip orphaned table/pipe rows
            if "|" in stripped:
                continue
            # Remove HTML tags
            cleaned = re.sub(r"<[^>]+>", "", stripped)
            # Remove unicode garbage
            cleaned = re.sub(r"[^\x00-\x7F]+", " ", cleaned)
            # Remove page footers
            if re.match(r".*Form 10-[QK]\s*\|\s*\d+\s*$", cleaned):
                continue
            if cleaned.startswith("See accompanying Notes"):
                continue
            # Remove signature section
            if re.match(r"^#+\s*SIGNATURE", cleaned, re.IGNORECASE):
                break

            if cleaned:
                text_parts.append(cleaned)

    # Clean up text
    text = "\n".join(text_parts)
    text = re.sub(r"\n{3,}", "\n\n", text)
    text = text.strip()

    return text, tables


def main():
    print("=" * 60)
    print("SEC 10-Q 분리: 본문(텍스트) + 테이블(구조화)")
    print("=" * 60)

    for ticker in TICKERS:
        input_path = os.path.join(SEC_DIR, ticker, "10-Q", "2025_10q_q1.txt")
        text_path = os.path.join(SEC_DIR, ticker, "10-Q", "2025_10q_q1_text.txt")
        tables_path = os.path.join(SEC_DIR, ticker, "10-Q", "2025_10q_q1_tables.json")

        if not os.path.exists(input_path):
            print(f"  [{ticker}] 파일 없음")
            continue

        text, tables = split_filing(input_path, ticker)

        with open(text_path, "w", encoding="utf-8") as f:
            f.write(text)

        with open(tables_path, "w", encoding="utf-8") as f:
            json.dump(tables, f, indent=2, ensure_ascii=False)

        orig_size = os.path.getsize(input_path)
        text_size = os.path.getsize(text_path)
        text_tokens = len(text) // 4
        total_rows = sum(len(t["rows"]) for t in tables)

        print(f"  [{ticker}]")
        print(f"    본문: {text_tokens:,} tokens ({text_size*100//orig_size}% of original)")
        print(f"    테이블: {len(tables)}개 테이블, {total_rows}개 데이터 행")

    print("\n완료!")


if __name__ == "__main__":
    main()
