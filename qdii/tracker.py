"""采集编排层：种子清单、逐只调度、落库。

分层：
  config.py   渠道/平台配置
  sources.py  数据源适配器（天天基金、证监会披露平台）
  store.py    SQLite 存储与版本化迁移
  tracker.py  本文件——只负责"按清单跑一遍并落库"
"""
from __future__ import annotations

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(ROOT, ".pylib"))

import config
import health
import notify
import sources
import store


SEEDS = [
    # 纳斯达克100
    ("021000", "NDX"), ("008971", "NDX"), ("000834", "NDX"), ("012752", "NDX"),
    ("539001", "NDX"), ("019736", "NDX"), ("019737", "NDX"), ("019441", "NDX"),
    ("019442", "NDX"), ("018966", "NDX"), ("018967", "NDX"), ("021773", "NDX"),
    ("019548", "NDX"), ("019547", "NDX"), ("023422", "NDX"), ("019173", "NDX"),
    ("019172", "NDX"), ("016452", "NDX"), ("016453", "NDX"), ("040046", "NDX"),
    ("014978", "NDX"), ("019524", "NDX"), ("022664", "NDX"), ("019525", "NDX"),
    ("160213", "NDX"), ("270042", "NDX"), ("006479", "NDX"), ("021778", "NDX"),
    ("018044", "NDX"), ("018043", "NDX"), ("022525", "NDX"), ("015299", "NDX"),
    ("015300", "NDX"), ("012870", "NDX"), ("161130", "NDX"), ("016532", "NDX"),
    ("016533", "NDX"), ("021838", "NDX"), ("024237", "NDX"), ("016057", "NDX"),
    ("016055", "NDX"),
    # 标普500
    ("096001", "SPX"), ("008401", "SPX"), ("519981", "SPX100"), ("019305", "SPX"),
    ("017641", "SPX"), ("007722", "SPX"), ("007721", "SPX"), ("022523", "SPX"),
    ("018738", "SPX"), ("018065", "SPX"), ("018064", "SPX"), ("006075", "SPX"),
    ("050025", "SPX"), ("161125", "SPX"), ("012860", "SPX"), ("017030", "SPX"),
    ("017028", "SPX"),
]


def collect(code: str, index_key: str):
    rec = {"code": code, "index_key": index_key}
    errors = []
    error_list = []

    def fail(stage, e):
        errors.append(f"{stage} {type(e).__name__}")
        error_list.append((code, stage, f"{type(e).__name__}: {e}"))

    try:
        rec.update(sources.fetch_perf(code))
    except Exception as e:
        fail("perf", e)
    try:
        rec["status"] = sources.fetch_status(code)
    except Exception as e:
        fail("status", e)
    for key, fn in (("basic", lambda: sources.fetch_basic(code)),
                    ("te", lambda: sources.fetch_tracking_error(code))):
        try:
            val = fn()
            if key == "basic":
                rec.update(val)
            elif key == "te":
                rec["tracking_error"] = val
        except Exception as e:
            fail(key, e)
    try:
        val = sources.fetch_limit(code, rec.get("short_name"))
        rec.update({f"limit_{k}": v for k, v in val.items()})
        if not val.get("ok"):
            detail = val.get("reason") or "未找到可用限额来源"
            errors.append("limit failed")
            error_list.append((code, "limit", detail))
    except Exception as e:
        fail("limit", e)
        rec["limit_ok"] = False
        rec["limit_found"] = False
        rec["limit_reason"] = f"{type(e).__name__}: {e}"
    try:
        # 该份额在代销渠道有没有售（天天基金为样本）——决定“代销额度”该不该显示
        rec["sold_agency"] = sources.fetch_agency_sold(code)
    except Exception as e:
        fail("agency", e)
    rec["errors"] = "; ".join(errors)
    rec["error_list"] = error_list
    return rec


def validate_config():
    """渠道配置自检：未知基金代码、未定义渠道都提示出来，不中断采集。"""
    seeds = {c for c, _ in SEEDS}
    problems = []
    for code, rows in config.CHANNEL_ROWS.items():
        if code not in seeds:
            problems.append(f"channels.csv 里的基金代码 {code} 不在跟踪清单里")
        for ch, _, _ in rows:
            if ch not in config.PLATFORMS:
                problems.append(f"channels.csv 用了未定义渠道 '{ch}'（{code}），请先加到 platforms.csv")
    for p in problems:
        print("  [配置警告]", p)
    return problems


def main():
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])
    seeds = SEEDS[:limit] if limit else SEEDS
    started_at = time.strftime("%Y-%m-%d %H:%M:%S")
    validate_config()
    srcs = sources.limit_sources()
    print(f"采集 {len(seeds)} 只基金（限额来源：{','.join(srcs)}）…")
    records = []
    t0 = time.time()
    with ThreadPoolExecutor(max_workers=4) as ex:
        futs = {ex.submit(collect, c, k): (c, k) for c, k in seeds}
        for i, fut in enumerate(as_completed(futs), 1):
            code, key = futs[fut]
            try:
                rec = fut.result()
            except Exception as e:
                rec = {"code": code, "index_key": key,
                       "errors": f"fatal {type(e).__name__}",
                       "error_list": [(code, "fatal", f"{type(e).__name__}: {e}")]}
            records.append(rec)
            if i % 10 == 0 or i == len(seeds):
                print(f"  {i}/{len(seeds)}  {time.time()-t0:.0f}s")
    records.sort(key=lambda r: (r.get("index_key") or "", r["code"]))
    path = store.save(records, write_csv=(limit is None),
                      channel_rows=config.CHANNEL_ROWS)

    total = len(records)
    status_ok = sum(1 for r in records if r.get("status"))
    limit_failed = sum(1 for r in records if r.get("limit_ok") is False)
    # 净值/状态缺失、或所有限额来源都失败，都算这只基金采集失败；
    # 来源正常但没有限额（暂停申购）时 limit_ok=True，不算失败。
    failed = sum(1 for r in records
                 if not r.get("status") or r.get("limit_ok") is False)
    ok = total - failed
    lim = sum(1 for r in records if r.get("limit_amount") is not None)
    duration = time.time() - t0
    status = health.classify(total, ok, failed)
    errs = [e for r in records for e in r.get("error_list", [])]

    # 运行日志与告警（R6）
    if limit is None:
        today = time.strftime("%Y-%m-%d")
        store.log_run(today, started_at, duration, total, ok, failed, status)
        store.log_errors(today, errs)
    msg = health.build_message(time.strftime("%Y-%m-%d"), status, total, ok,
                               failed, duration, errs)
    print(f"\n完成：{total} 只，净值/状态 {status_ok} 只，限额 {lim} 只，"
          f"失败 {failed} 只（其中限额源失败 {limit_failed} 只），"
          f"{duration:.0f}s  [{status}]")
    print("CSV:", path)
    print(f"DB : {store.DB_PATH}")
    if errs:
        print("\n失败明细：")
        for code, stage, err in errs[:10]:
            print(f"  {code} [{stage}] {err}")

    force = "--alert" in sys.argv
    if limit is None and (health.should_alert(status) or force):
        notify.send(msg)
    if status == "failed" and limit is None:
        sys.exit(1)

    print("\n抽样：")
    for r in records[:6]:
        print(f"  {r['code']} {r.get('short_name','?'):<28} "
              f"{r.get('status','?'):<8} 近1年 {r.get('ret_1y')}% "
              f"误差 {r.get('tracking_error')}% 限额 {r.get('limit_amount')} 元")


if __name__ == "__main__":
    main()
