# -*- coding: utf-8 -*-
"""渲染端测试：产物自洽、年份守门、版式回归。

渲染器的特殊约定是「--year 只改文案、不筛数据」，所以它必须能拦住误用；
另外报告是单文件离线物，任何外链都是缺陷。
"""

from __future__ import annotations

import os
import unittest

from context import EXAMPLES  # noqa: E402
import birdreport  # noqa: E402
import render  # noqa: E402


def demo(name, year):
    return birdreport.analyze(os.path.join(EXAMPLES, name), year=year)[0]


class BuildHtmlTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ebird = demo("demo_ebird.csv", 2026)
        cls.rc_list = demo("demo_record_center_list.csv", 2026)
        cls.ebird_html = render.build_html(cls.ebird, "2026")
        cls.list_html = render.build_html(cls.rc_list, "2026")

    def test_single_file_no_external_refs(self):
        for name, html_text in (("ebird", self.ebird_html), ("list", self.list_html)):
            with self.subTest(case=name):
                self.assertNotIn("http://", html_text)
                self.assertNotIn("https://", html_text)
                self.assertNotIn("<script", html_text)
                self.assertNotIn("src=", html_text)

    def test_sheet_count_in_range(self):
        n = self.ebird_html.count('<section class="sheet')
        self.assertGreaterEqual(n, 7)
        self.assertLessEqual(n, 16)

    def test_credit_is_present(self):
        """尾页署名是 CC BY-NC 的许可条件，改版不能弄丢。"""
        self.assertIn("CC BY-NC", self.ebird_html)
        self.assertIn("中国观鸟年报", self.ebird_html)
        self.assertIn("国家重点保护野生动物名录", self.ebird_html)

    def test_no_coordinates_in_output(self):
        """坐标只能用于内部计算，绝不能出现在报告里。"""
        for obs in []:
            pass
        self.assertNotRegex(self.ebird_html, r"\d{2,3}\.\d{3,},\s*\d{1,2}\.\d{3,}")

    def test_province_extra_row_wording(self):
        """回归：省份排行末尾不能出现「等 1 个省 / —」这种像排行条的假行。"""
        self.assertIn("其余", self.ebird_html)
        self.assertNotRegex(self.ebird_html, r"等\s*\d+\s*个省")

    def test_species_list_has_no_visit_chart_wording(self):
        """鸟种清单推不出次数，不能出现「出门 N 次」这类文案。"""
        self.assertNotIn("出门观鸟", self.list_html)

    def test_nickname_in_cover(self):
        s = dict(self.ebird)
        s["meta"] = dict(s["meta"], nickname="老张")
        html_text = render.build_html(s, "2026")
        self.assertIn("老张的观鸟", html_text)

    def test_nickname_with_birding_word_not_duplicated(self):
        s = dict(self.ebird)
        s["meta"] = dict(s["meta"], nickname="观鸟的老张")
        html_text = render.build_html(s, "2026")
        self.assertIn("观鸟的老张<br>年度报告", html_text)

    def test_empty_year_still_renders(self):
        s = demo("demo_ebird.csv", 1999)
        self.assertTrue(s.get("empty"))
        html_text = render.build_html(s, "1999")
        self.assertIn("这一年没有可用的记录", html_text)


class YearGuardTest(unittest.TestCase):
    """--year 只改文案的代价是：必须拦住「多年数据标成一年」。"""

    def test_multi_year_rejected(self):
        s = demo("demo_ebird.csv", None)
        self.assertTrue(s.get("multi_year"))
        with self.assertRaises(SystemExit) as cm:
            render.check_year(s, None)
        self.assertIn("多年度合计", str(cm.exception))

    def test_single_year_mismatch_rejected(self):
        s = demo("demo_ebird.csv", 2026)
        with self.assertRaises(SystemExit) as cm:
            render.check_year(s, 2025)
        self.assertIn("不符", str(cm.exception))

    def test_matching_year_passes(self):
        s = demo("demo_ebird.csv", 2026)
        render.check_year(s, 2026)          # 不抛异常即通过

    def test_filename_by_source(self):
        self.assertEqual(render.default_filename(demo("demo_ebird.csv", 2026), 2026),
                         "my_big_year_2026_ebird.html")
        self.assertEqual(render.default_filename(demo("demo_record_center_list.csv", 2026), 2026),
                         "my_big_year_2026_记录中心.html")


class HelperTest(unittest.TestCase):
    def test_cn_num(self):
        self.assertEqual(render.cn_num(0), "零")
        self.assertEqual(render.cn_num(7), "七")
        self.assertEqual(render.cn_num(10), "十")
        self.assertEqual(render.cn_num(21), "二十一")
        self.assertEqual(render.cn_num(105), "一百零五")

    def test_pct_floor(self):
        # 一条也要画得出来，不能是 0 高度
        self.assertEqual(render.pct(1, 100000), 1.5)
        self.assertEqual(render.pct(0, 10), 0.0)
        self.assertEqual(render.pct(1, 0), 0.0)

    def test_name_block(self):
        self.assertEqual(render.name_block("白头鹎", "Light-vented Bulbul")[0], "白头鹎")
        self.assertIn("名录未收录", render.name_block(None, "Some Bird")[1])
        self.assertEqual(render.name_block("白头鹎", None)[1], "")


if __name__ == "__main__":
    unittest.main()
