"""
生成可交互的限购表：支持排序、筛选（公司/指数/状态/渠道/费率/限额）、导出 CSV。

用法： python qdii/site.py [--open] [--out PATH]
输出： public/index.html（单文件，双击即用，无需服务器）

public/ 是仓库里唯一对外发布的目录，GitHub Pages 只指向它；
docs/ 放内部文档，永远不进 Pages。
"""
from __future__ import annotations

import json
import os
import sys
import webbrowser

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import config
import present

HTML = """<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>QDII 限购表</title>
<style>
* { box-sizing:border-box; }
body { margin:0; background:#f5f6f7; font-family:"Microsoft YaHei","PingFang SC",sans-serif; color:#222; }
.wrap { max-width:1280px; margin:0 auto; padding:20px 18px 60px; }
h1 { font-size:20px; margin:6px 0 2px; }
.sub { font-size:12px; color:#999; margin-bottom:14px; }
.panel { background:#fff; border-radius:8px; padding:14px 16px; margin-bottom:12px;
         box-shadow:0 1px 2px rgba(0,0,0,.04); }
.row { display:flex; flex-wrap:wrap; gap:10px 14px; align-items:center; }
label.f { font-size:12px; color:#666; display:flex; align-items:center; gap:5px; }
select,input[type=search],input[type=number] { font-size:13px; padding:5px 8px; border:1px solid #dcdfe6;
  border-radius:4px; background:#fff; color:#333; outline:none; }
input[type=search] { width:220px; }
select:focus,input:focus { border-color:#409eff; }
button { font-size:13px; padding:5px 12px; border:1px solid #dcdfe6; background:#fff;
  border-radius:4px; cursor:pointer; color:#333; }
button:hover { border-color:#409eff; color:#409eff; }
.stat { font-size:12px; color:#888; margin-left:auto; }
table { width:100%; border-collapse:collapse; font-size:12.5px; background:#fff;
        border-radius:8px; overflow:hidden; box-shadow:0 1px 2px rgba(0,0,0,.04); }
th { background:#f0f2f5; font-weight:600; padding:9px 8px; text-align:left; cursor:pointer;
     user-select:none; white-space:nowrap; border-bottom:1px solid #e4e7ed; position:sticky; top:0; }
th:hover { background:#e6e9ef; }
th .ar { color:#bbb; font-size:10px; margin-left:2px; }
th.on .ar { color:#409eff; }
td { padding:7px 8px; border-bottom:1px solid #f2f4f7; }
tbody tr:hover { background:#fafcff; }
.code { font-family:Consolas,monospace; color:#7a8290; font-size:11.5px; }
.num { text-align:right; font-family:Consolas,monospace; }
.pos { color:#c0392b; } .neg { color:#1e8449; }
.tag { display:inline-block; padding:1px 6px; border-radius:3px; font-size:11px; white-space:nowrap; }
.t-pause { background:#fdecea; color:#c0392b; }
.t-limit { background:#fff4e5; color:#b26a00; }
.chip { display:inline-block; padding:0 5px; margin-right:3px; border-radius:3px;
        font-size:10.5px; background:#eef2f8; color:#5a6472; }
.legend { font-size:11px; color:#999; line-height:1.9; margin-top:16px; }
.only-mobile { display:none !important; }

/* 手机：表格变卡片，筛选和排序控件铺满宽度 */
@media (max-width:760px) {
  .wrap { padding:14px 10px 40px; }
  h1 { font-size:17px; }
  .panel { padding:10px 12px; }
  label.f { width:100%; justify-content:space-between; }
  label.f select, label.f input { flex:1; margin-left:10px; }
  input[type=search] { width:auto; }
  .only-mobile { display:flex !important; }
  #csv, #reset { flex:1; }
  .stat { width:100%; margin:6px 0 0; }
  table { display:block; background:none; box-shadow:none; }
  thead { display:none; }
  tbody { display:block; }
  tbody tr { display:flex; flex-direction:column; background:#fff; border-radius:8px;
             padding:9px 11px; margin-bottom:8px; box-shadow:0 1px 2px rgba(0,0,0,.05); }
  tbody td { display:flex; justify-content:space-between; gap:12px; padding:2.5px 0;
             border:0; font-size:12.5px; text-align:right; }
  tbody td::before { content:attr(data-l); color:#9aa3ad; font-size:12px; flex:0 0 auto; }
  tbody td.opt { display:none; }
  td[data-l="基金名称"] { order:-2; font-weight:600; font-size:13.5px; padding-bottom:0; }
  td[data-l="代码"] { order:-1; color:#9aa3ad; font-size:11.5px; padding-top:0; }
  td[data-l="基金名称"]::before, td[data-l="代码"]::before { display:none; }
  td[data-l="状态"] { padding-top:5px; }
}
</style></head><body><div class="wrap">
<h1>纳斯达克100 / 标普500 基金限购表</h1>
<div class="sub" id="asof"></div>

<div class="panel">
  <div class="row" style="margin-bottom:10px">
    <label class="f">搜索<input type="search" id="q" placeholder="代码 / 名称 / 公司"></label>
    <label class="f">指数<select id="idx"><option value="">全部</option>
      <option value="NDX">纳斯达克100</option><option value="SPX">标普500</option>
      <option value="SPX100">标普100</option></select></label>
    <label class="f">基金公司<select id="comp"><option value="">全部</option></select></label>
    <label class="f">状态<select id="st"><option value="">全部</option>
      <option value="在售">可申购（限大额）</option><option value="暂停">暂停申购</option></select></label>
  </div>
  <div class="row">
    <label class="f">销售渠道<select id="ch"><option value="">全部</option></select></label>
    <label class="f">费率<select id="fee"><option value="">全部</option>
      <option value="0.6">≤0.60%</option><option value="0.8">≤0.80%</option>
      <option value="1.0">≤1.00%</option><option value="1.2">≤1.20%</option></select></label>
    <label class="f">限额<select id="lim"><option value="">全部</option>
      <option value="5">≥5 元</option><option value="10">≥10 元</option>
      <option value="50">≥50 元</option><option value="100">≥100 元</option>
      <option value="200">≥200 元</option></select></label>
    <label class="f">跟踪误差<select id="te"><option value="">全部</option>
      <option value="1">≤1%</option><option value="1.5">≤1.5%</option>
      <option value="2">≤2%</option></select></label>
    <label class="f only-mobile">排序<select id="sort"></select><button id="dir">↓ 降序</button></label>
    <button id="reset">重置</button>
    <button id="csv">导出 CSV</button>
    <span class="stat" id="stat"></span>
  </div>
</div>

<table><thead><tr id="head"></tr></thead><tbody id="body"></tbody></table>

<div class="legend">
  __LEGEND__
</div>
</div>
<script>
const DATA = __DATA__;
const PLATFORMS = __PLATFORMS__;
const COLS = [
  {k:'code',  t:'代码',      cls:'code', w:'76px'},
  {k:'name',  t:'基金名称',  cls:'',     w:''},
  {k:'company',t:'公司',     cls:'',     w:'92px'},
  {k:'index', t:'指数',      cls:'',     w:'86px'},
  {k:'status',t:'状态',      cls:'',     w:'86px'},
  {k:'fee',   t:'费率',      cls:'num',  w:'66px'},
  {k:'agency',t:'代销限额',  cls:'num',  w:'78px'},
  {k:'direct',t:'直销限额',  cls:'num',  w:'78px'},
  {k:'te',    t:'跟踪误差',  cls:'num',  w:'72px'},
  {k:'retPlat',t:'近1年',    cls:'num',  w:'72px'},
  {k:'ret',   t:'自算',      cls:'num',  w:'66px'},
  {k:'chan',  t:'渠道',      cls:'',     w:'120px'},
];
const CHAN_LABEL = PLATFORMS;
const IDX_LABEL = {NDX:'纳斯达克100', SPX:'标普500', SPX100:'标普100'};
let sortKey = 'agency', sortDir = -1;

const $ = id => document.getElementById(id);
const fmt = (v, suf='') => v === null || v === undefined ? '<span style="color:#ccc">—</span>'
                          : (v.toLocaleString('zh-CN') + suf);
const fmtRet = v => v === null || v === undefined ? '<span style="color:#ccc">—</span>'
                          : (v > 0 ? '+' : '') + v.toFixed(2) + '%';
const na = t => `<span style="color:#b6bec9;font-size:11px">${t}</span>`;
const tag = s => s.indexOf('暂停') >= 0
  ? '<span class="tag t-pause">暂停申购</span>'
  : '<span class="tag t-limit">限制大额</span>';

function head() {
  $('head').innerHTML = COLS.map(c =>
    `<th data-k="${c.k}" style="width:${c.w}" class="${sortKey===c.k?'on':''}">${c.t}` +
    `<span class="ar">${sortKey===c.k ? (sortDir>0?'▲':'▼') : '↕'}</span></th>`).join('');
  $('head').querySelectorAll('th').forEach(th => th.onclick = () => {
    const k = th.dataset.k;
    if (sortKey === k) sortDir = -sortDir; else { sortKey = k; sortDir = -1; }
    render();
  });
  $('sort').value = sortKey;
  $('dir').textContent = sortDir > 0 ? '↑ 升序' : '↓ 降序';
}

function value(r, k) {
  if (k === 'chan') return (r.channels||[]).join(',');
  return r[k];
}

function filtered() {
  const q = $('q').value.trim().toLowerCase();
  const idx = $('idx').value, comp = $('comp').value, st = $('st').value;
  const ch = $('ch').value, fee = parseFloat($('fee').value || '999');
  const lim = parseFloat($('lim').value || '0'), te = parseFloat($('te').value || '999');
  return DATA.filter(r => {
    if (q && !(r.code + r.name + (r.company||'')).toLowerCase().includes(q)) return false;
    if (idx && r.index !== idx) return false;
    if (comp && r.company !== comp) return false;
    if (st === '在售' && r.status.indexOf('暂停') >= 0) return false;
    if (st === '暂停' && r.status.indexOf('暂停') < 0) return false;
    if (ch && !(r.channels||[]).includes(ch)) return false;
    if (r.fee !== null && r.fee > fee) return false;
    if (lim > 0 && (r.maxLimit === null || r.maxLimit < lim)) return false;
    if (r.te !== null && r.te > te) return false;
    return true;
  });
}

function diffStyle(r) {
  if (r.ret === null || r.retPlat === null) return 'color:#c3c9d1';
  return Math.abs(r.ret - r.retPlat) >= 0.3 ? 'color:#c0392b;font-weight:600' : 'color:#9aa3ad';
}
function diffTip(r) {
  if (r.ret === null || r.retPlat === null) return '';
  return `平台 ${r.retPlat}% / 自算 ${r.ret}% / 差 ${(r.ret - r.retPlat).toFixed(2)}pp`;
}

function render() {
  head();
  const rows = filtered();
  const buy = rows.filter(r => r.status.indexOf('暂停') < 0).length;
  $('stat').textContent = `共 ${rows.length} 只 · 可申购 ${buy} 只`;
  rows.sort((a, b) => {
    let x = value(a, sortKey), y = value(b, sortKey);
    if (Array.isArray(x)) { x = x.length; y = y.length; }
    if (x === null || x === undefined) return 1;
    if (y === null || y === undefined) return -1;
    if (typeof x === 'string') return sortDir * x.localeCompare(y, 'zh');
    return sortDir * (x - y);
  });
  $('body').innerHTML = rows.map(r => {
    const paused = r.status.indexOf('暂停') >= 0;
    const dim = paused ? ' style="color:#c3c9d1"' : '';
    return `<tr>` +
      `<td class="code" data-l="代码">${r.code}</td>` +
      `<td data-l="基金名称">${r.name}${r.note ? '<sup>*</sup>' : ''}</td>` +
      `<td data-l="公司">${r.company || ''}</td>` +
      `<td data-l="指数">${IDX_LABEL[r.index] || r.index}</td>` +
      `<td data-l="状态">${tag(r.status)}</td>` +
      `<td class="num" data-l="费率">${fmt(r.fee, '%')}</td>` +
      `<td class="num" data-l="代销限额"${dim}>${paused ? fmt(null) : (r.agAva === false ? na('不代销') : fmt(r.agency))}</td>` +
      `<td class="num" data-l="直销限额"${dim}>${paused ? fmt(null) : (r.dirAva === false ? na('不直销') : fmt(r.direct))}</td>` +
      `<td class="num" data-l="跟踪误差">${fmt(r.te, '%')}</td>` +
      `<td class="num ${(r.retPlat ?? r.ret) > 0 ? 'pos' : 'neg'}" data-l="近1年%">${fmtRet(r.retPlat ?? r.ret)}</td>` +
      `<td class="num opt" data-l="自算近1年%" title="${diffTip(r)}" style="${diffStyle(r)}">${fmtRet(r.ret)}</td>` +
      `<td data-l="渠道">${(r.channels||[]).map(c=>`<span class="chip">${CHAN_LABEL[c]||c}</span>`).join('')}</td>` +
      `</tr>`;
  }).join('') || '<tr><td colspan="12" style="text-align:center;color:#bbb;padding:30px">没有符合条件的基金</td></tr>';
}

function csv() {
  const rows = filtered();
  const head = ['代码','名称','公司','指数','状态','费率%','代销限额','直销限额','跟踪误差%','近1年%','自算近1年%','渠道','备注'];
  const lines = [head.join(',')].concat(rows.map(r => [
    r.code, r.name, r.company||'', IDX_LABEL[r.index]||r.index, r.status,
    r.fee ?? '', r.agency ?? '', r.direct ?? '', r.te ?? '', r.retPlat ?? '', r.ret ?? '',
    (r.channels||[]).map(c=>CHAN_LABEL[c]||c).join('|'), r.note||''
  ].map(v => `"${String(v).replace(/"/g,'""')}"`).join(',')));
  const blob = new Blob(['\\ufeff' + lines.join('\\n')], {type:'text/csv;charset=utf-8'});
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob);
  a.download = 'qdii_limits.csv';
  a.click();
}

// 公司下拉
const comps = [...new Set(DATA.map(r => r.company).filter(Boolean))].sort((a,b)=>a.localeCompare(b,'zh'));
comps.forEach(c => { const o = document.createElement('option'); o.value = o.textContent = c; $('comp').appendChild(o); });
Object.entries(PLATFORMS).forEach(([id, nm]) => {
  const o = document.createElement('option'); o.value = id; o.textContent = nm; $('ch').appendChild(o);
});
document.getElementById('asof').textContent =
  `数据截至 ${DATA.length ? DATA[0].asof : ''} ｜ 代销样本-天天基金；直销-基金公司公告 ｜ 内容仅供参考，不构成投资建议`;

// 手机上没有表头可点，用下拉排序
COLS.forEach(c => { const o = document.createElement('option'); o.value = c.k; o.textContent = c.t; $('sort').appendChild(o); });
$('sort').onchange = () => { sortKey = $('sort').value; render(); };
$('dir').onclick = () => { sortDir = -sortDir; render(); };

['q','idx','comp','st','ch','fee','lim','te'].forEach(id => $(id).addEventListener('input', render));
$('reset').onclick = () => { ['q','idx','comp','st','ch','fee','lim','te'].forEach(id => $(id).value='');
                             sortKey='agency'; sortDir=-1; render(); };
$('csv').onclick = csv;
render();
</script></body></html>"""


def output_path():
    """Pages 发布物固定写 public/index.html；--out 可覆盖（本地调试用）。"""
    if "--out" in sys.argv:
        return sys.argv[sys.argv.index("--out") + 1]
    return os.path.join(ROOT, "public", "index.html")


def main():
    con = present.connect()
    rows = present.build_rows(con)
    data = [{
        "code": r["code"], "name": r["name"], "company": r["company"],
        "index": r["index"], "status": r["status"], "fee": r["fee"],
        "agency": r["agency"], "direct": r["direct"], "te": r["tracking_error"],
        "ret": r["ret"], "retPlat": r["ret_plat"], "maxLimit": r["max_limit"],
        "agAva": r["agency_available"], "dirAva": r["direct_available"],
        "channels": r["channels"], "note": r["note"], "asof": r["asof"],
    } for r in rows]

    html = (HTML.replace("__DATA__", json.dumps(data, ensure_ascii=False))
                .replace("__PLATFORMS__", json.dumps(config.load_platforms(), ensure_ascii=False))
                .replace("__LEGEND__", "<br>".join(present.LEGEND + [present.DISCLAIMER])))
    out = output_path()
    if os.path.dirname(out):
        os.makedirs(os.path.dirname(out), exist_ok=True)
    with open(out, "w", encoding="utf-8") as fh:
        fh.write(html)
    print(f"已生成: {out}  ({len(data)} 只)")
    if "--open" in sys.argv and os.environ.get("GITHUB_ACTIONS") != "true":
        webbrowser.open("file:///" + os.path.abspath(out).replace("\\", "/"))


if __name__ == "__main__":
    main()
