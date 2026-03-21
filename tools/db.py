#!/usr/bin/env python3
"""SQLite 数据库工具。存储、查询、去重已发现的项目。

用法:
  python tools/db.py add --url URL --score 0.85 --summary "..." --tags "quant,rl" --signals "HBM,CUDA"
  python tools/db.py check --urls URL1,URL2,URL3
  python tools/db.py list --top 50 --tag "quant"
  python tools/db.py stats
  python tools/db.py trends --days 30
"""

import argparse
import json
import os
import sqlite3
import sys
from datetime import datetime, timedelta
from pathlib import Path

DB_PATH = Path(__file__).parent.parent / "data" / "autoresearch.db"


def get_db() -> sqlite3.Connection:
    """Get database connection, creating tables if needed."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    conn.execute("""
        CREATE TABLE IF NOT EXISTS discoveries (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            url TEXT UNIQUE NOT NULL,
            name TEXT,
            owner TEXT,
            summary TEXT,
            score REAL,
            tags TEXT,                  -- comma-separated
            hardware_signals TEXT,      -- comma-separated hardware signals detected
            supply_chain_hits TEXT,     -- comma-separated matched supply chain trends
            stars INTEGER,
            language TEXT,
            source TEXT,               -- github_search, arxiv, trending, blog, etc.
            discovered_at TEXT DEFAULT (datetime('now')),
            report_date TEXT           -- which daily report included this
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS signal_tracking (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            signal_name TEXT NOT NULL,
            mention_count INTEGER DEFAULT 0,
            source TEXT,               -- arxiv, github, blog
            UNIQUE(date, signal_name, source)
        )
    """)
    conn.commit()
    return conn


def cmd_add(args):
    """Add a new discovery."""
    conn = get_db()
    try:
        conn.execute(
            """INSERT OR REPLACE INTO discoveries
               (url, name, owner, summary, score, tags, hardware_signals,
                supply_chain_hits, stars, language, source, report_date)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                args.url,
                args.name or "",
                args.owner or "",
                args.summary or "",
                args.score or 0,
                args.tags or "",
                args.signals or "",
                args.chain_hits or "",
                args.stars or 0,
                args.language or "",
                args.source or "manual",
                args.report_date or datetime.now().strftime("%Y-%m-%d"),
            ),
        )
        conn.commit()
        json.dump({"status": "ok", "url": args.url}, sys.stdout)
    except sqlite3.IntegrityError:
        json.dump({"status": "duplicate", "url": args.url}, sys.stdout)
    finally:
        conn.close()


def cmd_check(args):
    """Check which URLs are new (not in database)."""
    conn = get_db()
    urls = [u.strip() for u in args.urls.split(",") if u.strip()]
    existing = set()
    for url in urls:
        row = conn.execute("SELECT url FROM discoveries WHERE url = ?", (url,)).fetchone()
        if row:
            existing.add(url)
    conn.close()

    new_urls = [u for u in urls if u not in existing]
    json.dump({"new": new_urls, "existing": list(existing)}, sys.stdout)


def cmd_list(args):
    """List top discoveries."""
    conn = get_db()
    query = "SELECT * FROM discoveries"
    params = []

    if args.tag:
        query += " WHERE tags LIKE ?"
        params.append(f"%{args.tag}%")

    query += " ORDER BY score DESC, stars DESC"

    if args.top:
        query += " LIMIT ?"
        params.append(args.top)

    rows = conn.execute(query, params).fetchall()
    conn.close()

    results = [dict(row) for row in rows]
    json.dump(results, sys.stdout, ensure_ascii=False, indent=2)


def cmd_stats(args):
    """Show database statistics."""
    conn = get_db()
    total = conn.execute("SELECT COUNT(*) FROM discoveries").fetchone()[0]

    # By tag
    rows = conn.execute("SELECT tags FROM discoveries WHERE tags != ''").fetchall()
    tag_counts = {}
    for row in rows:
        for tag in row[0].split(","):
            tag = tag.strip()
            if tag:
                tag_counts[tag] = tag_counts.get(tag, 0) + 1

    # By source
    source_counts = {}
    rows = conn.execute(
        "SELECT source, COUNT(*) FROM discoveries GROUP BY source"
    ).fetchall()
    for row in rows:
        source_counts[row[0] or "unknown"] = row[1]

    # By hardware signal
    signal_counts = {}
    rows = conn.execute(
        "SELECT hardware_signals FROM discoveries WHERE hardware_signals != ''"
    ).fetchall()
    for row in rows:
        for sig in row[0].split(","):
            sig = sig.strip()
            if sig:
                signal_counts[sig] = signal_counts.get(sig, 0) + 1

    # Recent discoveries
    recent = conn.execute(
        "SELECT url, name, score, discovered_at FROM discoveries ORDER BY discovered_at DESC LIMIT 5"
    ).fetchall()

    conn.close()

    json.dump(
        {
            "total_discoveries": total,
            "by_tag": tag_counts,
            "by_source": source_counts,
            "hardware_signal_frequency": signal_counts,
            "recent_5": [dict(r) for r in recent],
        },
        sys.stdout,
        ensure_ascii=False,
        indent=2,
    )


def cmd_track_signal(args):
    """Record a signal mention count for trend tracking."""
    conn = get_db()
    date = args.date or datetime.now().strftime("%Y-%m-%d")
    conn.execute(
        """INSERT OR REPLACE INTO signal_tracking (date, signal_name, mention_count, source)
           VALUES (?, ?, ?, ?)""",
        (date, args.signal, args.count, args.source or "mixed"),
    )
    conn.commit()
    conn.close()
    json.dump({"status": "ok"}, sys.stdout)


def cmd_trends(args):
    """Show signal mention trends over time."""
    conn = get_db()
    days = args.days or 30
    since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")

    rows = conn.execute(
        """SELECT signal_name, date, mention_count, source
           FROM signal_tracking
           WHERE date >= ?
           ORDER BY signal_name, date""",
        (since,),
    ).fetchall()
    conn.close()

    # Group by signal
    trends = {}
    for row in rows:
        name = row[0]
        if name not in trends:
            trends[name] = []
        trends[name].append({"date": row[1], "count": row[2], "source": row[3]})

    json.dump(trends, sys.stdout, ensure_ascii=False, indent=2)


def main():
    parser = argparse.ArgumentParser(description="AutoResearch database")
    sub = parser.add_subparsers(dest="command")

    # add
    p_add = sub.add_parser("add", help="Add a discovery")
    p_add.add_argument("--url", required=True)
    p_add.add_argument("--name")
    p_add.add_argument("--owner")
    p_add.add_argument("--summary")
    p_add.add_argument("--score", type=float)
    p_add.add_argument("--tags")
    p_add.add_argument("--signals", help="Hardware signals detected")
    p_add.add_argument("--chain-hits", help="Supply chain trends matched")
    p_add.add_argument("--stars", type=int)
    p_add.add_argument("--language")
    p_add.add_argument("--source", default="manual")
    p_add.add_argument("--report-date")

    # check
    p_check = sub.add_parser("check", help="Check which URLs are new")
    p_check.add_argument("--urls", required=True, help="Comma-separated URLs")

    # list
    p_list = sub.add_parser("list", help="List discoveries")
    p_list.add_argument("--top", type=int, default=50)
    p_list.add_argument("--tag")

    # stats
    sub.add_parser("stats", help="Show statistics")

    # track-signal
    p_track = sub.add_parser("track-signal", help="Record signal mention count")
    p_track.add_argument("--signal", required=True)
    p_track.add_argument("--count", type=int, required=True)
    p_track.add_argument("--date")
    p_track.add_argument("--source")

    # trends
    p_trends = sub.add_parser("trends", help="Show signal trends")
    p_trends.add_argument("--days", type=int, default=30)

    args = parser.parse_args()

    if not args.command:
        parser.print_help()
        sys.exit(1)

    cmd_map = {
        "add": cmd_add,
        "check": cmd_check,
        "list": cmd_list,
        "stats": cmd_stats,
        "track-signal": cmd_track_signal,
        "trends": cmd_trends,
    }
    cmd_map[args.command](args)
    print()  # trailing newline


if __name__ == "__main__":
    main()
