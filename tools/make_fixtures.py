"""生成公告解析回归夹具：把真实公告正文抽成 txt 存到 tests/fixtures/。

只在需要更新夹具时手动运行：
    python tools/make_fixtures.py
"""
import io
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "qdii"))
sys.path.insert(0, os.path.join(ROOT, ".pylib"))

import sources  # noqa: E402

FIXTURES = os.path.join(ROOT, "tests", "fixtures")
CASES = [
    ("016452", "南方纳斯达克100指数发起(QDII)A", "nanfang_a"),
    ("021000", "南方纳斯达克100指数发起(QDII)I", "nanfang_i"),
    ("000834", "大成纳斯达克100ETF联接(QDII)A", "dacheng_a"),
    ("539001", "建信纳斯达克100指数(QDII)A人民币", "jianxin_a"),
    ("019441", "万家纳斯达克100指数发起式(QDII)A", "wanjia_a"),
    ("019524", "华泰柏瑞纳斯达克100ETF发起式联接(QDII)A", "huatai_a"),
    ("519981", "长信标普100等权重指数人民币", "changxin"),
]


def main():
    os.makedirs(FIXTURES, exist_ok=True)
    for code, name, tag in CASES:
        fid, _ = sources.eid_fund_id(code)
        if not fid:
            print(f"  跳过 {code}：未找到基金")
            continue
        anns = [a for a in sources.eid_announcements(fid, want=60)
                if ("申购" in a["title"] or "大额" in a["title"])
                and any(k in a["title"] for k in ("暂停", "限制", "调整"))]
        pick = sources.pick_announcement(anns, name)
        if not pick:
            print(f"  跳过 {code}：没有匹配公告")
            continue
        pdf = sources.http(
            f"{sources.EID}/fund/disclose/instance_show_pdf_id.do?instanceid={pick['instanceid']}",
            raw=True, referer=sources.EID + "/fund/disclose/index.html", timeout=60)
        if pdf[:4] != b"%PDF":
            print(f"  跳过 {code}：不是 PDF")
            continue
        from pypdf import PdfReader
        text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(pdf)).pages)
        path = os.path.join(FIXTURES, f"{tag}.txt")
        io.open(path, "w", encoding="utf-8", newline="\n").write(
            f"# 公告标题: {pick['title']}\n# 基金: {code} {name}\n" + text)
        got = sources.extract_limits(text)
        print(f"  {tag:<10} {code}  -> 代销 {got.get('agency', (None,))[0]}  "
              f"直销 {got.get('direct', (None,))[0]}  文本 {len(text)} 字")


if __name__ == "__main__":
    main()
