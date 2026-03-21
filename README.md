# AutoResearch — CC-Native 科技产业链研究系统

Claude Code 驱动的自主研究系统。从技术采用信号中推导科技产业链的需求变化。

## 核心逻辑

```
arXiv 论文 / GitHub 项目 / 公司技术博客
        ↓ CC 每日扫描
技术采用信号（什么在被快速采用？）
        ↓ CC 推导
产业需求变化（谁的需求在增长？）
        ↓ 查询 supply_chain/*.yaml
全球受益标的（中/美/台/日/韩）
        ↓ CC 撰写
投研报告 → reports/YYYY-MM-DD.md
```

## 分工

| CC 做 | 你做 |
|-------|------|
| 技术信号发现 | 维护产业链知识图谱 (supply_chain/) |
| 产业需求推导 | 审核 CC 的推导是否靠谱 |
| 报告撰写 | 判断具体标的和时机 |

## 使用

```bash
# 手动触发一次研究循环
claude -p "run autoresearch"
```

## 项目结构

```
tools/              CC 使用的 Python 工具脚本
supply_chain/       产业链知识图谱 (YAML，用户维护)
reports/            CC 撰写的每日研究报告
data/               SQLite 数据库 (gitignore)
state/              CC 的研究状态
scripts/            调度脚本
```
