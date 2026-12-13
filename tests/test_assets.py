# -*- coding: utf-8 -*-
"""资产与底图测试：这些文件是「看起来对就行」的重灾区，必须机械校验。"""

from __future__ import annotations

import json
import os
import unittest

from context import ROOT  # noqa: E402
import verify_maps  # noqa: E402


def read_text(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def load(name):
    with open(os.path.join(ROOT, "assets", name), encoding="utf-8") as f:
        return json.load(f)


class AssetTest(unittest.TestCase):
    def test_counts_match_documented(self):
        """SKILL.md 里写的数字必须与资产实际条数一致，改数据别忘改文档。"""
        expect = {
            "cbr_v12.json": ("species", 1516),
            "ioc_zh.json": ("species", 11227),
            "ioc_ssp.json": ("subspecies", 19797),
            "names.json": ("species", 1508),
            "protected.json": ("species", 394),
        }
        for name, (key, n) in expect.items():
            with self.subTest(asset=name):
                data = load(name)
                self.assertEqual(len(data[key]), n)
                self.assertEqual(data.get("count", n), n)

    def test_license_fields(self):
        """每个资产自带许可字段，NOTICE 与 LICENSE-DATA 才有依据。"""
        for name in ("cbr_v12.json", "ioc_zh.json", "ioc_ssp.json", "names.json"):
            with self.subTest(asset=name):
                data = load(name)
                self.assertIn("license", data)
                self.assertTrue(data["license"])

    def test_css_has_no_remote_font(self):
        """离线是硬承诺：样式表里不能出现 @import / url(http…)。"""
        css = read_text("assets", "journal.css")
        self.assertNotIn("@import", css)
        self.assertNotIn("http", css)

    def test_no_remote_refs_in_scripts(self):
        """脚本不联网：除了 XML 命名空间常量，不应出现 http 字面量。"""
        for name in ("birdreport.py", "render.py", "make_gallery.py", "make_cover.py"):
            with self.subTest(script=name):
                src = read_text("scripts", name)
                for line in src.splitlines():
                    if "http" in line:
                        self.assertTrue(
                            "schemas.openxmlformats.org" in line or "www.w3.org" in line,
                            f"{name} 出现可疑外链：{line.strip()[:80]}",
                        )


class MapTest(unittest.TestCase):
    """底图的口径校验直接复用 tools/verify_maps.py，避免两套标准。"""

    def test_verify_maps_passes(self):
        argv = ["--json"]
        import contextlib
        import io
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = verify_maps.main(argv)
        report = json.loads(buf.getvalue())
        failed = [r["check"] for r in report["results"] if not r["ok"]]
        self.assertEqual(code, 0, f"底图验收失败：{failed}")

    def test_province_keys_are_full_names(self):
        """地图键是全称（广西壮族自治区），统计键是简称，两套要能对上。"""
        names = load("china-map.json")["provinces"]
        self.assertIn("广西壮族自治区", names)
        self.assertIn("内蒙古自治区", names)
        self.assertIn("台湾省", names)
        self.assertIn("香港特别行政区", names)
        self.assertIn("澳门特别行政区", names)

    def test_world_countries_have_metadata(self):
        countries = load("world-map.json")["countries"]
        cn = countries["CN"]
        self.assertEqual(cn["zh"], "中国")
        self.assertIn(cn["c"], {"Asia", "Europe", "Africa", "North America",
                               "South America", "Oceania", "Antarctica"})


if __name__ == "__main__":
    unittest.main()
