"""Download recent news for given tickers using yfinance.

Usage:
    python sec_analysis/scripts/download_news.py AAPL NVDA TSLA GOOGL META
"""

import json
import os
import sys
from datetime import datetime, timezone

import yfinance as yf

PROJECT_ROOT = os.path.realpath(os.path.join(os.path.dirname(__file__), "..", ".."))
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "news_data")


def fetch_news(ticker: str) -> list[dict]:
    """Fetch recent news for a ticker via yfinance."""
    t = yf.Ticker(ticker)
    raw_news = t.news or []

    articles = []
    for item in raw_news:
        content = item.get("content", {})
        title = content.get("title", "")
        summary = content.get("summary", "")
        pub_date = content.get("pubDate", "")
        provider = content.get("provider", {}).get("displayName", "")
        url = content.get("canonicalUrl", {}).get("url", "")

        if not title:
            continue

        articles.append({
            "ticker": ticker,
            "title": title,
            "summary": summary,
            "pub_date": pub_date,
            "provider": provider,
            "url": url,
        })

    return articles


def save_json(articles: list[dict], ticker: str, output_dir: str):
    """Save articles as JSON."""
    path = os.path.join(output_dir, f"{ticker}_news.json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(articles, f, indent=2, ensure_ascii=False)


def save_text(articles: list[dict], ticker: str, output_dir: str):
    """Save articles as text file for cognee.add()."""
    path = os.path.join(output_dir, f"{ticker}_news.txt")

    company_names = {
        "AAPL": "Apple", "NVDA": "NVIDIA", "TSLA": "Tesla",
        "GOOGL": "Alphabet (Google)", "META": "Meta Platforms",
        "MSFT": "Microsoft", "AMZN": "Amazon",
    }
    name = company_names.get(ticker, ticker)

    lines = [f"=== {name} ({ticker}) Recent News ===\n"]

    for article in articles:
        date_str = article["pub_date"][:10] if article["pub_date"] else "Unknown"
        provider = f" ({article['provider']})" if article["provider"] else ""

        lines.append(f"[{date_str}] {article['title']}{provider}")
        if article["summary"]:
            lines.append(f"  Summary: {article['summary']}")
        if article["url"]:
            lines.append(f"  URL: {article['url']}")
        lines.append("")

    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


def main():
    if len(sys.argv) < 2:
        print("Usage: python download_news.py TICKER [TICKER ...]")
        print("Example: python download_news.py AAPL NVDA TSLA GOOGL META")
        sys.exit(1)

    tickers = [t.upper() for t in sys.argv[1:]]
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    print("=" * 60)
    print("yfinance 뉴스 수집")
    print("=" * 60)
    print(f"출력 디렉토리: {OUTPUT_DIR}")
    print(f"대상 기업: {', '.join(tickers)}")
    print()

    total_articles = 0
    for ticker in tickers:
        articles = fetch_news(ticker)
        save_json(articles, ticker, OUTPUT_DIR)
        save_text(articles, ticker, OUTPUT_DIR)
        total_articles += len(articles)
        print(f"  [{ticker}] {len(articles)}건 수집")

    print()
    print(f"완료: 총 {total_articles}건, {len(tickers)}개 기업")
    print(f"파일 위치: {OUTPUT_DIR}/")


if __name__ == "__main__":
    main()
