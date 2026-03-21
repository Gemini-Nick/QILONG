#!/usr/bin/env python3
"""科技公司技术博客监控工具。抓取 NVIDIA, Google AI, Meta AI 等技术博客更新。

用法:
  python tools/blog_fetch.py --source nvidia --days 7
  python tools/blog_fetch.py --all --days 14
  python tools/blog_fetch.py --source nvidia --signal-scan --signals "HBM,FP8,Blackwell"

输出: JSON array of {title, url, date, source, summary}
"""

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

import httpx

# Tech company blog RSS/Atom feeds
BLOG_SOURCES = {
    "nvidia": {
        "name": "NVIDIA Technical Blog",
        "url": "https://developer.nvidia.com/blog/feed/",
        "type": "rss",
    },
    "google_ai": {
        "name": "Google AI Blog",
        "url": "https://blog.research.google/feeds/posts/default?alt=rss",
        "type": "rss",
    },
    "meta_ai": {
        "name": "Meta AI Research",
        "url": "https://ai.meta.com/blog/rss/",
        "type": "rss",
    },
    "openai": {
        "name": "OpenAI Blog",
        "url": "https://openai.com/blog/rss.xml",
        "type": "rss",
    },
    "deepmind": {
        "name": "Google DeepMind",
        "url": "https://deepmind.google/blog/rss.xml",
        "type": "rss",
    },
    "huggingface": {
        "name": "Hugging Face Blog",
        "url": "https://huggingface.co/blog/feed.xml",
        "type": "atom",
    },
}


def parse_rss(xml_text: str, source_name: str, days: int) -> list[dict]:
    """Parse RSS feed."""
    results = []
    cutoff = datetime.now() - timedelta(days=days)

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return results

    # Try RSS 2.0 format
    for item in root.iter("item"):
        title_el = item.find("title")
        link_el = item.find("link")
        pub_date_el = item.find("pubDate")
        desc_el = item.find("description")

        if title_el is None or link_el is None:
            continue

        title = title_el.text or ""
        link = link_el.text or ""

        # Parse date (best effort)
        pub_date = ""
        if pub_date_el is not None and pub_date_el.text:
            pub_date = pub_date_el.text
            # Try to filter by date
            try:
                for fmt in [
                    "%a, %d %b %Y %H:%M:%S %z",
                    "%a, %d %b %Y %H:%M:%S %Z",
                    "%Y-%m-%dT%H:%M:%S%z",
                ]:
                    try:
                        dt = datetime.strptime(pub_date.strip(), fmt)
                        if dt.replace(tzinfo=None) < cutoff:
                            continue
                        break
                    except ValueError:
                        continue
            except Exception:
                pass

        summary = ""
        if desc_el is not None and desc_el.text:
            # Strip HTML tags for a clean summary
            summary = re.sub(r"<[^>]+>", "", desc_el.text)[:300]

        results.append({
            "title": title.strip(),
            "url": link.strip(),
            "date": pub_date,
            "source": source_name,
            "summary": summary.strip(),
        })

    return results


def parse_atom(xml_text: str, source_name: str, days: int) -> list[dict]:
    """Parse Atom feed."""
    results = []
    ns = {"atom": "http://www.w3.org/2005/Atom"}

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return results

    for entry in root.findall("atom:entry", ns):
        title_el = entry.find("atom:title", ns)
        link_el = entry.find("atom:link", ns)
        updated_el = entry.find("atom:updated", ns)
        summary_el = entry.find("atom:summary", ns) or entry.find("atom:content", ns)

        if title_el is None:
            continue

        title = title_el.text or ""
        link = link_el.get("href", "") if link_el is not None else ""
        date = updated_el.text if updated_el is not None else ""
        summary = ""
        if summary_el is not None and summary_el.text:
            summary = re.sub(r"<[^>]+>", "", summary_el.text)[:300]

        results.append({
            "title": title.strip(),
            "url": link.strip(),
            "date": date,
            "source": source_name,
            "summary": summary.strip(),
        })

    return results


def fetch_blogs(sources: list[str], days: int = 7) -> list[dict]:
    """Fetch blog posts from specified sources."""
    all_posts = []

    with httpx.Client(timeout=20, follow_redirects=True) as client:
        for source_key in sources:
            if source_key not in BLOG_SOURCES:
                continue

            src = BLOG_SOURCES[source_key]
            try:
                resp = client.get(src["url"])
                resp.raise_for_status()

                if src["type"] == "atom":
                    posts = parse_atom(resp.text, src["name"], days)
                else:
                    posts = parse_rss(resp.text, src["name"], days)

                all_posts.extend(posts)
            except Exception as e:
                all_posts.append({
                    "title": f"[ERROR fetching {src['name']}]",
                    "url": src["url"],
                    "date": "",
                    "source": src["name"],
                    "summary": str(e),
                })

    return all_posts


def signal_scan(posts: list[dict], signals: list[str]) -> dict:
    """Count signal keyword mentions in blog posts."""
    counts = {s: 0 for s in signals}
    matching = {s: [] for s in signals}

    for post in posts:
        text = (post["title"] + " " + post["summary"]).lower()
        for signal in signals:
            if signal.lower() in text:
                counts[signal] += 1
                matching[signal].append({"title": post["title"], "url": post["url"]})

    return {
        "total_posts_scanned": len(posts),
        "signal_counts": counts,
        "signal_posts": {k: v[:3] for k, v in matching.items()},
    }


def main():
    parser = argparse.ArgumentParser(description="Fetch tech company blog posts")
    parser.add_argument("--source", help="Blog source (nvidia, google_ai, meta_ai, openai, deepmind, huggingface)")
    parser.add_argument("--all", action="store_true", help="Fetch from all sources")
    parser.add_argument("--days", type=int, default=7, help="Look back N days")
    parser.add_argument("--signal-scan", action="store_true", help="Run signal frequency scan")
    parser.add_argument("--signals", help="Comma-separated signal keywords")
    args = parser.parse_args()

    if args.all:
        sources = list(BLOG_SOURCES.keys())
    elif args.source:
        sources = [args.source]
    else:
        sources = list(BLOG_SOURCES.keys())

    try:
        posts = fetch_blogs(sources, days=args.days)

        if args.signal_scan and args.signals:
            signal_list = [s.strip() for s in args.signals.split(",")]
            scan = signal_scan(posts, signal_list)
            output = {"posts": posts, "signal_analysis": scan}
        else:
            output = posts

        json.dump(output, sys.stdout, ensure_ascii=False, indent=2)
        print()
    except Exception as e:
        json.dump({"error": str(e)}, sys.stdout)
        sys.exit(1)


if __name__ == "__main__":
    main()
