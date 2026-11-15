"""运行健康判定：纯函数，便于测试。

区分三档：
  ok      全部成功
  partial 个别失败（记录即可，不打扰）
  failed  失败比例过高或整体失败（必须告警）
"""
from __future__ import annotations

FAIL_RATIO = 0.10      # 失败占比达到 10%
FAIL_MIN = 3           # 且至少 3 只，避免 58 只里挂 1 只就报警


def classify(total: int, ok_count: int, failed: int) -> str:
    """阈值取 max(3, 总数×10%)：两者都达到才算 failed。

    58 只时阈值 6 只；200 只时阈值 20 只。
    """
    if total <= 0 or ok_count <= 0:
        return "failed"
    if failed >= max(FAIL_MIN, total * FAIL_RATIO):
        return "failed"
    return "partial" if failed > 0 else "ok"


def should_alert(status: str, stale: bool = False) -> bool:
    return stale or status == "failed"


def build_message(trade_date, status, total, ok_count, failed,
                  duration_s, errors=None, stale=False) -> str:
    head = "【QDII 采集告警】" if should_alert(status, stale) else "【QDII 采集完成】"
    lines = [f"{head} {trade_date}",
             f"状态：{status}"
             + ("（数据不是今天的）" if stale else ""),
             f"成功 {ok_count}/{total}，失败 {failed}，耗时 {duration_s:.0f}s"]
    if errors:
        lines.append("失败明细：")
        for code, stage, err in errors[:10]:
            lines.append(f"  · {code} [{stage}] {err}")
        if len(errors) > 10:
            lines.append(f"  … 另有 {len(errors) - 10} 条")
    return "\n".join(lines)
