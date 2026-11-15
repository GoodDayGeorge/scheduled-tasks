import sys, os, re, io, json, time, urllib.request, urllib.parse
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), ".pylib"))
from pypdf import PdfReader

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import importlib
T = importlib.import_module("qdii.tracker")

code = sys.argv[1] if len(sys.argv) > 1 else "019441"
fid, via = T.eid_fund_id(code)
print("fund_id", fid, "via", via)
page = T.http(f"{T.EID}/fund/disclose/fund_detail_search.do?cFundCode={fid}&rnd=1",
              referer=T.EID + "/fund/disclose/index.html")
rows = T.eid_announcements(fid, want=10)
print("公告数", len(rows))
for r in rows[:6]:
    print("  ", r["instanceid"], r["title"][:60])
cands = [r for r in rows if re.search(r"(暂停|限制|调整).{0,12}(申购|大额)", r["title"])]
print("相关:", len(cands))
if not cands:
    sys.exit()
pdf = T.http(f"{T.EID}/fund/disclose/instance_show_pdf_id.do?instanceid={cands[0]['instanceid']}",
             raw=True, referer=T.EID + "/fund/disclose/index.html", timeout=60)
text = "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(pdf)).pages)
print("\n正文长度", len(text))
print("原始片段:\n", text[:600])
hit = T.extract_limit(text)
print("\nextract_limit ->", hit)
