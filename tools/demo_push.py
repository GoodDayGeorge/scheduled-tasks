"""生成一份「有变动」的推送示例，用于看格式。

不碰真实库：复制一份到 data/demo.db，插入一条模拟的昨日快照。
"""
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "qdii"))

import daily  # noqa: E402
import store  # noqa: E402

REAL = os.path.join(ROOT, "data", "qdii.db")
DEMO = os.path.join(ROOT, "data", "demo.db")
YDAY = "2026-11-07"

shutil.copyfile(REAL, DEMO)
store.DB_PATH = DEMO
con = store.connect()

today = con.execute("select max(trade_date) from snapshot").fetchone()[0]

# 用今天的行复制成"昨天"，再人为改几处，模拟真实会出现的变动
con.execute("delete from snapshot where trade_date=?", (YDAY,))
con.execute("""insert into snapshot (trade_date, code, nav_date, nav, status, ret_1y,
                ret_1y_plat, tracking_error, limit_yuan, limit_agency, limit_direct,
                limit_channel, limit_title, limit_pdf, limit_sentence)
               select ?, code, nav_date, nav, status, ret_1y, ret_1y_plat,
                      tracking_error, limit_yuan, limit_agency, limit_direct,
                      limit_channel, limit_title, limit_pdf, limit_sentence
               from snapshot where trade_date=?""", (YDAY, today))

# 三处典型变动：关门、降额、提额
con.execute("update snapshot set status='限制大额申购', limit_agency=100, limit_direct=500 "
            "where trade_date=? and code='096001'", (YDAY,))
con.execute("update snapshot set status='暂停申购', limit_agency=null, limit_direct=null "
            "where trade_date=? and code='008971'", (YDAY,))
con.execute("update snapshot set limit_agency=50, limit_direct=100 "
            "where trade_date=? and code='000834'", (YDAY,))
con.commit()

blocks = daily.build_blocks(con, today)
md = daily.render_md(blocks)
html = daily.render_html(blocks)

print(md)
path = os.path.join(ROOT, "data", "preview_demo.html")
with open(path, "w", encoding="utf-8") as fh:
    fh.write(f"""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<title>PushPlus 推送效果（含变动）</title>
<style>body{{margin:0;background:#ededed;display:flex;justify-content:center;padding:24px 0}}
.phone{{width:375px;background:#fff;border-radius:8px;padding:14px 14px 18px;box-shadow:0 2px 10px rgba(0,0,0,.08)}}
.head{{font-size:12px;color:#9aa3ad;margin-bottom:10px}}</style></head><body><div class="phone">
<div class="head">PushPlus 推送效果预览（含模拟变动）</div>{html}</div></body></html>""")
print("\n预览:", path)
con.close()
try:
    os.remove(DEMO)
except OSError:
    pass
