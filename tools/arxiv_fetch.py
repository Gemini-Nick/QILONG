#!/usr/bin/env python3
"""arXiv 论文搜索工具。支持关键词频率统计，用于追踪技术采用趋势。

用法:
  python tools/arxiv_fetch.py --categories cs.LG,cs.AI --days 7 --max-results 50
  python tools/arxiv_fetch.py --query "HBM memory" --days 30
  python tools/arxiv_fetch.py --signal-scan --signals "HBM,FP8,CPO,CXL" --days 30

输出: JSON array of {arxiv_id, title, abstract, authors, published, categories, code_url}
      --signal-scan 模式额外输出各信号关键词的出现频率
"""

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from urllib.parse import quote

import httpx

ARXIV_API = "https://export.arxiv.org/api/query"


def fetch_arxiv(
    categories: list[str] | None = None,
    query: str | None = None,
    days: int = 7,
    max_results: int = 50,
) -> list[dict]:
    """Fetch recent papers from arXiv."""
    # Build query
    parts = []
    if categories:
        cat_query = " OR ".join(f"cat:{c}" for c in categories)
        parts.append(f"({cat_query})")
    if query:
        parts.append(f'all:"{query}"')

    search_query = " AND ".join(parts) if parts else "cat:cs.LG"

    params = {
        "search_query": search_query,
        "start": 0,
        "max_results": max_results,
        "sortBy": "submittedDate",
        "sortOrder": "descending",
    }

    with httpx.Client(timeout=30, follow_redirects=True) as client:
        resp = client.get(ARXIV_API, params=params)
        resp.raise_for_status()

    # Parse XML
    ns = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
    root = ET.fromstring(resp.text)

    cutoff = datetime.now() - timedelta(days=days)
    results = []

    for entry in root.findall("atom:entry", ns):
        published_str = entry.find("atom:published", ns).text
        published = datetime.fromisoformat(published_str.replace("Z", "+00:00"))

        if published.replace(tzinfo=None) < cutoff:
            continue

        # Extract arxiv ID
        entry_id = entry.find("atom:id", ns).text
        arxiv_id = entry_id.split("/abs/")[-1]

        # Authors
        authors = []
        for author in entry.findall("atom:author", ns):
            name = author.find("atom:name", ns)
            if name is not None:
                authors.append(name.text)

        # Categories
        categories_found = []
        for cat in entry.findall("atom:category", ns):
            categories_found.append(cat.get("term", ""))

        # Code URL (from arxiv:comment or links)
        code_url = ""
        for link in entry.findall("atom:link", ns):
            href = link.get("href", "")
            if "github.com" in href:
                code_url = href
                break

        title = entry.find("atom:title", ns).text.strip().replace("\n", " ")
        abstract = entry.find("atom:summary", ns).text.strip().replace("\n", " ")

        results.append({
            "arxiv_id": arxiv_id,
            "title": title,
            "abstract": abstract[:500] + ("..." if len(abstract) > 500 else ""),
            "authors": authors[:5],  # limit to first 5
            "published": published_str,
            "categories": categories_found,
            "code_url": code_url,
            "url": f"https://arxiv.org/abs/{arxiv_id}",
        })

    return results


def signal_scan(papers: list[dict], signals: list[str]) -> dict:
    """Count how many papers mention each signal keyword."""
    counts = {s: 0 for s in signals}
    matching_papers = {s: [] for s in signals}

    for paper in papers:
        text = (paper["title"] + " " + paper["abstract"]).lower()
        for signal in signals:
            if signal.lower() in text:
                counts[signal] += 1
                matching_papers[signal].append({
                    "arxiv_id": paper["arxiv_id"],
                    "title": paper["title"],
                })

    return {
        "total_papers_scanned": len(papers),
        "signal_counts": counts,
        "signal_papers": {
            k: v[:5] for k, v in matching_papers.items()  # top 5 per signal
        },
    }


def check_connection() -> dict:
    """Verify arXiv API is reachable."""
    try:
        with httpx.Client(timeout=10, follow_redirects=True) as client:
            resp = client.get(
                ARXIV_API,
                params={"search_query": "cat:cs.LG", "max_results": 1},
            )
            if resp.status_code == 200:
                root = ET.fromstring(resp.text)
                ns = {"atom": "http://www.w3.org/2005/Atom"}
                entries = root.findall("atom:entry", ns)
                return {"status": "ok", "papers_found": len(entries)}
            else:
                return {"status": "error", "http_code": resp.status_code}
    except Exception as e:
        return {"status": "error", "error": str(e)}


def main():
    parser = argparse.ArgumentParser(description="Fetch arXiv papers")
    parser.add_argument("--categories", help="Comma-separated arXiv categories (e.g. cs.LG,cs.AI)")
    parser.add_argument("--query", help="Free-text search query")
    parser.add_argument("--days", type=int, default=7, help="Look back N days")
    parser.add_argument("--max-results", type=int, default=50, help="Max papers to fetch")
    parser.add_argument("--signal-scan", action="store_true", help="Run signal frequency scan")
    parser.add_argument("--signals", help="Comma-separated signal keywords for --signal-scan")
    parser.add_argument("--check", action="store_true", help="Check if arXiv API is reachable")
    args = parser.parse_args()

    if args.check:
        result = check_connection()
        json.dump(result, sys.stdout, indent=2)
        print()
        return

    categories = args.categories.split(",") if args.categories else None

    try:
        papers = fetch_arxiv(
            categories=categories,
            query=args.query,
            days=args.days,
            max_results=args.max_results,
        )

        if args.signal_scan and args.signals:
            signal_list = [s.strip() for s in args.signals.split(",")]
            scan_result = signal_scan(papers, signal_list)
            output = {
                "papers": papers,
                "signal_analysis": scan_result,
            }
        else:
            output = papers

        json.dump(output, sys.stdout, ensure_ascii=False, indent=2)
        print()
    except Exception as e:
        json.dump({"error": str(e)}, sys.stdout)
        sys.exit(1)


if __name__ == "__main__":
    main()
