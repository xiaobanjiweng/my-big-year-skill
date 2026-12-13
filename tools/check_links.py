#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""文档链接检查 —— 防止 README 里写着一个不存在的文件。

只看相对链接（`](docs/x.md)`、`](assets/y.json)`、`![alt](screenshots/z.png)`），
外链不请求网络（CI 里请求外网既慢又不稳定，外链失效交给人工与 PR 审阅）。

代码块与行内代码会被跳过，避免示例命令里的路径被当成链接。

    python3 tools/check_links.py

退出码：0 全部可达，1 有断链。
"""

from __future__ import annotations

import argparse
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SKIP_DIRS = {".git", "__pycache__", "dist", "figures", "node_modules", ".venv"}
LINK_RE = re.compile(r"!?\[[^\]]*\]\(([^)\s]+)")
FENCE_RE = re.compile(r"```.*?```", re.S)
INLINE_CODE_RE = re.compile(r"`[^`\n]*`")


def md_files():
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for fn in filenames:
            if fn.lower().endswith((".md", ".markdown")):
                yield os.path.join(dirpath, fn)


def strip_code(text):
    return INLINE_CODE_RE.sub("", FENCE_RE.sub("", text))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Markdown 相对链接检查")
    ap.add_argument("--quiet", action="store_true")
    args = ap.parse_args(argv)

    broken, checked, skipped = [], 0, []
    for path in md_files():
        rel_md = os.path.relpath(path, ROOT).replace(os.sep, "/")
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except (OSError, UnicodeDecodeError):
            continue
        for target in LINK_RE.findall(strip_code(text)):
            if target.startswith(("http://", "https://", "mailto:", "#", "tel:")):
                continue
            clean = target.split("#", 1)[0].split("?", 1)[0]
            if not clean:
                continue
            resolved = os.path.normpath(os.path.join(os.path.dirname(path), clean))
            # `../../releases`、`../../issues` 这类是 GitHub 网页路径，指向仓库之外，
            # 本地当然不存在；它由 GitHub 渲染，不在检查范围内。
            if not resolved.startswith(ROOT + os.sep) and resolved != ROOT:
                skipped.append(f"{rel_md} → {target}")
                continue
            checked += 1
            if not os.path.exists(resolved):
                broken.append(f"{rel_md} → {target}")

    if broken:
        for b in broken:
            print(f"✗ {b}", file=sys.stderr)
        print(f"\n{len(broken)} 条断链（共检查 {checked} 条）", file=sys.stderr)
        return 1
    if not args.quiet:
        note = f"，跳过 {len(skipped)} 条仓库外路径（GitHub 网页链接）" if skipped else ""
        print(f"✓ {checked} 条相对链接全部可达{note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
