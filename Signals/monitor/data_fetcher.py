# -*- coding: utf-8 -*-
"""
三数据源统一接口，统一输出 czsc.RawBar 列表

- TushareSource : A股日线盘后分析
- AKShareSource : A股/港股/美股 历史K线，候选池筛选
- FutuSource     : 盘中实时 15min/30min K线订阅
"""

import sys
import warnings
import pandas as pd
from datetime import datetime
from typing import List, Optional, Callable

warnings.filterwarnings("ignore")

# 统一使用已安装的 czsc（0.10.11，Rust 加速版）
from czsc import RawBar, Freq


# ─────────────────────────────────────────────────────────
# 工具：DataFrame → RawBar 列表
# ─────────────────────────────────────────────────────────
def _to_raw_bars(df: pd.DataFrame, symbol: str, freq: Freq,
                 dt_col: str, o: str, h: str, l: str, c: str,
                 v: str, a: Optional[str] = None) -> List[RawBar]:
    """通用 DataFrame → RawBar 转换"""
    bars = []
    df = df.sort_values(dt_col).reset_index(drop=True)
    for i, row in df.iterrows():
        amount = int(float(row[a])) if a and a in row and pd.notna(row[a]) else 0
        vol = float(row[v]) if pd.notna(row[v]) else 0
        bars.append(RawBar(
            symbol=symbol,
            dt=pd.to_datetime(row[dt_col]),
            id=i,
            freq=freq,
            open=float(row[o]),
            high=float(row[h]),
            low=float(row[l]),
            close=float(row[c]),
            vol=int(vol),
            amount=amount,
        ))
    return bars


# ─────────────────────────────────────────────────────────
# 1. Tushare — A股日线（盘后）
# ─────────────────────────────────────────────────────────
class TushareSource:
    """A股日线历史数据，适合盘后缠论分析"""

    def __init__(self, token: str):
        import tushare as ts
        ts.set_token(token)
        self._ts = ts

    def get_daily(self, symbol: str, sdt: str, edt: str,
                  adj: str = "qfq") -> List[RawBar]:
        """
        获取 A股日线 RawBar

        :param symbol: Tushare 格式代码，如 '601958.SH'
        :param sdt: 开始日期 'YYYYMMDD'
        :param edt: 结束日期 'YYYYMMDD'
        :param adj: 复权 qfq/hfq/None
        """
        df = self._ts.pro_bar(ts_code=symbol, adj=adj, freq="D",
                              start_date=sdt, end_date=edt)
        if df is None or df.empty:
            return []
        df = df.rename(columns={"trade_date": "dt"})
        return _to_raw_bars(df, symbol, Freq.D,
                            "dt", "open", "high", "low", "close", "vol", "amount")


# ─────────────────────────────────────────────────────────
# 2. AKShare — A股/港股/美股 历史K线（免费，盘后）
# ─────────────────────────────────────────────────────────
class AKShareSource:
    """
    多市场历史K线，完全免费无限制
    支持：A股（日线+分钟线）/ 港股（日线）/ 美股（日线）
    """

    # AKShare A股 symbol 前缀映射
    _A_PREFIX = {"SH": "sh", "SZ": "sz", "BJ": "bj"}

    def _futu_to_ak_a(self, futu_code: str) -> tuple:
        """SH.601958 → ('sh601958', '601958')"""
        mkt, code = futu_code.split(".")
        return self._A_PREFIX.get(mkt, "sh") + code, code

    def get_a_daily(self, futu_code: str, sdt: str, edt: str,
                    adj: str = "qfq") -> List[RawBar]:
        """A股日线（完整历史）"""
        import akshare as ak
        ak_sym, pure_code = self._futu_to_ak_a(futu_code)
        df = ak.stock_zh_a_hist(symbol=pure_code, period="daily",
                                 start_date=sdt.replace("-", ""),
                                 end_date=edt.replace("-", ""),
                                 adjust=adj)
        if df is None or df.empty:
            return []
        df = df.rename(columns={"日期": "dt", "开盘": "open", "最高": "high",
                                 "最低": "low", "收盘": "close", "成交量": "vol",
                                 "成交额": "amount"})
        return _to_raw_bars(df, futu_code, Freq.D,
                            "dt", "open", "high", "low", "close", "vol", "amount")

    def get_a_minute(self, futu_code: str, freq: Freq) -> List[RawBar]:
        """
        A股分钟线（近 5 天，无复权）
        freq: Freq.F15 / Freq.F30
        """
        import akshare as ak
        ak_sym, _ = self._futu_to_ak_a(futu_code)
        period_map = {"1分钟": "1", "5分钟": "5", "15分钟": "15",
                      "30分钟": "30", "60分钟": "60"}
        period = period_map.get(freq.value, "15")
        df = ak.stock_zh_a_minute(symbol=ak_sym, period=period, adjust="")
        if df is None or df.empty:
            return []
        df = df.rename(columns={"day": "dt", "volume": "vol"})
        return _to_raw_bars(df, futu_code, freq,
                            "dt", "open", "high", "low", "close", "vol", "amount")

    def get_hk_daily(self, futu_code: str, adj: str = "qfq") -> List[RawBar]:
        """港股日线（完整历史），futu_code: HK.00700"""
        import akshare as ak
        _, code = futu_code.split(".")
        df = ak.stock_hk_daily(symbol=code, adjust=adj)
        if df is None or df.empty:
            return []
        df = df.rename(columns={"date": "dt", "volume": "vol"})
        df["amount"] = 0
        return _to_raw_bars(df, futu_code, Freq.D,
                            "dt", "open", "high", "low", "close", "vol", "amount")

    def get_us_daily(self, futu_code: str, adj: str = "qfq") -> List[RawBar]:
        """美股日线（完整历史），futu_code: US.AAPL"""
        import akshare as ak
        _, ticker = futu_code.split(".")
        df = ak.stock_us_daily(symbol=ticker, adjust=adj)
        if df is None or df.empty:
            return []
        df = df.rename(columns={"date": "dt", "volume": "vol"})
        df["amount"] = 0
        return _to_raw_bars(df, futu_code, Freq.D,
                            "dt", "open", "high", "low", "close", "vol", "amount")


# ─────────────────────────────────────────────────────────
# 3. AKShare 轮询 — 沪深 A股盘中实时 K线（美国 IP 可用）
# ─────────────────────────────────────────────────────────
class AKSharePollingSource:
    """
    AKShare 轮询版实时数据源，接口与 FutuSource 完全兼容。

    适用场景：
      - 服务器位于美国等境外，Futu API 对沪深数据有地区限制
      - 无法或不便安装 FutuOpenD 网关

    原理：
      定期调用 AKShare stock_zh_a_minute 接口，
      比对上次已发送的 K 线时间戳，检测新收盘 K 线并触发回调。
      对 15min/30min 级别，建议 poll_interval=20s，延迟可控。

    限制：
      - 仅支持 A 股（SH/SZ/BJ）分钟线
      - 历史初始化深度约 5 个交易日（AKShare 接口限制）
      - 数据无复权
    """

    _FREQ_MINUTES = {
        "1分钟": 1, "5分钟": 5, "15分钟": 15, "30分钟": 30, "60分钟": 60,
    }

    def __init__(self, poll_interval: int = 20):
        """
        :param poll_interval: 轮询间隔（秒）。
                              建议 15–30s；过短会频繁请求 AKShare，
                              过长可能漏报（极少见于 15min 级别）。
        """
        self.poll_interval = poll_interval
        self._ak = AKShareSource()
        self._handler_cb: Optional[Callable] = None
        self._subscriptions: List[tuple] = []     # [(code, freq), ...]
        self._last_dt: dict = {}                  # {(code, freq.value): datetime}
        self._running = False
        self._thread = None

    def connect(self):
        """兼容 FutuSource 接口，无需实际连接"""
        return self

    def set_bar_callback(self, callback: Callable[[str, Freq, "RawBar"], None]):
        """设置 K 线回调，签名与 FutuSource 相同"""
        self._handler_cb = callback

    def subscribe(self, codes: List[str], freqs: List[Freq]):
        """
        订阅实时 K 线。
        首次调用时记录当前最新 K 线时间戳，避免将历史数据误发为新 K 线。
        """
        self._subscriptions = [(code, freq) for code in codes for freq in freqs]
        for code, freq in self._subscriptions:
            key = (code, freq.value)
            if key not in self._last_dt:
                try:
                    bars = self._ak.get_a_minute(code, freq)
                    self._last_dt[key] = bars[-1].dt if bars else None
                except Exception:
                    self._last_dt[key] = None
        if not self._running:
            self._start_polling()
        return 0, "OK"

    def get_history_bars(self, futu_code: str, freq: Freq,
                         num: int = 500) -> List[RawBar]:
        """
        返回历史 K 线用于初始化 CZSC 对象。
        AKShare 约 5 个交易日，15min 级别约 80 根，满足基础缠论初始化。
        """
        return self._ak.get_a_minute(futu_code, freq)

    def close(self):
        """停止轮询线程"""
        self._running = False
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=5)

    # ── 内部轮询逻辑 ──────────────────────────────────────

    def _start_polling(self):
        import threading
        self._running = True
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()

    def _poll_loop(self):
        import time
        while self._running:
            try:
                self._poll_once()
            except Exception:
                pass
            time.sleep(self.poll_interval)

    def _poll_once(self):
        now = datetime.now()
        for code, freq in self._subscriptions:
            try:
                bars = self._ak.get_a_minute(code, freq)
                if not bars:
                    continue
                key = (code, freq.value)
                last_dt = self._last_dt.get(key)
                delta_min = self._FREQ_MINUTES.get(freq.value, 15)
                for bar in bars:
                    # 只发射已收盘 K 线：K 线结束时刻 < 当前时刻
                    bar_end = bar.dt + pd.Timedelta(minutes=delta_min)
                    if bar_end > now:
                        continue
                    if last_dt is None or bar.dt > last_dt:
                        last_dt = bar.dt
                        self._last_dt[key] = bar.dt
                        if self._handler_cb:
                            self._handler_cb(code, freq, bar)
            except Exception:
                pass


# ─────────────────────────────────────────────────────────
# 数据源工厂 — 根据配置自动选择实时数据源
# ─────────────────────────────────────────────────────────
def create_realtime_source(use_futu: bool = True,
                            futu_host: str = "127.0.0.1",
                            futu_port: int = 11111,
                            poll_interval: int = 20):
    """
    实时数据源工厂函数。

    :param use_futu:      True → FutuSource（需本地 FutuOpenD，境内 IP）
                          False → AKSharePollingSource（无需 OpenD，美国 IP 可用）
    :param futu_host:     FutuOpenD 地址（use_futu=True 时有效）
    :param futu_port:     FutuOpenD 端口（use_futu=True 时有效）
    :param poll_interval: 轮询间隔秒数（use_futu=False 时有效）
    :return: 已 connect() 的数据源对象
    """
    if use_futu:
        return FutuSource(host=futu_host, port=futu_port).connect()
    return AKSharePollingSource(poll_interval=poll_interval).connect()


# ─────────────────────────────────────────────────────────
# 4. Futu — 盘中实时 K线订阅（需境内 IP + FutuOpenD）
# ─────────────────────────────────────────────────────────
class FutuSource:
    """
    盘中实时订阅，K线收盘时自动回调
    需要本地运行 FutuOpenD 网关（默认 127.0.0.1:11111）
    """

    def __init__(self, host: str = "127.0.0.1", port: int = 11111):
        self.host = host
        self.port = port
        self._ctx = None
        self._handler_cb: Optional[Callable] = None

    def connect(self):
        from futu import OpenQuoteContext
        self._ctx = OpenQuoteContext(host=self.host, port=self.port)
        return self

    def set_bar_callback(self, callback: Callable[[str, Freq, RawBar], None]):
        """
        设置 K 线回调函数
        callback(futu_code: str, freq: Freq, bar: RawBar)
        """
        from futu import CurKlineHandlerBase, RET_OK

        source = self

        class _Handler(CurKlineHandlerBase):
            def on_recv_rsp(self, rsp_pb):
                ret, data = super().on_recv_rsp(rsp_pb)
                if ret != RET_OK or data is None or data.empty:
                    return ret, data
                for _, row in data.iterrows():
                    freq = source._kltype_to_freq(row.get("k_type", "K_15M"))
                    bar = RawBar(
                        symbol=row["code"],
                        dt=pd.to_datetime(row["time_key"]),
                        id=0,
                        freq=freq,
                        open=float(row["open"]),
                        high=float(row["high"]),
                        low=float(row["low"]),
                        close=float(row["close"]),
                        vol=int(row["volume"]),
                        amount=int(float(row.get("turnover", 0))),
                    )
                    callback(row["code"], freq, bar)
                return ret, data

        self._ctx.set_handler(_Handler())

    def subscribe(self, codes: List[str], freqs: List[Freq]):
        """订阅实时 K 线"""
        from futu import SubType
        freq_map = {
            "1分钟": SubType.K_1M, "5分钟": SubType.K_5M,
            "15分钟": SubType.K_15M, "30分钟": SubType.K_30M,
            "60分钟": SubType.K_60M,
        }
        sub_types = [freq_map[f.value] for f in freqs if f.value in freq_map]
        ret, data = self._ctx.subscribe(codes, sub_types)
        return ret, data

    def get_history_bars(self, futu_code: str, freq: Freq,
                         num: int = 500) -> List[RawBar]:
        """拉取历史K线用于初始化 CZSC 对象"""
        from futu import KLType, RET_OK
        kltype_map = {
            "15分钟": KLType.K_15M, "30分钟": KLType.K_30M,
            "60分钟": KLType.K_60M, "日线": KLType.K_DAY,
        }
        ktype = kltype_map.get(freq.value, KLType.K_15M)
        ret, df = self._ctx.get_cur_kline(futu_code, num=num, ktype=ktype)
        if ret != 0 or df is None or df.empty:
            return []
        df = df.rename(columns={"time_key": "dt", "volume": "vol",
                                  "turnover": "amount"})
        return _to_raw_bars(df, futu_code, freq,
                            "dt", "open", "high", "low", "close", "vol", "amount")

    def close(self):
        if self._ctx:
            self._ctx.close()

    @staticmethod
    def _kltype_to_freq(k_type: str) -> Freq:
        mapping = {
            "K_1M": Freq.F1, "K_5M": Freq.F5,
            "K_15M": Freq.F15, "K_30M": Freq.F30,
            "K_60M": Freq.F60, "K_DAY": Freq.D,
        }
        return mapping.get(k_type, Freq.F15)
