"""Token 费用反算器。

用法示例：
    python tools/cost_calc.py --tokens 106000000
    python tools/cost_calc.py --tokens 106000000 --cache-hit 0.85 --out-ratio 0.04
    python tools/cost_calc.py --tokens 106000000 --bill 300      # 已知账单，反推等效单价

价格单位：元 / 百万 token。默认值仅作示例，请按官方定价页改成实际价格。
"""
from __future__ import annotations

import argparse


def cost(tokens_m: float, hit: float, out_ratio: float,
         p_hit: float, p_miss: float, p_out: float):
    inp = tokens_m * (1 - out_ratio)
    out = tokens_m * out_ratio
    c_in = inp * (hit * p_hit + (1 - hit) * p_miss)
    c_out = out * p_out
    return {
        "input_m": inp, "output_m": out,
        "input_cost": c_in, "output_cost": c_out,
        "total": c_in + c_out,
        "effective": (c_in + c_out) / tokens_m if tokens_m else 0,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tokens", type=float, required=True, help="总 token 数（不是百万）")
    ap.add_argument("--cache-hit", type=float, default=0.85, help="输入里缓存命中占比 0~1")
    ap.add_argument("--out-ratio", type=float, default=0.04, help="输出 token 占总 token 比例")
    ap.add_argument("--p-hit", type=float, default=0.5, help="缓存命中 输入价 元/M")
    ap.add_argument("--p-miss", type=float, default=2.0, help="缓存未命中 输入价 元/M")
    ap.add_argument("--p-out", type=float, default=8.0, help="输出价 元/M")
    ap.add_argument("--bill", type=float, default=None, help="已知账单金额，用来反推等效单价")
    a = ap.parse_args()

    total_m = a.tokens / 1e6
    print(f"总 token：{a.tokens:,.0f}（{total_m:.2f} M）")
    print(f"假设：缓存命中率 {a.cache_hit:.0%}｜输出占比 {a.out_ratio:.1%}｜"
          f"单价 命中 {a.p_hit}/未命中 {a.p_miss}/输出 {a.p_out} 元每百万\n")

    r = cost(total_m, a.cache_hit, a.out_ratio, a.p_hit, a.p_miss, a.p_out)
    print(f"  输入 {r['input_m']:.2f} M  →  {r['input_cost']:.2f} 元")
    print(f"  输出 {r['output_m']:.2f} M  →  {r['output_cost']:.2f} 元")
    print(f"  合计 {r['total']:.2f} 元   等效单价 {r['effective']:.2f} 元/M\n")

    print("口径影响（同样的 token 数，费用可以差十倍）：")
    rows = [
        ("全部按未命中输入价算", 0.0, 0.0),
        ("高缓存命中 + 少输出", 0.90, 0.03),
        ("高缓存命中 + 多输出", 0.90, 0.15),
        ("无缓存 + 正常输出", 0.0, 0.05),
        ("全部按输出价算", 0.0, 1.0),
    ]
    print(f"  {'场景':<22}{'费用(元)':>10}{'等效单价(元/M)':>16}")
    for name, h, o in rows:
        x = cost(total_m, h, o, a.p_hit, a.p_miss, a.p_out)
        print(f"  {name:<22}{x['total']:>10.2f}{x['effective']:>16.2f}")

    if a.bill is not None:
        eff = a.bill / total_m
        print(f"\n反推：账单 {a.bill:.2f} 元 ÷ {total_m:.2f} M = 等效单价 {eff:.2f} 元/M")
        if eff < a.p_miss:
            implied_hit = (a.p_miss - eff) / (a.p_miss - a.p_hit) if a.p_miss != a.p_hit else 0
            print(f"  若输出占比可忽略，说明缓存命中率约 {implied_hit:.0%}")
        else:
            print("  等效单价高于未命中输入价，说明输出占比不小，或有更高单价/含税因素")


if __name__ == "__main__":
    main()
