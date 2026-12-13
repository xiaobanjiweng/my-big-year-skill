#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
观鸟年报渲染器 —— 把 birdreport.py 产出的 summary.json 渲染成单文件 HTML。

风格：田野手账（牛皮纸、胶带、印章、标本标签、手绘分隔线）。
零依赖、零外链、零图片素材：纸纹与装饰全部由 CSS 生成，字体走系统字体栈。

用法：
  python3 render.py summary.json -o 观鸟年报-2026.html

当前版本不承接任何照片：报告里没有一屏是放鸟图的。
"""

from __future__ import annotations

import argparse
import html
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _version import __version__  # noqa: E402  （脚本按路径直接运行，需手动入栈）

# --------------------------------------------------------------------------
# 工具
# --------------------------------------------------------------------------

def esc(v) -> str:
    return html.escape("" if v is None else str(v))


def name_block(zh, en, species=None, tag="span"):
    """返回 (主名, 副名HTML)。有中英双语则副英文；只有中文则不重复；只有英文则标"名录未收录"。"""
    main = zh or en or species or ""
    if zh and en:
        return main, f'<{tag} class="en">{esc(en)}</{tag}>'
    if not zh:
        return main, f'<{tag} class="miss">名录未收录</{tag}>'
    return main, ""


def cn_num(n) -> str:
    """把数字转成中文小写，用于印章/装饰性数字。

    常见于 1–99，但三年数据里也会出三位数，所以 100+ 也要正确（曾写成「1百五」）。
    """
    digits = "零一二三四五六七八九"
    if n is None:
        return "—"
    n = int(n)
    if n < 0:
        return str(n)
    if n < 10:
        return digits[n]
    if n < 20:
        return "十" + (digits[n % 10] if n % 10 else "")
    if n < 100:
        return digits[n // 10] + "十" + (digits[n % 10] if n % 10 else "")
    if n < 1000:
        head = digits[n // 100] + "百"
        rest = n % 100
        if not rest:
            return head
        if rest < 10:
            return head + "零" + digits[rest]
        return head + cn_num(rest)
    if n < 10000:
        head = digits[n // 1000] + "千"
        rest = n % 1000
        if not rest:
            return head
        if rest < 100:
            return head + "零" + cn_num(rest)
        return head + cn_num(rest)
    return str(n)


def pct(part, total) -> float:
    """柱高百分比。0 就是 0 —— 给 0 留 1.5% 的「最小可见高度」会画出不存在的记录。"""
    if not total:
        return 0.0
    if not part:
        return 0.0
    return max(1.5, round(part / total * 100, 1))


def md(iso: str) -> str:
    """2026-05-01 -> 5月1日"""
    if not iso or len(iso) < 10:
        return ""
    try:
        m, d = int(iso[5:7]), int(iso[8:10])
        return f"{m}月{d}日"
    except (ValueError, IndexError):
        return iso


def mmdd(iso: str) -> str:
    if not iso or len(iso) < 10:
        return ""
    return f"{int(iso[5:7])}/{int(iso[8:10])}"


# --------------------------------------------------------------------------
# 样式（田野手账）
# --------------------------------------------------------------------------

def load_css():
    """优先读取 assets/journal.css；文件缺失时退回内置最小样式，保证仍可打开。"""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "journal.css")
    try:
        with open(path, encoding="utf-8") as f:
            return f.read()
    except OSError:
        return _FALLBACK_CSS


_FALLBACK_CSS = """
body{font-family:-apple-system,"PingFang SC",sans-serif;background:#faf7f0;padding:24px;color:#33322e}
.sheet{max-width:430px;margin:0 auto 20px;background:#fff;padding:28px;border-radius:16px;border:1px solid #ece6d9}
.kicker{font-size:10px;letter-spacing:.2em;color:#a8a294;text-transform:uppercase}
.chart{display:flex;align-items:flex-end;gap:6px;height:140px}
.bar{flex:1;display:flex;flex-direction:column;justify-content:flex-end;height:100%}
.bar i{background:#6f9a67;border-radius:4px 4px 0 0}
.figures{display:grid;grid-template-columns:1fr 1fr;gap:14px}
.fig .n{font-size:32px}
.rank{list-style:none;padding:0}
.hl .item{border-bottom:1px dotted #e5e5e5;padding:8px 0}
.subgrid{display:grid;grid-template-columns:1fr 1fr;gap:10px}
.once .tagx{display:inline-block;background:#e2eef5;padding:4px 9px;border-radius:8px;margin:3px}
"""


# --------------------------------------------------------------------------
# 各屏渲染
# --------------------------------------------------------------------------

def sheet(cls, inner, tape=True):
    t = ""
    if tape:
        t = '<div class="tape tl"></div><div class="tape tr"></div>'
    return f'<section class="sheet {cls}">{t}{inner}</section>'


def gen_tagline(s) -> str:
    """封面两句话：第一句说次数与种数，第二句说最肝/最少。只陈述数据。"""
    t = s.get("totals", {})
    rec = t.get("records")
    sp = t.get("species", 0)

    if rec is not None:
        first = f"出门观鸟 {rec} 次，记录 {sp} 种鸟。"
    else:
        first = f"记录 {sp} 种鸟。"
    lines = [first]

    peak, low = s.get("peak_month"), s.get("low_month")
    gran = (s.get("capabilities") or {}).get("granularity")
    if peak and low and peak["month"] != low["month"]:
        if gran == "species-list":
            lines.append(f"{peak['month']} 月加新最多，{low['month']} 月最少。")
        else:
            lines.append(f"{peak['month']} 月最肝，{low['month']} 月最躺。")
    else:
        fb, lb = s.get("first_bird") or {}, s.get("last_bird") or {}
        if fb.get("name_zh") and lb.get("name_zh"):
            lines.append(f"从 {md(fb.get('date'))} 的{fb['name_zh']}，到 {md(lb.get('date'))} 的{lb['name_zh']}。")
    return "<br>".join(lines[:2])


def render_cover(s, year):
    t = s.get("totals", {})
    locs = s.get("location_count") or len(s.get("locations", []))
    gran = (s.get("capabilities") or {}).get("granularity")
    bits = [f"{t.get('species', 0)} 种鸟"]
    if gran == "species-list":
        if t.get("date_points"):
            bits.append(f"覆盖 {t['date_points']} 天")
    else:
        if t.get("observations"):
            bits.append(f"{t['observations']} 条记录")
        if locs:
            bits.append(f"{locs} 个观测点")
    cutoff = s.get("data_cutoff") or {}
    if cutoff.get("partial") and cutoff.get("last"):
        bits.append(f"数据截至 {md(cutoff['last'])}")

    monthly = s.get("monthly", [])
    peak = max((m["species"] for m in monthly), default=0) or 1
    bars = "".join(
        f'<i class="{"peak" if m["species"] == peak else ""}" '
        f'style="height:{max(3, round(m["species"] / peak * 30))}px"></i>'
        for m in monthly
    )
    nick = str((s.get("meta") or {}).get("nickname") or "").strip()
    nick = re.sub(r"的$", "", nick)
    if nick:
        # 昵称本身已经带"观鸟"（如「观鸟的老张」）就不要再叠一次
        who = esc(nick)
        tail = "<br>年度报告" if "观鸟" in nick else "的观鸟<br>年度报告"
        title_html = f"{who}{tail}"
    else:
        title_html = "我的观鸟<br>年度报告"
    # 昵称超过 5 个字就缩一档，否则会顶出纸面
    h1_cls = "long" if len(nick) > 5 else ""
    return sheet("cover", f"""
<div>
  <div class="eyebrow">My Big Year</div>
  <div class="year">{esc(year)}</div>
  <h1 class="{h1_cls}">{title_html}</h1>
</div>
<div class="mid">
  <div class="tagline">{gen_tagline(s)}</div>
  <div class="mini">{bars}</div>
</div>
<div class="foot">
  <div class="counts">{esc(' · '.join(bits))}</div>
</div>
""")


def render_overview(s, year):
    t, r = s.get("totals", {}), s.get("range", {})
    gran = (s.get("capabilities") or {}).get("granularity")
    rec = t.get("records")
    new = s.get("new_species")
    locs = s.get("location_count") or 0
    sp = t.get("species", 0)

    if rec is not None:
        c1 = ("出门观鸟", f"{rec}<small>次</small>")
    else:
        c1 = ("有记录的日子", f'{t.get("date_points", 0)}<small>天</small>')

    if gran == "species-list":
        c2 = ("今年加新了", f"{sp}<small>种</small>")
        c3 = ("已覆盖", f'{t.get("order_count", 0)}<small>目</small>')
        c4 = ("包括了", f'{t.get("family_count", 0)}<small>科</small>')
    else:
        c2 = ("记录到的鸟种", f"{sp}<small>种</small>")
        c3 = ("今年加新了", f"{new}<small>种</small>") if new is not None else ("今年加新了", "—")
        c4 = ("去过的鸟点", f"{locs}<small>个</small>")

    bnd = s.get("best_new_day") or {}
    tail = f'加新最多的一天是 {esc(md(bnd.get("date")))}，一天加 {esc(bnd.get("species"))} 种。' if bnd else ""

    cells = "".join(
        f'<div class="fig"><div class="l">{esc(k)}</div><div class="n">{v}</div></div>'
        for k, v in (c1, c2, c3, c4)
    )
    return sheet("", f"""
<div>
  <div class="kicker">Overview</div>
  <h2>这一年里，你：</h2>
  <p class="sub">{esc(r.get('first',''))} — {esc(r.get('last',''))}</p>
</div>
<div class="figures">{cells}</div>
<div class="rule"></div>
<p class="hand">{tail}</p>
""")


def render_month_visits(s):
    """这个月你看了多少次鸟 —— 次数口径，与"看到多少种"分开成屏。"""
    monthly = s.get("monthly", [])
    if not monthly or not any(m.get("visits") for m in monthly):
        return None
    peak = max(m["visits"] for m in monthly)
    if not peak:
        return None
    bars = []
    for m in monthly:
        h = pct(m["visits"], peak)
        cls = "bar" + (" peak" if m["visits"] == peak else "") + (" zero" if not m["visits"] else "")
        val = f'<b>{m["visits"]}</b>' if m["visits"] else ""
        bars.append(f'<div class="{cls}">{val}<i style="height:{h}%"></i><span>{m["month"]}</span></div>')

    active = [m for m in monthly if m["visits"]]
    total = sum(m["visits"] for m in monthly)
    peak_month = next((m for m in monthly if m["visits"] == peak), None)
    avg = round(total / len(active), 1) if active else 0
    sub = f"{peak_month['month']} 月出门最多，{peak} 次" if peak_month else "各月出门次数"
    cutoff = s.get("data_cutoff") or {}
    tail = f'全年一共出门 <b>{total}</b> 次，有记录的月份平均每月 <b>{avg}</b> 次。'
    note = ""
    if cutoff.get("partial") and cutoff.get("last"):
        note = f'<p class="cutoff">数据截至 {esc(md(cutoff["last"]))}，之后的月份还没开始。</p>'
    return sheet("", f"""
<div>
  <div class="kicker">How Often</div>
  <h2>这个月你看了多少次鸟</h2>
  <p class="sub">{sub}</p>
</div>
<div class="chart vchart">{''.join(bars)}</div>
<div class="rule"></div>
<p class="hand">{tail}</p>
{note}
""")


def render_months(s):
    monthly = s.get("monthly", [])
    peak = max((m["species"] for m in monthly), default=0)
    bars = []
    for m in monthly:
        h = pct(m["species"], peak) if peak else 0
        cls = "bar" + (" peak" if m["species"] == peak and peak else "") + (" zero" if not m["species"] else "")
        val = f'<b>{m["species"]}</b>' if m["species"] else ""
        bars.append(f'<div class="{cls}">{val}<i style="height:{h}%"></i><span>{m["month"]}</span></div>')
    peak_month = next((m for m in monthly if m["species"] == peak), None)
    best = s.get("best_day") or {}
    gran = (s.get("capabilities") or {}).get("granularity")
    if gran == "species-list":
        sub_txt = f"{peak_month['month']} 月加新最多，加了 {peak} 个新" if peak_month else "各月加新分布"
        tail = (f'加新最多的一天是 <b>{esc(md(best.get("date","")))}</b>，'
                f'一天加了 <b>{esc(best.get("species","—"))}</b> 种。')
    else:
        sub_txt = f"{peak_month['month']} 月最肝，一个月见到 {peak} 种" if peak_month else "各月鸟种分布"
        tail = (f'最"卷"的一天是 <b>{esc(md(best.get("date","")))}</b>，'
                f'一天之内记下 <b>{esc(best.get("species","—"))}</b> 种。')
    cutoff = s.get("data_cutoff") or {}
    cutoff_note = ""
    if cutoff.get("partial") and cutoff.get("last"):
        cutoff_note = (f'<p class="cutoff">数据截至 {esc(cutoff["last"])}，'
                       f'空着的月份是还没到，不是没出门。</p>')
    return sheet("", f"""
<div>
  <div class="kicker">The Rhythm</div>
  <h2>你的鸟运曲线</h2>
  <p class="sub">{sub_txt}</p>
</div>
<div class="chart">{''.join(bars)}</div>
<div class="rule"></div>
<p class="hand">{tail}</p>
{cutoff_note}
""")


def render_locations(s):
    locs = s.get("locations", [])
    if not locs:
        return None
    top = sorted(locs, key=lambda l: (-l["visits"], -l["species"]))
    total = s.get("location_count") or len(locs)
    best = top[0] if top else None
    rest = "".join(
        f'<li><span class="nm">{esc(l["name"])}<i>{esc(l["visits"])} 次</i></span>'
        f'<span class="v">{esc(l["species"])} 种</span></li>'
        for l in top[1:4]
    )
    return sheet("", f"""
<div>
  <div class="kicker">Places</div>
  <h2 class="big-title">这一年你去过<em>{esc(total)}</em>个鸟点</h2>
  <p class="sub">其中你最爱去的鸟点是——</p>
</div>
<div class="fav">
  <div class="fav-name">{esc(best["name"]) if best else "—"}</div>
  <div class="fav-meta">去了 {esc(best["visits"]) if best else 0} 次 · 记下 {esc(best["species"]) if best else 0} 种</div>
</div>
<ul class="rank from2">{rest}</ul>
<div class="rule"></div>
<p class="hand">同一个鸟点反复去，是<em>好鸟看不完</em>，还是<em>一直在空军</em><span class="qmark">?</span></p>
""")


def render_first_last(s):
    """今年我见到的第一只鸟 / 最后一只鸟。"""
    fb, lb = s.get("first_bird"), s.get("last_bird")
    if not fb and not lb:
        return None

    def block(rec, label):
        if not rec:
            return ""
        main, en_html = name_block(rec.get("name_zh"), rec.get("name_en"), rec.get("species"), "div")
        loc = f'<div class="loc">{esc(rec.get("location"))}</div>' if rec.get("location") else ""
        return (
            f'<div class="pc"><div class="tag">{esc(label)}</div>'
            f'<div class="date">{esc(rec.get("date", ""))}</div>'
            f'<div class="bird">{esc(main)}</div>{en_html}{loc}</div>'
        )

    return sheet("", f"""
<div>
  <div class="kicker">First &amp; Last</div>
  <h2>今年我见到的第一只鸟</h2>
  <p class="sub">还有这一年见到的最后一只鸟</p>
</div>
<div class="fl">
  {block(fb, "第一只")}
  {block(lb, "最后一只")}
</div>
""", tape=False)


def render_rare(s):
    """你见过哪些稀罕鸟？依据《国家重点保护野生动物名录》（2021）。"""
    p = s.get("protected") or {}
    l1, l2 = p.get("level1") or [], p.get("level2") or []
    if not l1 and not l2:
        return None
    total = p.get("total") or 0

    def tag(x, lv):
        main, _ = name_block(x.get("name_zh"), x.get("name_en"), x["species"], "span")
        en = x.get("name_en") or ""
        return f'<span class="rare-tag {lv}" title="{esc(en)}">{esc(main)}</span>'

    l1_tags = "".join(tag(x, "lv1") for x in l1)
    # 二级标签不能全铺：104 个会溢出纸面被裁掉。留 38 个 + 一行"等 N 种"
    l2_show = l2[:38]
    l2_tags = "".join(tag(x, "lv2") for x in l2_show)
    l2_more = (f'<span class="small" style="margin-left:4px">（共 {len(l2)} 种）</span>'
               if len(l2) > len(l2_show) else "")
    l1_block = f'<div class="rare-sec"><div class="rare-h">国家一级 · {len(l1)} 种</div><div class="rare-tags">{l1_tags}</div></div>' if l1 else ""
    l2_block = f'<div class="rare-sec"><div class="rare-h">国家二级 · {len(l2)} 种</div><div class="rare-tags">{l2_tags}{l2_more}</div></div>' if l2 else ""
    return sheet("", f"""
<div>
  <div class="kicker">Rare Ones</div>
  <h2>你见过哪些稀罕鸟？</h2>
  <p class="sub">按《国家重点保护野生动物名录》（2021）</p>
</div>
<div class="rare">
  {l1_block}
  {l2_block}
</div>
<div class="rule"></div>
<p class="small">名录共收录鸟类 394 种，你记录到其中 {total} 种。</p>
""")


def render_most_frequent(s):
    rows = s.get("most_frequent") or []
    if not rows:
        return None
    first = rows[0]
    main, en_html = name_block(first.get("name_zh"), first.get("name_en"), first["species"], "div")
    others = "".join(
        f'<li><span class="nm">{esc(name_block(x.get("name_zh"), x.get("name_en"), x["species"])[0])}</span>'
        f'<span class="v">{esc(x["count"])} 次</span></li>'
        for x in rows[1:]
    )
    return sheet("", f"""
<div>
  <div class="kicker">Most Seen</div>
  <h2>见过最多次的鸟</h2>
</div>
<div class="hero">
  <div class="big">{esc(first["count"])}<small>次</small></div>
  <div class="bird">{esc(main)}</div>
  {en_html}
</div>
<ul class="rank from2">{others}</ul>
""", tape=False)


_MAP_CACHE = None


def _load_map():
    global _MAP_CACHE
    if _MAP_CACHE is not None:
        return _MAP_CACHE
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "china-map.json")
    try:
        with open(path, encoding="utf-8") as f:
            _MAP_CACHE = json.load(f)
    except (OSError, ValueError):
        _MAP_CACHE = {"provinces": {}, "viewBox": "0 0 567 455"}
    return _MAP_CACHE


# 分级着色：档位按用户指定（0 灰 / 1-49 蓝 / 50-99 绿 / 100-199 橙 /
# 200-299 红 / 300-499 深红 / 500-799 紫），取莫兰迪调和值，避免高饱和刺眼。
_PROV_SCALE = [
    (0, 0, "#e9e5da", "0"),
    (1, 49, "#a9bfcb", "1–49"),
    (50, 99, "#9db08f", "50–99"),
    (100, 199, "#d8a878", "100–199"),
    (200, 299, "#c0736b", "200–299"),
    (300, 499, "#8f4f4a", "300–499"),
    (500, 799, "#9b6b9e", "500–799"),
    (800, 10 ** 9, "#7b4f83", "800 以上"),
]

_SUFFIX_RE = re.compile(r"(省|市|自治区|特别行政区)$")


def _prov_short(name):
    """地图键是全称（广西壮族自治区），统计键是简称（广西）。"""
    s = _SUFFIX_RE.sub("", str(name or "").strip())
    return re.sub(r"(壮族|回族|维吾尔|藏族)", "", s)


def _prov_color(n):
    for lo, hi, color, _ in _PROV_SCALE:
        if lo <= n <= hi:
            return color
    return _PROV_SCALE[0][2]


def render_provinces(s):
    provs = s.get("provinces") or []
    abroad = s.get("abroad") or []
    if not provs and not abroad:
        return None
    has_world = len(s.get("country_species") or {}) >= 2
    title = "中国观鸟热力图" if has_world else "观鸟热力图"
    kicker = "China" if has_world else "Heatmap"
    counts = s.get("province_species") or {}
    m = _load_map()
    names = m.get("provinces", {})

    paths = []
    for full_name, d in names.items():
        short = _prov_short(full_name)
        n = int(counts.get(short, 0) or 0)
        cls = "mp zero" if not n else "mp"
        paths.append(f'<path class="{cls}" style="fill:{_prov_color(n)}" d="{d}"/>')

    # 图例只列用得到的档位：全列出来会挤成两行，还占掉地图的空间
    used = [int(v or 0) for v in counts.values()]
    tiers = []
    for lo, hi, color, label in _PROV_SCALE:
        if lo == 0:
            tiers.append(f'<span><i style="background:{color}"></i>{label} 种</span>')
        elif any(lo <= x <= hi for x in used):
            tiers.append(f'<span><i style="background:{color}"></i>{label} 种</span>')
    legend = '<div class="legend">' + "".join(tiers) + "</div>"

    ranked = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))
    top = ranked[:4]
    rows = "".join(
        f'<li><span>{esc(k)}</span><b>{esc(v)} 种</b></li>' for k, v in top
    )
    more = len(ranked) - len(top)
    # 只是「没列完」的提示行，不能伪装成一条排行（此前写作「等 N 个省 + 破折号」，
    # 读起来像是有个省叫「等 1 个省」、种数是「—」）
    tail = f'<li class="more"><span>其余 {more} 个省未列出</span></li>' if more > 0 else ""
    listblock = f'<ul class="provlist">{rows}{tail}</ul>' if top else ""

    return sheet("", f"""
<div>
  <div class="kicker">{kicker}</div>
  <h2>{title}</h2>
  <p class="sub">一共 {esc(len(provs))} 个省级行政区 · 按该省记录到的鸟种数着色</p>
</div>
<div class="mapwrap"><svg viewBox="{esc(m.get('viewBox', '0 0 567 455'))}" class="chinamap" style="max-height:262px">{''.join(paths)}</svg></div>
{legend}
{listblock}
""")


_WORLD_CACHE = None


def _load_world():
    global _WORLD_CACHE
    if _WORLD_CACHE is not None:
        return _WORLD_CACHE
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "world-map.json")
    try:
        with open(path, encoding="utf-8") as f:
            _WORLD_CACHE = json.load(f)
    except (OSError, ValueError):
        _WORLD_CACHE = {"countries": {}, "viewBox": "0 0 1000 520"}
    return _WORLD_CACHE


def render_world(s):
    """世界观鸟地图：统计单位是国家。只有出过国才出这一屏。"""
    cs = s.get("country_species") or {}
    # 港澳台不是国家。统计端 _country_code() 已把它们归一为 CN，这里再兜一次：
    # 底图里没有 TW/HK/MO 这三个键，真漏了的话国家排行会凭空多出「TW 40 种」这种条目。
    # 注意不能把数字直接加到 CN 上——两个数的鸟种可能大量重叠，相加会虚增。
    stray = [k for k in ("TW", "HK", "MO") if k in cs]
    if stray:
        cs = {k: v for k, v in cs.items() if k not in stray}
        print(f"⚠️  country_species 里出现了 {stray}，已忽略；"
              f"请检查统计端是否漏了 _country_code() 归一", file=sys.stderr)
    if len(cs) < 2:
        return None
    w = _load_world()
    countries = w.get("countries", {})
    if not countries:
        return None

    paths = []
    for iso, info in countries.items():
        n = int(cs.get(iso, 0) or 0)
        cls = "mp zero" if not n else "mp"
        paths.append(f'<path class="{cls}" style="fill:{_prov_color(n)}" d="{info["d"]}"/>')

    # 十段线：世界图比例下这些细长条会被抹平，单独描边画出来，保证版图完整
    scs = w.get("scs") or []
    if scs:
        cn_n = int(cs.get("CN", 0) or 0)
        line_color = _prov_color(cn_n) if cn_n else _PROV_SCALE[0][2]
        paths.append(
            '<g class="scs">' + "".join(
                f'<path d="{d}" fill="none" stroke="{line_color}" stroke-width="0.9" '
                f'stroke-linecap="round" stroke-linejoin="round"/>'
                for d in scs
            ) + "</g>"
        )

    used = [int(v or 0) for v in cs.values()]
    tiers = []
    for lo, hi, color, label in _PROV_SCALE:
        if lo == 0 or any(lo <= x <= hi for x in used):
            tiers.append(f'<span><i style="background:{color}"></i>{label} 种</span>')
    legend = '<div class="legend">' + "".join(tiers) + "</div>"

    # 国家排行：中国按境内总数算，其余按该国记录数
    trips = s.get("country_trips") or {}
    ranked = sorted(((iso, int(v or 0)) for iso, v in cs.items()), key=lambda kv: -kv[1])
    rows = "".join(
        f'<li><span>{esc(countries.get(iso, {}).get("zh") or iso)}'
        f'<i class="trips">{esc(trips.get(iso, 0))} 次</i></span><b>{n} 种</b></li>'
        for iso, n in ranked[:4]
    )
    more = len(ranked) - 4
    if more > 0:
        rows += f'<li><span>等 {more} 个国家</span><b>—</b></li>'

    # 洲别汇总
    cont = {}
    for iso, n in cs.items():
        c = countries.get(iso, {}).get("c") or "其他"
        cont[c] = cont.get(c, 0) + 1
    cn_cont = {"Asia": "亚洲", "Europe": "欧洲", "Africa": "非洲", "Oceania": "大洋洲",
               "North America": "北美洲", "South America": "南美洲"}
    cont_txt = " · ".join(f"{cn_cont.get(k, k)} {v} 国" for k, v in
                          sorted(cont.items(), key=lambda kv: -kv[1]))
    cont_sum = sum(cs.values())
    abroad = s.get("abroad") or []
    sub = f"一共 {len(cs)} 个国家" + (f" · 境外 {len(abroad)} 个" if abroad else "")

    return sheet("world", f"""
<div>
  <div class="kicker">World</div>
  <h2>世界观鸟热力图</h2>
  <p class="sub">{esc(sub)} · 按该国家记录到的鸟种数着色</p>
</div>
<div class="mapwrap worldwrap"><svg viewBox="{esc(w.get('viewBox', '0 0 1000 520'))}" class="worldmap">{''.join(paths)}</svg></div>
{legend}
<ul class="provlist">{rows}</ul>
<div class="continent"><span>{esc(cont_txt)}</span><b>合计 {esc(cont_sum)} 种（含重复计）</b></div>
""")

def render_base(s):
    """base 地 vs 外地。只有用户主动告诉常驻地时才出这一屏。"""
    b = s.get("base_compare") or {}
    if not b:
        return None
    home, away = b.get("home") or {}, b.get("away") or {}
    prov = b.get("province") or ""
    city = b.get("city") or ""
    label = f"{prov}{('·' + city) if city else ''}"      # 据点全称：云南·昆明
    home_tag = f"在{city or prov}看了"                    # 左栏标题：在昆明看了

    def side(d, cls, tag):
        hours = d.get("hours")
        bits = [f'跑了 {esc(d.get("trips", 0))} 次', f'见到 {esc(d.get("species", 0))} 种']
        if hours:
            bits.append(f'在野外 {esc(hours)} 小时')
        return (f'<div class="bside {cls}"><div class="bt">{esc(tag)}</div>'
                f'<div class="bn">{esc(d.get("species", 0))}<small>种</small></div>'
                f'<div class="bl">{" · ".join(bits)}</div></div>')

    far = b.get("farthest")
    if far:
        basis = "直线距离" if far.get("precise") else "按省级中心点估算"
        place = far.get("location") or far.get("province") or ""
        # 中文地名直接接，英文地名加书名号，否则"公里外的Tasman Island"会挤成一团
        place_html = f'「{esc(place)}」' if re.search(r"[A-Za-z]", place) else esc(place)
        farline = (f'最远的一次跑到 <b>{esc(far["km"])}</b> 公里外的'
                   f'{place_html}'
                   f'（{esc(md(far.get("date") or ""))}，{basis}）')
    else:
        farline = ""

    away_provs = b.get("away_provinces") or []
    abroad = s.get("abroad") or []
    # 外地跑的是省还是国家，看数据实际情况：有境外记录就报国家
    if away_provs and abroad:
        away_txt = f"去过 {len(away_provs)} 个省、{len(abroad)} 个国家"
    elif away_provs:
        away_txt = f"去过 {len(away_provs)} 个省"
    elif abroad:
        away_txt = f"去过 {len(abroad)} 个国家"
    else:
        away_txt = "还没有外地记录"

    # 次数占比条：一眼看出主场和外地各占多少
    ht, at = home.get("trips", 0), away.get("trips", 0)
    tot = ht + at
    hpct = (ht / tot * 100) if tot else 0
    ratio = ""
    if tot:
        ratio = (f'<div class="ratio"><i class="h" style="width:{hpct:.1f}%"></i>'
                 f'<i class="a" style="width:{100 - hpct:.1f}%"></i></div>'
                 f'<div class="ratiokey"><span>主场 {hpct:.0f}%</span>'
                 f'<span>外地 {100 - hpct:.0f}%</span></div>')

    # 去过最多的外省（按该省鸟种数）
    counts = s.get("province_species") or {}
    others = [(k, v) for k, v in counts.items() if k != b.get("province")][:3]
    otherlist = ""
    if others:
        rows = "".join(f"<li><span>{esc(k)}</span><b>{esc(v)} 种</b></li>" for k, v in others)
        otherlist = f'<ul class="otherlist">{rows}</ul>'
    if abroad:
        otherlist += (f'<p class="small" style="margin:8px 0 0">境外记录 · {esc("、".join(abroad))}</p>')

    return sheet("", f"""
<div>
  <div class="kicker">Home &amp; Away</div>
  <h2>你的主场，和你的远方</h2>
  <p class="sub">以 {esc(label)} 为据点</p>
</div>
<div class="basegrid">
  {side(home, "home", home_tag)}
  {side(away, "away", away_txt)}
</div>
{ratio}
<div class="basefoot">
  <p class="far">{farline}</p>
</div>
{otherlist}
""")


def render_new_species(s):
    """加新一览。数量多时用词云铺满；只有几种时改成一列清单，带上首次记录日期。

    词云是为「几十上百种」设计的：4 种新鸟铺在 430×574 的纸上只会剩一大片空白，
    反而像没渲染完。
    """
    n = s.get("new_species")
    if not n:
        return None
    full = s.get("new_species_list") or []
    bnd = s.get("best_new_day") or {}
    extra_tag = '<span class="new-extra">+%d 种，此处略</span>'

    if 0 < len(full) <= 12:
        rows = []
        for x in full:
            main, _ = name_block(x.get("name_zh"), x.get("name_en"), x["species"], "span")
            rows.append(
                f'<li><span class="nm">{esc(main)}</span>'
                f'<span class="d">{esc(md(x.get("first_seen")))}</span></li>'
            )
        body = f'<ul class="newlist">{"".join(rows)}</ul>'
    else:
        items = full[:88]
        tags = []
        for j, x in enumerate(items):
            nm = x.get("name_zh") or x.get("name_en") or x["species"]
            h = sum(map(ord, nm))
            size = 9 + (h % 6)
            rot = (h % 7) - 3
            dy = h % 5
            if j == 0:
                size = 19
            elif j < 3:
                size = 14
            tags.append(
                f'<span class="cloud" style="font-size:{size}px;transform:rotate({rot}deg);margin-top:{dy}px">{esc(nm)}</span>'
            )
        if len(full) > len(items):
            tags.append(extra_tag % (len(full) - len(items)))
        body = f'<div class="cloud-wrap">{"".join(tags)}</div>'

    # 只排了一部分就必须说清楚，否则读者会以为这一年只加了这么些
    if len(full) > 88:
        cap = f"这里先排 88 种"
    else:
        cap = "全部排在这里"
    tail = f'<p class="hand">加新最多的一天是 {esc(md(bnd.get("date")))}，一天加 {esc(bnd.get("species"))} 种。</p>' if bnd else ""
    return sheet("", f"""
<div>
  <div class="kicker">New To Me</div>
  <h2>今年加了多少新？</h2>
  <p class="sub">一共 {esc(n)} 种，{cap}</p>
</div>
{body}
{tail}
""")


def render_subspecies(s):
    """真亚种：中文名 + 括号亚种名 + 日期，压在一行内。"""
    sub = s.get("subspecies") or {}
    items = sub.get("items") or []
    # 只有一两条时单独占一屏太空，信息量不如留给别的屏
    if len(items) < 3:
        return None
    cells = []
    for x in items:
        zh = x.get("name_zh")
        latin = x.get("latin") or ""
        label = x.get("sub_zh")            # 海南亚种 / 指名亚种 / None
        main = zh or x.get("name_en") or x["species"]
        mark = f'<span class="sub-mark">{esc(label)}</span>' if label else ""
        lat = f'<span class="sub-lat">{esc(latin)}</span>' if latin else ""
        cells.append(
            f'<div class="subitem"><b>{esc(main)}</b>{mark}'
            f'<span class="d">{esc(mmdd(x.get("first_seen")))}</span>{lat}</div>'
        )
    groups = sub.get("groups") or 0
    junk = sub.get("junk") or 0
    unverified = sub.get("unverified") or 0
    note = ("亚种不是独立鸟种，不计入鸟种数。判定以 IOC 世界鸟类名录 v15.2 的三名法为准；"
            "中文标注按「地名/特征 + 亚种」惯例，无通行译名的保留拉丁加词。")
    extras = []
    if groups:
        extras.append(f"{groups} 个亚种群/复合种")
    if junk:
        extras.append(f"{junk} 个形态型/家养型/杂交")
    if unverified:
        extras.append(f"{unverified} 个未定种或存疑三名法")
    if extras:
        note += "另有 " + "、".join(extras) + "条目，同样未计入鸟种数。"
    return sheet("", f"""
<div>
  <div class="kicker">Subspecies</div>
  <h2>见过的亚种</h2>
  <p class="sub">{esc(sub['count'])} 个亚种 · {esc(sub['observations'])} 条记录</p>
</div>
<div class="subgrid sub2">{''.join(cells)}</div>
<div class="rule"></div>
<p class="small">{note}</p>
""")


def render_intensity(s):
    """语序优先：小字说事由，大数字嵌在句子中间。"""
    it = s.get("intensity") or {}
    eff = s.get("effort_total") or {}
    rows = []

    lt = it.get("longest_trip")
    if lt and lt.get("duration_min"):
        rows.append(("最肝的一次", "我连续观了", f"{round(lt['duration_min'] / 60, 1)}", "小时",
                     f"{md(lt.get('date',''))} · {lt.get('location') or ''}"))
    fa = it.get("farthest")
    if fa and fa.get("distance_km"):
        rows.append(("最废腿的一次", "我一口气走了", f"{round(fa['distance_km'], 1)}", "公里",
                     f"{md(fa.get('date',''))} · {fa.get('location') or ''}"))
    et = s.get("earliest_trip") or {}
    if et.get("time"):
        nights = s.get("night_trips") or 0
        early = s.get("early_trips") or 0
        if et.get("is_night"):
            # 00:00–03:59 是夜观，说成"早起"就错了
            rows.append(("最黑的一次", "我", et["time"], "就摸黑出门",
                         f"{md(et.get('date'))} · 全年夜观 {nights} 次"))
        else:
            meta_bits = []
            if early:
                meta_bits.append(f"7 点前出发 {early} 次")
            if nights:
                meta_bits.append(f"全年夜观 {nights} 次")
            rows.append(("最早起床的一次", "我", et["time"], "就出门了", " · ".join(meta_bits)))
    if eff.get("hours"):
        rows.append(("全年在野外", "加起来", f"{eff['hours']}", "小时", ""))
    if eff.get("km"):
        rows.append(("全年走的路", "加起来", f"{eff['km']}", "公里", ""))
    if it.get("max_observers"):
        rows.append(("最多的一次", "身边", f"{it['max_observers']}", "个人一起", ""))

    if not rows:
        return None
    cells = "".join(
        f'<div class="eff"><div class="eff-label">{esc(a)}</div>'
        f'<div class="eff-line">{esc(b)} <b>{esc(c)}</b> {esc(d)}</div>'
        + (f'<div class="eff-meta">{esc(e)}</div>' if e else "")
        + "</div>"
        for a, b, c, d, e in rows[:6]
    )
    return sheet("", f"""
<div>
  <div class="kicker">Effort</div>
  <h2>你下的功夫</h2>
  <p class="sub">不是每次都轻松</p>
</div>
<div class="effs{' one' if len(rows) <= 3 else ''}">{cells}</div>
""")


def render_keywords(s):
    """标签由规则生成，数量与字号都不统一，避免整齐划一。"""
    t = s.get("totals", {})
    r = s.get("range", {})
    peak = s.get("peak_month") or {}
    it = s.get("intensity") or {}
    eff = s.get("effort_total") or {}

    keys = []
    sp = t.get("species", 0)
    if sp >= 300:
        keys.append("高产出型选手")
    elif sp >= 150:
        keys.append("稳定输出")
    else:
        keys.append("细水长流")

    m = peak.get("month")
    if m in (4, 5, 9, 10):
        keys.append("迁徙季战士")
    elif m in (7, 8):
        keys.append("盛夏不歇")
    elif m in (1, 2, 12):
        keys.append("越冷越出门")

    days = r.get("active_days", 0)
    if days >= 60:
        keys.append("几乎住在野外")
    elif days >= 24:
        keys.append("周末出走派")
    else:
        keys.append("偶尔出门")

    new = s.get("new_species") or 0
    if sp and new / sp > 0.6:
        keys.append("一路都在加新")
    once = t.get("once_only_species") or 0
    if sp and once / sp > 0.5:
        keys.append("一看一个准")
    if s.get("earliest_time") and s["earliest_time"] < "06:00":
        keys.append("天没亮就出门")
    lt = (it.get("longest_trip") or {})
    if lt.get("duration_min") and lt["duration_min"] >= 480:
        keys.append("一蹲一整天")
    if eff.get("km") and eff["km"] >= 300:
        keys.append("腿力惊人")
    if s.get("abroad"):
        keys.append("跨国观鸟")
    orders = s.get("orders") or []
    if orders:
        keys.append(f"{orders[0]['name']}爱好者")
    dp = t.get("date_points") or 0
    if sp and dp:
        keys.append(f"每次出门看 {round(sp / dp)} 种")
    provs = s.get("provinces") or []
    if len(provs) >= 3:
        keys.append(f"跑了 {len(provs)} 个省")
    pr = s.get("protected") or {}
    lv1 = len(pr.get("level1") or [])
    if lv1:
        keys.append(f"见过 {lv1} 种国一")
    elif pr.get("total"):
        keys.append(f"见过 {pr['total']} 种保护鸟")

    tags = []
    for k in keys:
        h = sum(map(ord, k))
        size = 14 + (h % 7)
        rot = (h % 15) - 7
        mx = (h % 5) - 2          # 水平偏移只留 ±2px，否则最右侧会顶出纸面
        my = (h % 15) - 7
        tags.append(
            f'<span class="key" style="font-size:{size}px;transform:rotate({rot}deg);'
            f'margin:{my}px 3px 2px {mx}px">{esc(k)}</span>'
        )

    year = (r.get("first") or "")[:4]
    return sheet("", f"""
<div>
  <div class="kicker">Who You Are</div>
  <h2>{esc(year)} 年的你</h2>
</div>
<div class="keys">{''.join(tags)}</div>
""")


def render_colophon(s, year):
    meta = s.get("meta", {})
    src = {"ebird": "eBird", "birdreport": "中国观鸟记录中心"}.get(meta.get("source"), meta.get("source"))
    gran = {"checklist": "按观鸟清单（checklist）统计",
            "species-list": "按鸟种清单统计（每鸟种一条，日期为首见）",
            "detail": "按记录明细统计"}.get(meta.get("granularity"), "—")
    cutoff = s.get("data_cutoff") or {}
    span = f"{s.get('range',{}).get('first','')} — {s.get('range',{}).get('last','')}"
    if cutoff.get("partial"):
        span += "（年度未结束）"
    # 亚种页条目太少时不出屏，被剔除的条目就没地方交代，这里补一行
    excl = int((s.get("subspecies") or {}).get("excluded_total") or 0)
    excl_row = ("<dt>鸟种口径</dt><dd>只算种级：另有 "
                f"{excl} 条亚种 / 形态型 / 复合种 / 未定种记录未计入鸟种数</dd>"
                if excl else
                "<dt>鸟种口径</dt><dd>只算种级：亚种、形态型、复合种、未定种不计入鸟种数</dd>")
    # 缺列不写进报告，只在这里说明"用了哪些口径"，避免读者把空当零
    return sheet("", f"""
<div>
  <div class="kicker">Colophon</div>
  <h2 class="end-title"><span>别翻啦</span><strong>这是最后一页</strong></h2>
</div>
<dl class="colophon">
  <dt>数据来源</dt><dd>{esc(src)} · {esc(meta.get('file',''))}</dd>
  <dt>统计口径</dt><dd>{esc(gran)}</dd>
  {excl_row}
  <dt>时间范围</dt><dd>{esc(span)}</dd>
  <dt>生成日期</dt><dd>{esc(meta.get('generated_at',''))}</dd>
  <dt>数据处理</dt><dd>全部在本机完成，未上传任何服务器。报告不含精确经纬度。</dd>
</dl>
<div class="rule-solid"></div>
<div class="credit">
  <div class="ct">鸟种名称依据</div>
  <p>《中国观鸟年报-中国鸟类名录 v12.0》（2024），学名、中文名、英文名与保护等级同表对齐；<br>
  名录未收录的境外鸟种，回退 IOC World Bird List 15.1（经 Chinese-bird-name-bridge，CC BY-NC 4.0）。<br>
  国家重点保护等级依据《国家重点保护野生动物名录》（2021）。报告为非商业用途。</p>
</div>
<p class="small" style="margin:10px 0 0">{esc(year)} · 观鸟年报</p>
""")


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------

def resolve_year(summary, year=None):
    """决定封面与文件名写哪一年：--year > meta.year > range 覆盖的年份。

    单年数据即使解析时没传 --year，也要拿到正确年份，
    否则文件名会退化成 my_big_year_年度_ebird.html。
    """
    if year:
        return str(year)[:4]
    meta = summary.get("meta") or {}
    if meta.get("year"):
        return str(meta["year"])[:4]
    rng = summary.get("range") or {}
    first = str(rng.get("first") or "")[:4]
    last = str(rng.get("last") or "")[:4]
    if first and first == last:
        return first
    if first and last:
        return f"{first}–{last}"
    return "年度"


def build_html(s, year=None):
    meta = s.get("meta", {})
    year = resolve_year(s, year)

    parts = [render_cover(s, year)]
    if s.get("empty"):
        parts.append(sheet("", '<div class="empty">这一年没有可用的记录。<br>换一年试试？</div>'))
        return assemble(parts, year)

    for fn in (
        lambda: render_overview(s, year),
        lambda: render_month_visits(s),
        lambda: render_months(s),
        lambda: render_first_last(s),
        lambda: render_most_frequent(s),
        lambda: render_locations(s),
        lambda: render_provinces(s),
        lambda: render_world(s),
        lambda: render_base(s),
        lambda: render_intensity(s),
        lambda: render_rare(s),
        # 亚种屏默认不出：没有任何数据源提供亚种中文名，摆拉丁名反而看不懂
        lambda: render_new_species(s),
        lambda: render_keywords(s),
        lambda: render_colophon(s, year),
    ):
        piece = fn()
        if isinstance(piece, list):
            parts.extend(piece)
        elif piece:
            parts.append(piece)
    return assemble(parts, year)


def assemble(parts, year):
    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{esc(year)} 观鸟年报</title>
<style>{load_css()}</style>
</head>
<body>
{''.join(parts)}
</body>
</html>
"""


def source_label(summary) -> str:
    """把内部来源标识翻成文件名里用的标签。"""
    meta = summary.get("meta") or {}
    src = str(meta.get("source") or "").lower()
    if "ebird" in src:
        return "ebird"
    return "记录中心"


def default_filename(summary, year=None) -> str:
    """my_big_year_2026_ebird.html / my_big_year_2026_记录中心.html"""
    y = resolve_year(summary, year)
    return f"my_big_year_{y}_{source_label(summary)}.html"


def check_year(summary, year):
    """渲染端的 --year 只改封面与页脚文案，不筛数据。

    所以必须先确认 summary.json 真的只覆盖这一年，否则会产出
    「标题写 2026、内容是 2024–2026 三年合计」的报告。筛选发生在
    birdreport.py 的 --year，这里只做一致性校验。
    """
    rng = summary.get("range") or {}
    meta = summary.get("meta") or {}
    first = str(rng.get("first") or "")[:4]
    last = str(rng.get("last") or "")[:4]
    meta_year = str(meta.get("year") or "")[:4] or None
    covered = {y for y in (first, last, meta_year) if y}
    multi = bool(summary.get("multi_year")) or len({first, last} - {""}) > 1

    if multi and not meta_year:
        span = f"{first}–{last}" if first and last else "多个年份"
        sys.exit(
            f"✗ summary.json 是多年度合计（{span}），直接渲染会把多年数据标成一个年份。\n"
            f"  render.py 的 --year 只改文案，不做筛选；筛选要回到解析端：\n"
            f"    python3 scripts/birdreport.py \"<原始表格>\" --year <年份> --out summary.json\n"
            f"  请先问用户要哪一年，再重新解析。"
        )

    if year:
        y = str(year)[:4]
        if y not in covered:
            span = first if first == last else f"{first or '?'}–{last or '?'}"
            hint = f"，该文件已按 {meta_year} 年筛选" if meta_year else ""
            sys.exit(
                f"✗ --year {year} 与 summary.json 覆盖的年份不符（{span}{hint}）。\n"
                f"  render.py 的 --year 只改文案，不做筛选。要出 {year} 年的报告，\n"
                f"  请先用 birdreport.py --year {year} 重新解析。"
            )


def main(argv=None):
    ap = argparse.ArgumentParser(description="观鸟年报渲染器")
    ap.add_argument("summary", help="summary.json 路径")
    ap.add_argument("-o", "--out", default=None, help="输出 HTML 路径")
    ap.add_argument("--year", default=None, help="仅改封面年份文案；必须与 summary.json 实际覆盖年份一致")
    ap.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    args = ap.parse_args(argv)

    try:
        with open(args.summary, encoding="utf-8") as f:
            summary = json.load(f)
    except FileNotFoundError:
        sys.exit(f"✗ 找不到 summary.json：{args.summary}\n"
                 f"  先用 birdreport.py 解析原始表格，再渲染。")
    except json.JSONDecodeError as e:
        sys.exit(f"✗ {args.summary} 不是合法的 JSON（第 {e.lineno} 行第 {e.colno} 列）。\n"
                 f"  这个文件应由 birdreport.py --out 生成，不要手工编辑。")

    check_year(summary, args.year)
    html_text = build_html(summary, args.year)
    out = args.out or default_filename(summary, args.year)
    with open(out, "w", encoding="utf-8") as f:
        f.write(html_text)
    size_kb = os.path.getsize(out) / 1024
    n_sheet = html_text.count('<section class="sheet')
    print(f"已生成：{out}（{size_kb:.0f} KB，{n_sheet} 屏）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
