#!/usr/bin/env python3
"""arXiv 论文搜索工具。支持关键词频率统计，用于追踪技术采用趋势。

首先尝试直接访问 arXiv API；如果被网络限制，自动回退到 GitHub 搜索
（搜索包含 arXiv 链接的仓库和 awesome-lists）作为替代数据源。

用法:
  python tools/arxiv_fetch.py --categories cs.LG,cs.AI --days 7 --max-results 50
  python tools/arxiv_fetch.py --query "HBM memory" --days 30
  python tools/arxiv_fetch.py --signal-scan --signals "HBM,FP8,CPO,CXL" --days 30

输出: JSON array of {arxiv_id, title, abstract, authors, published, categories, code_url}
      --signal-scan 模式额外输出各信号关键词的出现频率
"""

import argparse
import json
import os
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from urllib.parse import quote

import httpx

ARXIV_API = "https://export.arxiv.org/api/query"
GITHUB_API = "https://api.github.com"


def _github_headers() -> dict:
    """Build GitHub API headers with optional token."""
    headers = {"Accept": "application/vnd.github.v3+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"token {token}"
    return headers


def _is_arxiv_reachable() -> bool:
    """Quick check if arXiv API is accessible from this environment."""
    try:
        headers = {
            "User-Agent": "AutoResearch/1.0 (mailto:research@example.com)",
        }
        with httpx.Client(timeout=8, follow_redirects=True, headers=headers) as client:
            resp = client.get(
                ARXIV_API,
                params={"search_query": "cat:cs.LG", "max_results": 1},
            )
            return resp.status_code == 200
    except Exception:
        return False


# ── arXiv 直连模式 ──────────────────────────────────────────────


def fetch_arxiv_direct(
    categories: list[str] | None = None,
    query: str | None = None,
    days: int = 7,
    max_results: int = 50,
) -> list[dict]:
    """Fetch recent papers directly from arXiv API."""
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

    headers = {
        "User-Agent": "AutoResearch/1.0 (mailto:research@example.com)",
    }
    with httpx.Client(timeout=30, follow_redirects=True, headers=headers) as client:
        resp = client.get(ARXIV_API, params=params)
        resp.raise_for_status()

    ns = {"atom": "http://www.w3.org/2005/Atom", "arxiv": "http://arxiv.org/schemas/atom"}
    root = ET.fromstring(resp.text)

    cutoff = datetime.now() - timedelta(days=days)
    results = []

    for entry in root.findall("atom:entry", ns):
        published_str = entry.find("atom:published", ns).text
        published = datetime.fromisoformat(published_str.replace("Z", "+00:00"))

        if published.replace(tzinfo=None) < cutoff:
            continue

        entry_id = entry.find("atom:id", ns).text
        arxiv_id = entry_id.split("/abs/")[-1]

        authors = []
        for author in entry.findall("atom:author", ns):
            name = author.find("atom:name", ns)
            if name is not None:
                authors.append(name.text)

        categories_found = []
        for cat in entry.findall("atom:category", ns):
            categories_found.append(cat.get("term", ""))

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
            "authors": authors[:5],
            "published": published_str,
            "categories": categories_found,
            "code_url": code_url,
            "url": f"https://arxiv.org/abs/{arxiv_id}",
            "source_method": "arxiv_api",
        })

    return results


# ── GitHub 回退模式 ─────────────────────────────────────────────


def fetch_arxiv_via_github(
    categories: list[str] | None = None,
    query: str | None = None,
    days: int = 7,
    max_results: int = 50,
) -> list[dict]:
    """Search GitHub for repos related to AI research papers.

    Uses multiple search strategies:
    1. Direct query + "paper" / "arxiv" keywords for paper-with-code repos
    2. Category-based searches for trending research repos
    3. Stars filter to surface high-quality projects
    """
    import re

    cat_map = {
        "cs.LG": "machine learning",
        "cs.AI": "artificial intelligence",
        "cs.CV": "computer vision",
        "cs.CL": "NLP language model",
        "cs.AR": "hardware architecture GPU",
        "cs.DC": "distributed computing",
        "cs.NE": "neural network",
        "cs.RO": "robotics",
    }

    since_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    results = []
    seen_urls = set()

    # Build multiple search queries for better coverage
    queries = []

    if query:
        queries.append(query)

    if categories:
        for cat in categories[:3]:
            kw = cat_map.get(cat, cat.replace(".", " "))
            queries.append(kw)

    if not queries:
        queries = ["LLM inference optimization", "machine learning research"]

    # When signal-scanning, also search for each signal keyword directly
    # (caller can pass signals via the query parameter, but we also add
    # implicit searches for common AI infra terms to improve hit rate)
    # This is handled in the main fetch_arxiv() function below.

    try:
        with httpx.Client(timeout=20) as client:
            for gh_query in queries:
                if len(results) >= max_results:
                    break

                params = {
                    "q": f"{gh_query} stars:>5 pushed:>{since_date}",
                    "sort": "stars",
                    "order": "desc",
                    "per_page": min(max_results - len(results), 30),
                }

                resp = client.get(
                    f"{GITHUB_API}/search/repositories",
                    params=params,
                    headers=_github_headers(),
                )

                if resp.status_code != 200:
                    continue

                data = resp.json()
                for item in data.get("items", []):
                    url = item.get("html_url", "")
                    if url in seen_urls:
                        continue
                    seen_urls.add(url)

                    desc = item.get("description") or ""
                    name = item.get("name", "")
                    full_name = item.get("full_name", "")

                    arxiv_id = ""
                    match = re.search(r"(\d{4}\.\d{4,5})", desc)
                    if match:
                        arxiv_id = match.group(1)

                    results.append({
                        "arxiv_id": arxiv_id or f"github:{full_name}",
                        "title": f"{name}: {desc[:200]}" if desc else name,
                        "abstract": desc[:500],
                        "authors": [item.get("owner", {}).get("login", "unknown")],
                        "published": item.get("created_at", ""),
                        "categories": item.get("topics", [])[:5],
                        "code_url": url,
                        "url": url,
                        "stars": item.get("stargazers_count", 0),
                        "source_method": "github_fallback",
                    })

    except Exception as e:
        print(f"[WARN] GitHub fallback failed: {e}", file=sys.stderr)

    return results[:max_results]


# ── 统一入口 ────────────────────────────────────────────────────


def fetch_arxiv(
    categories: list[str] | None = None,
    query: str | None = None,
    days: int = 7,
    max_results: int = 50,
    signals: list[str] | None = None,
) -> list[dict]:
    """Fetch papers — tries arXiv API first, falls back to GitHub search.

    When signals are provided and using GitHub fallback, also searches
    for each signal keyword to improve signal scan hit rate.
    """
    if _is_arxiv_reachable():
        print("[INFO] Using arXiv API directly", file=sys.stderr)
        return fetch_arxiv_direct(categories, query, days, max_results)
    else:
        print("[INFO] arXiv API unreachable, falling back to GitHub search", file=sys.stderr)
        papers = fetch_arxiv_via_github(categories, query, days, max_results)

        # When signal-scanning via GitHub fallback, also search for signal keywords
        if signals:
            seen = {p.get("url", "") for p in papers}
            remaining = max_results - len(papers)
            if remaining > 0:
                for sig in signals[:5]:  # limit to top 5 signals
                    if remaining <= 0:
                        break
                    extra = fetch_arxiv_via_github(
                        query=sig, days=days, max_results=min(10, remaining)
                    )
                    for p in extra:
                        if p.get("url", "") not in seen:
                            seen.add(p["url"])
                            papers.append(p)
                            remaining -= 1

        return papers[:max_results]


def signal_scan(papers: list[dict], signals: list[str]) -> dict:
    """Count how many papers mention each signal keyword."""
    counts = {s: 0 for s in signals}
    matching_papers = {s: [] for s in signals}

    for paper in papers:
        text = (paper.get("title", "") + " " + paper.get("abstract", "")).lower()
        for signal in signals:
            if signal.lower() in text:
                counts[signal] += 1
                matching_papers[signal].append({
                    "arxiv_id": paper.get("arxiv_id", ""),
                    "title": paper.get("title", ""),
                })

    return {
        "total_papers_scanned": len(papers),
        "signal_counts": counts,
        "signal_papers": {
            k: v[:5] for k, v in matching_papers.items()
        },
    }


def check_connection() -> dict:
    """Verify connectivity — checks arXiv first, then GitHub fallback."""
    arxiv_ok = _is_arxiv_reachable()
    if arxiv_ok:
        return {"status": "ok", "method": "arxiv_api"}

    # Check GitHub fallback
    try:
        with httpx.Client(timeout=10) as client:
            resp = client.get(
                f"{GITHUB_API}/search/repositories",
                params={"q": "arxiv machine learning", "per_page": 1},
                headers=_github_headers(),
            )
            if resp.status_code == 200:
                return {
                    "status": "ok",
                    "method": "github_fallback",
                    "note": "arXiv API unreachable, using GitHub search as alternative",
                }
            else:
                return {"status": "error", "error": f"Both arXiv and GitHub failed (GH: {resp.status_code})"}
    except Exception as e:
        return {"status": "error", "error": f"arXiv unreachable, GitHub failed: {e}"}


def main():
    parser = argparse.ArgumentParser(description="Fetch arXiv papers")
    parser.add_argument("--categories", help="Comma-separated arXiv categories (e.g. cs.LG,cs.AI)")
    parser.add_argument("--query", help="Free-text search query")
    parser.add_argument("--days", type=int, default=7, help="Look back N days")
    parser.add_argument("--max-results", type=int, default=50, help="Max papers to fetch")
    parser.add_argument("--signal-scan", action="store_true", help="Run signal frequency scan")
    parser.add_argument("--signals", help="Comma-separated signal keywords for --signal-scan")
    parser.add_argument("--check", action="store_true", help="Check connectivity")
    args = parser.parse_args()

    if args.check:
        result = check_connection()
        json.dump(result, sys.stdout, indent=2)
        print()
        return

    categories = args.categories.split(",") if args.categories else None

    signal_list = [s.strip() for s in args.signals.split(",")] if args.signals else None

    try:
        papers = fetch_arxiv(
            categories=categories,
            query=args.query,
            days=args.days,
            max_results=args.max_results,
            signals=signal_list if args.signal_scan else None,
        )

        if args.signal_scan and signal_list:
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
