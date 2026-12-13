# -*- coding: utf-8 -*-
"""解析端测试：口径、容错、错误提示。

重点盯两类问题：
1. 数字自洽（鸟种数在封面、地图、月度之间必须同口径）
2. 报错可控（用户给错文件时给中文提示，而不是 traceback）
"""

from __future__ import annotations

import os
import unittest

from context import EXAMPLES, TempDirCase, write_min_xlsx  # noqa: E402
import birdreport  # noqa: E402


class DemoParseTest(unittest.TestCase):
    """三份示例的结构性断言：都在 setUpClass 里跑一次，避免重复解析。"""

    @classmethod
    def setUpClass(cls):
        cls.ebird, _ = birdreport.analyze(
            os.path.join(EXAMPLES, "demo_ebird.csv"), year=2026)
        cls.rc_report, _ = birdreport.analyze(
            os.path.join(EXAMPLES, "demo_record_center_report.csv"), year=2025)
        cls.rc_list, _ = birdreport.analyze(
            os.path.join(EXAMPLES, "demo_record_center_list.csv"), year=2026)

    def test_source_detected(self):
        self.assertEqual(self.ebird["meta"]["source"], "ebird")
        self.assertEqual(self.rc_report["meta"]["source"], "birdreport")
        self.assertEqual(self.rc_list["meta"]["source"], "birdreport")

    def test_granularity(self):
        self.assertEqual(self.ebird["meta"]["granularity"], "checklist")
        self.assertEqual(self.rc_report["meta"]["granularity"], "checklist")
        self.assertEqual(self.rc_list["meta"]["granularity"], "species-list")

    def test_species_list_has_no_trip_count(self):
        """鸟种清单推不出出门次数：必须给 None，不能拿行数或日期数冒充。"""
        self.assertIsNone(self.rc_list["totals"]["records"])
        self.assertEqual(self.rc_list["totals"]["date_points"],
                         self.rc_list["range"]["active_days"])
        self.assertTrue(all(m["visits"] == 0 for m in self.rc_list["monthly"]))

    def test_species_counts_are_consistent_across_screens(self):
        """回归：亚种曾混进省份/国家/月度统计，出现「封面 28 种、地图 31 种」。"""
        for s in (self.ebird, self.rc_report, self.rc_list):
            total = s["totals"]["species"]
            with self.subTest(source=s["meta"]["source"], year=s["meta"]["year"]):
                for prov, n in (s.get("province_species") or {}).items():
                    self.assertLessEqual(n, total, f"{prov} 的鸟种数超过总鸟种数")
                for iso, n in (s.get("country_species") or {}).items():
                    self.assertLessEqual(n, total, f"{iso} 的鸟种数超过总鸟种数")
                for m in s["monthly"]:
                    self.assertLessEqual(m["species"], total, f"{m['month']} 月鸟种数超过全年")
                if s is self.ebird:
                    self.assertEqual(s["country_species"]["CN"], total)

    def test_junk_taxa_excluded(self):
        """亚种子集与种级统计必须互斥：剔除的条目不能出现在鸟种总数里。"""
        sub = self.ebird["subspecies"]
        self.assertGreaterEqual(sub["excluded_total"], 1)
        self.assertEqual(
            sub["excluded_total"],
            sub["count"] + sub["groups"] + sub["unverified"] + sub["junk"],
        )

    def test_multi_year_and_new_species(self):
        self.assertTrue(self.ebird["multi_year"])
        self.assertIsNotNone(self.ebird["new_species"])
        self.assertLessEqual(self.ebird["new_species"], self.ebird["totals"]["species"])

    def test_no_absolute_path_in_meta(self):
        """summary.json 会被随手转发，meta 里不能留下本机绝对路径。"""
        for s in (self.ebird, self.rc_report, self.rc_list):
            self.assertNotIn("path", s["meta"])
            self.assertNotIn("/", s["meta"]["file"])
            self.assertNotIn("\\", s["meta"]["file"])

    def test_year_filter(self):
        self.assertEqual(self.ebird["range"]["first"][:4], "2026")
        self.assertEqual(self.ebird["range"]["last"][:4], "2026")
        self.assertTrue(any("排除" in w for w in self.ebird["warnings"]))

    def test_missing_fields_are_hints_not_report_text(self):
        """缺列只体现在 suggestions（给对话用），不进 totals。"""
        self.assertIn("lat", self.rc_report["meta"]["missing_fields"])
        self.assertTrue(self.rc_report["meta"]["suggestions"])
        self.assertNotIn("suggestions", self.rc_report["totals"])

    def test_ebird_has_no_order_family(self):
        """eBird 没有目/科字段，就不该冒出目科构成。"""
        self.assertFalse(self.ebird["capabilities"]["has_order"])
        self.assertEqual(self.ebird["orders"], [])


class InputErrorTest(TempDirCase):
    """错误输入的提示：必须是中文、可执行，不能是 traceback。"""

    def test_missing_file(self):
        with self.assertRaises(SystemExit) as cm:
            birdreport.analyze(self.path("nope.csv"))
        self.assertIn("找不到输入文件", str(cm.exception))

    def test_xls_rejected(self):
        p = self.path("old.xls")
        with open(p, "wb") as f:
            f.write(b"\xd0\xcf\x11\xe0")
        with self.assertRaises(SystemExit) as cm:
            birdreport.analyze(p)
        self.assertIn(".xlsx", str(cm.exception))

    def test_fake_xlsx(self):
        """把 csv 改名成 .xlsx 是很常见的操作，提示要说到点子上。"""
        p = self.path("fake.xlsx")
        with open(p, "w", encoding="utf-8") as f:
            f.write("中文名,日期\n白头鹎,2026-01-01\n")
        with self.assertRaises(SystemExit) as cm:
            birdreport.analyze(p)
        self.assertIn("不是有效的 xlsx", str(cm.exception))

    def test_no_species_column(self):
        p = self.path("bad.csv")
        with open(p, "w", encoding="utf-8") as f:
            f.write("姓名,年龄\n张三,30\n")
        with self.assertRaises(SystemExit) as cm:
            birdreport.analyze(p)
        self.assertIn("没有识别到鸟种名称列", str(cm.exception))


class EncodingTest(TempDirCase):
    """中文表格的真实情况：UTF-8 BOM、GBK、分号分隔、表头前有标题行。"""

    def _write(self, name, text, encoding):
        p = self.path(name)
        with open(p, "wb") as f:
            f.write(text.encode(encoding))
        return p

    def test_utf8_bom_with_title_row(self):
        text = (
            "我的观鸟记录 2026\n"
            "报告编号,观测开始时间,观测结束时间,中文名,拉丁名,省,观测点名称,鸟种数量\n"
            "R1,2026-04-01 07:00,2026-04-01 09:00,白头鹎,Pycnonotus sinensis,浙江,城北湿地,3\n"
            "R1,2026-04-01 07:00,2026-04-01 09:00,麻雀,Passer montanus,浙江,城北湿地,5\n"
        )
        p = self._write("bom.csv", text, "utf-8-sig")
        s, _ = birdreport.analyze(p, year=2026)
        self.assertEqual(s["meta"]["header_row"], 2)
        self.assertEqual(s["totals"]["species"], 2)
        self.assertEqual(s["totals"]["records"], 1)

    def test_gbk_semicolon(self):
        text = (
            "报告编号;观测开始时间;观测结束时间;中文名;拉丁名;省;观测点名称\n"
            "R1;2026-05-02 06:30;2026-05-02 08:00;白头鹎;Pycnonotus sinensis;浙江;城北湿地\n"
        )
        p = self._write("gbk.csv", text, "gb18030")
        s, _ = birdreport.analyze(p, year=2026)
        self.assertEqual(s["meta"]["header_row"], 1)
        self.assertEqual(s["totals"]["species"], 1)

    def test_interval_only_time(self):
        """定点记：只有「观测时间」区间，也要能算出时长与出门次数。"""
        text = (
            "报告编号,中文名,观测点名称,观测时间\n"
            "R1,白头鹎,南京里村,2026-10-03 07:45至10-03 18:40\n"
            "R2,白头鹎,南京里村,2026-10-04 14:58至00:18\n"
        )
        p = self._write("interval.csv", text, "utf-8")
        s, _ = birdreport.analyze(p, year=2026)
        self.assertEqual(s["totals"]["records"], 2)
        self.assertTrue(s["capabilities"]["has_duration"])
        # 07:45→18:40 = 655 分钟；14:58→次日 00:18 = 560 分钟（跨零点补一天）
        self.assertEqual(s["intensity"]["longest_trip"]["duration_min"], 655)


class XlsxTest(TempDirCase):
    """xlsx 读取不依赖第三方库，日期序列号要认得出来。"""

    def test_read_xlsx_with_excel_dates(self):
        p = self.path("t.xlsx")
        write_min_xlsx(
            p,
            rows=[
                ["报告编号", "观测开始时间", "观测结束时间", "中文名", "拉丁名", "省", "观测点名称", "鸟种数量"],
                ["R1", 46113.2916667, 46113.375, "白头鹎", "Pycnonotus sinensis", "浙江", "城北湿地", 3],
            ],
            date_style_cols=(1, 2),
        )
        s, obs = birdreport.analyze(p, year=2026)
        self.assertEqual(s["totals"]["species"], 1)
        self.assertEqual(obs[0]["date"], "2026-04-01")
        self.assertTrue(s["capabilities"]["has_duration"])

    def test_excel_serial_1900_bug(self):
        # 序列号 1 = 1900-01-01；60 之前要按 1899-12-31 起算
        self.assertEqual(birdreport.excel_serial_to_datetime(1).date().isoformat(), "1900-01-01")
        self.assertEqual(birdreport.excel_serial_to_datetime(59).date().isoformat(), "1900-02-28")
        self.assertEqual(birdreport.excel_serial_to_datetime(61).date().isoformat(), "1900-03-01")
        self.assertIsNone(birdreport.excel_serial_to_datetime(0))


class IntervalTest(unittest.TestCase):
    """「观测时间」区间：记录中心三种写法都要算得对，跨年不能算出负数。"""

    def test_same_day(self):
        self.assertEqual(birdreport.parse_interval("2026-10-03 07:45至10-03 18:40"),
                         ("2026-10-03", "07:45", 655))

    def test_end_time_only(self):
        self.assertEqual(birdreport.parse_interval("2026-10-04 14:58至00:18"),
                         ("2026-10-04", "14:58", 560))

    def test_cross_year(self):
        # 12-31 → 01-01 必须补一年，只补一天会得到负数
        self.assertEqual(birdreport.parse_interval("2026-12-31 22:00至01-01 03:30"),
                         ("2026-12-31", "22:00", 330))

    def test_both_years_written(self):
        self.assertEqual(birdreport.parse_interval("2026-10-03 07:45至2026-10-04 09:10"),
                         ("2026-10-03", "07:45", 1525))

    def test_garbage(self):
        self.assertEqual(birdreport.parse_interval("晴天"), (None, None, None))
        self.assertEqual(birdreport.parse_interval("2026-13-45 07:45至10-03 18:40"),
                         (None, None, None))


class TaxonTest(unittest.TestCase):
    """种级判定：这条规则一旦松动，报告里所有鸟种数都会虚高。"""

    def test_real_subspecies(self):
        # 取自 ioc_ssp.json 的真实三名法；同属另一亚种写法不在表里，应判为 unverified
        self.assertEqual(birdreport.classify_taxon("Turnix suscitator haynaldi",
                                                   "Turnix suscitator haynaldi"), "subspecies")
        self.assertEqual(birdreport.classify_taxon("Anas crecca nimia",
                                                   "Anas crecca nimia"), "unverified")

    def test_domestic_and_hybrid_are_junk(self):
        self.assertEqual(birdreport.classify_taxon("Graylag Goose (Domestic type)",
                                                   "Anser anser domesticus"), "junk")
        self.assertEqual(birdreport.classify_taxon("A x B Thrush (hybrid)",
                                                   "Turdus a x b"), "junk")

    def test_slash_and_group(self):
        # 斜杠复合种按 junk 处理（比 group 更早命中），不进鸟种数也不进亚种屏
        self.assertEqual(birdreport.classify_taxon("Vega/Mongolian Gull", "Larus vegae"), "junk")
        self.assertEqual(birdreport.classify_taxon("Common Chiffchaff (Iberian)",
                                                   "Phylloscopus [collybita] group"), "group")

    def test_plain_species(self):
        self.assertEqual(birdreport.classify_taxon("White Wagtail", "Motacilla alba"), "other")


if __name__ == "__main__":
    unittest.main()
