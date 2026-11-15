import os
import re
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "qdii"))
import daily  # noqa: E402
import store  # noqa: E402

con = store.connect()
today = con.execute("select max(trade_date) from snapshot").fetchone()[0]
blocks = daily.build_blocks(con, today)
html = daily.render_html(blocks)
md = daily.render_md(blocks)

print("=" * 64)
print("A. 现在发给 PushPlus 的 content（HTML，template=html）")
print("=" * 64)
print(html[:700] + ("\n… 共 %d 字符" % len(html)))

print()
print("=" * 64)
print("B. 微信里实际看到的排版（标签渲染后的文字结构）")
print("=" * 64)
plain = re.sub(r"<div[^>]*>", "\n", html)
plain = re.sub(r"<[^>]+>", "", plain)
for line in [x.strip() for x in plain.split("\n") if x.strip()]:
    print("   " + line)

print()
print("=" * 64)
print("C. 对照：旧版把 Markdown 塞进 html 模板（** 会原样显示）")
print("=" * 64)
print(md.replace("\n", "<br>")[:300])
