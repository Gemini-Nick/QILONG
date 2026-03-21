#!/usr/bin/env python3
"""GitHub Trending 抓取工具。获取当前热门仓库。

用法:
  python tools/github_trending.py --language python --since weekly
  python tools/github_trending.py --since daily

输出: JSON array of {url, owner, name, description, stars, stars_today, language}

注意: GitHub 没有官方 Trending API，此工具通过搜索 API 近似实现。
"""

import argparse
import json
import os
import sys
from datetime import datetime, timedelta

import httpx


def get_trending(
    language: str | None = None,
    since: str = "weekly",
) -> list[dict]:
    """Get trending repos by searching recently created/updated repos with high star velocity."""
    token = os.environ.get("GITHUB_TOKEN", "")
    headers = {"Accept": "application/vnd.github.v3+json"}
    if token:
        headers["Authorization"] = f"token {token}"

    # Determine date range
    days_map = {"daily": 1, "weekly": 7, "monthly": 30}
    days = days_map.get(since, 7)
    date_since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

    # Build query: recently created repos with stars
    q_parts = [f"created:>={date_since}", "stars:>=5"]
    if language:
        q_parts.append(f"language:{language}")

    q = " ".join(q_parts)

    results = []
    with httpx.Client(timeout=30) as client:
        resp = client.get(
            "https://api.github.com/search/repositories",
            params={
                "q": q,
                "sort": "stars",
                "order": "desc",
                "per_page": 30,
            },
            headers=headers,
        )
        resp.raise_for_status()
        data = resp.json()

        for item in data.get("items", []):
            # Calculate approximate stars per day
            created = datetime.fromisoformat(item["created_at"].replace("Z", "+00:00"))
            age_days = max((datetime.now(created.tzinfo) - created).days, 1)
            stars_per_day = round(item["stargazers_count"] / age_days, 1)

            results.append({
                "url": item["html_url"],
                "owner": item["owner"]["login"],
                "name": item["name"],
                "description": item.get("description", ""),
                "stars": item["stargazers_count"],
                "stars_per_day": stars_per_day,
                "forks": item["forks_count"],
                "language": item.get("language", ""),
                "topics": item.get("topics", []),
                "created_at": item["created_at"],
            })

    return results


def main():
    parser = argparse.ArgumentParser(description="Get GitHub trending repos")
    parser.add_argument("--language", help="Filter by language")
    parser.add_argument("--since", default="weekly", choices=["daily", "weekly", "monthly"])
    args = parser.parse_args()

    try:
        results = get_trending(language=args.language, since=args.since)
        json.dump(results, sys.stdout, ensure_ascii=False, indent=2)
        print()
    except httpx.HTTPStatusError as e:
        json.dump({"error": str(e), "status_code": e.response.status_code}, sys.stdout)
        sys.exit(1)


if __name__ == "__main__":
    main()
