"""把限购表渲染成「纯 CSS 可筛选」的推送内容。

为什么这么做：PushPlus 会把 `<script>` 剥掉（实测），所以微信里没法跑 JS；
但 `<style>`、`<input>`、CSS 兄弟选择器都保留。于是用 radio + `:checked ~` 做筛选：

    #i1:checked ~ table tr.d:not(.i1) { display:none }

每个筛选值一条规则，互不干扰，多条同时命中即"与"关系。代价是**不能排序**
（CSS 不能重排 DOM），所以行序在生成时就按"指数 → 限额降序"排好。

用法：
    python qdii/mobile.py           # 生成 data/mobile.html 预览
    python qdii/mobile.py --push    # 推送到微信
"""
from __future__ import annotations

import html as htmllib
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import notify
import present

INDEX_IDS = {"NDX": ("i1", "纳指"), "SPX": ("i2", "标普500"), "SPX100": ("i3", "标普100")}
LIMIT_STEPS = (10, 50, 100, 200)   # 行上的类名 m1..m4（限额 ≥ 该档）
FEE_STEPS = (0.8, 1.0)             # f1, f2（费率 ≤ 该档）
TE_STEPS = (1.0, 1.5, 2.0)         # t1..t3（跟踪误差 ≤ 该档）

# PushPlus 单条内容上限 2 万字，所以类名用短标识、暂停行压成一行
MAX_CHARS = 20000

CSS = """
body{margin:0;font-family:-apple-system,BlinkMacSystemFont,'PingFang SC','Microsoft YaHei',sans-serif;
     color:#222;font-size:12px;line-height:1.5}
h1{font-size:16px;margin:0 0 3px}
.sub{font-size:11px;color:#9aa3ad;margin-bottom:10px}
.sec{font-size:12px;font-weight:600;color:#0b57a4;border-left:3px solid #0b57a4;
     padding-left:7px;margin:12px 0 5px}
.chg{font-size:12px;color:#333;padding-left:10px;line-height:1.7}
.gl{font-size:11px;color:#9aa3ad;margin:9px 0 4px}
.chip{display:inline-block;margin:0 4px 4px 0;padding:3px 8px;border:1px solid #d8dde5;
      border-radius:11px;font-size:11.5px;color:#4a5160;background:#fafbfc;white-space:nowrap}
.r{position:absolute;opacity:0;width:0;height:0;pointer-events:none}
.r:checked + .chip{background:#0b57a4;border-color:#0b57a4;color:#fff}
table{width:100%;border-collapse:collapse;table-layout:fixed;font-size:11px;margin-top:6px}
th{background:#f7f8fa;color:#8a929c;font-size:9.5px;font-weight:600;padding:5px 3px;
   border-bottom:1px solid #e4e7ed;text-align:left;white-space:nowrap}
td{padding:5px 3px;border-bottom:1px solid #f2f4f7;font-size:10.5px}
td.n{text-align:right;white-space:nowrap;font-variant-numeric:tabular-nums}
.pos{color:#c0392b}.neg{color:#1e8449}
.na{color:#b6bec9;font-size:11px}
.idx{color:#9aa3ad;font-size:10px;margin-right:3px}
td i{color:#9aa3ad;font-size:9.5px;font-style:normal;margin-right:2px}
td s{color:#b6bec9;font-size:9.5px;text-decoration:none}
code{color:#b6bec9;font-size:10px}
footer{font-size:10.5px;color:#9aa3ad;line-height:1.7;margin-top:12px}
"""


def _esc(s) -> str:
    return htmllib.escape(str(s or ""))


def build(rows, changes=None, date="", link=None, weekday="", skip_paused=False) -> str:
    """rows = present.build_rows() 的结果；返回一段可直接推送的 HTML。

    skip_paused=True 时只列可申购的份额——内容逼近 2 万字上限时的降级方案。
    """
    all_rows = rows
    if skip_paused:
        rows = [r for r in rows if not present.is_paused(r)]
    live = [r for r in rows if not present.is_paused(r)]
    paused = [r for r in rows if present.is_paused(r)]

    # 公司维度：按中文序编号，只列有基金的
    comps = sorted({r["company"] for r in rows if r["company"]})
    comp_id = {c: f"c{i}" for i, c in enumerate(comps, 1)}

    def max_limit(r):
        vals = []
        if r["agency_available"]:
            vals.append(r["agency"])
        if r.get("direct_available", True):
            vals.append(r["direct"])
        vals = [v for v in vals if v is not None]
        return max(vals) if vals else None

    # 排序在服务端固定：指数 → 限额降序 → 代码
    order = {"NDX": 0, "SPX": 1, "SPX100": 2}
    rows = sorted(rows, key=lambda r: (order.get(r["index"], 9),
                                       -(max_limit(r) or 0), r["code"]))

    def row_class(r):
        cls = ["d"]
        idx = INDEX_IDS.get(r["index"])
        if idx:
            cls.append(idx[0])
        cls.append("s1" if not present.is_paused(r) else "s2")
        if "限制大额" in (r["status"] or ""):
            cls.append("s3")
        if r["company"] in comp_id:
            cls.append(comp_id[r["company"]])
        lim = max_limit(r)
        if lim is not None:
            cls += [f"m{i}" for i, n in enumerate(LIMIT_STEPS, 1) if lim >= n]
        if r["fee"] is not None:
            cls += [f"f{i}" for i, n in enumerate(FEE_STEPS, 1) if r["fee"] <= n + 1e-9]
        if r["tracking_error"] is not None:
            cls += [f"t{i}" for i, n in enumerate(TE_STEPS, 1)
                    if r["tracking_error"] <= n + 1e-9]
        return " ".join(cls)

    out = ['<div>', f"<style>{CSS}</style>"]
    out.append('<h1>QDII 限购表</h1>')
    skipped = len(all_rows) - len(rows)
    note = f" · 另 {skipped} 只暂停未列" if skipped else ""
    out.append(f'<div class="sub">{_esc(date)}{(" " + weekday) if weekday else ""} · '
               f'共 {len(all_rows)} 只 · 可申购 {len(live)} · 暂停 {len(paused)}{note}</div>')

    if changes:
        out.append(f'<div class="sec">今日变动 {len(changes)} 条</div>')
        out += [f'<div class="chg">{_esc(c)}</div>' for c in changes]

    # --- 筛选控件（必须是 table 的前置兄弟节点，:checked ~ table 才能命中）---
    out.append('<div class="gl">指数</div>')
    out.append('<input class="r" type="radio" name="ix" id="i0" checked>'
               '<label class="chip" for="i0">全部</label>')
    for key, (cid, label) in INDEX_IDS.items():
        n = sum(1 for r in rows if r["index"] == key)
        if n:
            out.append(f'<input class="r" type="radio" name="ix" id="{cid}">'
                       f'<label class="chip" for="{cid}">{label} {n}</label>')

    if paused and not skip_paused:
        out.append('<div class="gl">状态</div>')
        out.append('<input class="r" type="radio" name="st" id="s0">'
                   '<label class="chip" for="s0">全部</label>')
        out.append(f'<input class="r" type="radio" name="st" id="s1" checked>'
                   f'<label class="chip" for="s1">可申购 {len(live)}</label>')
        out.append(f'<input class="r" type="radio" name="st" id="s2">'
                   f'<label class="chip" for="s2">暂停 {len(paused)}</label>')
        out.append('<input class="r" type="radio" name="st" id="s3">'
                   '<label class="chip" for="s3">只要限大额</label>')

    out.append('<div class="gl">限额</div>')
    out.append('<input class="r" type="radio" name="lm" id="l0" checked>'
               '<label class="chip" for="l0">全部</label>')
    for n in LIMIT_STEPS:
        out.append(f'<input class="r" type="radio" name="lm" id="l{n}">'
                   f'<label class="chip" for="l{n}">≥{n}元</label>')

    out.append('<div class="gl">费率</div>')
    out.append('<input class="r" type="radio" name="fe" id="f0" checked>'
               '<label class="chip" for="f0">全部</label>')
    for n in FEE_STEPS:
        out.append(f'<input class="r" type="radio" name="fe" id="f{int(n * 100)}">'
                   f'<label class="chip" for="f{int(n * 100)}">≤{n:.2f}%</label>')

    out.append('<div class="gl">跟踪误差</div>')
    out.append('<input class="r" type="radio" name="te" id="t0" checked>'
               '<label class="chip" for="t0">全部</label>')
    for n in TE_STEPS:
        k = int(n * 100)
        out.append(f'<input class="r" type="radio" name="te" id="t{k}">'
                   f'<label class="chip" for="t{k}">≤{n:g}%</label>')

    out.append('<div class="gl">基金公司</div>')
    out.append('<input class="r" type="radio" name="co" id="c0" checked>'
               '<label class="chip" for="c0">全部</label>')
    for c in comps:
        n = sum(1 for r in rows if r["company"] == c)
        out.append(f'<input class="r" type="radio" name="co" id="{comp_id[c]}">'
                   f'<label class="chip" for="{comp_id[c]}">{_esc(c)} {n}</label>')

    # --- 表格 ---
    out.append('<table><colgroup><col><col style="width:46px"><col style="width:40px">'
               '<col style="width:38px"><col style="width:38px"><col style="width:44px">'
               '</colgroup>'
               '<thead><tr><th>基金</th><th style="text-align:right">代销</th>'
               '<th style="text-align:right">直销</th>'
               '<th style="text-align:right">费率</th>'
               '<th style="text-align:right">误差</th>'
               '<th style="text-align:right">近1年</th></tr></thead><tbody>')
    for r in rows:
        paused_row = present.is_paused(r)
        idx = INDEX_IDS.get(r["index"], ("", ""))[1]
        name = present.compact_name(r["name"])
        head = f'<i>{idx}</i><b>{_esc(name)}</b> <s>{r["code"]}</s>'
        if paused_row:
            # 暂停的压成一行：反正买不了，把 2 万字额度留给能买的
            out.append(f'<tr class="{row_class(r)}"><td colspan="6">{head}'
                       f'<span class="na"> 暂停申购</span></td></tr>')
            continue
        ret = r["ret_plat"] if r["ret_plat"] is not None else r["ret"]
        ag = (present.fmt_limit(r["agency"]) if r["agency_available"]
              else '<span class="na">不代销</span>')
        di = (present.fmt_limit(r["direct"]) if r.get("direct_available", True)
              else '<span class="na">不直销</span>')
        cls = "pos" if (ret or 0) > 0 else "neg"
        fee = present.fmt_pct(r["fee"]) if r["fee"] is not None else "—"
        te = present.fmt_pct(r["tracking_error"]) if r["tracking_error"] is not None else "—"
        out.append(
            f'<tr class="{row_class(r)}"><td>{head}</td>'
            f'<td class="n">{ag}</td><td class="n">{di}</td>'
            f'<td class="n">{fee}</td><td class="n">{te}</td>'
            f'<td class="n {cls}">{present.fmt_ret(ret)}</td></tr>')

    out.append("</tbody></table>")

    # --- 规则：只作用于数据行 tr.d，全部/表头不受影响 ---
    rules = []
    for key, (cid, _) in INDEX_IDS.items():
        rules.append(f"#{cid}:checked ~ table tr.d:not(.{cid}){{display:none}}")
    rules.append("#s1:checked ~ table tr.d:not(.s1){display:none}")
    rules.append("#s2:checked ~ table tr.d:not(.s2){display:none}")
    rules.append("#s3:checked ~ table tr.d:not(.s3){display:none}")
    for i, n in enumerate(LIMIT_STEPS, 1):
        rules.append(f"#l{n}:checked ~ table tr.d:not(.m{i}){{display:none}}")
    for i, n in enumerate(FEE_STEPS, 1):
        rules.append(f"#f{int(n * 100)}:checked ~ table tr.d:not(.f{i}){{display:none}}")
    for i, n in enumerate(TE_STEPS, 1):
        rules.append(f"#t{int(n * 100)}:checked ~ table tr.d:not(.t{i}){{display:none}}")
    for c in comps:
        rules.append(f"#{comp_id[c]}:checked ~ table tr.d:not(.{comp_id[c]}){{display:none}}")
    out.append(f"<style>{''.join(rules)}</style>")

    out.append('<footer>点上方按钮筛选：同一行里选一个，不同行同时生效（点「全部」取消）。'
               '名称前的「纳指 / 标普500 / 标普100」是指数归属。'
               '<br>代销/直销单位元（万＝万元）；费率＝管理费+托管费+销售服务费；'
               '误差＝近一年年化跟踪误差，越小越好。'
               '<br>数据：天天基金 + 证监会基金披露平台 ｜ 仅供参考，不构成投资建议</footer>')
    if link:
        out.append(f'<footer><a href="{_esc(link)}" style="color:#0b57a4">'
                   f'电脑上打开完整版（可排序 / 导出 CSV）</a></footer>')
    out.append("</div>")
    return "".join(out)


def build_fit(rows, **kw) -> str:
    """尽量带上暂停行；超过 PushPlus 的 2 万字上限就降级为只列可申购。"""
    html = build(rows, **kw)
    if len(html) <= MAX_CHARS:
        return html
    html = build(rows, skip_paused=True, **kw)
    if len(html) > MAX_CHARS:
        print(f"[警告] 内容 {len(html)} 字符仍超限（上限 {MAX_CHARS}），可能被服务端拒绝")
    return html


def main():
    import daily          # 延迟导入：daily 会 import mobile，模块级导入会成环
    con = present.connect()
    today = present.latest_date(con)
    rows = present.build_rows(con, today)
    m = daily.build_model(con, today, rows)
    html = build(rows, changes=m["changes"], date=today,
                 link=m["link"], weekday=m["weekday"])

    path = os.path.join(ROOT, "data", "mobile.html")
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("<!doctype html><html lang='zh-CN'><head><meta charset='utf-8'>"
                 "<meta name='viewport' content='width=device-width,initial-scale=1'>"
                 "<title>QDII 限购表</title></head><body>"
                 + html + "</body></html>")
    print("已生成:", path, f"({len(html)} 字符)")

    if "--push" in sys.argv:
        title = f"QDII 限购表 {today}"
        notify.send("", title=title, html=html)


if __name__ == "__main__":
    main()
