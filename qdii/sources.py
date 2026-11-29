"""数据源适配器。

- 天天基金 pingzhongdata / tsdata / lsjz：净值、申购状态、费率、跟踪误差
- 证监会基金披露平台：公告列表与 PDF，抽取申购限额

每个 fetch_* 只负责"拿到原始数据并归一化"，不碰数据库。
"""
from __future__ import annotations

import datetime
import gzip
import io
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, ".pylib"))

UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0 Safari/537.36")

FEE_RE = re.compile(r"(管理费率|托管费率|销售服务费率)\s*([\d.]+)%")

def http(url, data=None, timeout=30, raw=False, referer="https://fund.eastmoney.com/",
         xhr=False, retries=3):
    headers = {"User-Agent": UA, "Referer": referer, "Accept": "*/*",
               "Accept-Encoding": "gzip, deflate"}
    if xhr:
        headers.update({"X-Requested-With": "XMLHttpRequest",
                        "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8"})
    last = None
    for attempt in range(retries + 1):
        try:
            req = urllib.request.Request(url, data=data, headers=headers)
            with urllib.request.urlopen(req, timeout=timeout) as r:
                b = r.read()
            if r.headers.get("Content-Encoding") == "gzip":
                b = gzip.decompress(b)
            if raw:
                return b
            ct = r.headers.get("Content-Type", "")
            m = re.search(r"charset=([\w-]+)", ct, re.I)
            s = b.decode(m.group(1) if m else "utf-8", errors="replace")
            if s.count("\ufffd") > 50:
                s = b.decode("gb18030", errors="replace")
            return s
        except Exception as e:
            last = e
            if attempt < retries:
                time.sleep(0.8 * (attempt + 1) + 0.3 * (attempt + 1) ** 2)
    raise last

def strip_tags(html: str) -> str:
    html = re.sub(r"<script.*?</script>", " ", html, flags=re.S)
    html = re.sub(r"<[^>]+>", " ", html)
    return re.sub(r"\s+", " ", html)

def _f(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return None

def fetch_perf(code: str):
    """最新净值 + 近1年收益。

    近1年口径 = 复权净值增长率（分红再投资），与天天基金/支付宝一致：
    用「日涨幅」逐日复利，而不是拿累计净值相除——有分红的基金（如大成标普500等权重）
    累计净值法会少算约 2 个百分点。
    """
    js = http(f"https://fund.eastmoney.com/pingzhongdata/{code}.js",
              referer="https://fund.eastmoney.com/")
    m = re.search(r"Data_netWorthTrend\s*=\s*(\[.*?\]);", js, re.S)
    if not m:
        raise ValueError("netWorthTrend missing")
    pts = json.loads(m.group(1))
    if len(pts) < 30:
        raise ValueError("too few nav points")
    last = pts[-1]
    last_d = datetime.date.fromtimestamp(last["x"] / 1000)
    target = last_d - datetime.timedelta(days=365)
    factor, days = 1.0, 0
    for p in pts:
        d = datetime.date.fromtimestamp(p["x"] / 1000)
        if d > target:
            factor *= 1 + (p.get("equityReturn") or 0) / 100
            days += 1
    if days < 30:
        raise ValueError("not enough trading days in 1y window")
    acc = re.search(r"Data_ACWorthTrend\s*=\s*(\[.*?\]);", js, re.S)
    nav = json.loads(acc.group(1))[-1][1] if acc else last["y"]
    out = {"nav_date": last_d.isoformat(), "nav": nav,
           "ret_1y": round((factor - 1) * 100, 2)}
    # 平台自报的近1年（同一份 JS 里就有），仅用于交叉校验
    m3 = re.search(r'syl_1n\s*=\s*"?(-?[\d.]+)', js)
    out["ret_1y_plat"] = float(m3.group(1)) if m3 else None
    m2 = re.search(r'fS_name\s*=\s*"([^"]+)"', js)
    if m2:
        out["short_name"] = m2.group(1).strip()
    return out

# 详情页「交易状态」的写法 → 项目内部口径
STATUS_MAP = {
    "开放申购": "开放申购",
    "限大额": "限制大额申购",
    "暂停申购": "暂停申购",
    "暂停交易": "暂停申购",
    "封闭期": "暂停申购",
}


def fetch_status(code: str):
    """当前申购状态（开放申购 / 限制大额申购 / 暂停申购）。

    以基金详情页的「交易状态」为准，**不能读 lsjz 的最后一行**：QDII 在
    海外休市日（如美股感恩节）当天统一暂停申赎，那一行会被当成"当前
    暂停申购"，导致休市后所有基金集体误报（2026-11-28 实际发生）。
    lsjz 只在详情页解析失败时兜底。
    """
    html = http(f"https://fund.eastmoney.com/{code}.html")
    m = re.search(r"交易状态[：:]\s*(开放申购|限大额|暂停申购|暂停交易|封闭期)",
                  strip_tags(html))
    if m:
        return STATUS_MAP[m.group(1)]
    return _status_from_lsjz(code)


def _status_from_lsjz(code: str):
    """兜底：取净值列表最新一行的申购状态（休市日可能失真）。"""
    url = (f"https://api.fund.eastmoney.com/f10/lsjz?fundCode={code}"
           f"&pageIndex=1&pageSize=20&callback=cb")
    txt = http(url, referer="https://fundf10.eastmoney.com/jjjz_%s.html" % code)
    m = re.search(r"cb\((.*)\)", txt, re.S)
    payload = json.loads(m.group(1) if m else txt)
    rows = ((payload.get("Data") or {}).get("LSJZList")) or []
    if not rows:
        raise ValueError("empty lsjz")
    return (rows[0].get("SGZT") or "").strip()

def fetch_basic(code: str):
    """基本概况页：名称、公司、类型、跟踪标的、三项费率。"""
    html = http(f"https://fundf10.eastmoney.com/jbgk_{code}.html")
    txt = strip_tags(html)
    info = {}
    name = re.search(r"基金简称\s*(\S+)", txt)
    if name:
        info["short_name"] = name.group(1)
    full = re.search(r"基金全称\s*(\S+?)\s+基金简称", txt)
    if full:
        info["full_name"] = full.group(1)
    comp = re.search(r"基金管理人\s*(\S+?)\s+基金托管人", txt)
    if comp:
        info["company"] = comp.group(1)
    tgt = re.search(r"跟踪标的\s*(\S+?)\s", txt)
    if tgt:
        info["track_index"] = tgt.group(1)
    typ = re.search(r"基金类型\s*(\S+?)\s+发行日期", txt)
    if typ:
        info["fund_type"] = typ.group(1)
    fees = dict(FEE_RE.findall(txt))
    info["mgmt_fee"] = _f(fees.get("管理费率"))
    info["cust_fee"] = _f(fees.get("托管费率"))
    info["svc_fee"] = _f(fees.get("销售服务费率"))
    parts = [x for x in (info["mgmt_fee"], info["cust_fee"], info["svc_fee"]) if x is not None]
    info["total_fee"] = round(sum(parts), 4) if parts else None
    return info

def fetch_tracking_error(code: str):
    """年化跟踪误差。页面偶尔不返回数值，重试一次再放弃。"""
    for attempt in range(2):
        txt = strip_tags(http(f"https://fundf10.eastmoney.com/tsdata_{code}.html"))
        m = re.search(r"年化跟踪误差[^%]{0,60}?([\d.]+)%", txt)
        if m:
            return float(m.group(1))
        if attempt == 0:
            time.sleep(0.8)
    return None

EID = "http://eid.csrc.gov.cn"

SIBLING = {"021000": "016452", "022664": "019524", "022525": "018043",
           "022523": "007721", "023422": "012752", "021773": "018966",
           "021838": "016532", "024237": "016055"}

def share_class(name: str | None) -> str | None:
    """从基金简称里取份额类别字母：A/C/E/I/D/F。"""
    if not name:
        return None
    for pat in (r"\(QDII(?:-LOF)?\)([A-Z])", r"（QDII）([A-Z])",
                r"([A-Z])(?:人民币|美元现汇|美元现钞)$", r"([A-Z])$"):
        m = re.search(pat, name)
        if m:
            return m.group(1)
    return None

def eid_fund_id(code: str):
    for c in (code, SIBLING.get(code)):
        if not c:
            continue
        body = urllib.parse.urlencode({"cFundCode": c}).encode()
        try:
            txt = http(f"{EID}/fund/disclose/validate_fund.do?t={time.time()}", data=body,
                       referer=EID + "/fund/disclose/index.html", xhr=True)
            j = json.loads(txt)
        except (json.JSONDecodeError, Exception):
            continue
        if j.get("isSuccess"):
            return j.get("fundId"), c
    return None, None

ANN_ROW = re.compile(r"instance_show_pdf_id\.do\?instanceid=(\d+)([^>]*)>(.*?)</a>", re.S)

def eid_announcements(fund_id, want=40):
    page = http(f"{EID}/fund/disclose/fund_detail_search.do?cFundCode={fund_id}&rnd=1",
                referer=EID + "/fund/disclose/index.html")
    rows = []
    for m in ANN_ROW.finditer(page):
        title = re.sub(r"<[^>]+>", "", m.group(3)).strip()
        if title:
            rows.append({"instanceid": m.group(1), "title": title})
    if not rows:  # 兜底：页面结构变化时仍能抓到标题
        for iid, title in re.findall(r"instanceid=(\d+)[^>]*>([^<]{6,160})<", page):
            rows.append({"instanceid": iid, "title": title.strip()})
    return rows[:want]

LIMIT_PAT = re.compile(
    r"(?:不超过|不得超过|不得高于|不高于|高于|上限(?:为)?|限额(?:为)?|"
    r"限制(?:仍|继续)?(?:为)?|"
    r"调整(?:至|为))"
    r"(?:人民币)?([\d,]+(?:\.\d+)?)(万元|万|元)")


def fetch_agency_sold(code: str):
    """天天基金（我们的代销样本）是否开通了这只份额的代销。

    True=开通，False=未开通（费率页会写“该基金尚未开通天天基金代销”），
    None=判断不了（抓取失败或页面结构变了）——宁可沿用旧口径也不要乱改数据。
    """
    try:
        txt = re.sub(r"\s+", "", strip_tags(http(
            f"https://fundf10.eastmoney.com/jjfl_{code}.html")))
    except Exception:
        return None
    for kw in ("尚未开通天天基金代销", "暂未开通天天基金代销", "暂不代销"):
        if kw in txt:
            return False
    return True if "申购费率" in txt else None


DIRECT_KW = ("直销", "官网", "官方APP", "本公司网上", "网上交易平台", "基金公司网上")

AGENCY_KW = ("代销", "销售机构", "各销售", "第三方销售")

def extract_limits(text: str):
    """抽取公告里所有限额并按渠道归类。

    返回 {"agency": (元, 原文), "direct": (元, 原文), "amount": 最严金额, "sentence": 原文}
    没有渠道限定的句子视为“全渠道”，同时填入代销与直销。
    PDF 抽文常在汉字间夹空格，原始与压平两种形态都试。
    """
    found = []  # [(元, channel, sentence)]
    # PDF 会把一句话折成多行，先把被折行接回去，否则“直销”和“100元”可能落在两个片段里
    merged = []
    for ln in text.split("\n"):
        ln = ln.strip()
        if not ln:
            continue
        if merged and not re.search(r"[。；:：]$", merged[-1]):
            merged[-1] += ln
        else:
            merged.append(ln)
    for raw in re.split(r"[。；]", "\n".join(merged)):
        flat = re.sub(r"\s+", "", raw.replace("\u3000", ""))
        for s in (raw, flat):
            if "元" not in s or not re.search(r"(申购|限额|限制)", s):
                continue
            m = LIMIT_PAT.search(s)
            if not m:
                continue
            v = float(m.group(1).replace(",", ""))
            if m.group(2) in ("万元", "万"):
                v *= 10000
            if any(k in s for k in DIRECT_KW):
                ch = "direct"
            elif any(k in s for k in AGENCY_KW):
                ch = "agency"
            else:
                ch = "all"
            found.append((v, ch, re.sub(r"\s+", " ", raw).strip()))
            break
    if not found:
        # 表格形态：限制申购金额（单位：人民币元） 5
        flat_all = re.sub(r"\s+", "", text.replace("\u3000", ""))
        for m in re.finditer(r"单位[：:]人民币元[）)][^0-9]{0,40}?([\d,]+(?:\.\d+)?)",
                             flat_all):
            start = max(0, m.start() - 40)
            found.append((float(m.group(1).replace(",", "")), "all",
                          flat_all[start:m.end() + 5]))
    if not found:
        return {}
    ex_dir = [f for f in found if f[1] == "direct"]
    ex_age = [f for f in found if f[1] == "agency"]
    alls = [f for f in found if f[1] == "all"]
    # 显式写了“直销/代销”的优先，没有被渠道限定的句子才兜底
    ba = min(ex_age, key=lambda x: x[0]) if ex_age else (
        min(alls, key=lambda x: x[0]) if alls else None)
    bd = min(ex_dir, key=lambda x: x[0]) if ex_dir else (
        min(alls, key=lambda x: x[0]) if alls else None)
    strict = min(found, key=lambda x: x[0])
    return {
        "agency": (ba[0], ba[2]) if ba else (None, None),
        "direct": (bd[0], bd[2]) if bd else (None, None),
        "amount": strict[0],
        "sentence": strict[2],
    }

def is_limit_announcement(title: str) -> bool:
    """判断一条公告是不是「申购限额」公告。

    限额公告只讲申购；海外休市（如美股感恩节）的临时公告会同时暂停申购
    **和赎回**，标题里带「赎回」，它没有金额，拿来当限额会把已有额度冲成空
    （2026-11-28 长信 500 元被冲掉）。
    """
    return (("申购" in title or "大额" in title)
            and any(k in title for k in ("暂停", "限制", "调整"))
            and "赎回" not in title)


def pick_announcement(anns, name):
    """挑“管到本份额”的那条公告。

    规则：标题写了 X 类 -> 只适用于 X 类；标题没写类别 -> 适用于未单独公告的份额。
    单独抽出来便于回归测试（南方 A/C 与 I 类分开发公告就是踩过的坑）。
    """
    cls = share_class(name)
    cls_in_title = [re.findall(r"([A-Z])类", a["title"]) for a in anns]
    if cls:
        for a, cs in zip(anns, cls_in_title):
            if cls in cs:
                return a
    for a, cs in zip(anns, cls_in_title):
        if not cs:
            return a
    # 只有「别的份额」的公告时返回 None——绝不能把 I 类的额度套到 A 类上
    return None


def fetch_limit(code: str, name: str | None = None):
    fid, via = eid_fund_id(code)
    if not fid:
        return {"ok": False, "reason": "未在证监会披露平台找到该基金"}
    # 标题里“暂停/限制/调整”和“申购”可能隔很远（如“调整……I类份额申购……金额限制”），
    # 所以按关键词是否同时出现判断，不用距离。
    anns = [a for a in eid_announcements(fid, want=60)
            if is_limit_announcement(a["title"])]
    if not anns:
        return {"ok": False, "reason": "未找到申购限制公告"}

    # 限额按份额类别分别公告，必须挑“管到本份额”的那一条
    latest = pick_announcement(anns, name)
    if latest is None:
        return {"ok": False, "reason": "未找到适用于该份额类别的公告"}
    pdf = http(f"{EID}/fund/disclose/instance_show_pdf_id.do?instanceid={latest['instanceid']}",
               raw=True, referer=EID + "/fund/disclose/index.html", timeout=60)
    if pdf[:4] != b"%PDF":
        return {"ok": False, "reason": "公告不是 PDF"}
    from pypdf import PdfReader
    reader = PdfReader(io.BytesIO(pdf))
    text = "\n".join((p.extract_text() or "") for p in reader.pages)
    got = extract_limits(text)
    return {
        "ok": bool(got),
        "fund_id": fid,
        "title": re.sub(r"\s+", " ", latest["title"]).strip(),
        "pdf_url": f"{EID}/fund/disclose/instance_show_pdf_id.do?instanceid={latest['instanceid']}",
        "agency": got.get("agency", (None, None))[0],
        "direct": got.get("direct", (None, None))[0],
        "amount": got.get("amount"),
        "sentence": got.get("sentence"),
        "reason": None if got else "公告未匹配到金额",
    }

