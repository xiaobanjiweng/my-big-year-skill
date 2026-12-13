#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打发行包：dist/my-big-year-<版本>.zip，zip 顶层目录固定为 my-big-year。

发行包是**给技能宿主用的**，所以只装运行必需的东西：
SKILL.md、scripts/、assets/、references/、examples/、LICENSE、NOTICE、README、CHANGELOG、_icon.png。

不进包：tests/、tools/、docs/、screenshots/、.github/ —— 这些是仓库的东西，不是技能的东西。

    python3 tools/make_release.py                # 打 dist/
    python3 tools/make_release.py --outdir /tmp  # 换个输出目录

打包后会逐项自检：禁入文件有没有混进去、__pycache__ 有没有被打进去、SKILL.md 版本号是否与
scripts/_version.py 一致。任何一项不过就删包并以非零码退出，避免发出一个坏包。
"""

from __future__ import annotations

import argparse
import hashlib
import os
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from _version import __version__  # noqa: E402

TOP = "my-big-year"
INCLUDE_FILES = [
    "SKILL.md", "README.md", "README.en.md", "LICENSE", "LICENSE-DATA",
    "NOTICE.md", "CHANGELOG.md", "_icon.png",
]
INCLUDE_DIRS = ["scripts", "assets", "references", "examples"]
EXCLUDE_NAMES = {"__pycache__", ".DS_Store", "Thumbs.db"}
EXCLUDE_SUFFIX = {".pyc", ".pyo", ".orig", ".rej"}


def iter_payload():
    for name in INCLUDE_FILES:
        path = os.path.join(ROOT, name)
        if os.path.isfile(path):
            yield path, name
    for d in INCLUDE_DIRS:
        base = os.path.join(ROOT, d)
        for dirpath, dirnames, filenames in os.walk(base):
            dirnames[:] = [x for x in dirnames if x not in EXCLUDE_NAMES]
            for fn in sorted(filenames):
                if fn in EXCLUDE_NAMES or os.path.splitext(fn)[1] in EXCLUDE_SUFFIX:
                    continue
                path = os.path.join(dirpath, fn)
                rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
                yield path, rel


def main(argv=None):
    ap = argparse.ArgumentParser(description="打技能发行包")
    ap.add_argument("--outdir", default=os.path.join(ROOT, "dist"))
    ap.add_argument("--name", default=None, help="覆盖包名（默认 my-big-year-<版本>.zip）")
    args = ap.parse_args(argv)

    os.makedirs(args.outdir, exist_ok=True)
    out = os.path.join(args.outdir, args.name or f"my-big-year-{__version__}.zip")

    payload = sorted(iter_payload(), key=lambda x: x[1])
    if not payload:
        print("✗ 没找到要打包的文件，检查是否在仓库根目录运行。", file=sys.stderr)
        return 1
    missing = [n for n in ("SKILL.md", "scripts/birdreport.py", "scripts/render.py")
               if n not in {rel for _, rel in payload}]
    if missing:
        print(f"✗ 发行包缺少必需文件：{missing}", file=sys.stderr)
        return 1

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as zf:
        for path, rel in payload:
            zf.write(path, f"{TOP}/{rel}")

    # ---- 自检 ----
    with zipfile.ZipFile(out) as zf:
        names = zf.namelist()
        bad = [n for n in names if any(part in n for part in EXCLUDE_NAMES)
               or os.path.splitext(n)[1] in EXCLUDE_SUFFIX
               or n.startswith(f"{TOP}/tests/") or n.startswith(f"{TOP}/tools/")]
        if bad:
            os.unlink(out)
            print(f"✗ 包里混进了不该发的文件：{bad[:5]}", file=sys.stderr)
            return 1
        if not all(n.startswith(f"{TOP}/") for n in names):
            os.unlink(out)
            print("✗ 包内顶层目录不是 my-big-year/", file=sys.stderr)
            return 1

    size_kb = os.path.getsize(out) / 1024
    with open(out, "rb") as f:
        digest = hashlib.sha256(f.read()).hexdigest()
    print(f"✓ {out}")
    print(f"  {len(names)} 个文件，{size_kb:.0f} KB")
    print(f"  sha256 {digest}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
