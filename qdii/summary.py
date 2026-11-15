import sqlite3, os

DB = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "qdii.db")
con = sqlite3.connect(DB)


def q(sql):
    return con.execute(sql).fetchall()


print("状态分布:")
for r in q("select f.index_key, s.status, count(*) from snapshot s join fund f using(code) "
          "group by 1,2 order by 1,3 desc"):
    print("  ", r)

print("\n限额提取覆盖:")
print("  已取到金额:", q("select count(*) from snapshot where limit_yuan is not null")[0][0])
print("  限大额但没金额:", q("select count(*) from snapshot where status like '%限%' and limit_yuan is null")[0][0])
print("  暂停申购:", q("select count(*) from snapshot where status like '%暂停%'")[0][0])

print("\n限大额但没取到金额的基金:")
for r in q("select s.code, f.short_name, m.limit_reason from snapshot s "
           "join fund f using(code) left join fund_meta m using(code) "
           "where s.status like '%限%' and s.limit_yuan is null limit 30"):
    print("  ", r[0], (r[1] or "")[:34], "|", r[2])

print("\n状态为空的基金（代码可能失效）:")
for r in q("select s.code, f.short_name, m.limit_reason from snapshot s "
           "join fund f using(code) left join fund_meta m using(code) where s.status is null"):
    print("  ", r[0], (r[1] or "")[:34], "|", r[2])

print("\n=== 纳斯达克100 表 ===")
print(f"{'代码':<8}{'简称':<34}{'状态':<8}{'近1年':>8}{'费率':>7}{'误差':>7}{'代销':>9}{'直销':>9}")
for r in q("select s.code,f.short_name,s.status,s.ret_1y,f.total_fee,s.tracking_error,"
           "s.limit_agency,s.limit_direct from snapshot s join fund f using(code) "
           "where f.index_key='NDX' order by s.limit_agency is null, s.limit_agency desc"):
    code, name, st, ret, fee, te, ag, di = r
    print(f"{code:<8}{(name or '')[:33]:<34}{(st or ''):<8}"
          f"{(f'{ret:+.2f}%' if ret is not None else 'n/a'):>8}"
          f"{(f'{fee}%' if fee is not None else '-'):>7}"
          f"{(f'{te}%' if te is not None else '-'):>7}"
          f"{(f'{ag:,.0f}' if ag else '-'):>9}"
          f"{(f'{di:,.0f}' if di else '-'):>9}")
