# AutoResearch — CC-Native 科技产业链研究系统

Claude Code 驱动的自主研究系统。从技术采用信号中推导科技产业链的需求变化，匹配全球受益标的。

## 核心逻辑

```
arXiv 论文 / GitHub 项目 / 公司技术博客 (NVIDIA, Google, Meta...)
        ↓ CC 每日扫描 + 信号频率统计
技术采用信号（什么在被快速采用？FP8? HBM? CPO?）
        ↓ CC 推导产业链含义
产业需求变化（谁的需求在增长？）
        ↓ 查询 supply_chain/*.yaml 知识图谱
全球受益标的（中/美/台/日/韩）
        ↓ CC 撰写
投研报告 → reports/YYYY-MM-DD.md
```

## 人机分工

| CC 做 | 你做 |
|-------|------|
| 扫描 arXiv/GitHub/技术博客 | 维护产业链知识图谱 (`supply_chain/*.yaml`) |
| 检测技术信号频率变化 | 审核 CC 的产业链推导 |
| 匹配信号到产业链趋势 | 判断具体标的和投资时机 |
| 撰写每日研究报告 | 根据市场反馈修正图谱 |

维护 YAML 图谱的过程就是投研能力的刻意练习——强迫自己结构化思考"这个技术趋势到底利好产业链哪个环节"。

## 快速开始

```bash
# 1. 安装依赖
pip install httpx pyyaml python-dotenv

# 2. 配置 GitHub Token (提高 API 速率限制)
cp .env.example .env
# 编辑 .env 填入你的 GitHub Personal Access Token

# 3. 验证所有数据源是否可用
python tools/arxiv_fetch.py --check              # arXiv API
python tools/blog_fetch.py --check-sources        # 博客 RSS 源
python tools/github_search.py "AI" --limit 3      # GitHub Search API
python tools/github_trending.py --since daily      # GitHub Trending
python tools/supply_chain_match.py --keywords "HBM" # 产业链匹配

# 4. 触发完整研究循环
claude -p "run autoresearch"
```

## 工具一览

| 工具 | 功能 | 示例 |
|------|------|------|
| `github_search.py` | 搜索 GitHub 仓库 | `python tools/github_search.py "HBM memory" --min-stars 50` |
| `github_trending.py` | 获取 Trending 仓库 | `python tools/github_trending.py --language python --since weekly` |
| `arxiv_fetch.py` | 搜索 arXiv 论文 + 信号扫描 | `python tools/arxiv_fetch.py --categories cs.LG --signal-scan --signals "HBM,FP8"` |
| `blog_fetch.py` | 科技公司技术博客监控 | `python tools/blog_fetch.py --all --signal-scan --signals "Blackwell,CPO"` |
| `repo_detail.py` | 仓库深度分析 (含硬件需求检测) | `python tools/repo_detail.py sgl-project/sglang` |
| `supply_chain_match.py` | 技术信号 → 产业链受益标的 | `python tools/supply_chain_match.py --keywords "HBM,FP8,CPO"` |
| `db.py` | SQLite 存储/去重/趋势追踪 | `python tools/db.py stats` |

## 产业链知识图谱

`supply_chain/` 目录下的 YAML 文件是系统最核心的资产：

| 文件 | 覆盖范围 | 示例标的 |
|------|---------|---------|
| `ai_compute.yaml` | GPU/HBM/封装 | NVIDIA, SK Hynix, TSMC, 长电科技 |
| `ai_networking.yaml` | 光模块/CPO/CXL | 中际旭创, Broadcom, 天孚通信, 住友电工 |
| `ai_software.yaml` | 框架/推理优化/Agent | Meta, Google, Qualcomm, MediaTek |
| `semiconductor.yaml` | 设备/材料/EDA | ASML, TEL, 信越化学, Synopsys |

每个 YAML 文件结构：
```yaml
trends:
  - name: "HBM 高带宽内存需求爆发"
    signals: ["HBM", "HBM3E", "high bandwidth memory"]  # CC 匹配用
    stage: "growing"                                       # early/growing/mature
    chain:
      - role: HBM 制造
        companies:
          - {name: SK Hynix, ticker: "000660.KS", market: KR}
          - {name: Micron, ticker: "MU", market: US}
```

## 项目结构

```
data-flow/
├── CLAUDE.md              # CC 的研究指令（自主研究循环定义）
├── DISCOVERIES.md         # CC 自动维护的精选发现列表
├── supply_chain/          # 产业链知识图谱（你维护，CC 查询）
│   ├── ai_compute.yaml
│   ├── ai_networking.yaml
│   ├── ai_software.yaml
│   └── semiconductor.yaml
├── tools/                 # CC 使用的 Python 工具
│   ├── github_search.py
│   ├── github_trending.py
│   ├── arxiv_fetch.py
│   ├── blog_fetch.py
│   ├── repo_detail.py
│   ├── supply_chain_match.py
│   └── db.py
├── reports/               # 每日研究报告 (CC 撰写)
├── data/                  # SQLite 数据库 (gitignore)
└── state/                 # 研究状态 (上次运行、趋势追踪)
```

## 设计理念

**CC 是研究员大脑，Python 工具是手脚，YAML 图谱是产业链认知沉淀。**

- 不需要 Anthropic API Key — CC 本身就是 AI 引擎
- 极简依赖 — 只需 `httpx` + `pyyaml`
- 信号驱动 — 不是泛泛找项目，而是追踪技术采用曲线推导产业需求
- 全球视野 — 产业链映射覆盖中/美/台/日/韩
