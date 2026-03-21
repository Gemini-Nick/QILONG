#!/usr/bin/env python3
"""GitHub 仓库搜索工具。CC 用此工具发现新的 AI/量化研究项目。

用法:
  python tools/github_search.py "quantitative trading" --min-stars 10 --since 2026-03-14
  python tools/github_search.py "HBM memory" --language python --limit 20

输出: JSON array，每项包含 url, owner, name, description, stars, forks, language, topics, updated_at
"""

import argparse
import json
import os
import sys
from datetime import datetime, timedelta

import httpx


def search_repos(
    query: str,
    min_stars: int = 0,
    since: str | None = None,
    language: str | None = None,
    limit: int = 30,
) -> list[dict]:
    """Search GitHub repos via REST API."""
    token = os.environ.get("GITHUB_TOKEN", "")
    headers = {"Accept": "application/vnd.github.v3+json"}
    if token:
        headers["Authorization"] = f"token {token}"

    # Build query string
    q_parts = [query]
    if min_stars > 0:
        q_parts.append(f"stars:>={min_stars}")
    if since:
        q_parts.append(f"pushed:>={since}")
    if language:
        q_parts.append(f"language:{language}")

    q = " ".join(q_parts)

    results = []
    page = 1
    per_page = min(limit, 100)

    with httpx.Client(timeout=30) as client:
        while len(results) < limit:
            resp = client.get(
                "https://api.github.com/search/repositories",
                params={
                    "q": q,
                    "sort": "stars",
                    "order": "desc",
                    "per_page": per_page,
                    "page": page,
                },
                headers=headers,
            )
            resp.raise_for_status()
            data = resp.json()

            items = data.get("items", [])
            if not items:
                break

            for item in items:
                results.append({
                    "url": item["html_url"],
                    "owner": item["owner"]["login"],
                    "name": item["name"],
                    "description": item.get("description", ""),
                    "stars": item["stargazers_count"],
                    "forks": item["forks_count"],
                    "language": item.get("language", ""),
                    "topics": item.get("topics", []),
                    "updated_at": item["updated_at"],
                    "created_at": item["created_at"],
                })

                if len(results) >= limit:
                    break

            page += 1

    return results


def main():
    parser = argparse.ArgumentParser(description="Search GitHub repositories")
    parser.add_argument("query", help="Search query")
    parser.add_argument("--min-stars", type=int, default=0, help="Minimum star count")
    parser.add_argument("--since", help="Only repos pushed after this date (YYYY-MM-DD)")
    parser.add_argument("--language", help="Filter by programming language")
    parser.add_argument("--limit", type=int, default=30, help="Max results to return")
    args = parser.parse_args()

    try:
        results = search_repos(
            query=args.query,
            min_stars=args.min_stars,
            since=args.since,
            language=args.language,
            limit=args.limit,
        )
        json.dump(results, sys.stdout, ensure_ascii=False, indent=2)
        print()  # trailing newline
    except httpx.HTTPStatusError as e:
        json.dump({"error": str(e), "status_code": e.response.status_code}, sys.stdout)
        sys.exit(1)


if __name__ == "__main__":
    main()
