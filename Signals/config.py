# -*- coding: utf-8 -*-
"""
全局配置文件
"""

# ── Tushare ──────────────────────────────────────────────
TUSHARE_TOKEN = "35671ecb7ef3524dfcb8f352ad8eabbc9c139b26224b7072363da502"

# ── 实时数据源选择 ────────────────────────────────────────
# USE_FUTU = True  : 使用 FutuSource（需本地运行 FutuOpenD，适合境内 IP）
# USE_FUTU = False : 使用 AKSharePollingSource（无需 OpenD，美国/境外 IP 可用）
USE_FUTU = False

# ── Futu OpenD（USE_FUTU=True 时有效）────────────────────
FUTU_HOST = "127.0.0.1"
FUTU_PORT = 11111

# ── AKShare 轮询配置（USE_FUTU=False 时有效）─────────────
# 轮询间隔（秒）。15min K线建议 20s，30min K线可适当放宽到 30s。
AKSHARE_POLL_INTERVAL = 20

# ── 飞书机器人 ────────────────────────────────────────────
# 在飞书开放平台创建机器人后填入
FEISHU_APP_ID = ""
FEISHU_APP_SECRET = ""
FEISHU_RECEIVE_ID = ""      # 接收人 open_id 或群 chat_id
FEISHU_RECEIVE_TYPE = "chat_id"  # "open_id" 或 "chat_id"

# ── 标的池配置 ────────────────────────────────────────────
MAX_POOL_SIZE = 50          # 标的池上限
SCORE_THRESHOLD = 60        # 评分低于此值淘汰

# ── 监控级别 ──────────────────────────────────────────────
MONITOR_FREQS = ["15min", "30min"]

# ── 用户初始白名单（Futu 格式：市场.代码）────────────────
# A股: SH.600000 / SZ.000001
# 港股: HK.00700
# 美股: US.AAPL
WHITELIST = [
    "SH.601958",   # 金钼股份
]
