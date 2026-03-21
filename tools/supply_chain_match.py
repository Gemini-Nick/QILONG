#!/usr/bin/env python3
"""产业链信号匹配工具。将技术关键词匹配到 supply_chain/ YAML 中的产业链趋势。

用法:
  python tools/supply_chain_match.py --keywords "HBM,FP8,800G"
  python tools/supply_chain_match.py --text "This paper proposes a new HBM3E-aware memory management..."

输出: JSON，匹配到的产业链趋势和受益公司
"""

import argparse
import json
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    # Fallback: simple YAML parser for our specific format
    yaml = None


def load_yaml_simple(path: str) -> dict:
    """Simple YAML loader that handles our specific format without PyYAML."""
    import re

    with open(path, "r", encoding="utf-8") as f:
        content = f.read()

    # For our use case, we just need to extract signals and company info
    # This is a simplified parser - for production use PyYAML
    trends = []
    current_trend = None

    for line in content.split("\n"):
        stripped = line.strip()

        if stripped.startswith("- name:"):
            if current_trend:
                trends.append(current_trend)
            current_trend = {
                "name": stripped.split(":", 1)[1].strip().strip('"'),
                "signals": [],
                "companies": [],
            }
        elif stripped.startswith('- "') and current_trend and "signals" not in stripped:
            current_trend["signals"].append(stripped.strip('- "'))
        elif stripped.startswith("- {name:") and current_trend:
            # Parse inline dict
            match = re.search(r'name:\s*([^,}]+)', stripped)
            ticker_match = re.search(r'ticker:\s*"?([^",}]+)', stripped)
            market_match = re.search(r'market:\s*(\w+)', stripped)
            if match:
                company = {"name": match.group(1).strip()}
                if ticker_match:
                    company["ticker"] = ticker_match.group(1).strip()
                if market_match:
                    company["market"] = market_match.group(1).strip()
                current_trend["companies"].append(company)

    if current_trend:
        trends.append(current_trend)

    return trends


def load_supply_chain() -> list[dict]:
    """Load all supply chain YAML files."""
    sc_dir = Path(__file__).parent.parent / "supply_chain"
    all_trends = []

    for yaml_file in sc_dir.glob("*.yaml"):
        if yaml is not None:
            with open(yaml_file, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
            if data and "trends" in data:
                for trend in data["trends"]:
                    trend["_source_file"] = yaml_file.stem
                    # Flatten companies from chain
                    companies = []
                    for chain_item in trend.get("chain", []):
                        role = chain_item.get("role", "")
                        for co in chain_item.get("companies", []):
                            co["role"] = role
                            companies.append(co)
                    trend["_all_companies"] = companies
                    all_trends.append(trend)
        else:
            # Fallback simple parser
            trends = load_yaml_simple(str(yaml_file))
            for t in trends:
                t["_source_file"] = yaml_file.stem
                t["_all_companies"] = t.pop("companies", [])
            all_trends.extend(trends)

    return all_trends


def match_signals(keywords: list[str], trends: list[dict]) -> list[dict]:
    """Match keywords against supply chain signals."""
    matches = []
    keywords_lower = [k.lower() for k in keywords]

    for trend in trends:
        trend_signals = [s.lower() for s in trend.get("signals", [])]
        matched_keywords = []

        for kw in keywords_lower:
            for sig in trend_signals:
                if kw in sig or sig in kw:
                    matched_keywords.append(kw)
                    break

        if matched_keywords:
            matches.append({
                "trend": trend.get("name", ""),
                "stage": trend.get("stage", ""),
                "domain": trend.get("_source_file", ""),
                "matched_keywords": list(set(matched_keywords)),
                "beneficiaries": [
                    {
                        "name": co.get("name", ""),
                        "ticker": co.get("ticker", ""),
                        "market": co.get("market", ""),
                        "role": co.get("role", ""),
                    }
                    for co in trend.get("_all_companies", [])
                ],
            })

    return matches


def match_text(text: str, trends: list[dict]) -> list[dict]:
    """Scan free text for supply chain signal matches."""
    text_lower = text.lower()
    matches = []

    for trend in trends:
        matched_signals = []
        for sig in trend.get("signals", []):
            if sig.lower() in text_lower:
                matched_signals.append(sig)

        if matched_signals:
            matches.append({
                "trend": trend.get("name", ""),
                "stage": trend.get("stage", ""),
                "domain": trend.get("_source_file", ""),
                "matched_signals": matched_signals,
                "beneficiaries": [
                    {
                        "name": co.get("name", ""),
                        "ticker": co.get("ticker", ""),
                        "market": co.get("market", ""),
                        "role": co.get("role", ""),
                    }
                    for co in trend.get("_all_companies", [])
                ],
            })

    return matches


def main():
    parser = argparse.ArgumentParser(description="Match signals to supply chain")
    parser.add_argument("--keywords", help="Comma-separated keywords to match")
    parser.add_argument("--text", help="Free text to scan for signals")
    args = parser.parse_args()

    if not args.keywords and not args.text:
        parser.print_help()
        sys.exit(1)

    try:
        trends = load_supply_chain()

        if args.keywords:
            keywords = [k.strip() for k in args.keywords.split(",")]
            results = match_signals(keywords, trends)
        else:
            results = match_text(args.text, trends)

        json.dump(results, sys.stdout, ensure_ascii=False, indent=2)
        print()
    except Exception as e:
        json.dump({"error": str(e)}, sys.stdout)
        sys.exit(1)


if __name__ == "__main__":
    main()
