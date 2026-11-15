"""展示层共用：把库里的数据转成"一行一只基金"的视图模型，并统一格式化与脚注文案。

site.py / render.py / daily.py 都从这里取数，避免同一套口径在三个地方各写一遍。
"""
from __future__ import annotations

import os
import re
import sqlite3

import config
import store

INDEX_LABEL = {"NDX": "纳斯达克100", "SPX": "标普500", "SPX100": "标普100 等权重"}

# 脚注只在这里维护一次
LEGEND = [
    "*近1年：平台口径复权净值增长率（分红再投资），已扣除管理费、托管费、销售服务费等运作费用。",
    "「自算」为独立复算的校验值，两者偏差 ≥0.3pp 会标红，此时以「近1年」为准。",
    "*代销：取得基金销售业务资格的第三方独立机构，如蚂蚁基金、天天基金、同花顺等。",
    "*直销：基金公司官方自营销售渠道，包括官网、官方 APP。",
    "「不代销」= 该份额没有第三方代销渠道（如 I 类、理财通专属 D 类），公告里的额度只适用于直销。",
    "*费率：管理费+托管费+销售服务费，每日从基金资产中计提。",
    "*跟踪误差：过去一年年化值，用于衡量净值收益率与标的指数收益率的偏离程度，越小越好。",
]

DISCLAIMER = ("数据来源：天天基金（净值/申购状态/费率/跟踪误差）、证监会基金披露平台（限购公告）。"
              "限额随时调整，以基金公司最新公告为准。仅供参考，不构成投资建议，风险自负。")


def connect():
    return store.connect()


def latest_date(con) -> str:
    row = con.execute("SELECT MAX(trade_date) FROM snapshot").fetchone()
    return row[0] if row else ""


def build_rows(con, trade_date: str | None = None) -> list[dict]:
    """返回展示用行：已合并主数据、快照与渠道。"""
    trade_date = trade_date or latest_date(con)
    if not trade_date:
        return []
    rows = con.execute("""
        SELECT s.code, f.short_name, f.company, f.index_key, s.status,
               f.total_fee, s.limit_agency, s.limit_direct, s.tracking_error,
               s.ret_1y, s.ret_1y_plat, f.channel_note, s.sold_agency
        FROM snapshot s JOIN fund f USING(code)
        WHERE s.trade_date = ?
        ORDER BY f.index_key DESC, s.code""", (trade_date,)).fetchall()

    chans: dict[str, list[tuple[str, str]]] = {}
    for code, ch, state in con.execute(
            "SELECT code, channel, state FROM share_channel WHERE trade_date=?",
            (trade_date,)):
        chans.setdefault(code, []).append((ch, state))

    out = []
    for code, name, comp, idx, status, fee, ag, di, te, ret, ret_plat, note, sold in rows:
        pairs = chans.get(code, [])
        sold_agency = None if sold is None else bool(sold)
        # 渠道可得性：某类型（直销/代销）只要有任一平台在售，这一列才有意义。
        # 代销：天天基金 sold_agency，或理财通等「代销类型」平台；
        # 直销：默认在售，渠道专属份额（如财付通独家 D 类）在 channels.csv 里标未售覆盖。
        agency_ok = any(st != "未售" and config.PLATFORM_TYPES.get(ch) == "代销"
                        for ch, st in pairs)
        direct_ok = any(st != "未售" and config.PLATFORM_TYPES.get(ch) == "直销"
                        for ch, st in pairs)
        limits = [x for x in (ag if agency_ok else None,
                              di if direct_ok else None) if x is not None]
        out.append({
            "code": code,
            "name": name or "",
            "company": comp or "",
            "index": idx,
            "index_label": INDEX_LABEL.get(idx, idx or ""),
            "status": status or "",
            "fee": fee,
            "agency": ag,
            "direct": di,
            "agency_available": agency_ok,
            "direct_available": direct_ok,
            "sold_agency": sold_agency,
            "tracking_error": te,
            "ret": ret,
            "ret_plat": ret_plat,
            "max_limit": max(limits) if limits else None,
            "channels": [ch for ch, st in pairs if st != "未售"],
            "note": note or "",
            "asof": trade_date,
        })
    return out


def is_paused(row) -> bool:
    return "暂停" in (row.get("status") or "")


def fmt_money(v) -> str:
    if v is None:
        return "—"
    return f"{v:,.0f}"


def fmt_pct(v, signed=False) -> str:
    if v is None:
        return "—"
    return f"{v:+.2f}%" if signed else f"{v:.2f}%"


# 限额显示：1 万以下按元，以上折成万，避免数字撑破手机上的列宽
def fmt_limit(v) -> str:
    if v is None:
        return "—"
    if v >= 10000:
        return f"{v / 10000:g}万"
    return f"{v:,.0f}"


def fmt_ret(v) -> str:
    return "—" if v is None else f"{v:+.2f}%"


_QDII = re.compile(r"[（(]\s*QDII[^）)]*[）)]", re.I)
_IDX = re.compile(r"(纳斯达克100|标普500|标普100)")
_CNY = re.compile(r"[（(]\s*人民币\s*[）)]|人民币")


def compact_name(name: str, cny: bool = False, n: int = 22) -> str:
    """手机上省宽度：去掉 (QDII)、指数名（分组/标记已说明）、人民币；
    份额类别字母和 (美元) 必须保留——A/C/I/D 的额度是按份额分别公告的。

    cny=True 时保留「人民币」，用于同一组里去掉后重名的情况。
    """
    s = _QDII.sub("", name or "")
    s = _IDX.sub("", s)
    if not cny:
        s = _CNY.sub("", s)
    s = re.sub(r"\s+", "", s)
    return s if len(s) <= n else s[:n]


def limit_text(row, channel: str) -> str:
    """某一渠道列该显示什么：没有该渠道时显示「不代销 / 不直销」，而不是金额。"""
    if channel == "agency":
        return fmt_limit(row["agency"]) if row.get("agency_available") else "不代销"
    return fmt_limit(row["direct"]) if row.get("direct_available", True) else "不直销"


def chan_label(row, platforms) -> str:
    return "、".join(platforms.get(c, c) for c in row.get("channels", []))
