#!/usr/bin/env python3
"""把报告 HTML 逐屏导出为图片，并生成图集页与缩略图总览。

用法:
    python3 make_gallery.py my_big_year_2026_ebird.html
    python3 make_gallery.py report.html --out-dir figures/ebird --gallery 图集.html

依赖：本机 Chrome 或 Edge（无头截图）。其余只用标准库。
"""
import argparse
import base64
import html
import os
import pathlib
import re
import shutil
import struct as _st
import subprocess
import sys
import tempfile
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _version import __version__  # noqa: E402  （脚本按路径直接运行，需手动入栈）

CARD_W, CARD_H = 430, 574          # 一屏卡片（3:4）
SCALE = 2                          # 输出 2 倍图 → 860×1148
WIN_W, WIN_H = 800, 1200           # 注意：窗口小于约 700px 时无头 Chrome 会缩放输出

OVERRIDE = """
<style>
/* 把卡片钉在 (0,0)、尺寸固定，裁切坐标由此确定 */
html,body{margin:0!important;padding:0!important;background:#faf7f0!important;
  display:block!important;width:%(w)dpx!important;height:%(h)dpx!important;overflow:hidden!important}
.sheet{position:absolute!important;left:0!important;top:0!important;
  width:%(w)dpx!important;height:%(h)dpx!important;max-width:none!important;min-height:0!important;
  aspect-ratio:auto!important;margin:0!important;transform:none!important;
  border-radius:0!important;border:0!important;box-shadow:none!important;overflow:hidden!important}
.cover .eyebrow{right:0!important}
</style>
""" % {"w": CARD_W, "h": CARD_H}

CHROME_CANDIDATES = [
    # macOS
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
    # Linux
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/snap/bin/chromium",
    "/opt/microsoft/msedge/msedge",
    "/var/lib/flatpak/exports/bin/com.google.Chrome",
    "/var/lib/flatpak/exports/bin/org.chromium.Chromium",
    # Windows
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Chromium\Application\chrome.exe",
]

CHROME_COMMANDS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                   "chrome", "msedge", "microsoft-edge", "brave-browser")


def find_chrome():
    for p in CHROME_CANDIDATES:
        if os.path.isfile(p):
            return p
    for name in CHROME_COMMANDS:
        p = shutil.which(name)
        if p:
            return p
    return None


def file_uri(path):
    """构造 file:// URI。Windows 上直接拼 "file://C:\\..." 是错的，必须走 as_uri()。"""
    return pathlib.Path(path).resolve().as_uri()


def shot(chrome, page_text, out_png, width, height, scale=SCALE, timeout=120):
    """把一段 HTML 截成 PNG。失败时抛 RuntimeError，绝不静默产出半成品。"""
    tmp = tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8")
    try:
        tmp.write(page_text)
        tmp.close()
        proc = subprocess.run(
            [chrome, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
             f"--force-device-scale-factor={scale}", f"--screenshot={out_png}",
             f"--window-size={width},{height}", file_uri(tmp.name)],
            capture_output=True, timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise RuntimeError(f"截图超时（{timeout}s）：{os.path.basename(out_png)}")
    finally:
        os.unlink(tmp.name)
    # 浏览器写不出文件时返回码常常还是 0，必须再确认文件真的在，否则会报假成功
    if proc.returncode != 0 or not os.path.isfile(out_png):
        detail = (proc.stderr or b"").decode("utf-8", "replace").strip().splitlines()
        tail = detail[-1] if detail else "无输出"
        raise RuntimeError(
            f"截图失败（{os.path.basename(out_png)}）；浏览器返回码 {proc.returncode}；{tail[:200]}"
        )


# --------------------------------------------------------------------------
# PNG 读写（只用标准库，避免依赖外部图像工具）
# --------------------------------------------------------------------------

def png_read(path):
    raw = open(path, "rb").read()
    if raw[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("不是 PNG 文件")
    pos, idat, w, color = 8, [], None, None
    while pos < len(raw):
        ln = _st.unpack_from(">I", raw, pos)[0]
        typ = raw[pos + 4:pos + 8]
        data = raw[pos + 8:pos + 8 + ln]
        if typ == b"IHDR":
            w, h, depth, color, _c, _f, inter = _st.unpack(">IIBBBBB", data)
            if depth != 8 or inter != 0:
                raise ValueError("仅支持 8bit 非隔行 PNG")
        elif typ == b"IDAT":
            idat.append(data)
        elif typ == b"IEND":
            break
        pos += 12 + ln
    ch = {0: 1, 2: 3, 4: 2, 6: 4}[color]
    buf = zlib.decompress(b"".join(idat))
    stride = w * ch
    out = bytearray(h * stride)
    prev = bytearray(stride)
    ip = 0
    for y in range(h):
        f = buf[ip]; ip += 1
        line = bytearray(buf[ip:ip + stride]); ip += stride
        if f == 1:
            for i in range(ch, stride):
                line[i] = (line[i] + line[i - ch]) & 0xFF
        elif f == 2:
            for i in range(stride):
                line[i] = (line[i] + prev[i]) & 0xFF
        elif f == 3:
            for i in range(stride):
                a = line[i - ch] if i >= ch else 0
                line[i] = (line[i] + ((a + prev[i]) >> 1)) & 0xFF
        elif f == 4:
            for i in range(stride):
                a = line[i - ch] if i >= ch else 0
                b = prev[i]
                c = prev[i - ch] if i >= ch else 0
                pa, pb, pc = abs(b - c), abs(a - c), abs(a + b - 2 * c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 0xFF
        out[y * stride:(y + 1) * stride] = line
        prev = line
    return w, h, ch, out


def png_write(path, w, h, ch, data):
    stride = w * ch
    rows = bytearray()
    for y in range(h):
        rows.append(0)
        rows += data[y * stride:(y + 1) * stride]

    def chunk(t, d):
        return _st.pack(">I", len(d)) + t + d + _st.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)

    color = {1: 0, 2: 4, 3: 2, 4: 6}[ch]
    png = b"\x89PNG\r\n\x1a\n"
    png += chunk(b"IHDR", _st.pack(">IIBBBBB", w, h, 8, color, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(rows), 6))
    png += chunk(b"IEND", b"")
    open(path, "wb").write(png)


def png_crop(src, out, x0, y0, cw, ch_):
    w, h, ch, data = png_read(src)
    x0 = max(0, min(x0, w - cw))
    y0 = max(0, min(y0, h - ch_))
    stride = w * ch
    dst = bytearray(cw * ch_ * ch)
    for y in range(ch_):
        s = (y0 + y) * stride + x0 * ch
        d = y * cw * ch
        dst[d:d + cw * ch] = data[s:s + cw * ch]
    png_write(out, cw, ch_, ch, bytes(dst))


# --------------------------------------------------------------------------
# 报告切分与逐屏渲染
# --------------------------------------------------------------------------

def split_sections(path):
    with open(path, encoding="utf-8") as f:
        src = f.read()
    head, rest = src.split("<section", 1)
    chunks = ("<section" + rest).split("<section")
    parts = ["<section" + c for c in chunks[1:]]      # chunks[0] 是首个 <section 前的空串
    parts = [p.replace("</body>\n</html>", "").replace("</body>", "").replace("</html>", "") for p in parts]
    return head, parts


def page_title(part):
    m = re.search(r"<h2[^>]*>(.*?)</h2>", part, re.S)
    if not m:
        m2 = re.search(r'<div class="kicker">(.*?)</div>', part, re.S)
        return html.unescape(re.sub(r"<[^>]+>", "", m2.group(1))).strip() if m2 else ""
    txt = re.sub(r"<br\s*/?>", " ", m.group(1))
    txt = re.sub(r"<[^>]+>", "", txt)
    return html.unescape(re.sub(r"\s+", " ", txt)).strip()


def render_page(chrome, head, part, out_png):
    page = head.replace("</head>", OVERRIDE + "</head>", 1) + part + "\n</body>\n</html>"
    raw = out_png + ".raw.png"
    try:
        shot(chrome, page, raw, WIN_W, WIN_H)
        png_crop(raw, out_png, 0, 0, CARD_W * SCALE, CARD_H * SCALE)
    finally:
        if os.path.isfile(raw):
            os.unlink(raw)


def data_uri(path):
    with open(path, "rb") as f:
        return "data:image/png;base64," + base64.b64encode(f.read()).decode()


def build_gallery(files, titles, out_html, title):
    cards = []
    for i, (png, t) in enumerate(zip(files, titles), 1):
        cards.append(f"""  <figure class="p">
    <img src="{data_uri(png)}" alt="第 {i} 页">
    <figcaption><b>{i:02d}</b> {html.escape(t)}</figcaption>
  </figure>""")
    page = f"""<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(title)}</title>
<style>
  *{{box-sizing:border-box}}
  body{{margin:0;padding:34px 20px 60px;background:#f7f4ec;color:#33322e;
    font-family:"Kaiti SC","STKaiti","KaiTi","PingFang SC",sans-serif}}
  header{{max-width:1080px;margin:0 auto 26px}}
  h1{{font-size:26px;font-weight:600;margin:0 0 6px}}
  .sub{{font-size:13px;color:#8c8578}}
  .grid{{max-width:1080px;margin:0 auto;display:grid;
    grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:22px 18px}}
  .p{{margin:0}}
  .p img{{width:100%;height:auto;display:block;border-radius:12px 5px 13px 6px;
    border:1px solid #e6dfd0;box-shadow:0 8px 20px -14px rgba(120,105,80,.55)}}
  figcaption{{font-size:12px;color:#6b675f;margin-top:7px;line-height:1.5}}
  figcaption b{{font-family:"SF Mono",Georgia,serif;color:#a8a294;margin-right:4px}}
</style></head>
<body>
<header>
  <h1>{html.escape(title)}</h1>
  <div class="sub">共 {len(files)} 页 · 每页 {CARD_W * SCALE}×{CARD_H * SCALE} 的 {SCALE} 倍图，可直接保存或分享</div>
</header>
<div class="grid">
{chr(10).join(cards)}
</div>
</body></html>
"""
    with open(out_html, "w", encoding="utf-8") as f:
        f.write(page)


def contact_sheet(chrome, files, titles, out_png, title, cols=5, thumb_w=250):
    cells = []
    for i, (png, t) in enumerate(zip(files, titles), 1):
        cells.append(f'<figure><img src="{data_uri(png)}">'
                     f'<figcaption>{i:02d} · {html.escape(t)}</figcaption></figure>')
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><style>
    body{{margin:0;padding:26px;background:#f7f4ec;
      font-family:"Kaiti SC","KaiTi","PingFang SC",sans-serif;color:#33322e}}
    h1{{font-size:20px;margin:0 0 18px;font-weight:600}}
    .g{{display:grid;grid-template-columns:repeat({cols},{thumb_w}px);gap:16px 14px}}
    figure{{margin:0}}
    img{{width:{thumb_w}px;border-radius:8px;border:1px solid #e6dfd0;display:block}}
    figcaption{{font-size:11px;color:#6b675f;margin-top:5px}}
    </style></head><body><h1>{html.escape(title)}</h1>
    <div class="g">{''.join(cells)}</div></body></html>"""
    rows = (len(files) + cols - 1) // cols
    h = int(52 + rows * (thumb_w * CARD_H / CARD_W + 26))
    w = cols * thumb_w + 26 * 2 + 24
    os.makedirs(os.path.dirname(os.path.abspath(out_png)), exist_ok=True)
    shot(chrome, page, out_png, w, h, scale=2)


def main(argv=None):
    ap = argparse.ArgumentParser(description="把观鸟年报逐屏导出为图片并生成图集")
    ap.add_argument("report", help="报告 HTML 路径")
    ap.add_argument("--out-dir", default=None, help="图片输出目录（默认 figures/<报告名>）")
    ap.add_argument("--gallery", default=None, help="图集 HTML 路径")
    ap.add_argument("--contact", default=None, help="缩略图总览 PNG 路径")
    ap.add_argument("--cols", type=int, default=5, help="缩略图总览列数，默认 5")
    ap.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    args = ap.parse_args(argv)

    chrome = find_chrome()
    if not chrome:
        print("✗ 没找到 Chrome / Edge / Chromium，图集功能需要浏览器无头截图。\n"
              "  报告本体不受影响，可以先把 HTML 直接交给用户。", file=sys.stderr)
        return 2

    report = os.path.abspath(args.report)
    if not os.path.isfile(report):
        print(f"✗ 找不到报告：{report}", file=sys.stderr)
        return 2
    stem = os.path.splitext(os.path.basename(report))[0]
    out_dir = args.out_dir or os.path.join("figures", stem)
    os.makedirs(out_dir, exist_ok=True)
    # 三个产物统一落在 out_dir 下：逐页图、图集页、总览图分开跑是之前的坑
    gallery = args.gallery or os.path.join(out_dir, f"{stem}_图集.html")
    contact = args.contact or os.path.join(out_dir, f"{stem}_总览.png")
    for path in (gallery, contact):
        parent = os.path.dirname(os.path.abspath(path))
        os.makedirs(parent, exist_ok=True)

    try:
        head, parts = split_sections(report)
    except ValueError:
        print(f"✗ {report} 里没有 <section> 屏，不像是本项目渲染出来的报告。", file=sys.stderr)
        return 3
    if not parts:
        print(f"✗ {report} 里没有可导出的屏。", file=sys.stderr)
        return 3
    files, titles = [], []
    for i, part in enumerate(parts, 1):
        png = os.path.join(out_dir, f"{i:02d}.png")
        try:
            render_page(chrome, head, part, png)
        except RuntimeError as e:
            print(f"✗ 第 {i} 页截图失败：{e}", file=sys.stderr)
            if files:
                print(f"  已完成的 {len(files)} 页仍在：{out_dir}", file=sys.stderr)
            return 3
        files.append(png)
        titles.append(page_title(part) or f"第 {i} 页")
        print(f"  {os.path.basename(png)}  {titles[-1]}")

    try:
        build_gallery(files, titles, gallery, f"{stem} · 观鸟年报图集")
        contact_sheet(chrome, files, titles, contact, f"{stem} · 观鸟年报图集", cols=args.cols)
    except RuntimeError as e:
        print(f"✗ {e}", file=sys.stderr)
        print(f"  逐页图仍在：{out_dir}", file=sys.stderr)
        return 3
    for path, label in ((gallery, "图集"), (contact, "总览")):
        if not os.path.isfile(path):
            print(f"✗ {label} 没生成：{path}", file=sys.stderr)
            return 3
    print(f"✓ 图片 {len(files)} 张 → {out_dir}")
    print(f"✓ 图集 → {gallery}")
    print(f"✓ 总览 → {contact}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
