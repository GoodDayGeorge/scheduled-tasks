"""全市场相关基金盘点：从天天基金全量基金列表里筛出纳指/标普500 相关基金，
与当前跟踪清单比对，找出遗漏。"""
import json
import os
import re
import sqlite3
import sys
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/124.0 Safari/537.36"}


def fetch_all_funds():
    url = "https://fund.eastmoney.com/js/fundcode_search.js"
    raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=30).read()
    txt = raw.decode("utf-8", "replace")
    m = re.search(r"=\s*(\[.*\])\s*;?\s*$", txt, re.S)
    return json.loads(m.group(1))


def main():
    funds = fetch_all_funds()
    print(f"天天基金全库: {len(funds)} 只")

    ndx = [f for f in funds if re.search(r"纳斯达克100|纳指100|纳指", f[2])]
    spx = [f for f in funds if re.search(r"标普500|标普 500|S&P500|标普", f[2])]

    def show(title, rows):
        print(f"\n=== {title} ({len(rows)}) ===")
        for code, py, name, typ, _ in sorted(rows, key=lambda x: x[0]):
            print(f"  {code}  {name:<44} {typ}")

    show("纳指相关", ndx)
    show("标普相关", spx)

    # 当前跟踪清单
    sys.path.insert(0, ROOT)
    import importlib
    T = importlib.import_module("qdii.tracker")
    seeds = {c for c, _ in T.SEEDS}

    universe = {f[0] for f in ndx if re.search(r"纳斯达克100|纳指100", f[2])}
    universe |= {f[0] for f in spx if "标普500" in f[2]}
    print(f"\n=== 清单比对 ===")
    print("  当前跟踪:", len(seeds))
    print("  应有(按名称):", len(universe))
    missing = sorted(universe - seeds)
    extra = sorted(seeds - universe)
    print("  遗漏:", len(missing))
    for c in missing:
        row = next((f for f in funds if f[0] == c), None)
        if row:
            print(f"    + {c}  {row[2]:<44} {row[3]}")

    # 数据库里南方的情况
    db = os.path.join(ROOT, "data", "qdii.db")
    if os.path.exists(db):
        con = sqlite3.connect(db)
        print("\n=== 数据库里的南方纳指 ===")
        for r in con.execute(
                "select s.code,f.short_name,s.status,s.limit_yuan,s.ret_1y "
                "from snapshot s left join fund f using(code) where s.code like '02%' "
                "and (f.short_name like '%南方%' or s.code in ('016452','016453','021000'))"):
            print("  ", r)
        print("\n=== 全部含'南方'的行 ===")
        for r in con.execute("select s.code,f.short_name,s.status from snapshot s "
                             "join fund f using(code) where f.short_name like '%南方%'"):
            print("  ", r)


if __name__ == "__main__":
    main()
