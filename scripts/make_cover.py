#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成技能封面缩略图：只有几个大字 my big year。

    python3 scripts/make_cover.py -o assets/cover.png

需要本机 Chrome / Edge（与图集功能同一套依赖）。整张图只有文字，
不含任何鸟类形象，也不用外部素材。
"""
from __future__ import annotations

import argparse
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _version import __version__  # noqa: E402  （脚本按路径直接运行，需手动入栈）

CHROME_CANDIDATES = [
    # macOS
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
    "/Applications/Chromium.app/Contents/MacOS/Chromium",
    # Linux
    "/usr/bin/google-chrome",
    "/usr/bin/google-chrome-stable",
    "/usr/bin/chromium",
    "/usr/bin/chromium-browser",
    "/snap/bin/chromium",
    "/usr/bin/microsoft-edge",
    # Windows
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
]

CHROME_COMMANDS = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser",
                   "chrome", "msedge", "microsoft-edge")

HTML = """<!DOCTYPE html><html><head><meta charset="utf-8"><style>
  html,body{margin:0;padding:0;width:%(size)dpx;height:%(size)dpx;overflow:hidden}
  body{
    background:#faf7f0;
    background-image:radial-gradient(circle at 18%% 12%%,#f2efe4 0%%,transparent 45%%),
                     radial-gradient(circle at 82%% 88%%,#eef2e6 0%%,transparent 42%%);
    display:flex;align-items:center;justify-content:center;
  }
  /* 粗黑体，不用手写体：缩略图常在信息流里被缩小显示，笔画粗才认得出 */
  .word{
    font-family:"Arial Black","Helvetica Neue","PingFang SC",Helvetica,Arial,sans-serif;
    font-weight:900;color:#33322e;text-align:center;white-space:nowrap;
    font-size:%(font)dpx;line-height:.94;letter-spacing:-.035em;
    text-transform:lowercase;
  }
  .word span{display:block}
</style></head><body>
  <div class="word"><span>my</span><span>big year</span></div>
</body></html>"""


def find_chrome():
    for p in CHROME_CANDIDATES:
        if os.path.isfile(p):
            return p
    for name in CHROME_COMMANDS:
        p = shutil.which(name)
        if p:
            return p
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(description="生成 my big year 封面缩略图")
    ap.add_argument("-o", "--out", default="assets/cover.png")
    ap.add_argument("--size", type=int, default=800, help="输出边长（像素）")
    ap.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    args = ap.parse_args(argv)

    chrome = find_chrome()
    if not chrome:
        print("⚠️  没有找到 Chrome/Edge，无法截图。请手动用浏览器打开 HTML 截图。", file=sys.stderr)
        return 1

    size = args.size
    html = HTML % {
        "size": size,
        "font": int(size * 0.185),
    }
    with tempfile.NamedTemporaryFile("w", suffix=".html", delete=False, encoding="utf-8") as f:
        f.write(html)
        tmp = f.name
    try:
        out = os.path.abspath(args.out)
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        subprocess.run(
            [chrome, "--headless=new", "--disable-gpu", "--no-sandbox", "--hide-scrollbars",
             "--force-device-scale-factor=1", f"--screenshot={out}",
             f"--window-size={size},{size}", pathlib.Path(tmp).resolve().as_uri()],
            capture_output=True, timeout=90,
        )
        if os.path.exists(out):
            print(f"已生成：{out}（{size}×{size}）")
            return 0
        print("⚠️  截图失败，未生成文件", file=sys.stderr)
        return 1
    finally:
        os.unlink(tmp)


if __name__ == "__main__":
    sys.exit(main())
