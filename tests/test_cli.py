# -*- coding: utf-8 -*-
"""命令行端到端：把子进程真的跑一遍。

单测覆盖不到的是「脚本被直接运行时」的行为：相对路径、退出码、输出文件名、
`--version`。CI 在三个系统上跑这套，也能抓到跨平台的路径问题。
"""

from __future__ import annotations

import os
import subprocess
import sys
import unittest

from context import EXAMPLES, ROOT, TempDirCase  # noqa: E402

SCRIPTS = os.path.join(ROOT, "scripts")


def run(script, *args, cwd=None):
    return subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), *args],
        capture_output=True, text=True, cwd=cwd, timeout=180,
    )


class VersionTest(unittest.TestCase):
    def test_all_scripts_report_version(self):
        for script in ("birdreport.py", "render.py", "make_gallery.py", "make_cover.py"):
            with self.subTest(script=script):
                r = run(script, "--version")
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertRegex(r.stdout.strip(), r"^\S+ \d+\.\d+\.\d+$")


class PipelineTest(TempDirCase):
    """三份示例：解析 → 渲染，产物要真出现且大小合理。"""

    CASES = [
        ("demo_record_center_report.csv", "2025", "_记录中心"),
        ("demo_record_center_list.csv", "2026", "_记录中心"),
        ("demo_ebird.csv", "2026", "_ebird"),
    ]

    def test_end_to_end(self):
        for src, year, suffix in self.CASES:
            with self.subTest(src=src):
                summary = self.path(f"{src}.json")
                r1 = run("birdreport.py", os.path.join(EXAMPLES, src), "--year", year,
                         "--out", summary)
                self.assertEqual(r1.returncode, 0, r1.stderr)
                self.assertTrue(os.path.isfile(summary))
                self.assertIn("已写入", r1.stdout)

                r2 = run("render.py", summary, "--year", year, cwd=self.tmp)
                self.assertEqual(r2.returncode, 0, r2.stderr)
                html = os.path.join(self.tmp, f"my_big_year_{year}{suffix}.html")
                self.assertTrue(os.path.isfile(html), f"默认文件名不对：{os.listdir(self.tmp)}")
                self.assertGreater(os.path.getsize(html) / 1024, 20)

    def test_render_refuses_multi_year_summary(self):
        summary = self.path("all.json")
        r1 = run("birdreport.py", os.path.join(EXAMPLES, "demo_ebird.csv"), "--out", summary)
        self.assertEqual(r1.returncode, 0, r1.stderr)
        r2 = run("render.py", summary, cwd=self.tmp)
        self.assertNotEqual(r2.returncode, 0)
        self.assertIn("多年度合计", r2.stderr)
        self.assertIn("birdreport.py", r2.stderr)

    def test_render_reports_bad_summary(self):
        bad = self.path("bad.json")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("{not json")
        r = run("render.py", bad, cwd=self.tmp)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("不是合法的 JSON", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_missing_summary(self):
        r = run("render.py", self.path("nope.json"), cwd=self.tmp)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("找不到 summary.json", r.stderr)
        self.assertNotIn("Traceback", r.stderr)


class GalleryGuardTest(TempDirCase):
    """图集依赖本机浏览器；没有浏览器时要给出人话，而不是崩。"""

    def test_report_without_sections(self):
        p = self.path("plain.html")
        with open(p, "w", encoding="utf-8") as f:
            f.write("<html><body><p>hi</p></body></html>")
        r = run("make_gallery.py", p, "--out-dir", self.path("figs"))
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("没有 <section>", r.stderr)
        self.assertNotIn("Traceback", r.stderr)


if __name__ == "__main__":
    unittest.main()
