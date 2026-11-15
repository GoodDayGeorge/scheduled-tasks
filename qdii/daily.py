"""每日播报：对比昨日快照，生成一条推送 + 一份纯文本。

推送（PushPlus）用的是「纯 CSS 可筛选」表格，由 mobile.py 渲染——微信里不能跑 JS，
但 <style> 和 radio 能用，所以筛选靠 CSS 兄弟选择器实现。
企业微信群机器人只支持 markdown，走 render_md 的纯文本。

功能更全的版本（点表头排序、导出 CSV）是 data/index.html：
本地用 serve.py 打开，或 publish.py 传到 GitHub Pages。

用法：
  python qdii/daily.py            # 打印 + 生成预览 data/preview_pushplus.html
  python qdii/daily.py --push     # 按 config/notify.env 推送
"""
from __future__ import annotations

import datetime as dt
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import mobile
import netinfo
import notify
import present
import publish
import store

GROUPS = (("NDX", "纳斯达克100"), ("SPX", "标普500"), ("SPX100", "标普100 等权重"))
DASH_PORT = 8848
WEEKDAY = "一二三四五六日"


def prev_trade_date(con, today):
    row = con.execute("select trade_date from snapshot where trade_date<? "
                      "order by trade_date desc limit 1", (today,)).fetchone()
    return row[0] if row else None


def build_model(con, today, rows=None):
    """播报用视图模型：日期、今日变动、网页版链接。"""
    rows = rows if rows is not None else present.build_rows(con, today)
    prev = prev_trade_date(con, today)

    changes = []
    if prev:
        old = {r[0]: r for r in con.execute(
            "select code, status, limit_agency, limit_direct from snapshot "
            "where trade_date=?", (prev,))}
        for r in rows:
            o = old.get(r["code"])
            if not o:
                continue
            parts = []
            if (o[1] or "") != (r["status"] or ""):
                parts.append(f"{o[1] or '—'} → {r['status'] or '—'}")
            if (o[2] or 0) != (r["agency"] or 0):
                parts.append(f"代销 {present.fmt_limit(o[2])} → "
                             f"{present.fmt_limit(r['agency'])}")
            if (o[3] or 0) != (r["direct"] or 0):
                parts.append(f"直销 {present.fmt_limit(o[3])} → "
                             f"{present.fmt_limit(r['direct'])}")
            if parts:
                changes.append(f"{present.compact_name(r['name'])}：{'；'.join(parts)}")

    try:
        weekday = "周" + WEEKDAY[dt.date.fromisoformat(today).weekday()]
    except ValueError:
        weekday = ""

    live = [r for r in rows if not present.is_paused(r)]
    return {
        "date": today, "weekday": weekday, "prev": prev, "changes": changes,
        "rows": rows, "total": len(rows), "buyable": len(live),
        "link": dashboard_url(),
    }


def dashboard_url() -> str | None:
    """完整版的地址。

    优先级：
      1. DASHBOARD_URL（显式配置，局域网或任何地址）
      2. GH_REPO 或 CI 的 GITHUB_REPOSITORY → 拼出 Pages 地址
      3. DASHBOARD_URL=auto → 现场探测本机 8848
    局域网地址在电脑本机永远探测成功，所以绝不默认附带（v0.3.4 的教训）。
    """
    url = (os.environ.get("DASHBOARD_URL") or "").strip()
    if url and url != "auto":
        return url
    # 本机用 GH_REPO，Actions 里 GitHub 自己会注入 GITHUB_REPOSITORY
    repo = (os.environ.get("GH_REPO")
            or os.environ.get("GITHUB_REPOSITORY") or "").strip()
    if repo and "/" in repo:
        branch = (os.environ.get("GH_BRANCH") or "main").strip()
        return publish.page_url(repo, branch)
    if url == "auto":
        ip = netinfo.lan_ip()
        if ip and netinfo.port_open(ip, DASH_PORT):
            return f"http://{ip}:{DASH_PORT}/"
    return None


def render_md(m: dict) -> str:
    """纯文本版：企业微信 markdown 不支持表格，只能这样排。也用于终端输出。"""
    out = [f"QDII 限购日报 {m['date']} {m['weekday']}".strip(),
           f"共 {m['total']} 只 · 可申购 {m['buyable']}"]
    if m["changes"]:
        out.append("")
        out.append(f"今日变动 {len(m['changes'])} 条")
        out += [f"  {c}" for c in m["changes"]]
    elif not m["prev"]:
        out.append("首次快照，暂无对比基准")

    for r in [x for x in m["rows"] if not present.is_paused(x)]:
        ret = r["ret_plat"] if r["ret_plat"] is not None else r["ret"]
        out.append(f"  {r['code']} {present.compact_name(r['name'])}　"
                   f"代销 {present.limit_text(r, 'agency')} / "
                   f"直销 {present.limit_text(r, 'direct')}　"
                   f"近1年 {present.fmt_ret(ret)}")
    paused = [x for x in m["rows"] if present.is_paused(x)]
    if paused:
        out.append(f"  暂停申购 {len(paused)} 只")
    if m["link"]:
        out.append("")
        out.append(f"完整版（可排序/导出）：{m['link']}")
    out += ["", "数据：天天基金 + 证监会基金披露平台",
            "仅供参考，不构成投资建议；以基金公司公告为准"]
    return "\n".join(out)


def preview_file(html_body, m):
    """手机宽度预览：本地打开就是微信里的样子。"""
    page = f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>推送预览 {m['date']}</title>
<style>
body {{ margin:0; background:#ededed; display:flex; justify-content:center; padding:24px 0; }}
.phone {{ width:375px; background:#fff; border-radius:10px; padding:14px 10px 16px;
          box-shadow:0 2px 10px rgba(0,0,0,.08); }}
.head {{ font-size:12px; color:#9aa3ad; margin:0 4px 10px; }}
</style></head><body><div class="phone">
<div class="head">推送预览（微信内打开与此一致，宽度 375）</div>
{html_body}
</div></body></html>"""
    path = os.path.join(ROOT, "data", "preview_pushplus.html")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(page)
    return path


def main():
    con = store.connect()
    today = present.latest_date(con)
    rows = present.build_rows(con, today)
    m = build_model(con, today, rows)

    md = render_md(m)
    html = mobile.build_fit(rows, changes=m["changes"], date=today,
                            link=m["link"], weekday=m["weekday"])

    print(md)
    print("\n预览已生成:", preview_file(html, m))
    print("HTML 长度:", len(html), "字符")

    if "--push" in sys.argv:
        notify.send(md, title="QDII 限购日报 " + today, html=html)


if __name__ == "__main__":
    main()
