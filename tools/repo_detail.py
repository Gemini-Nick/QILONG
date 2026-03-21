#!/usr/bin/env python3
"""获取单个 GitHub 仓库的详细信息。CC 用此工具深入研究有潜力的项目。

用法:
  python tools/repo_detail.py owner/repo

输出: JSON，包含 readme_content, tree, stars, languages, dependencies 等
"""

import argparse
import base64
import json
import os
import sys

import httpx


def get_repo_detail(owner_repo: str) -> dict:
    """Fetch detailed info about a GitHub repo."""
    token = os.environ.get("GITHUB_TOKEN", "")
    headers = {"Accept": "application/vnd.github.v3+json"}
    if token:
        headers["Authorization"] = f"token {token}"

    owner, repo = owner_repo.split("/", 1)

    with httpx.Client(timeout=30) as client:
        # Basic repo info
        resp = client.get(
            f"https://api.github.com/repos/{owner}/{repo}",
            headers=headers,
        )
        resp.raise_for_status()
        info = resp.json()

        result = {
            "url": info["html_url"],
            "description": info.get("description", ""),
            "stars": info["stargazers_count"],
            "forks": info["forks_count"],
            "language": info.get("language", ""),
            "topics": info.get("topics", []),
            "license": info.get("license", {}).get("spdx_id", ""),
            "created_at": info["created_at"],
            "updated_at": info["updated_at"],
            "open_issues": info["open_issues_count"],
        }

        # Languages
        try:
            resp = client.get(
                f"https://api.github.com/repos/{owner}/{repo}/languages",
                headers=headers,
            )
            resp.raise_for_status()
            result["languages"] = resp.json()
        except Exception:
            result["languages"] = {}

        # README
        try:
            resp = client.get(
                f"https://api.github.com/repos/{owner}/{repo}/readme",
                headers=headers,
            )
            resp.raise_for_status()
            readme_data = resp.json()
            content = base64.b64decode(readme_data["content"]).decode("utf-8", errors="replace")
            # Truncate very long READMEs
            if len(content) > 10000:
                content = content[:10000] + "\n\n... [truncated, total length: {}]".format(len(content))
            result["readme_content"] = content
        except Exception:
            result["readme_content"] = ""

        # File tree (top-level + key directories)
        try:
            resp = client.get(
                f"https://api.github.com/repos/{owner}/{repo}/git/trees/HEAD",
                headers=headers,
            )
            resp.raise_for_status()
            tree_data = resp.json()
            result["tree"] = [
                {"path": item["path"], "type": item["type"]}
                for item in tree_data.get("tree", [])
            ]
        except Exception:
            result["tree"] = []

        # Detect dependencies (requirements.txt, pyproject.toml, package.json)
        deps = {}
        for dep_file in ["requirements.txt", "pyproject.toml", "package.json", "Dockerfile"]:
            try:
                resp = client.get(
                    f"https://api.github.com/repos/{owner}/{repo}/contents/{dep_file}",
                    headers=headers,
                )
                if resp.status_code == 200:
                    file_data = resp.json()
                    content = base64.b64decode(file_data["content"]).decode("utf-8", errors="replace")
                    if len(content) > 5000:
                        content = content[:5000] + "\n... [truncated]"
                    deps[dep_file] = content
            except Exception:
                pass
        result["dependency_files"] = deps

        # Detect hardware signals in dependencies and README
        hw_signals = []
        all_text = result.get("readme_content", "") + " ".join(deps.values())
        all_text_lower = all_text.lower()

        hw_keywords = {
            "CUDA": ["cuda", "nvidia", "cudnn"],
            "HBM": ["hbm", "high bandwidth memory"],
            "TPU": ["tpu", "jax", "xla"],
            "AMD ROCm": ["rocm", "hip", "amd gpu"],
            "Apple Silicon": ["mlx", "apple silicon", "mps"],
            "FP8/FP4": ["fp8", "fp4", "mixed precision"],
            "Multi-GPU": ["distributed training", "deepspeed", "fsdp", "megatron"],
            "Inference Optimized": ["tensorrt", "vllm", "onnx", "triton inference"],
        }
        for signal_name, keywords in hw_keywords.items():
            if any(kw in all_text_lower for kw in keywords):
                hw_signals.append(signal_name)

        result["hardware_signals"] = hw_signals

    return result


def main():
    parser = argparse.ArgumentParser(description="Get GitHub repo details")
    parser.add_argument("repo", help="owner/repo (e.g. pytorch/pytorch)")
    args = parser.parse_args()

    try:
        result = get_repo_detail(args.repo)
        json.dump(result, sys.stdout, ensure_ascii=False, indent=2)
        print()
    except httpx.HTTPStatusError as e:
        json.dump({"error": str(e), "status_code": e.response.status_code}, sys.stdout)
        sys.exit(1)
    except ValueError:
        json.dump({"error": "Invalid repo format. Use owner/repo"}, sys.stdout)
        sys.exit(1)


if __name__ == "__main__":
    main()
