"""查看最近的运行状态与失败明细。

用法：
    python qdii/status.py            # 最近 10 次运行
    python qdii/status.py --errors   # 顺带打印最近一次的失败明细
"""
from __future__ import annotations

import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import store


def main():
    # Windows 控制台默认 GBK，打印 ✅ 会抛 UnicodeEncodeError；CI 的日志
    # 也是同样的坑。用 replace 兜底，符号降级但不中断。
    try:
        sys.stdout.reconfigure(errors="replace")
    except (AttributeError, OSError):
        pass

    rows = store.recent_runs(10)
    if not rows:
        print("还没有运行记录。先跑一次 python qdii\\tracker.py")
        return

    print(f"{'日期':<12}{'开始时间':<20}{'耗时':>7}{'成功':>6}{'失败':>6}  状态")
    for d, started, dur, total, ok, failed, status, _msg in rows:
        flag = {"ok": "✅", "partial": "🟡", "failed": "❌"}.get(status, "?")
        print(f"{d:<12}{(started or ''):<20}{(dur or 0):>6.0f}s{ok:>6}{failed:>6}  {flag} {status}")

    today = rows[0][0]
    con = store.connect()
    errs = con.execute("""SELECT code, stage, error FROM run_error
                          WHERE trade_date=? ORDER BY code""", (today,)).fetchall()
    if "--errors" in sys.argv and errs:
        print(f"\n{today} 失败明细（{len(errs)} 条）：")
        for code, stage, err in errs:
            print(f"  {code} [{stage}] {err}")
    elif errs:
        print(f"\n{today} 有 {len(errs)} 条失败明细，加 --errors 查看")
    con.close()


if __name__ == "__main__":
    main()
