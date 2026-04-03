"""Download XBRL Company Facts JSON from SEC EDGAR for given tickers.

Usage:
    python download_xbrl_data.py AAPL MSFT AMZN

Ticker → CIK mapping is resolved automatically via SEC EDGAR's company_tickers.json.
SEC requires a User-Agent header. See: https://www.sec.gov/os/accessing-edgar-data
"""

import json
import os
import sys
import time
import urllib.request

PROJECT_ROOT = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "xbrl_data")

USER_AGENT = "CogneeResearch admin@example.com"

TICKERS_URL = "https://www.sec.gov/files/company_tickers.json"
FACTS_URL = "https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json"

_ticker_to_cik_cache: dict = {}


def _fetch_json(url: str) -> dict:
    """Fetch JSON from URL with SEC-required headers."""
    req = urllib.request.Request(url)
    req.add_header("User-Agent", USER_AGENT)
    req.add_header("Accept", "application/json")
    with urllib.request.urlopen(req, timeout=30) as response:
        return json.loads(response.read())


def _load_ticker_map() -> dict:
    """Load ticker → CIK mapping from SEC EDGAR."""
    global _ticker_to_cik_cache
    if _ticker_to_cik_cache:
        return _ticker_to_cik_cache

    print("SEC EDGAR 티커 목록 로딩...")
    data = _fetch_json(TICKERS_URL)

    for entry in data.values():
        ticker = entry["ticker"].upper()
        cik = str(entry["cik_str"]).zfill(10)
        _ticker_to_cik_cache[ticker] = cik

    print(f"  {len(_ticker_to_cik_cache):,}개 티커 로딩 완료")
    return _ticker_to_cik_cache


def resolve_cik(ticker: str) -> str | None:
    """Resolve a ticker symbol to its CIK number."""
    ticker_map = _load_ticker_map()
    return ticker_map.get(ticker.upper())


def download_company_facts(ticker: str, cik: str, output_dir: str) -> bool:
    """Download XBRL Company Facts JSON for a single company."""
    url = FACTS_URL.format(cik=cik)
    output_path = os.path.join(output_dir, f"{ticker.upper()}.json")

    print(f"  [{ticker}] CIK={cik} | {url}")

    try:
        req = urllib.request.Request(url)
        req.add_header("User-Agent", USER_AGENT)
        req.add_header("Accept", "application/json")

        with urllib.request.urlopen(req, timeout=30) as response:
            data = response.read()

        parsed = json.loads(data)
        entity_name = parsed.get("entityName", "Unknown")
        fact_count = sum(
            len(tag_data.get("units", {}).get(unit, []))
            for tag_data in parsed.get("facts", {}).get("us-gaap", {}).values()
            for unit in tag_data.get("units", {})
        )

        with open(output_path, "wb") as f:
            f.write(data)

        size_mb = len(data) / (1024 * 1024)
        print(f"         -> {entity_name} | {fact_count:,} facts | {size_mb:.1f} MB")
        return True

    except urllib.error.HTTPError as e:
        print(f"         -> HTTP Error {e.code}: {e.reason}")
        return False
    except Exception as e:
        print(f"         -> Error: {e}")
        return False


def main():
    if len(sys.argv) < 2:
        print("Usage: python download_xbrl_data.py TICKER [TICKER ...]")
        print("Example: python download_xbrl_data.py AAPL MSFT AMZN")
        sys.exit(1)

    tickers = [t.upper() for t in sys.argv[1:]]

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    print("=" * 60)
    print("XBRL Company Facts 다운로드 (SEC EDGAR)")
    print("=" * 60)
    print(f"출력 디렉토리: {OUTPUT_DIR}")
    print(f"대상 기업: {', '.join(tickers)}")
    print()

    success = 0
    failed = []

    for i, ticker in enumerate(tickers):
        cik = resolve_cik(ticker)
        if not cik:
            print(f"  [{ticker}] CIK를 찾을 수 없습니다. 티커명을 확인하세요.")
            failed.append(ticker)
            continue

        if download_company_facts(ticker, cik, OUTPUT_DIR):
            success += 1
        else:
            failed.append(ticker)

        if i < len(tickers) - 1:
            time.sleep(0.5)

    print()
    print(f"완료: {success}/{len(tickers)} 다운로드 성공")
    if failed:
        print(f"실패: {', '.join(failed)}")
    print(f"파일 위치: {OUTPUT_DIR}/")


if __name__ == "__main__":
    main()
