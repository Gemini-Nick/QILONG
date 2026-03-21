#!/usr/bin/env python3
"""一键验证所有数据源和工具是否可用。

用法:
  python tools/check_all.py
"""

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent.parent
TOOLS_DIR = ROOT / "tools"


def run_tool(args: list[str], timeout: int = 15) -> tuple[bool, str]:
    """Run a tool and return (success, output/error)."""
    try:
        result = subprocess.run(
            [sys.executable] + args,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=str(ROOT),
        )
        if result.returncode == 0:
            return True, result.stdout.strip()
        else:
            error = result.stderr.strip() or result.stdout.strip()
            return False, error
    except subprocess.TimeoutExpired:
        return False, "Timeout"
    except Exception as e:
        return False, str(e)


def check_dependencies():
    """Check Python dependencies."""
    print("=" * 50)
    print("1. Python 依赖检查")
    print("=" * 50)
    deps = {"httpx": "httpx", "yaml": "pyyaml", "dotenv": "python-dotenv"}
    all_ok = True
    for module, package in deps.items():
        try:
            __import__(module)
            print(f"  [OK] {package}")
        except ImportError:
            print(f"  [MISSING] {package} — 运行: pip install {package}")
            all_ok = False
    return all_ok


def check_env():
    """Check environment variables."""
    print("\n" + "=" * 50)
    print("2. 环境变量检查")
    print("=" * 50)

    # Try loading .env
    env_file = ROOT / ".env"
    if env_file.exists():
        from dotenv import load_dotenv
        load_dotenv(env_file)
        print(f"  [OK] .env 文件存在")
    else:
        print(f"  [WARN] .env 文件不存在 — 运行: cp .env.example .env")

    token = os.environ.get("GITHUB_TOKEN", "")
    if token:
        print(f"  [OK] GITHUB_TOKEN 已设置 (长度: {len(token)})")
        return True
    else:
        print(f"  [WARN] GITHUB_TOKEN 未设置 — GitHub API 速率限制为 60 次/小时")
        print(f"         设置后可达 5000 次/小时")
        return False


def check_github():
    """Check GitHub API."""
    print("\n" + "=" * 50)
    print("3. GitHub API")
    print("=" * 50)

    ok, out = run_tool(["tools/github_search.py", "AI agent", "--limit", "2"])
    if ok:
        try:
            data = json.loads(out)
            print(f"  [OK] GitHub Search — 找到 {len(data)} 个结果")
        except json.JSONDecodeError:
            print(f"  [FAIL] GitHub Search — 返回非 JSON: {out[:100]}")
            return False
    else:
        print(f"  [FAIL] GitHub Search — {out[:100]}")
        return False

    ok, out = run_tool(["tools/github_trending.py", "--since", "weekly"])
    if ok:
        try:
            data = json.loads(out)
            print(f"  [OK] GitHub Trending — 找到 {len(data)} 个热门项目")
        except json.JSONDecodeError:
            print(f"  [FAIL] GitHub Trending — 返回非 JSON")
            return False
    else:
        print(f"  [FAIL] GitHub Trending — {out[:100]}")
        return False

    return True


def check_arxiv():
    """Check arXiv API (with GitHub fallback)."""
    print("\n" + "=" * 50)
    print("4. arXiv API")
    print("=" * 50)

    ok, out = run_tool(["tools/arxiv_fetch.py", "--check"])
    if ok:
        try:
            data = json.loads(out)
            if data.get("status") == "ok":
                method = data.get("method", "arxiv_api")
                if method == "github_fallback":
                    print(f"  [OK] arXiv via GitHub 回退 (arXiv API 不可达，使用 GitHub 搜索替代)")
                else:
                    print(f"  [OK] arXiv API 直连")
                return True
        except json.JSONDecodeError:
            pass
    print(f"  [FAIL] arXiv API — {out[:100]}")
    return False


def check_blogs():
    """Check blog RSS sources."""
    print("\n" + "=" * 50)
    print("5. 博客 RSS 源")
    print("=" * 50)

    ok, out = run_tool(["tools/blog_fetch.py", "--check-sources"], timeout=60)
    if ok:
        try:
            data = json.loads(out)
            working = sum(1 for r in data if r.get("valid_feed"))
            total = len(data)
            method = data[0].get("method", "rss") if data else "unknown"
            if method == "github_fallback":
                print(f"  [INFO] RSS 不可达，使用 GitHub 活动扫描替代")
            for r in data:
                if r.get("valid_feed"):
                    note = r.get("note", f"{r.get('posts_found', 0)} 篇文章")
                    print(f"  [OK] {r['name']} — {note}")
                else:
                    print(f"  [FAIL] {r['name']} — {r.get('error', 'unknown')}")
            return working > 0
        except json.JSONDecodeError:
            pass
    print(f"  [FAIL] 无法检测 — {out[:100]}")
    return False


def check_supply_chain():
    """Check supply chain matching."""
    print("\n" + "=" * 50)
    print("6. 产业链匹配")
    print("=" * 50)

    ok, out = run_tool(["tools/supply_chain_match.py", "--keywords", "HBM,CPO,FP8"])
    if ok:
        try:
            data = json.loads(out)
            print(f"  [OK] 匹配到 {len(data)} 个产业链趋势")
            for m in data:
                n_companies = len(m.get("beneficiaries", []))
                print(f"       → {m['trend']} ({m['stage']}) — {n_companies} 家公司")
            return True
        except json.JSONDecodeError:
            pass
    print(f"  [FAIL] 产业链匹配 — {out[:100]}")
    return False


def check_db():
    """Check database."""
    print("\n" + "=" * 50)
    print("7. 数据库")
    print("=" * 50)

    ok, out = run_tool(["tools/db.py", "stats"])
    if ok:
        try:
            data = json.loads(out)
            print(f"  [OK] SQLite 正常 — 已有 {data['total_discoveries']} 条发现")
            return True
        except json.JSONDecodeError:
            pass
    print(f"  [FAIL] 数据库 — {out[:100]}")
    return False


def main():
    print("AutoResearch 系统健康检查")
    print("=" * 50)
    print()

    results = {}
    results["dependencies"] = check_dependencies()
    results["env"] = check_env()
    results["github"] = check_github()
    results["arxiv"] = check_arxiv()
    results["blogs"] = check_blogs()
    results["supply_chain"] = check_supply_chain()
    results["db"] = check_db()

    # Summary
    print("\n" + "=" * 50)
    print("总结")
    print("=" * 50)

    ok_count = sum(1 for v in results.values() if v)
    total = len(results)
    print(f"\n  {ok_count}/{total} 项检查通过\n")

    critical = ["dependencies", "github", "supply_chain", "db"]
    critical_ok = all(results[k] for k in critical)

    if critical_ok:
        print("  核心功能正常! 可以运行: claude -p \"run autoresearch\"")
        if not results["arxiv"]:
            print("  (arXiv 不可用，CC 会跳过论文搜索)")
        if not results["blogs"]:
            print("  (部分博客源不可用，CC 会跳过对应博客)")
    else:
        failed = [k for k in critical if not results[k]]
        print(f"  关键组件异常: {', '.join(failed)}")
        print("  请先修复以上问题再运行 autoresearch。")


if __name__ == "__main__":
    main()
