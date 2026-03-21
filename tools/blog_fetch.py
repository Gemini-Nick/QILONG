#!/usr/bin/env python3
"""科技公司技术博客监控工具。

首先尝试 RSS 直连；如果被网络限制，自动回退到 GitHub 搜索
（搜索公司官方 GitHub 仓库的近期更新）作为替代数据源。

用法:
  python tools/blog_fetch.py --source nvidia --days 7
  python tools/blog_fetch.py --all --days 14
  python tools/blog_fetch.py --source nvidia --signal-scan --signals "HBM,FP8,Blackwell"
  python tools/blog_fetch.py --check-sources          # 验证源是否可用

输出: JSON array of {title, url, date, source, summary}
"""

import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta

import httpx

GITHUB_API = "https://api.github.com"

# RSS feeds (primary)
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

# GitHub fallback — company repos/orgs to scan for recent activity
GITHUB_FALLBACK = {
    "nvidia": {
        "name": "NVIDIA Technical Blog",
        "repos": ["NVIDIA/TensorRT-LLM", "NVIDIA/NeMo", "NVIDIA/Megatron-LM",
                  "NVIDIA/cutlass", "NVIDIA/Model-Optimizer"],
        "search_extra": "NVIDIA AI inference GPU",
    },
    "google_ai": {
        "name": "Google AI Blog",
        "repos": ["google-research/google-research", "google-deepmind/gemma"],
        "search_extra": "Google AI research",
    },
    "meta_ai": {
        "name": "Meta AI Research",
        "repos": ["meta-llama/llama", "meta-pytorch/MSLK",
                  "facebookresearch/segment-anything"],
        "search_extra": "Meta AI research",
    },
    "openai": {
        "name": "OpenAI Blog",
        "repos": ["openai/openai-python", "openai/tiktoken"],
        "search_extra": "OpenAI API model",
    },
    "deepmind": {
        "name": "Google DeepMind",
        "repos": ["google-deepmind/alphafold", "google-deepmind/graphcast"],
        "search_extra": "DeepMind research",
    },
    "huggingface": {
        "name": "Hugging Face Blog",
        "repos": ["huggingface/transformers", "huggingface/text-generation-inference",
                  "huggingface/diffusers"],
        "search_extra": "Hugging Face open source model",
    },
}


def _github_headers() -> dict:
    headers = {"Accept": "application/vnd.github.v3+json"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"token {token}"
    return headers


def _is_rss_reachable() -> bool:
    """Quick check if any RSS feed is accessible."""
    try:
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; AutoResearch/1.0)",
            "Accept": "application/xml, text/xml, */*",
        }
        with httpx.Client(timeout=8, follow_redirects=True, headers=headers) as client:
            # Try HuggingFace (usually most accessible)
            resp = client.get("https://huggingface.co/blog/feed.xml")
            return resp.status_code == 200
    except Exception:
        return False


# ── RSS 直连模式 ────────────────────────────────────────────────


def parse_rss(xml_text: str, source_name: str, days: int) -> list[dict]:
    """Parse RSS feed."""
    results = []
    cutoff = datetime.now() - timedelta(days=days)

    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return results

    for item in root.iter("item"):
        title_el = item.find("title")
        link_el = item.find("link")
        pub_date_el = item.find("pubDate")
        desc_el = item.find("description")

        if title_el is None or link_el is None:
            continue

        title = title_el.text or ""
        link = link_el.text or ""

        pub_date = ""
        if pub_date_el is not None and pub_date_el.text:
            pub_date = pub_date_el.text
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


def fetch_blogs_rss(sources: list[str], days: int = 7) -> list[dict]:
    """Fetch blog posts via RSS (direct mode)."""
    all_posts = []
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; AutoResearch/1.0)",
        "Accept": "application/rss+xml, application/xml, text/xml, */*",
    }
    with httpx.Client(timeout=20, follow_redirects=True, headers=headers) as client:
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


# ── GitHub 回退模式 ─────────────────────────────────────────────


def fetch_blogs_github(sources: list[str], days: int = 7) -> list[dict]:
    """Fetch recent activity from company GitHub repos as blog substitute."""
    all_posts = []
    since_date = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%dT00:00:00Z")

    with httpx.Client(timeout=20) as client:
        for source_key in sources:
            if source_key not in GITHUB_FALLBACK:
                continue

            fb = GITHUB_FALLBACK[source_key]

            # Strategy 1: Check recent commits/releases on known repos
            for repo in fb["repos"][:3]:  # limit to 3 repos per source
                try:
                    # Get recent releases
                    resp = client.get(
                        f"{GITHUB_API}/repos/{repo}/releases",
                        params={"per_page": 5},
                        headers=_github_headers(),
                    )
                    if resp.status_code == 200:
                        for release in resp.json():
                            pub_date = release.get("published_at", "")
                            if pub_date and pub_date >= since_date[:10]:
                                body = release.get("body") or ""
                                all_posts.append({
                                    "title": f"[Release] {repo}: {release.get('name', release.get('tag_name', ''))}",
                                    "url": release.get("html_url", ""),
                                    "date": pub_date,
                                    "source": fb["name"],
                                    "summary": re.sub(r"<[^>]+>", "", body)[:300],
                                    "source_method": "github_releases",
                                })

                    # Get recent commits (last page)
                    resp = client.get(
                        f"{GITHUB_API}/repos/{repo}/commits",
                        params={"since": since_date, "per_page": 10},
                        headers=_github_headers(),
                    )
                    if resp.status_code == 200:
                        commits = resp.json()
                        if commits:
                            # Summarize recent commits as a "blog post"
                            messages = []
                            for c in commits[:5]:
                                msg = c.get("commit", {}).get("message", "").split("\n")[0]
                                messages.append(msg)
                            all_posts.append({
                                "title": f"[GitHub Activity] {repo}: {len(commits)} recent commits",
                                "url": f"https://github.com/{repo}/commits",
                                "date": commits[0].get("commit", {}).get("author", {}).get("date", ""),
                                "source": fb["name"],
                                "summary": " | ".join(messages[:5])[:300],
                                "source_method": "github_commits",
                            })

                except Exception:
                    continue

            # Strategy 2: Search for recent repos from the org
            try:
                org = fb["repos"][0].split("/")[0] if fb["repos"] else ""
                if org:
                    pushed_since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
                    resp = client.get(
                        f"{GITHUB_API}/search/repositories",
                        params={
                            "q": f"org:{org} pushed:>{pushed_since}",
                            "sort": "updated",
                            "per_page": 5,
                        },
                        headers=_github_headers(),
                    )
                    if resp.status_code == 200:
                        for item in resp.json().get("items", []):
                            desc = item.get("description") or ""
                            all_posts.append({
                                "title": f"[Active Repo] {item['full_name']}: {desc[:100]}",
                                "url": item.get("html_url", ""),
                                "date": item.get("updated_at", ""),
                                "source": fb["name"],
                                "summary": desc[:300],
                                "source_method": "github_org_search",
                            })
            except Exception:
                pass

    return all_posts


# ── 统一入口 ────────────────────────────────────────────────────


def fetch_blogs(sources: list[str], days: int = 7) -> list[dict]:
    """Fetch blog posts — tries RSS first, falls back to GitHub."""
    if _is_rss_reachable():
        print("[INFO] Using RSS feeds directly", file=sys.stderr)
        return fetch_blogs_rss(sources, days)
    else:
        print("[INFO] RSS feeds unreachable, falling back to GitHub activity scan", file=sys.stderr)
        return fetch_blogs_github(sources, days)


def signal_scan(posts: list[dict], signals: list[str]) -> dict:
    """Count signal keyword mentions in blog posts."""
    counts = {s: 0 for s in signals}
    matching = {s: [] for s in signals}

    for post in posts:
        text = (post.get("title", "") + " " + post.get("summary", "")).lower()
        for signal in signals:
            if signal.lower() in text:
                counts[signal] += 1
                matching[signal].append({"title": post["title"], "url": post["url"]})

    return {
        "total_posts_scanned": len(posts),
        "signal_counts": counts,
        "signal_posts": {k: v[:3] for k, v in matching.items()},
    }


def check_sources() -> list[dict]:
    """Verify which sources are reachable (RSS + GitHub fallback)."""
    results = []

    # Check RSS
    rss_ok = _is_rss_reachable()

    if rss_ok:
        headers = {
            "User-Agent": "Mozilla/5.0 (compatible; AutoResearch/1.0)",
            "Accept": "application/xml, text/xml, */*",
        }
        with httpx.Client(timeout=15, follow_redirects=True, headers=headers) as client:
            for key, src in BLOG_SOURCES.items():
                entry = {"key": key, "name": src["name"], "url": src["url"], "method": "rss"}
                try:
                    resp = client.get(src["url"])
                    entry["status"] = resp.status_code
                    if resp.status_code == 200:
                        try:
                            root = ET.fromstring(resp.text)
                            items = root.iter("item")
                            n_rss = sum(1 for _ in items)
                            ns = {"atom": "http://www.w3.org/2005/Atom"}
                            entries = root.findall("atom:entry", ns)
                            n_atom = len(entries)
                            entry["posts_found"] = n_rss + n_atom
                            entry["valid_feed"] = (n_rss + n_atom) > 0
                        except ET.ParseError:
                            entry["valid_feed"] = False
                            entry["error"] = "Not valid XML"
                    else:
                        entry["valid_feed"] = False
                        entry["error"] = f"HTTP {resp.status_code}"
                except Exception as e:
                    entry["status"] = 0
                    entry["valid_feed"] = False
                    entry["error"] = str(e)
                results.append(entry)
    else:
        # Check GitHub fallback
        with httpx.Client(timeout=15) as client:
            for key, fb in GITHUB_FALLBACK.items():
                entry = {"key": key, "name": fb["name"], "method": "github_fallback"}
                try:
                    repo = fb["repos"][0] if fb["repos"] else None
                    if repo:
                        resp = client.get(
                            f"{GITHUB_API}/repos/{repo}",
                            headers=_github_headers(),
                        )
                        entry["status"] = resp.status_code
                        entry["valid_feed"] = resp.status_code == 200
                        if resp.status_code == 200:
                            data = resp.json()
                            entry["posts_found"] = 0  # will be populated on actual fetch
                            entry["repo_stars"] = data.get("stargazers_count", 0)
                            entry["note"] = "GitHub fallback active (RSS blocked)"
                        else:
                            entry["error"] = f"HTTP {resp.status_code}"
                    else:
                        entry["valid_feed"] = False
                        entry["error"] = "No repos configured"
                except Exception as e:
                    entry["status"] = 0
                    entry["valid_feed"] = False
                    entry["error"] = str(e)
                results.append(entry)

    return results


def main():
    parser = argparse.ArgumentParser(description="Fetch tech company blog posts")
    parser.add_argument("--source", help="Blog source (nvidia, google_ai, meta_ai, openai, deepmind, huggingface)")
    parser.add_argument("--all", action="store_true", help="Fetch from all sources")
    parser.add_argument("--days", type=int, default=7, help="Look back N days")
    parser.add_argument("--signal-scan", action="store_true", help="Run signal frequency scan")
    parser.add_argument("--signals", help="Comma-separated signal keywords")
    parser.add_argument("--check-sources", action="store_true", help="Verify all sources are reachable")
    args = parser.parse_args()

    if args.check_sources:
        results = check_sources()
        json.dump(results, sys.stdout, ensure_ascii=False, indent=2)
        print()
        ok = sum(1 for r in results if r.get("valid_feed"))
        method = results[0].get("method", "unknown") if results else "unknown"
        print(f"\n{ok}/{len(results)} sources working (method: {method}):", file=sys.stderr)
        for r in results:
            status = "OK" if r.get("valid_feed") else "FAILED"
            detail = r.get("note", f"{r.get('posts_found', 0)} posts") if r.get("valid_feed") else r.get("error", "unknown")
            print(f"  [{status}] {r['name']}: {detail}", file=sys.stderr)
        return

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
