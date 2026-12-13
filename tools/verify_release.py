#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""仓库一致性检查 —— CI 与本地提交前都跑这个。

校验的都是「改一处忘了改另一处」才会出错的地方：

1. 版本号三处一致：scripts/_version.py、SKILL.md frontmatter、CHANGELOG 最新一条
2. SKILL.md 的 frontmatter 必填字段齐全（宿主靠这几个字段在技能列表里展示）
3. 关键文件在位（脚本、资产、示例、references、许可文件）
4. 发行内容里不出现本机绝对路径与本机用户名（隐私声明说「数据不出本机」，文档先得做到）
5. CHANGELOG 最新条目日期不晚于今天（防止写错年份）
6. skills 资产里的计数与文档声称的数字一致（1516 种 / 19797 亚种 / 236 国…）

    python3 tools/verify_release.py
    python3 tools/verify_release.py --json

退出码：0 通过，1 有问题。
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from _version import __version__  # noqa: E402

REQUIRED_FILES = [
    "SKILL.md", "README.md", "LICENSE", "LICENSE-DATA", "NOTICE.md", "CHANGELOG.md",
    "scripts/birdreport.py", "scripts/render.py", "scripts/make_gallery.py",
    "scripts/make_cover.py", "scripts/_version.py",
    "assets/journal.css", "assets/cbr_v12.json", "assets/ioc_zh.json", "assets/ioc_ssp.json",
    "assets/china-map.json", "assets/world-map.json", "assets/protected.json",
    "references/data-formats.md", "references/questions.md", "references/workflow.md",
    "references/style-guide.md",
    "examples/demo_ebird.csv", "examples/demo_record_center_report.csv",
    "examples/demo_record_center_list.csv",
]
SKILL_REQUIRED_KEYS = ["name", "version", "display_name", "description", "author"]
# 会被打进发行包、因此不允许出现本机路径的文本文件
SCANNED_SUFFIX = {".md", ".py", ".json", ".css", ".csv", ".yml", ".yaml", ".txt"}
SKIP_DIRS = {".git", "__pycache__", "dist", "figures", "screenshots", ".github", "node_modules"}
# 形如 /Users/xxx、/home/xxx、C:\Users\xxx 的绝对路径
ABS_PATH_RE = re.compile(r"(?:^|[\s\"'(\[])(/(?:Users|home)/[A-Za-z0-9._-]+|[A-Za-z]:\\\\?Users\\\\?[A-Za-z0-9._-]+)")


def read(rel):
    with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
        return f.read()


def frontmatter(text):
    """极简 frontmatter 解析：只取第一层 `key: value`，够用且不引依赖。"""
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end < 0:
        return {}
    out = {}
    for line in text[3:end].splitlines():
        if not line.strip() or line.startswith((" ", "\t", "#")):
            continue
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip().strip('"')
    return out


def scan_abs_paths():
    hits = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for fn in filenames:
            path = os.path.join(dirpath, fn)
            if os.path.splitext(fn)[1].lower() not in SCANNED_SUFFIX:
                continue
            rel = os.path.relpath(path, ROOT).replace(os.sep, "/")
            if rel.startswith("tools/") or rel.startswith("tests/"):
                continue
            try:
                with open(path, encoding="utf-8") as f:
                    text = f.read()
            except (OSError, UnicodeDecodeError):
                continue
            for m in ABS_PATH_RE.finditer(text):
                hits.append(f"{rel}: {m.group(0).strip()}")
    return hits


def main(argv=None):
    ap = argparse.ArgumentParser(description="仓库一致性检查")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)

    results = []

    def check(name, ok, detail=""):
        results.append({"check": name, "ok": bool(ok), "detail": detail})

    # ---- 1. 版本号一致 ----
    skill = read("SKILL.md")
    fm = frontmatter(skill)
    check("SKILL.md version 与 scripts/_version.py 一致",
          fm.get("version") == __version__, f"SKILL.md={fm.get('version')} / 代码={__version__}")

    changelog = read("CHANGELOG.md")
    m = re.search(r"^##\s+(\d+\.\d+\.\d+)", changelog, re.M)
    check("CHANGELOG 最新版本与代码一致", bool(m) and m.group(1) == __version__,
          f"CHANGELOG={m.group(1) if m else '未找到'} / 代码={__version__}")

    # ---- 2. frontmatter 必填 ----
    missing_keys = [k for k in SKILL_REQUIRED_KEYS if not fm.get(k)]
    check("SKILL.md frontmatter 必填字段", not missing_keys, f"缺：{missing_keys}")
    check("SKILL.md name 为 my-big-year", fm.get("name") == "my-big-year", str(fm.get("name")))

    # ---- 3. 关键文件 ----
    absent = [f for f in REQUIRED_FILES if not os.path.isfile(os.path.join(ROOT, f))]
    check("关键文件齐全", not absent, f"缺：{absent}")

    # ---- 4. 无本机绝对路径 ----
    leaks = scan_abs_paths()
    check("发行内容不含本机绝对路径", not leaks, "；".join(leaks[:3]))

    # ---- 5. CHANGELOG 日期 ----
    md = re.search(r"^##\s+\d+\.\d+\.\d+\s+—\s+(\d{4})-(\d{2})-(\d{2})", changelog, re.M)
    if md:
        try:
            when = dt.date(int(md.group(1)), int(md.group(2)), int(md.group(3)))
            today = dt.date.today()
            check("CHANGELOG 最新条目的日期不晚于今天", when <= today, f"{when} > {today}")
        except ValueError:
            check("CHANGELOG 最新条目的日期合法", False, md.group(0))

    # ---- 6. 资产计数与文档声称一致 ----
    def count_of(rel, key):
        data = json.loads(read(rel))
        return len(data.get(key) or {})

    try:
        n_cbr = count_of("assets/cbr_v12.json", "species")
        check("SKILL.md 名录种数与 cbr_v12.json 一致", f"{n_cbr} 种" in skill, f"资产 {n_cbr} 种")
    except (OSError, ValueError):
        check("cbr_v12.json 可解析", False)

    try:
        n_ssp = count_of("assets/ioc_ssp.json", "subspecies")
        check("SKILL.md 亚种条数与 ioc_ssp.json 一致", f"{n_ssp} 个亚种" in skill, f"资产 {n_ssp} 条")
    except (OSError, ValueError):
        check("ioc_ssp.json 可解析", False)

    failed = [r for r in results if not r["ok"]]
    if args.json:
        print(json.dumps({"ok": not failed, "version": __version__, "results": results},
                         ensure_ascii=False, indent=2))
    else:
        for r in results:
            print(f"{'✓' if r['ok'] else '✗'} {r['check']}"
                  f"{'：' + r['detail'] if r['detail'] and not r['ok'] else ''}")
        print(f"\n版本 {__version__}｜{len(results) - len(failed)}/{len(results)} 项通过")
    return 0 if not failed else 1


if __name__ == "__main__":
    sys.exit(main())
