"""SQLite 存储层：建表、版本化迁移、落库。

迁移规则：只允许 ADD COLUMN / CREATE TABLE，绝不 DROP 或重建，
否则历史快照会丢——历史是本产品最重要的资产。
"""
from __future__ import annotations

import csv
import os
import sqlite3
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

DATA = os.path.join(ROOT, "data")

DB_PATH = os.path.join(DATA, "qdii.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS fund (
  code TEXT PRIMARY KEY, index_key TEXT, short_name TEXT, full_name TEXT,
  company TEXT, fund_type TEXT, track_index TEXT, channel_note TEXT,
  mgmt_fee REAL, cust_fee REAL, svc_fee REAL, total_fee REAL
);
CREATE TABLE IF NOT EXISTS snapshot (
  trade_date TEXT, code TEXT, nav_date TEXT, nav REAL, status TEXT, ret_1y REAL,
  ret_1y_plat REAL,
  tracking_error REAL, limit_yuan REAL, limit_agency REAL, limit_direct REAL,
  limit_channel TEXT, limit_title TEXT, limit_pdf TEXT, limit_sentence TEXT,
  PRIMARY KEY (trade_date, code)
);
CREATE TABLE IF NOT EXISTS fund_meta (
  code TEXT PRIMARY KEY, fund_id TEXT, limit_ok INTEGER, limit_reason TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS share_channel (
  trade_date TEXT, code TEXT, channel TEXT, state TEXT, note TEXT,
  PRIMARY KEY (trade_date, code, channel)
);
"""

# 迁移记录：(版本号, SQL)。只追加，不改旧条目。
MIGRATIONS = [
    (1, None),  # v1 = 初始 SCHEMA，见上方 SCHEMA
    # v2：运行日志与单只错误，用于失败排查与告警（R6）
    (2, """
CREATE TABLE IF NOT EXISTS run_log (
  trade_date TEXT PRIMARY KEY,
  started_at TEXT, finished_at TEXT, duration_s REAL,
  total INTEGER, ok_count INTEGER, failed INTEGER,
  status TEXT,          -- ok / partial / failed
  message TEXT
);
CREATE TABLE IF NOT EXISTS run_error (
  trade_date TEXT, code TEXT, stage TEXT, error TEXT,
  PRIMARY KEY (trade_date, code, stage)
);
"""),
    # v3：该份额在代销渠道是否有售（1/0/NULL=没查到）。1 表示天天基金开通了代销。
    #     没有代销渠道的份额，公告里的额度不该显示成「代销 N 元」。
    (3, "ALTER TABLE snapshot ADD COLUMN sold_agency INTEGER"),
    # v4：限额公告来源与公告元信息，便于换源后追溯数值来自哪条公告。
    (4, """
ALTER TABLE snapshot ADD COLUMN limit_source TEXT;
ALTER TABLE snapshot ADD COLUMN limit_announcement_date TEXT;
ALTER TABLE snapshot ADD COLUMN limit_announcement_id TEXT;
"""),
]


def connect():
    """打开数据库并把 schema 升到最新版本。"""
    os.makedirs(DATA, exist_ok=True)
    con = sqlite3.connect(DB_PATH)
    con.execute("""CREATE TABLE IF NOT EXISTS schema_version (
                     version INTEGER PRIMARY KEY, applied_at TEXT)""")
    cur = con.execute("SELECT COALESCE(MAX(version), 0) FROM schema_version").fetchone()[0]
    for ver, sql in MIGRATIONS:
        if ver <= cur:
            continue
        con.executescript(SCHEMA if ver == 1 else sql)
        con.execute("INSERT INTO schema_version(version, applied_at) "
                    "VALUES(?, datetime('now','localtime'))", (ver,))
    con.commit()
    return con


def save(records, write_csv=True, channel_rows=None):
    channel_rows = channel_rows or {}
    con = connect()
    today = time.strftime("%Y-%m-%d")
    for r in records:
        con.execute("""INSERT INTO fund(code,index_key,short_name,full_name,company,fund_type,
                        track_index,channel_note,mgmt_fee,cust_fee,svc_fee,total_fee)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(code) DO UPDATE SET
                        index_key=excluded.index_key, short_name=excluded.short_name,
                        full_name=excluded.full_name, company=excluded.company,
                        fund_type=excluded.fund_type, track_index=excluded.track_index,
                        channel_note=excluded.channel_note,
                        mgmt_fee=excluded.mgmt_fee, cust_fee=excluded.cust_fee,
                        svc_fee=excluded.svc_fee, total_fee=excluded.total_fee""",
                    (r["code"], r.get("index_key"), r.get("short_name"), r.get("full_name"),
                     r.get("company"), r.get("fund_type"), r.get("track_index"),
                     "；".join(n for _, _, n in channel_rows.get(r["code"], []) if n),
                     r.get("mgmt_fee"), r.get("cust_fee"), r.get("svc_fee"), r.get("total_fee")))
        con.execute("""INSERT OR REPLACE INTO snapshot(trade_date,code,nav_date,nav,status,ret_1y,
                        ret_1y_plat,tracking_error,limit_yuan,limit_agency,limit_direct,limit_channel,
                        limit_title,limit_pdf,limit_sentence,sold_agency,
                        limit_source,limit_announcement_date,limit_announcement_id)
                       VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (today, r["code"], r.get("nav_date"), r.get("nav"), r.get("status"),
                     r.get("ret_1y"), r.get("ret_1y_plat"),
                     r.get("tracking_error"),
                     r.get("limit_amount"), r.get("limit_agency"), r.get("limit_direct"),
                     None, r.get("limit_title"), r.get("limit_pdf_url"),
                     r.get("limit_sentence"),
                     None if r.get("sold_agency") is None else int(bool(r["sold_agency"])),
                     r.get("limit_source"), r.get("limit_announcement_date"),
                     r.get("limit_announcement_id")))
        con.execute("""INSERT OR REPLACE INTO fund_meta(code,fund_id,limit_ok,limit_reason,updated_at)
                       VALUES(?,?,?,?,datetime('now','localtime'))""",
                    (r["code"], r.get("limit_fund_id"), 1 if r.get("limit_ok") else 0,
                     r.get("limit_reason")))
        # 渠道映射：直销 / 通用代销 / 份额专属平台
        state = "暂停" if "暂停" in (r.get("status") or "") else "在售"
        # 代销不是"只要有这个份额就一定有"：I 类、理财通专属 D 类常常压根没有代销渠道，
        # 这时公告里的额度只适用于直销，不能在表里显示成「代销 N 元」。
        agency_state = "未售" if r.get("sold_agency") is False else state
        for ch, st in (("direct", state), ("agency", agency_state)):
            con.execute("""INSERT OR REPLACE INTO share_channel
                           (trade_date,code,channel,state,note) VALUES(?,?,?,?,?)""",
                        (today, r["code"], ch, st, ""))
        for ch, st, note in channel_rows.get(r["code"], []):
            con.execute("""INSERT OR REPLACE INTO share_channel
                           (trade_date,code,channel,state,note) VALUES(?,?,?,?,?)""",
                        (today, r["code"], ch, st, note))
    con.commit()
    con.close()

    path = os.path.join(DATA, f"snapshot_{today}.csv")
    if not write_csv:          # --limit 试跑不要把当天全量 CSV 冲掉
        return None
    cols = ["code", "index_key", "short_name", "company", "fund_type", "status",
            "nav_date", "ret_1y", "ret_1y_plat", "total_fee", "tracking_error",
            "limit_amount", "limit_agency", "limit_direct",
            "limit_source", "limit_announcement_date",
            "limit_title", "limit_sentence", "errors"]
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
        w.writeheader()
        for r in records:
            w.writerow(r)
    return path


def log_run(trade_date, started_at, duration_s, total, ok_count, failed,
            status, message=""):
    con = connect()
    con.execute("""INSERT OR REPLACE INTO run_log
                   (trade_date, started_at, finished_at, duration_s, total,
                    ok_count, failed, status, message)
                   VALUES(?,?,?,?,?,?,?,?,?)""",
                (trade_date, started_at, time.strftime("%Y-%m-%d %H:%M:%S"),
                 round(duration_s, 1), total, ok_count, failed, status, message))
    con.commit()
    con.close()


def log_errors(trade_date, errors):
    """errors: [(code, stage, error_text)]"""
    con = connect()
    con.execute("DELETE FROM run_error WHERE trade_date=?", (trade_date,))
    con.executemany("""INSERT OR REPLACE INTO run_error
                       (trade_date, code, stage, error) VALUES(?,?,?,?)""",
                    [(trade_date, c, s, e) for c, s, e in errors])
    con.commit()
    con.close()


def recent_runs(limit=10):
    con = connect()
    rows = con.execute("""SELECT trade_date, started_at, duration_s, total,
                                 ok_count, failed, status, message
                          FROM run_log ORDER BY trade_date DESC LIMIT ?""",
                       (limit,)).fetchall()
    con.close()
    return rows

