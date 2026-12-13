#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""底图验收 —— 纯标准库，CI 每次都会跑。

底图是本项目唯一「看起来对、其实可能错」的资产：路径少一个点、投影参数抄错一位，
渲染出来照样是一张地图，只是台湾没了、或者藏南被划到邻国去了。所以这里做机械校验：

1. 结构：viewBox、要素数、每条 path 都能解析出闭合环
2. 口径：8 个经纬度检查点在两张图上都必须落在中国境内；其中藏南两点还必须不落在印度境内
3. 十段线：两张图合计 10 段（省图没有十段线，世界图 10 段）
4. 台湾：主岛环顶点数 ≥ 80（抽稀过头会退化成一两个点的细条）
5. 体积：两张图合计 ≤ 400 KB（超了会让报告 HTML 变成几 MB）

只读，不改文件。用法：

    python3 tools/verify_maps.py
    python3 tools/verify_maps.py --json      # 机器可读

退出码：0 全部通过，1 有检查项失败。
"""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ASSETS = os.path.join(ROOT, "assets")

SIZE_BUDGET_KB = 400
TAIWAN_MIN_VERTICES = 80
SCS_EXPECTED_SEGMENTS = 10
EXPECTED_PROVINCES = 35
EXPECTED_COUNTRIES = 236

# 经纬度检查点：(名称, 经度, 纬度)
# 前五个是「必须画进中国」的边境与岛屿，后三个是藏南与阿克赛钦的实际控制线争议区，
# 按我国官方口径都属中国，且在邻国一侧必须判否。
CHECKPOINTS = [
    ("台湾本岛", 121.0, 23.7),
    ("澎湖", 119.57, 23.57),
    ("金门", 118.32, 24.43),
    ("香港", 114.17, 22.32),
    ("澳门", 113.55, 22.19),
    ("藏南·达旺", 91.85, 27.59),
    ("藏南·察隅以南", 96.9, 28.2),
    ("阿克赛钦", 79.5, 35.5),
]
# 上列点在这些国家境内必须判否（只查有争议的两个邻国）
MUST_NOT_BE_IN = {"IN": ["藏南·达旺", "藏南·察隅以南"], "BT": []}

_NUM = r"(-?\d+(?:\.\d+)?)"
_PAIR_RE = re.compile(_NUM + "," + _NUM)


def parse_rings(d):
    """把 SVG path 解析成环列表。底图只用 'M x,y x,y … Z'（隐式折线），不支持曲线。"""
    rings = []
    for seg in re.findall(r"M([^MZ]*)", d or ""):
        pts = [(float(a), float(b)) for a, b in _PAIR_RE.findall(seg)]
        if len(pts) >= 3:
            rings.append(pts)
    return rings


def point_in_ring(pt, ring):
    """射线法。点在环内返回 True（不处理自相交的极端情况，底图数据不会出现）。"""
    x, y = pt
    inside = False
    n = len(ring)
    for i in range(n):
        x1, y1 = ring[i]
        x2, y2 = ring[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xc = (x2 - x1) * (y - y1) / (y2 - y1) + x1
            if x < xc:
                inside = not inside
    return inside


def point_in_rings(pt, rings):
    return any(point_in_ring(pt, r) for r in rings)


class Projector:
    """SVG 坐标 ← 经纬度。投影参数直接读资产里的 proj 字段，避免脚本与资产各写一套。"""

    def __init__(self, proj):
        self.kind = proj.get("type")
        self.scale = float(proj["scale"])
        self.ox = float(proj["ox"])
        self.oy = float(proj["oy"])
        if self.kind not in ("equirect", "miller"):
            raise ValueError(f"不认识的投影类型：{self.kind}")

    def __call__(self, lng, lat):
        if self.kind == "equirect":
            # 等距圆柱：直接按角度线性映射（省图沿用旧版版式，单位是度）
            return (self.ox + lng * self.scale, self.oy - lat * self.scale)
        # Miller：y 用 1.25·ln(tan(π/4+0.4φ))，x 用经度弧度
        y = 1.25 * math.log(math.tan(math.pi / 4 + 0.4 * math.radians(lat)))
        return (self.ox + math.radians(lng) * self.scale, self.oy - y * self.scale)


def load(name):
    with open(os.path.join(ASSETS, name), encoding="utf-8") as f:
        return json.load(f)


def main(argv=None):
    ap = argparse.ArgumentParser(description="底图口径验收（只读）")
    ap.add_argument("--json", action="store_true", help="输出 JSON 结果")
    args = ap.parse_args(argv)

    results = []

    def check(name, ok, detail=""):
        results.append({"check": name, "ok": bool(ok), "detail": detail})

    try:
        china = load("china-map.json")
        world = load("world-map.json")
    except (OSError, ValueError) as e:
        print(f"✗ 底图读不出来：{e}", file=sys.stderr)
        return 1

    # ---- 1. 结构 ----
    check("省图 viewBox", str(china.get("viewBox", "")).startswith("0 0 567 "),
          str(china.get("viewBox")))
    check("世界图 viewBox", str(world.get("viewBox", "")).startswith("0 0 1000 "),
          str(world.get("viewBox")))

    provs = china.get("provinces") or {}
    check(f"省级要素 {EXPECTED_PROVINCES} 个", len(provs) == EXPECTED_PROVINCES, f"实际 {len(provs)}")

    prov_rings, broken = {}, []
    for name, d in provs.items():
        r = parse_rings(d)
        prov_rings[name] = r
        if not r:
            broken.append(name)
    check("每条省级 path 都能解析出闭合环", not broken, f"失败：{broken}" if broken else "")

    countries = world.get("countries") or {}
    check(f"国家/地区 {EXPECTED_COUNTRIES} 个", len(countries) == EXPECTED_COUNTRIES,
          f"实际 {len(countries)}")

    world_rings = {}
    broken_w = []
    for code, item in countries.items():
        r = parse_rings(item.get("d") if isinstance(item, dict) else "")
        if not r:
            broken_w.append(code)
        world_rings[code] = r
    check("每条国家 path 都能解析出闭合环", not broken_w, f"失败：{broken_w[:5]}" if broken_w else "")

    # ---- 2. 口径：点必须在中国境内 ----
    china_proj = Projector(china.get("proj") or {})
    world_proj = Projector(world.get("proj") or {})
    all_prov_rings = [r for rings in prov_rings.values() for r in rings]
    cn_rings = world_rings.get("CN", [])

    inside_fail = []
    for label, lng, lat in CHECKPOINTS:
        if not point_in_rings(china_proj(lng, lat), all_prov_rings):
            inside_fail.append(f"省图缺 {label}")
        if not point_in_rings(world_proj(lng, lat), cn_rings):
            inside_fail.append(f"世界图缺 {label}")
    check("8 个检查点在两张图上都属中国", not inside_fail, "；".join(inside_fail))

    # ---- 3. 邻国一侧必须判否（否则说明边界画到了邻国里）----
    leak = []
    for code, labels in MUST_NOT_BE_IN.items():
        rings = world_rings.get(code)
        if not rings:
            continue
        for label, lng, lat in CHECKPOINTS:
            if label in labels and point_in_rings(world_proj(lng, lat), rings):
                leak.append(f"{label} 落进了 {code}")
    check("争议点未落进邻国境内", not leak, "；".join(leak))

    # ---- 4. 台湾主岛不能被抽稀成细条 ----
    tw_rings = prov_rings.get("台湾省", [])
    tw_main = max(tw_rings, key=len) if tw_rings else []
    check(f"台湾主岛顶点 ≥ {TAIWAN_MIN_VERTICES}", len(tw_main) >= TAIWAN_MIN_VERTICES,
          f"实际 {len(tw_main)}")

    # ---- 5. 十段线 ----
    scs = world.get("scs") or []
    segs = sum(str(s).count("M") for s in scs)
    check(f"十段线 {SCS_EXPECTED_SEGMENTS} 段", segs == SCS_EXPECTED_SEGMENTS, f"实际 {segs} 段")

    # ---- 6. 港澳台不作为独立国家条目 ----
    strays = [c for c in ("TW", "HK", "MO") if c in countries]
    check("底图无 TW / HK / MO 独立国家条目", not strays, f"出现：{strays}" if strays else "")

    # ---- 7. 体积预算 ----
    total_kb = sum(
        os.path.getsize(os.path.join(ASSETS, n)) for n in ("china-map.json", "world-map.json")
    ) / 1024
    check(f"两张底图合计 ≤ {SIZE_BUDGET_KB} KB", total_kb <= SIZE_BUDGET_KB,
          f"实际 {total_kb:.0f} KB")

    failed = [r for r in results if not r["ok"]]
    if args.json:
        print(json.dumps({"ok": not failed, "results": results, "size_kb": round(total_kb, 1)},
                         ensure_ascii=False, indent=2))
    else:
        for r in results:
            mark = "✓" if r["ok"] else "✗"
            print(f"{mark} {r['check']}{'：' + r['detail'] if r['detail'] and not r['ok'] else ''}")
        print(f"\n底图合计 {total_kb:.0f} KB｜{len(results) - len(failed)}/{len(results)} 项通过")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
