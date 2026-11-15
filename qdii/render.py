"""
把最新快照渲染成一张 HTML 表（和公众号那张同款版式），浏览器打开后可直接截图发出去。

用法： python qdii/render.py [--open]
输出： data/report_<date>.html
"""
from __future__ import annotations

import os
import sys
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import present

OUT_DIR = os.path.join(ROOT, "data")

TEMPLATE = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<style>
  body {{ margin:0; background:#f5f6f7; font-family:"Microsoft YaHei","PingFang SC",sans-serif; }}
  .card {{ width:938px; margin:24px auto; background:#fff; padding:26px 30px 30px; }}
  h1 {{ font-size:20px; margin:6px 0 4px; letter-spacing:1px; }}
  .sub {{ font-size:11px; color:#999; margin-bottom:18px; line-height:1.7; }}
  table {{ width:100%; border-collapse:collapse; font-size:12.5px; }}
  th {{ background:#f0f2f5; font-weight:600; padding:7px 6px; border-bottom:1px solid #dcdfe6;
        white-space:nowrap; }}
  td {{ padding:6px; border-bottom:1px solid #eef0f3; }}
  tr.group td {{ background:#fafbfc; font-weight:600; color:#333; padding-top:14px; }}
  .code {{ color:#7a8290; font-family:Consolas,monospace; font-size:11.5px; }}
  .name {{ color:#1a1a1a; }}
  .num {{ text-align:right; font-family:Consolas,monospace; }}
  .pos {{ color:#c0392b; }} .neg {{ color:#1e8449; }}
  .tag {{ display:inline-block; padding:1px 6px; border-radius:3px; font-size:11px; }}
  .t-pause {{ background:#fdecea; color:#c0392b; }}
  .t-limit {{ background:#fff4e5; color:#b26a00; }}
  .t-open  {{ background:#e8f5e9; color:#1e8449; }}
  .foot {{ margin-top:18px; font-size:10.5px; color:#999; line-height:1.9; }}
  .legend {{ font-size:10.5px; color:#888; margin-top:10px; line-height:1.9; }}
</style></head><body><div class="card">
<h1>纳斯达克100 / 标普500 基金（被动）限购表</h1>
<div class="sub">数据截至 {asof} ｜ 代销样本-天天基金；直销-基金公司公告 ｜ 内容仅供参考，不构成投资建议</div>
<table>
<thead><tr>
  <th style="width:70px">基金代码</th><th style="text-align:left">基金名称</th>
  <th style="width:60px">费率</th><th style="width:90px">申购状态</th>
  <th style="width:82px">代销限额</th><th style="width:82px">直销限额</th>
  <th style="width:70px">跟踪误差</th><th style="width:70px">近1年</th>
</tr></thead>
<tbody>{rows}</tbody>
</table>
{notes}
<div class="legend">
  {legend}
</div>
<div class="foot">
  {disclaimer}
</div>
</div></body></html>
"""


def fmt_limit(v):
    if v is None:
        return "<span style='color:#bbb'>—</span>"
    if v >= 10000:
        return f"{v/10000:,.0f} 万"
    return f"{v:,.0f}"


def tag(status):
    s = status or ""
    if "暂停" in s:
        return "<span class='tag t-pause'>暂停申购</span>"
    if "限" in s:
        return "<span class='tag t-limit'>限制大额</span>"
    if "开放" in s:
        return "<span class='tag t-open'>开放申购</span>"
    return f"<span class='tag'>{s or '—'}</span>"


def main():
    con = present.connect()
    rows = present.build_rows(con)
    asof = rows[0]["asof"] if rows else ""

    body = []
    notes = []
    last_key = None
    for r in rows:
        if r["index"] != last_key:
            body.append(f"<tr class='group'><td colspan='8'>{r['index_label']}</td></tr>")
            last_key = r["index"]
        disp = r["ret_plat"] if r["ret_plat"] is not None else r["ret"]
        cls = "pos" if (disp or 0) > 0 else "neg"
        ag, di = r["agency"], r["direct"]
        if present.is_paused(r):      # 已暂停申购时限额无意义
            ag = di = None
        ag_txt = (fmt_limit(ag) if r["agency_available"]
                  else "<span style='color:#bbb'>不代销</span>")
        di_txt = (fmt_limit(di) if r.get("direct_available", True)
                  else "<span style='color:#bbb'>不直销</span>")
        mark = ""
        if r["note"]:
            mark = "<sup>*</sup>"
            notes.append(f"{r['name']}：{r['note']}")
        small = ""
        if (r["ret"] is not None and r["ret_plat"] is not None
                and abs(r["ret"] - r["ret_plat"]) >= 0.3):
            small = (f"<div style='font-size:9px;color:#b7bcc4;line-height:1.2'>"
                     f"自{r['ret']:.2f}</div>")
        body.append(
            "<tr>"
            f"<td class='code'>{r['code']}</td>"
            f"<td class='name'>{r['name']}{mark}</td>"
            f"<td class='num'>{(present.fmt_pct(r['fee']) if r['fee'] is not None else '--')}</td>"
            f"<td style='text-align:center'>{tag(r['status'])}</td>"
            f"<td class='num'>{ag_txt}</td>"
            f"<td class='num'>{di_txt}</td>"
            f"<td class='num'>{(present.fmt_pct(r['tracking_error']) if r['tracking_error'] is not None else '--')}</td>"
            f"<td class='num {cls}'>{(f'{disp:+.2f}%' if disp is not None else '--')}{small}</td>"
            "</tr>")

    note_html = ""
    if notes:
        note_html = ("<div class='legend'>* 份额专属渠道：<br>" +
                     "<br>".join("　" + n for n in notes) + "</div>")

    html = TEMPLATE.format(asof=asof, rows="\n".join(body), notes=note_html,
                           legend="<br>".join(present.LEGEND),
                           disclaimer=present.DISCLAIMER)
    os.makedirs(OUT_DIR, exist_ok=True)
    path = os.path.join(OUT_DIR, f"report_{asof}.html")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(html)
    print("已生成:", path)
    if "--open" in sys.argv:
        webbrowser.open("file:///" + path.replace("\\", "/"))


if __name__ == "__main__":
    main()
