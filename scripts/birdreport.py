#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
观鸟记录解析器 —— 零第三方依赖（仅 Python 标准库 3.9+）。

支持输入：
  * 中国观鸟记录中心导出：鸟种清单（鸟种数据导出.xlsx / table1.xlsx / table3.xlsx）、记录明细（鸟种记录导出.csv）
  * eBird 导出：MyEBirdData.csv / .xlsx（Download My Observations）
  * 任意制表符 / 逗号分隔文本（字段名近似即可）

输出：
  * 统一规范化的 observations 与年度统计 summary.json
  * 可选 --dump 额外输出逐条记录（summary 始终写入 --out）

用法：
  python3 birdreport.py <文件路径> [--source auto|birdreport|ebird] [--year 2026]
                        [--out summary.json] [--dump records.json] [--quiet]

设计原则：不猜得离谱。列名匹配不上时写入 warnings，由调用方（Agent）向用户确认。
"""

from __future__ import annotations

import argparse
import csv
import datetime as dt
import io
import json
import os
import re
import sys
import zipfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from _version import __version__  # noqa: E402  （脚本按路径直接运行，需手动入栈）

# --------------------------------------------------------------------------
# XLSX 读取（零依赖：zipfile + ElementTree）
# --------------------------------------------------------------------------

_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_NS_R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
_NS_PKG = "{http://schemas.openxmlformats.org/package/2006/relationships}"

# Excel 内置日期/时间格式编号
_DATE_FMT_IDS = set(range(14, 23)) | {27, 28, 29, 30, 31, 34, 35, 36, 45, 46, 47, 50, 51, 52, 53, 54, 55, 56, 57, 58}
_DATE_FMT_RE = re.compile(r"[ymdhs]", re.I)


def col_letters_to_index(ref: str) -> int:
    """'A1' -> 0, 'AB12' -> 27"""
    letters = re.match(r"([A-Za-z]+)", ref)
    if not letters:
        return 0
    idx = 0
    for ch in letters.group(1).upper():
        idx = idx * 26 + (ord(ch) - 64)
    return idx - 1


def excel_serial_to_datetime(value: float):
    """Excel 日期序列号 -> datetime。处理 1900 闰年 bug（序列号 < 60 的偏移）。"""
    if value is None:
        return None
    try:
        serial = float(value)
    except (TypeError, ValueError):
        return None
    if serial <= 0 or serial > 2958465:
        return None
    base = dt.datetime(1899, 12, 30)
    days = int(serial)
    frac = serial - days
    # 1900 系统把 1900-02-29 当作存在，序列号 60 之前需回退一天
    if serial < 60:
        base = dt.datetime(1899, 12, 31)
    moment = base + dt.timedelta(days=days, seconds=round(frac * 86400))
    if moment.year < 1900 or moment.year > 2200:
        return None
    return moment


class XlsxReader:
    def __init__(self, path: str):
        self.path = path
        self.zf = zipfile.ZipFile(path)
        self.shared = self._read_shared_strings()
        self.date_style_idx = self._read_date_styles()
        self.sheet_files = self._read_sheet_files()

    def close(self):
        self.zf.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # -- 内部读取 ----------------------------------------------------------
    def _xml(self, name: str):
        try:
            return ET.fromstring(self.zf.read(name))
        except KeyError:
            return None

    def _read_shared_strings(self):
        root = self._xml("xl/sharedStrings.xml")
        if root is None:
            return []
        out = []
        for si in root.findall(f"{_NS}si"):
            parts = [t.text or "" for t in si.iter(f"{_NS}t")]
            out.append("".join(parts))
        return out

    def _read_date_styles(self):
        """返回 cellXfs 中属于日期/时间格式的 style 下标集合。"""
        root = self._xml("xl/styles.xml")
        if root is None:
            return set()
        custom = {}
        numfmts = root.find(f"{_NS}numFmts")
        if numfmts is not None:
            for nf in numfmts.findall(f"{_NS}numFmt"):
                try:
                    fid = int(nf.get("numFmtId", "0"))
                except ValueError:
                    continue
                custom[fid] = nf.get("formatCode", "")
        result = set()
        cellxfs = root.find(f"{_NS}cellXfs")
        if cellxfs is None:
            return result
        for idx, xf in enumerate(cellxfs.findall(f"{_NS}xf")):
            try:
                fid = int(xf.get("numFmtId", "0"))
            except ValueError:
                continue
            if fid in _DATE_FMT_IDS:
                result.add(idx)
            elif fid in custom:
                code = re.sub(r'\[[^\]]*\]|".*?"', "", custom[fid])
                if _DATE_FMT_RE.search(code):
                    result.add(idx)
        return result

    def _read_sheet_files(self):
        """返回 [(sheet_name, zip内路径)]，按工作簿顺序。"""
        wb = self._xml("xl/workbook.xml")
        rels = self._xml("xl/_rels/workbook.xml.rels")
        rid_target = {}
        if rels is not None:
            for rel in rels.findall(f"{_NS_PKG}Relationship"):
                rid_target[rel.get("Id")] = rel.get("Target", "")
        out = []
        if wb is None:
            for name in self.zf.namelist():
                if name.startswith("xl/worksheets/sheet") and name.endswith(".xml"):
                    out.append((os.path.basename(name), name))
            return out
        sheets = wb.find(f"{_NS}sheets")
        if sheets is None:
            return out
        for sh in sheets.findall(f"{_NS}sheet"):
            name = sh.get("name", "Sheet")
            rid = sh.get(f"{_NS_R}id")
            target = rid_target.get(rid, "")
            target = target.lstrip("/")
            if not target.startswith("xl/"):
                target = "xl/" + target
            out.append((name, target))
        return out

    # -- 对外 --------------------------------------------------------------
    def read_sheet(self, sheet_path: str):
        """返回二维字符串/数值矩阵（首行在前）。日期转成 ISO 字符串。"""
        root = self._xml(sheet_path)
        if root is None:
            return []
        data = root.find(f"{_NS}sheetData")
        if data is None:
            return []
        rows = []
        for row in data.findall(f"{_NS}row"):
            cells = []
            cursor = 0
            for c in row.findall(f"{_NS}c"):
                ref = c.get("r")
                if ref:
                    cursor = col_letters_to_index(ref)
                while len(cells) < cursor:
                    cells.append(None)
                cells.append(self._cell_value(c))
                cursor += 1
            rows.append(cells)
        # 去掉尾部全空行
        while rows and all(v in (None, "") for v in rows[-1]):
            rows.pop()
        return rows

    def _cell_value(self, c):
        t = c.get("t")
        if t == "inlineStr":
            node = c.find(f"{_NS}is")
            if node is None:
                return None
            return "".join(x.text or "" for x in node.iter(f"{_NS}t"))
        v = c.find(f"{_NS}v")
        if v is None or v.text is None:
            return None
        raw = v.text
        if t == "s":
            try:
                return self.shared[int(raw)]
            except (ValueError, IndexError):
                return raw
        if t in ("str", "b", "e"):
            return raw
        # 数字：判断是否日期样式
        style = c.get("s")
        is_date = False
        if style is not None:
            try:
                is_date = int(style) in self.date_style_idx
            except ValueError:
                is_date = False
        if is_date:
            moment = excel_serial_to_datetime(raw)
            if moment is not None:
                if moment.hour or moment.minute or moment.second:
                    return moment.strftime("%Y-%m-%d %H:%M:%S")
                return moment.strftime("%Y-%m-%d")
        # 纯数字：保留整数形态
        try:
            f = float(raw)
            if f.is_integer():
                return int(f)
            return f
        except ValueError:
            return raw


def read_table_file(path: str):
    """读取 xlsx / csv / tsv / txt，返回 (rows, sheet_name, kind)。"""
    if not os.path.isfile(path):
        raise SystemExit(f"找不到输入文件：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext in (".xlsx", ".xlsm"):
        try:
            reader = XlsxReader(path)
        except zipfile.BadZipFile:
            raise SystemExit(
                f"这个文件不是有效的 xlsx（zip 结构打不开）：{path}\n"
                "  常见原因是把 csv 直接改成了 .xlsx 后缀，请用 Excel/WPS 另存为真 xlsx，或改用 .csv。"
            )
        with reader:
            best_rows, best_name, best_fill = [], None, -1
            for name, sp in reader.sheet_files:
                try:
                    rows = reader.read_sheet(sp)
                except Exception:
                    continue
                fill = sum(1 for r in rows for v in r if v not in (None, ""))
                if fill > best_fill:
                    best_rows, best_name, best_fill = rows, name, fill
        return best_rows, best_name, "xlsx"
    if ext == ".xls":
        raise SystemExit(
            "不支持旧版 .xls（二进制格式）。请用 Excel/WPS 另存为 .xlsx 或 .csv 后重试。"
        )
    # 文本类
    with open(path, "rb") as f:
        raw = f.read()
    text = None
    for enc in ("utf-8-sig", "utf-8", "gb18030", "big5", "latin-1"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    if text is None:
        raise SystemExit("无法识别文件编码，请另存为 UTF-8 编码的 CSV。")
    sample = text[:8192]
    delimiter = ","
    counts = {d: sample.count(d) for d in (",", "\t", ";", "|")}
    if counts:
        delimiter = max(counts, key=counts.get)
        if counts[delimiter] == 0:
            delimiter = ","
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=delimiter)]
    return rows, "csv", "text"


# --------------------------------------------------------------------------
# 中文名映射
# 数据源：IOC World Bird List 15.1 + Wikidata，经 Niaoyouji/Chinese-bird-name-bridge
# 整理，zh_CN 主名兼容《中国鸟类分类与分布名录》第四版（郑四）。
# 许可：CC BY-NC 4.0 —— 仅限非商业使用，署名见 assets/names.json 的 source 字段。
# 注意：郑四官方并无公开电子档，此处为主名兼容，不等同于纸质版逐条核对。
# --------------------------------------------------------------------------

_NAMES_BY_LATIN = None
_NAMES_BY_EN = None
_NAMES_BY_ZH = None
_ALIASES = None
_NAME_CACHE = {}

_SCI_RE = re.compile(r"^([A-Z][a-z]+)\s+([a-z][a-z\-]+)")
_PAREN_RE = re.compile(r"\s*[\(（][^\)）]*[\)）]\s*$")
# eBird 把家养型、野化型、杂交、未区分复合种单列成条目，它们不是独立鸟种
_JUNK_MARKS = ("Domestic", "Feral", "hybrid", "type", "sp.", "Slash", "Complex")


_IOC_ZH = None
_IOC_SSP = None
_SSP_ZH = None


def _asset(name):
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", name)


def _load_ioc_zh():
    """IOC v15.2 多语言表：学名 -> [中文, 英文]。用于填补名录未收录的境外/逃逸鸟种。"""
    global _IOC_ZH
    if _IOC_ZH is not None:
        return _IOC_ZH
    table = {}
    try:
        with open(_asset("ioc_zh.json"), encoding="utf-8") as f:
            for k, v in (json.load(f).get("species") or {}).items():
                table[k.strip().lower()] = v
    except (OSError, ValueError):
        pass
    _IOC_ZH = table
    return table


def _load_ioc_ssp():
    """IOC v15.2 亚种三名法集合 —— 判断"是不是真亚种"的唯一依据。"""
    global _IOC_SSP
    if _IOC_SSP is not None:
        return _IOC_SSP
    s = set()
    try:
        with open(_asset("ioc_ssp.json"), encoding="utf-8") as f:
            s = {x.strip().lower() for x in (json.load(f).get("subspecies") or []) if x}
    except (OSError, ValueError):
        pass
    _IOC_SSP = s
    return s


def _load_ssp_zh():
    global _SSP_ZH
    if _SSP_ZH is not None:
        return _SSP_ZH
    table = {}
    try:
        with open(_asset("ssp_zh.json"), encoding="utf-8") as f:
            table = {k.lower(): v for k, v in (json.load(f).get("epithets") or {}).items()}
    except (OSError, ValueError):
        pass
    _SSP_ZH = table
    return table


def ssp_label(scientific):
    """亚种的中文标注。

    学界惯例是「地名/特征 + 亚种」，且没有覆盖全球的权威译名表。这里只做两件能确定的事：
    加词与种加词相同 -> 指名亚种；加词命中常见词表 -> 如「海南亚种」。
    其余一律返回 None，交给渲染端保留拉丁加词，不硬翻。
    """
    parts = str(scientific or "").strip().split()
    if len(parts) < 3:
        return None
    ep = re.sub(r"[^a-z\-]", "", parts[2].lower())
    if not ep:
        return None
    if ep == parts[1].lower():
        return "指名亚种"
    zh = _load_ssp_zh().get(ep)
    return f"{zh}亚种" if zh else None


def classify_taxon(name, scientific):
    """判定一个条目是什么：subspecies / group / junk / unverified / other。

    eBird 的括号条目混着四种东西，之前靠关键词猜会把「亚种群」当成亚种。
    现在以 IOC 亚种表为准：三名法能在 19797 条里精确命中才算真亚种。
    """
    if is_junk_taxon(name):
        return "junk"
    sci = str(scientific or "").strip()
    low = sci.lower()
    parts = low.split()
    # 先认亚种群/复合种：`Phylloscopus [collybita] group` 也是三个 token，
    # 放在三名法之后会被误判成「IOC 不认的亚种」。
    if "[" in sci or "group" in low or "/" in sci or " x " in low:
        return "group"
    if len(parts) == 3:
        if low in _load_ioc_ssp():
            return "subspecies"
        return "unverified"          # 三名法但 IOC 不认，多半是异名或错拼
    return "other"


def _load_names():
    """主表《中国观鸟年报-中国鸟类名录 v12.0》，兜底 names.json（IOC 15.1）。

    v12.0 是中文名、学名、英文名、IUCN、国家保护等级同表的权威来源，
    且中文名与国内观鸟记录习惯一致（郑四体系），优先使用。
    """
    global _NAMES_BY_LATIN, _NAMES_BY_EN, _NAMES_BY_ZH
    if _NAMES_BY_LATIN is not None:
        return
    base = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets")
    latin, english, chinese = {}, {}, {}

    def _feed(rows):
        for row in rows:
            entry = {
                "zh": row.get("z"),
                "en": row.get("e"),
                "iucn": row.get("i"),
                "prot": row.get("p"),
            }
            if row.get("l"):
                latin.setdefault(row["l"].strip().lower(), entry)
            if row.get("e"):
                english.setdefault(row["e"].strip().lower(), entry)
            if row.get("z"):
                chinese.setdefault(row["z"].strip(), entry)

    try:
        with open(os.path.join(base, "cbr_v12.json"), encoding="utf-8") as f:
            _feed(json.load(f).get("species", []))
    except (OSError, ValueError):
        pass
    try:
        with open(os.path.join(base, "names.json"), encoding="utf-8") as f:
            _feed(json.load(f).get("species", []))
    except (OSError, ValueError):
        pass
    _NAMES_BY_LATIN, _NAMES_BY_EN, _NAMES_BY_ZH = latin, english, chinese


def _latin_species(scientific):
    """'Motacilla alba leucopsis' -> 'Motacilla alba'（亚种三名降为种级）。"""
    if not scientific:
        return None
    m = _SCI_RE.match(str(scientific).strip())
    return f"{m.group(1)} {m.group(2)}" if m else None


def _base_english(name):
    """'Little Swift (House)' -> 'Little Swift'。"""
    return _PAREN_RE.sub("", str(name or "")).strip()


def is_junk_taxon(name):
    """家养型 / 野化型 / 杂交 / 复合种 —— 不算独立鸟种，也不算亚种。"""
    m = re.search(r"[\(（]([^\)）]*)[\)）]", str(name or ""))
    if m and any(k in m.group(1) for k in _JUNK_MARKS):
        return True
    return "/" in str(name or "")


def lookup_name(scientific=None, english=None, species=None):
    """返回 (中文名, 英文名)。查不到中文时返回 (None, 英文名)。

    顺序：中文名直查 → 学名 → 学名降种级 → 英文名去括号 → 英文名。
    降级查询是必要的：eBird 的亚种条目（Little Swift (House)）学名是三名法，
    不退到种级就查不到中文名，会被误标成"名录未收录"。
    """
    _load_names()
    key = (scientific or "", english or "", species or "")
    if key in _NAME_CACHE:
        return _NAME_CACHE[key]

    zn = str(species or "").strip()
    if zn and re.search(r"[\u4e00-\u9fff]", zn) and _NAMES_BY_ZH:
        hit = _NAMES_BY_ZH.get(zn)
        result = (zn, (hit or {}).get("en") or english)
        _NAME_CACHE[key] = result
        return result

    hit = None
    for probe in (scientific, _latin_species(scientific)):
        if probe and _NAMES_BY_LATIN:
            hit = _NAMES_BY_LATIN.get(probe.strip().lower())
            if hit:
                break
    if not hit:
        for probe in (_base_english(species), _base_english(english), english):
            if probe and _NAMES_BY_EN:
                hit = _NAMES_BY_EN.get(probe.strip().lower())
                if hit:
                    break

    if hit:
        result = (hit["zh"], english or hit["en"])
    else:
        # 名录与 eBird 命名不一致时（分类拆分/合并），先用补丁表
        zh = alias_name(english, species)
        en_out = english
        if not zh:
            # 补丁表也没有 -> 用 IOC 多语言表（境外、逃逸、分类更新都能覆盖）
            ioc = _load_ioc_zh()
            for probe in (scientific, _latin_species(scientific)):
                if probe:
                    row = ioc.get(probe.strip().lower())
                    if row and row[0]:
                        zh = row[0]
                        en_out = en_out or row[1]
                        break
        if not en_out and zh and species and not re.search(r"[\u4e00-\u9fff]", species):
            en_out = _base_english(species)      # 显示时去掉亚种括号，副标题保持干净
        result = (zh, en_out)
    _NAME_CACHE[key] = result
    return result


def _load_aliases():
    """eBird 与国内名录的命名差异补丁（如 eBird 的 Little Swift = 名录的小白腰雨燕）。"""
    global _ALIASES
    if _ALIASES is not None:
        return _ALIASES
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "aliases.json")
    table = {}
    try:
        with open(path, encoding="utf-8") as f:
            for k, v in (json.load(f).get("aliases") or {}).items():
                table[k.strip().lower()] = v
    except (OSError, ValueError):
        pass
    _ALIASES = table
    return table


def alias_name(english=None, species=None):
    """按英文名（含带括号的原名与去括号后的名字）查命名差异补丁。"""
    table = _load_aliases()
    if not table:
        return None
    for probe in (species, english, _base_english(species), _base_english(english)):
        if probe:
            hit = table.get(str(probe).strip().lower())
            if hit:
                return hit
    return None


# --------------------------------------------------------------------------
# 国家重点保护野生动物名录（2021 年第 3 号公告）
# 数据源：assets/protected.json，含鸟类 394 条（一级 92、二级 302）
# --------------------------------------------------------------------------

_PROTECTED_BY_LATIN = None
_PROTECTED_BY_ZH = None


def _load_protected():
    global _PROTECTED_BY_LATIN, _PROTECTED_BY_ZH
    if _PROTECTED_BY_LATIN is not None:
        return
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "assets", "protected.json")
    latin, zh = {}, {}
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        for s in data.get("species", []):
            if s.get("latin"):
                latin[s["latin"].strip().lower()] = s["level"]
            if s.get("zh"):
                zh[s["zh"].strip()] = s["level"]
    except (OSError, ValueError):
        pass
    _PROTECTED_BY_LATIN, _PROTECTED_BY_ZH = latin, zh


def protection_level(scientific=None, name_zh=None, species=None):
    """返回 '一级' / '二级' / None。学名优先，中文名兜底（两套分类体系常有差异）。

    最后再用 v12.0 名录自带的保护等级兜底：名录按最新分类更新，
    能覆盖 protected.json（2021 年公告整理版）与现行分类的错位。
    """
    _load_protected()
    if scientific:
        lv = _PROTECTED_BY_LATIN.get(scientific.strip().lower())
        if lv:
            return lv
    for cand in (name_zh, species):
        if cand:
            lv = _PROTECTED_BY_ZH.get(str(cand).strip())
            if lv:
                return lv
    _load_names()
    for probe in (scientific, _latin_species(scientific)):
        if probe and _NAMES_BY_LATIN:
            hit = _NAMES_BY_LATIN.get(probe.strip().lower())
            if hit and hit.get("prot"):
                return hit["prot"]
    if name_zh and _NAMES_BY_ZH:
        hit = _NAMES_BY_ZH.get(str(name_zh).strip())
        if hit and hit.get("prot"):
            return hit["prot"]
    return None


# --------------------------------------------------------------------------
# 列名同义词（中英）
# --------------------------------------------------------------------------

COLUMN_SYNONYMS = {
    "species": ["中文名", "鸟种", "鸟名", "鸟种名称", "物种", "名称", "common name", "species", "name", "英文名", "物种名称"],
    "scientific": ["拉丁名", "学名", "scientific name", "拉丁", "latin"],
    "english": ["英文名", "english name", "英文名称"],
    "count": ["记录数量", "数量", "记录次数", "count", "个体数", "数量(只)", "数目", "how many"],
    # 不收录"观测时间"：记录中心桌面版这一列是"起始至结束"的区间，交给 interval 解析
    "date": ["首次记录日期", "记录时间", "记录日期", "观测日期", "日期", "date", "观察日期", "时间", "首次记录时间"],
    "time": ["time", "开始时间", "时刻", "时间", "起飞时间"],
    # 记录中心桌面版：观测时间 = "2026-10-03 07:45至10-03 18:40"，可同时给出日期、时刻与时长
    "interval": ["观测时间", "时间区间", "观察时间", "起止时间"],
    # 记录中心「报告记录导出」：起止各占一列，且是完整 datetime
    "start": ["观测开始时间", "开始观测时间", "起始时间"],
    "end": ["观测结束时间", "结束观测时间", "终止时间"],
    "protection_file": ["国内保护等级", "保护等级", "保护级别"],
    "location": ["观测地点", "观测点", "地点", "location", "位置", "地名", "公园"],
    "province": ["省", "省份", "state/province", "state", "province", "观测省市县地点"],
    "county": ["县", "区县", "county", "区"],
    "city": ["市", "州市", "city"],
    "lat": ["纬度", "latitude", "lat"],
    "lng": ["经度", "longitude", "lon", "lng"],
    # taxon_order 必须排在 order 之前：eBird 的 Taxonomic Order 是分类序号，不是"目"
    "taxon_order": ["taxonomic order", "taxon order", "分类序号"],
    "order": ["目", "目名", "order"],
    "family": ["科", "科名", "family"],
    # 不收录泛词"编号"：记录中心的"编号"是鸟种编号，不是清单编号
    "checklist": ["submission id", "记录编号", "报告编号", "清单编号", "checklist", "记录id", "观察编号"],
    "duration": ["duration (min)", "duration", "时长", "持续时间", "观察时长"],
    "distance": ["distance traveled (km)", "distance", "距离", "行进距离"],
    "observers": ["number of observers", "observers", "观察人数", "人数", "同行人数"],
    "protocol": ["protocol", "调查方法", "记录方式"],
    "breeding": ["breeding code", "繁殖代码"],
    "code": ["鸟种编号", "编号", "species code", "序号"],
}

# 每列命中即认为映射成立的最低分
_MIN_SCORE = 1

# 这些列名含有同义关键词，但语义完全不同，必须排除在映射之外：
# eBird 的 "Checklist Comments" 是文字备注，不是清单编号；
# "All Obs Reported" 也不是数量列。放任子串匹配会把它们错认成数据列。
_NO_MAP = (
    "checklist comments", "observation details", "ml catalog numbers",
    "all obs reported", "area covered",
)


def _norm_header(value) -> str:
    if value is None:
        return ""
    s = str(value).strip().lower()
    s = s.replace("\u3000", " ")
    s = re.sub(r"[（(].*?[)）]", "", s)      # 去掉括号补充说明
    s = re.sub(r"\s+", " ", s)
    return s.strip()


def detect_header(rows, scan: int = 15):
    """在前若干行中找最像表头的一行。返回 (行下标, 命中列数)。"""
    best_idx, best_hits = 0, -1
    synonyms = {k: [s.lower() for s in v] for k, v in COLUMN_SYNONYMS.items()}
    for i, row in enumerate(rows[:scan]):
        if not row:
            continue
        hits = 0
        for cell in row:
            h = _norm_header(cell)
            if not h:
                continue
            for cands in synonyms.values():
                if any(h == c or h.startswith(c) or c in h for c in cands):
                    hits += 1
                    break
        if hits > best_hits:
            best_idx, best_hits = i, hits
    return best_idx, best_hits


def map_columns(header_row):
    """两阶段列映射：先精确相等，再子串/前缀匹配。

    两阶段是必须的。单靠子串匹配会让 eBird 的 "Location ID"（L5193155）抢走
    "Location"（公园名）的位置，也会让 "Taxonomic Order" 抢走 "Order"。
    """
    mapping, unmapped = {}, []
    norm = [_norm_header(c) for c in header_row]
    used = set()

    def candidates(field):
        return [c.lower() for c in COLUMN_SYNONYMS[field] if c]

    # 阶段 1：精确相等（最可靠）
    for idx, h in enumerate(norm):
        if not h or idx in used:
            continue
        for field in COLUMN_SYNONYMS:
            if field in mapping:
                continue
            if h in candidates(field):
                mapping[field] = idx
                used.add(idx)
                break

    # 阶段 2：子串 / 前缀；带 id 后缀的列不允许被泛词认领
    for idx, h in enumerate(norm):
        if not h or idx in used:
            continue
        if any(h.startswith(x) or h == x for x in _NO_MAP):
            unmapped.append({"column": str(header_row[idx]).strip(), "index": idx})
            continue
        is_id_like = bool(re.search(r"\bid$", h))
        best, best_len = None, 0
        for field in COLUMN_SYNONYMS:
            if field in mapping:
                continue
            if is_id_like and field != "checklist":
                continue
            for c in candidates(field):
                if not c:
                    continue
                if h.startswith(c) or c in h:
                    if len(c) > best_len:
                        best, best_len = field, len(c)
        if best:
            mapping[best] = idx
            used.add(idx)
        else:
            unmapped.append({"column": str(header_row[idx]).strip(), "index": idx})
    return mapping, unmapped


# --------------------------------------------------------------------------
# 日期 / 数量解析
# --------------------------------------------------------------------------

_DATE_PATTERNS = [
    ("%Y-%m-%d %H:%M:%S", re.compile(r"^\d{4}-\d{1,2}-\d{1,2} \d{1,2}:\d{2}(:\d{2})?$")),
    ("%Y-%m-%d", re.compile(r"^\d{4}-\d{1,2}-\d{1,2}$")),
    ("%Y/%m/%d", re.compile(r"^\d{4}/\d{1,2}/\d{1,2}$")),
    ("%Y.%m.%d", re.compile(r"^\d{4}\.\d{1,2}\.\d{1,2}$")),
    ("%Y年%m月%d日", re.compile(r"^\d{4}年\d{1,2}月\d{1,2}日$")),
    ("%m/%d/%Y", re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")),
    ("%d/%m/%Y", re.compile(r"^\d{1,2}/\d{1,2}/\d{4}$")),
]


def parse_date(value):
    """返回 datetime.date 或 None。支持 ISO、斜杠、中文、Excel 序列号。"""
    if value is None or value == "":
        return None
    if isinstance(value, dt.datetime):
        return value.date()
    if isinstance(value, dt.date):
        return value
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        moment = excel_serial_to_datetime(float(value))
        return moment.date() if moment else None
    s = str(value).strip()
    if not s:
        return None
    # 纯数字字符串也当序列号
    if re.fullmatch(r"\d{5}(\.\d+)?", s):
        moment = excel_serial_to_datetime(float(s))
        if moment:
            return moment.date()
    s = s.replace("T", " ").split("+")[0].strip()
    for fmt, pattern in _DATE_PATTERNS:
        if pattern.match(s):
            try:
                return dt.datetime.strptime(s[: len(s)], fmt).date()
            except ValueError:
                # 处理单位数月日
                for f2 in (fmt.replace("%m", "%-m").replace("%d", "%-d"),):
                    try:
                        return dt.datetime.strptime(s, f2).date()
                    except ValueError:
                        continue
    # 宽松兜底：提取 年-月-日
    m = re.match(r"^(\d{4})\D+(\d{1,2})\D+(\d{1,2})", s)
    if m:
        try:
            return dt.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
        except ValueError:
            return None
    return None


def parse_count(value):
    """返回 (数量 int|None, 是否 presence-only)。'X' 视为存在但未计数。"""
    if value is None or value == "":
        return None, False
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value), False
    s = str(value).strip()
    if s.upper() in ("X", "x", "×"):
        return None, True
    m = re.match(r"^\s*(\d+)", s)
    if m:
        return int(m.group(1)), False
    return None, False


def parse_float(value):
    if value is None or value == "":
        return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    s = str(value).strip()
    m = re.match(r"^-?\d+(\.\d+)?", s)
    return float(m.group(0)) if m else None


def parse_time_of_day(value):
    """eBird 的 Time 是"一天中的比例"（0.6111 = 14:40），也兼容 HH:MM 文本。"""
    if value is None or value == "":
        return None
    if isinstance(value, dt.datetime):
        return value.strftime("%H:%M")
    if isinstance(value, dt.time):
        return value.strftime("%H:%M")
    if isinstance(value, str):
        s = value.strip()
        # 完整 datetime 文本（2026-11-08 06:39:00）只取时刻部分
        md_ = re.search(r"\d{4}-\d{1,2}-\d{1,2}\D+(\d{1,2}):(\d{2})(?::\d{2})?\s*$", s)
        if md_:
            hh, mm = int(md_.group(1)), int(md_.group(2))
            if 0 <= hh < 24 and 0 <= mm < 60:
                return f"{hh:02d}:{mm:02d}"
        # eBird 网页版导出是 12 小时制（06:33 AM / 5:46 PM）
        ampm = re.fullmatch(r"(\d{1,2}):(\d{2})(?::\d{2})?\s*([AaPp][Mm])", s)
        if ampm:
            hh, mm, ap = int(ampm.group(1)), int(ampm.group(2)), ampm.group(3).upper()
            if ap == "AM":
                hh = 0 if hh == 12 else hh
            else:
                hh = 12 if hh == 12 else hh + 12
            return f"{hh:02d}:{mm:02d}"
        m = re.fullmatch(r"(\d{1,2}):(\d{2})(?::\d{2})?", s)
        if m:
            hh, mm = int(m.group(1)), int(m.group(2))
            if 0 <= hh < 24 and 0 <= mm < 60:
                return f"{hh:02d}:{mm:02d}"
        try:
            value = float(s)
        except ValueError:
            return None
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        f = float(value)
        if 0 <= f < 1:
            minutes = int(round(f * 1440)) % 1440
            return f"{minutes // 60:02d}:{minutes % 60:02d}"
        if 1 <= f <= 2400 and f == int(f):      # 允许 1440 这类"分钟数"写法
            minutes = int(f) % 1440
            return f"{minutes // 60:02d}:{minutes % 60:02d}"
    return None


_INTERVAL_RE = re.compile(
    r"(\d{4})-(\d{1,2})-(\d{1,2})\s*(\d{1,2}):(\d{2})"
    r"\s*[至到\-~]\s*"
    r"(?:(\d{4})-)?(\d{1,2})-(\d{1,2})\s*(\d{1,2}):(\d{2})"
)
# 结束时间只写时刻：'2026-10-04 14:58至00:18'（同一份导出里两种写法混着出现）
_INTERVAL_TIME_ONLY_RE = re.compile(
    r"(\d{4})-(\d{1,2})-(\d{1,2})\s*(\d{1,2}):(\d{2})\s*[至到\-~]\s*(\d{1,2}):(\d{2})"
)


def parse_interval(value):
    """记录中心桌面导出的「观测时间」：'2026-10-03 07:45至10-03 18:40'。

    返回 (起始日期 ISO, 起始时刻 HH:MM, 时长分钟) 或 (None, None, None)。
    支持的写法：
      * '2026-10-03 07:45至10-03 18:40'（结束省略年份）
      * '2026-10-03 07:45至2026-10-04 09:10'（两端都写年份）
      * '2026-10-04 14:58至00:18'（结束只写时刻）
    跨零点（14:58 至 00:18）加一天；跨年（12-31 至 01-01）加一年 —— 只加一天的话
    01-01 会落在同一年，反而比开始时间更早，时长变成负数。
    """
    if not value:
        return None, None, None
    text = str(value)
    m = _INTERVAL_RE.search(text)
    if m:
        y, mo, d, hh, mi = (int(m.group(1)), int(m.group(2)), int(m.group(3)),
                            int(m.group(4)), int(m.group(5)))
        end_has_year = bool(m.group(6))
        y2 = int(m.group(6)) if end_has_year else y
        try:
            start = dt.datetime(y, mo, d, hh, mi)
            end = dt.datetime(y2, int(m.group(7)), int(m.group(8)), int(m.group(9)), int(m.group(10)))
            # 结束没写年份且月份回退，说明跨年，年份要补到次年
            if not end_has_year and (int(m.group(7)), int(m.group(8))) < (mo, d):
                end = end.replace(year=y + 1)
        except ValueError:
            return None, None, None
    else:
        m = _INTERVAL_TIME_ONLY_RE.search(text)
        if not m:
            return None, None, None
        y, mo, d, hh, mi = (int(m.group(1)), int(m.group(2)), int(m.group(3)),
                            int(m.group(4)), int(m.group(5)))
        try:
            start = dt.datetime(y, mo, d, hh, mi)
            end = start.replace(hour=int(m.group(6)), minute=int(m.group(7)), second=0, microsecond=0)
        except ValueError:
            return None, None, None
    if end < start:
        end += dt.timedelta(days=1)
    minutes = round((end - start).total_seconds() / 60)
    return start.date().isoformat(), f"{hh:02d}:{mi:02d}", (minutes if minutes > 0 else None)


def clean_location(value):
    """'某某湿地公园南园 (Some Wetland Park South)' -> '某某湿地公园南园'。

    用户要求报告只到公园/地名粒度，英文对照与坐标一律不进报告。
    """
    if value is None:
        return None
    s = re.sub(r"\s+", " ", str(value).strip())
    if not s:
        return None
    m = re.match(r"^([^\(（]+)[\(（]", s)
    if m:
        zh = m.group(1).strip(" ,，、-")
        if re.search(r"[\u4e00-\u9fff]", zh):
            return zh
    # 纯英文地点保留原样（去掉括号补充）
    return re.sub(r"\s*[\(（][^\)）]*[\)）]\s*$", "", s).strip() or None


# --------------------------------------------------------------------------
# 来源判定与规范化
# --------------------------------------------------------------------------

def guess_source(header_row, sheet_name=""):
    hdr = {_norm_header(c) for c in header_row if c}
    joined = " | ".join(sorted(hdr))
    ebird_marks = ("submission id", "taxonomic order", "protocol", "breeding code", "state/province")
    birdreport_marks = ("郑四", "鸟种编号", "记录次数", "首次记录日期", "定点记", "随手记",
                        "观测点名称", "报告编号", "观测时间")
    e_score = sum(1 for m in ebird_marks if any(m in h for h in hdr))
    b_score = sum(1 for m in birdreport_marks if any(m in h for h in hdr))
    if e_score > b_score:
        return "ebird", f"命中 eBird 特征字段 {e_score} 个"
    if b_score > e_score:
        return "birdreport", f"命中记录中心特征字段 {b_score} 个"
    return "unknown", f"未命中特征字段（表头：{joined[:120]}）"


def refine_location(location, province=None, city=None, county=None):
    """记录中心"随手记"的观测点名称是「省+市+区县」拼接出来的，不是真鸟点。

    遇到这种拼接地名退回区县粒度，避免报告里出现一长串行政区划。
    返回 (地名, 是否行政区拼接)。
    """
    if not location:
        return None, False
    loc = str(location).strip()
    # 观测点名称如果以区县/市结尾、且前面还挂着省名，就是行政区拼接，退回最细一级
    for probe in (county, city):
        probe = str(probe or "").strip()
        if probe and loc.endswith(probe) and len(loc) > len(probe) + 2:
            return probe, True
    for probe in (province, city):
        if probe and loc == str(probe).strip():
            return str(county or "").strip() or loc, True
    return loc, False


def normalize_rows(rows, header_idx, mapping, source, warnings):
    """把二维表转成统一记录列表。"""
    header = rows[header_idx]
    observations = []
    for r_i, row in enumerate(rows[header_idx + 1:], start=header_idx + 2):
        if not row or all(v in (None, "") for v in row):
            continue

        def get(field):
            idx = mapping.get(field)
            if idx is None or idx >= len(row):
                return None
            return row[idx]

        species = get("species")
        if species is None or str(species).strip() == "":
            continue
        species = re.sub(r"\s+", " ", str(species).strip())

        # 记录中心桌面版：观测时间是区间，可一次给出日期、时刻与时长
        i_date, i_time, i_dur = parse_interval(get("interval"))

        raw_date = get("date")
        day = parse_date(raw_date)
        if day is None and i_date:
            day = dt.date.fromisoformat(i_date)
        if day is None:
            # 记录中心明细里"观测时间"可能是区间，取起始
            alt = get("time")
            day = parse_date(alt)
        if day is None:
            # 「报告记录导出」没有单独的日期列，日期在"观测开始时间"里
            day = parse_date(get("start"))
        if day is None:
            warnings.append(f"第 {r_i} 行日期无法解析：{raw_date!r}（已跳过该行时间维度）")

        count, presence_only = parse_count(get("count"))

        province = get("province")
        city = get("city")
        county = get("county")
        location, coarse = refine_location(clean_location(get("location")), province, city, county)

        # 起止时间各占一列时，日期/时刻/时长都从这两列推
        start_raw, end_raw = get("start"), get("end")
        if day is None and start_raw:
            day = parse_date(start_raw)
        duration = parse_float(get("duration"))
        if duration is None:
            duration = i_dur
        if duration is None and start_raw and end_raw:
            t0, t1 = _parse_dt(start_raw), _parse_dt(end_raw)
            if t0 and t1:
                delta = t1 - t0
                if delta.total_seconds() > 0:
                    duration = round(delta.total_seconds() / 60)
        time_of_day = parse_time_of_day(get("time")) or parse_time_of_day(start_raw) or i_time

        # 目名保护：纯数字属于分类序号，不能当"目"输出
        raw_order = get("order")
        order = None
        if raw_order is not None:
            cand = str(raw_order).strip()
            if cand and not re.fullmatch(r"\d+", cand):
                order = cand

        checklist = get("checklist")
        observations.append({
            "species": species,
            "scientific": (str(get("scientific")).strip() if get("scientific") else None),
            "english": (str(get("english")).strip() if get("english") else None),
            "count": count,
            "presence_only": presence_only,
            "date": day.isoformat() if day else None,
            "time": time_of_day,
            "location": location,
            "location_coarse": coarse,
            "province": (str(province).strip() if province else None),
            "city": (str(city).strip() if city else None),
            "county": (str(county).strip() if county else None),
            "lat": parse_float(get("lat")),
            "lng": parse_float(get("lng")),
            "order": order,
            "family": (str(get("family")).strip() if get("family") else None),
            "taxon_order": parse_float(get("taxon_order")),
            "checklist": (str(checklist).strip() if checklist else None),
            "duration": duration,
            "distance": parse_float(get("distance")),
            "observers": parse_count(get("observers"))[0],
            "protection_file": (str(get("protection_file")).strip()
                                if get("protection_file") else None),
            "country": _country_code(province) if province else None,
            "row": r_i,
        })
    return observations


# --------------------------------------------------------------------------
# 统计
# --------------------------------------------------------------------------

def _trip(o):
    """一次出门 = 同一天 + 同一地点。

    eBird 的随手记（Casual Observation）每记一个鸟种就单开一个 Submission ID，
    按清单号去重会把"在同一地点待两天"算成"去了 8 次"。
    """
    return f'{o.get("date") or ""}|{o.get("location") or ""}'


def _parse_dt(value):
    """解析到「时刻」，用于算时长。parse_date 只给日期，用它相减会把小时抹平。"""
    if isinstance(value, dt.datetime):
        return value
    if isinstance(value, dt.date):
        return dt.datetime.combine(value, dt.time())
    s = str(value or "").strip()
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y/%m/%d %H:%M:%S",
                "%Y/%m/%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return dt.datetime.strptime(s, fmt)
        except ValueError:
            continue
    d = parse_date(value)
    return dt.datetime.combine(d, dt.time()) if d else None


# 单次超过 16 小时基本是跨天记录（两天连着记成一份清单），
# 不能当作"连续观鸟"来展示，也不该整个算进全年时长
_MULTIDAY_MIN = 960


def _is_multiday(minutes):
    return bool(minutes) and minutes > _MULTIDAY_MIN


def _month_of(iso):
    return int(iso[5:7]) if iso and len(iso) >= 7 else None


def build_summary(observations, source, meta):
    warnings = list(meta.pop("warnings", []))
    year = meta.get("year")

    if year:
        pool = [o for o in observations if o["date"] and o["date"].startswith(str(year))]
        out_of_year = len(observations) - len(pool)
        if out_of_year:
            warnings.append(f"已按 {year} 年筛选，排除 {out_of_year} 条其他年份记录")
    else:
        pool = [o for o in observations if o["date"]]
        years = Counter(o["date"][:4] for o in pool)
        if len(years) > 1:
            warnings.append(f"数据跨多个年份 {dict(sorted(years.items()))}，未指定 --year，统计为全部年份")

    if not pool:
        return {
            "meta": meta,
            "totals": {"species": 0, "records": 0, "observations": 0},
            "warnings": warnings + ["筛选后没有任何可用记录"],
            "empty": True,
        }

    dates = sorted({o["date"] for o in pool if o["date"]})
    by_species = defaultdict(list)
    for o in pool:
        by_species[o["species"]].append(o)

    # 种级判定必须提前：下面凡是「按鸟种集合」的统计（月度曲线、单日鸟种数、
    # 鸟点 / 省份 / 国家的鸟种数、目科构成）都只能用种级条目。
    # 否则亚种、家养型会被算进热力图与曲线，同一份数据会出现「封面 28 种、地图按 31 种着色」。
    # 出门次数（trips）仍用全量 pool：只记到亚种的一次出行，也确实是出了一次门。
    taxon_kind = {
        name: classify_taxon(name, next((i["scientific"] for i in items if i["scientific"]), None))
        for name, items in by_species.items()
    }
    non_species = {n for n, k in taxon_kind.items() if k != "other"}
    pool_sp = [o for o in pool if o["species"] not in non_species] if non_species else pool

    # 记录次数（一次观鸟）
    granularity = meta.get("granularity", "unknown")
    date_points = len(dates)
    if granularity == "species-list":
        # 鸟种清单按鸟种去重，"记录次数"无从推算，不能拿行数冒充
        records = None
        records_basis = "鸟种清单无法推算观鸟次数"
        warnings.append(
            f"该导出为鸟种清单（按鸟种去重），只能确定覆盖 {date_points} 个记录日期；观鸟次数不可推算"
        )
    else:
        keys = {_trip(o) for o in pool}
        records = len(keys)
        records_basis = "同一天同一地点算一次出门"
        n_ck = len({o["checklist"] for o in pool if o["checklist"]})
        if n_ck and n_ck != records:
            warnings.append(f"清单 {n_ck} 份，按「同一天同一地点」合并后为 {records} 次出门")

    # 月度
    monthly_species = defaultdict(set)
    monthly_visits = defaultdict(set)
    for o in pool_sp:
        m = _month_of(o["date"])
        if m is None:
            continue
        monthly_species[m].add(o["species"])
    for o in pool:
        m = _month_of(o["date"])
        if m is None:
            continue
        monthly_visits[m].add(_trip(o))
    # 鸟种清单推不出"出门几次"，次数列一律留空，别拿日期数冒充
    species_list = granularity == "species-list"
    monthly = [
        {
            "month": m,
            "species": len(monthly_species.get(m, ())),
            "visits": 0 if species_list else len(monthly_visits.get(m, ())),
        }
        for m in range(1, 13)
    ]

    # 单日 / 单次
    day_species = defaultdict(set)
    for o in pool_sp:
        if o["date"]:
            day_species[o["date"]].add(o["species"])
    best_day, best_day_n = None, 0
    for d, s in day_species.items():
        if len(s) > best_day_n:
            best_day, best_day_n = d, len(s)

    # 地点
    loc_stats = defaultdict(lambda: {"visits": set(), "species": set()})
    for o in pool:
        if o["location"]:
            loc_stats[o["location"]]["visits"].add(_trip(o))
    for o in pool_sp:
        if o["location"]:
            loc_stats[o["location"]]["species"].add(o["species"])
    locations = sorted(
        (
            {"name": k, "visits": len(v["visits"]), "species": len(v["species"])}
            for k, v in loc_stats.items()
        ),
        key=lambda x: (-x["species"], -x["visits"], x["name"]),
    )

    # 目 / 科
    def dist(field):
        c = Counter()
        for o in pool_sp:
            if field == "order":
                key = o["order"] or _infer_order(o["family"])
            else:
                key = o["family"]
            if key:
                c[key] += 1
        return [{"name": k, "count": v} for k, v in c.most_common()]

    # 鸟种排行
    species_stats = []
    for name, items in by_species.items():
        dates_s = sorted({i["date"] for i in items if i["date"]})
        species_stats.append({
            "species": name,
            "display": re.sub(r"\s*[\(（][^\)）]*[\)）]\s*$", "", name),
            "name_zh": next((i.get("name_zh") for i in items if i.get("name_zh")), None),
            "protection": next((i.get("protection") for i in items if i.get("protection")), None),
            "name_en": next((i.get("name_en") for i in items if i.get("name_en")), None),
            "scientific": next((i["scientific"] for i in items if i["scientific"]), None),
            "english": next((i["english"] for i in items if i["english"]), None),
            "order": next((i["order"] for i in items if i["order"]), None),
            "family": next((i["family"] for i in items if i["family"]), None),
            "occurrences": len(items),
            "days": len(dates_s),
            "first_seen": dates_s[0] if dates_s else None,
            "last_seen": dates_s[-1] if dates_s else None,
            "total_count": sum(i["count"] for i in items if i["count"]),
        })
    if granularity == "species-list":
        # 鸟种清单每行一个鸟种，出现次数恒为 1，排序只能退回数量/首见日期
        species_stats.sort(key=lambda x: (-(x["total_count"] or 0), x["first_seen"] or "9999"))
    else:
        species_stats.sort(key=lambda x: (-x["days"], -x["occurrences"], x["first_seen"] or "9999"))

    # 严格种级：亚种、形态型/家养型、杂交、未区分复合种、未定种都不算鸟种。
    # 它们只在「亚种」页列出，不进鸟种数、加新名单与常见鸟统计。
    _kind = taxon_kind
    excluded_stats = [st for st in species_stats if _kind.get(st["species"], "other") != "other"]
    species_stats = [st for st in species_stats if _kind.get(st["species"], "other") == "other"]
    if excluded_stats:
        warnings.append(
            f"已剔除 {len(excluded_stats)} 条亚种/形态型/杂交/复合种/未定种记录，不计入鸟种数"
        )

    once_only = [s for s in species_stats if s["days"] == 1] if granularity != "species-list" else []

    # 首鸟
    first_rec = min(
        (o for o in pool if o["date"]),
        key=lambda o: (o["date"], o["row"]),
        default=None,
    )
    last_rec = max((o for o in pool if o["date"]), key=lambda o: (o["date"], o["row"]), default=None)

    # 强度：整 24 小时的跨度视为录入失误，不参与"最肝"也不计入全年时长
    suspect_dur = [o for o in pool if o["duration"] and _is_multiday(o["duration"])]
    dur_pool = [o for o in pool if o["duration"] and not _is_multiday(o["duration"])]
    if suspect_dur:
        trips_span = len({_trip(o) for o in suspect_dur})
        worst = max(suspect_dur, key=lambda o: o["duration"])
        warnings.append(
            f"{trips_span} 次记录跨天（最长 {round(worst['duration']/60)} 小时，"
            f"{worst['date']} {worst.get('location') or ''}），不计入单次时长与全年小时数"
        )
    longest = max(dur_pool, key=lambda o: o["duration"], default=None)
    farthest = max((o for o in pool if o["distance"]), key=lambda o: o["distance"], default=None)
    max_observers = max((o["observers"] for o in pool if o["observers"]), default=None)

    # 高光鸟种（供第二阶段选图）：少见优先，剔除麻雀喜鹊这类"大路货"，
    # 再按月轮转取样，避免全部集中在同一次行程里
    common_set = {s["species"] for s in species_stats[:8]}
    pool_hl = [s for s in species_stats if s["species"] not in common_set]
    ordered = sorted(pool_hl, key=lambda x: (x["days"], x["first_seen"] or "9999"))
    by_month = defaultdict(list)
    for s in ordered:
        key = int(s["first_seen"][5:7]) if s["first_seen"] and len(s["first_seen"]) >= 7 else 0
        by_month[key].append(s)
    highlights, seen_names = [], set()
    months = sorted(by_month)
    while len(highlights) < 10 and any(by_month[m] for m in months):
        for m in months:
            if not by_month[m]:
                continue
            s = by_month[m].pop(0)
            if s["species"] in seen_names:
                continue
            seen_names.add(s["species"])
            highlights.append({
                "species": s["species"],
                "name_zh": s.get("name_zh"),
                "name_en": s.get("name_en"),
                "first_seen": s["first_seen"],
                "days": s["days"],
                "family": s["family"],
            })
            if len(highlights) >= 10:
                break

    span_days = None
    if dates:
        d0 = dt.date.fromisoformat(dates[0])
        d1 = dt.date.fromisoformat(dates[-1])
        span_days = (d1 - d0).days + 1

    # 亚种 / 形态型 / 复合种：eBird 会把它们单列成独立条目（如
    # "Graylag Goose (Domestic type)"、"Vega/Mongolian Gull"、"Little Swift (House)"）。
    # 它们不计入鸟种数（见上面的剔除逻辑），这一屏只作交代：今年还额外见过这些条目。
    subs, group_n, unverified_n, junk_n = [], 0, 0, 0
    for st in excluded_stats:
        kind = _kind[st["species"]]
        if kind == "subspecies":
            subs.append(st)
        elif kind == "group":
            group_n += 1
        elif kind == "unverified":
            unverified_n += 1
        elif kind == "junk":
            junk_n += 1

    subspecies = {
        "count": len(subs),
        "observations": sum(st["occurrences"] for st in subs),
        "groups": group_n,
        "unverified": unverified_n,
        "junk": junk_n,
        "excluded_total": len(excluded_stats),
        "items": [
            {
                "species": st["species"],
                "name_zh": st.get("name_zh"),
                "name_en": st.get("name_en"),
                "latin": st.get("scientific"),
                "sub_zh": ssp_label(st.get("scientific")),
                "first_seen": st["first_seen"],
                "days": st["days"],
            }
            for st in sorted(subs, key=lambda x: (x["first_seen"] or "9999", x["species"]))
        ][:16],
    }

    # ---- 全局首见日期：判断「今年加新」必须基于全量数据 ----
    global_first = {}
    for o in observations:
        d = o.get("date")
        if d:
            cur = global_first.get(o["species"])
            if cur is None or d < cur:
                global_first[o["species"]] = d
    history_years = sorted({d[:4] for d in global_first.values()})
    multi_year = len(history_years) > 1

    new_species = None
    new_note = None
    # 加新同样只按种级算：species_stats 已剔除亚种/形态型/复合种，
    # 直接用全量的 global_first 会把它们算成"新鸟种"，和鸟种数对不上
    new_dates = [global_first.get(st["species"]) for st in species_stats
                 if (global_first.get(st["species"]) or "").startswith(str(year))]
    if year:
        if multi_year:
            new_species = len(new_dates)
        else:
            new_note = "数据仅含单年，无法判断加新"

    best_new_day = None
    if multi_year and year and new_dates:
        daily_new = Counter(new_dates)
        if daily_new:
            d0, n0 = daily_new.most_common(1)[0]
            best_new_day = {"date": d0, "species": n0}

    # 今年加新的名单（按首次日期排序）
    # 家养型、杂交、复合种不是独立鸟种，进"加新"名单会虚增，一律剔除
    new_species_list = []
    junk_new = 0
    if new_species:
        picks = [
            x for x in species_stats
            if (global_first.get(x["species"]) or "").startswith(str(year))
        ]
        picks.sort(key=lambda x: (global_first.get(x["species"]) or "", x["species"]))
        fresh = []
        for p in picks:
            if classify_taxon(p["species"], p.get("scientific")) in ("junk", "group"):
                junk_new += 1
                continue
            fresh.append({
                "species": p["species"],
                "name_zh": p.get("name_zh"),
                "name_en": p.get("name_en"),
                "first_seen": global_first.get(p["species"]),
            })
        new_species_list = fresh
        if junk_new:
            new_species = len(fresh)
            warnings.append(f"已从加新名单剔除 {junk_new} 个家养型/杂交/复合种条目")

    # ---- 见过最多次的鸟（同一天/同一 checklist 只算一次）----
    freq = Counter()
    seen_pair = set()
    for o in pool:
        key = (o["species"], o["checklist"] or o["date"])
        if key in seen_pair:
            continue
        seen_pair.add(key)
        freq[o["species"]] += 1
    most_frequent = []
    if freq and granularity != "species-list":
        for sp_name, cnt in freq.most_common(5):
            stat = next((x for x in species_stats if x["species"] == sp_name), None)
            most_frequent.append({
                "species": sp_name,
                "name_zh": stat.get("name_zh") if stat else None,
                "name_en": stat.get("name_en") if stat else None,
                "count": cnt,
            })

    # ---- 最早的时刻：必须按 checklist 去重 ----
    # 一天里的几十条记录共用同一个开始时间，直接对观测行取最小值会把"18 次早起"
    # 算成"101 次"。这里先归到每一次出门，再取最小。
    def trip_key(o):
        return _trip(o)

    trip_time = {}
    for o in pool:
        if not o.get("time"):
            continue
        k = trip_key(o)
        if k not in trip_time or o["time"] < trip_time[k]:
            trip_time[k] = o["time"]
    earliest_time = min(trip_time.values()) if trip_time else None
    early_trips = sum(1 for t in trip_time.values() if t < "07:00")
    night_trips = sum(1 for t in trip_time.values() if t < "04:00")
    earliest_trip = None
    if earliest_time:
        rec = next((o for o in pool if o.get("time") == earliest_time), None)
        if rec:
            earliest_trip = {
                "time": earliest_time,
                "date": rec.get("date"),
                "location": rec.get("location"),
                # 00:00–03:59 属于夜观，不是"早起"，文案必须区分
                "is_night": earliest_time < "04:00",
            }

    # ---- 全年累计时长 / 里程（同一 checklist 只算一次）----
    def _sum_by_checklist(field):
        acc = {}
        for o in pool:
            if field == "duration" and o.get(field) and _is_multiday(o[field]):
                continue
            if o.get(field):
                k = _trip(o)
                acc[k] = max(acc.get(k, 0), o[field])
        return sum(acc.values()) if acc else None

    total_minutes = _sum_by_checklist("duration")
    total_km = _sum_by_checklist("distance")

    # ---- 省份 ----
    prov_counter = Counter()
    prov_species = defaultdict(set)
    prov_trips = defaultdict(set)
    for o in pool:
        p = _cn_province(o.get("province"))
        if p:
            prov_counter[p] += 1
            prov_trips[p].add(_trip(o))
    for o in pool_sp:
        p = _cn_province(o.get("province"))
        if p:
            prov_species[p].add(o["species"])
    provinces = [k for k, _ in prov_counter.most_common()]
    province_species = {
        p: len(prov_species[p]) for p in sorted(prov_species, key=lambda x: -len(prov_species[x]))
    }
    province_records = {p: len(prov_trips[p]) for p in prov_trips}

    # ---- 按国家统计（世界地图用，含中国本身）----
    country_species = defaultdict(set)
    country_trips = defaultdict(set)
    for o in pool:
        iso = o.get("country")
        if not iso:
            continue
        country_trips[iso].add(trip_key(o))
    for o in pool_sp:
        iso = o.get("country")
        if not iso:
            continue
        country_species[iso].add(o["species"])
    country_stats = {
        iso: {"species": len(sp), "trips": len(country_trips[iso])}
        for iso, sp in country_species.items()
    }

    # ---- 境外国家 ----
    abroad_counter = Counter()
    for o in pool:
        country = _abroad_country(o.get("province"))
        if country:
            abroad_counter[country] += 1
    abroad = [k for k, _ in abroad_counter.most_common()]

    # ---- 四至（只输出地名，不输出坐标）----
    geo = [o for o in pool if o.get("lat") and o.get("lng")]
    extent = None
    if geo:
        picks = {
            "north": max(geo, key=lambda o: o["lat"]),
            "south": min(geo, key=lambda o: o["lat"]),
            "east": max(geo, key=lambda o: o["lng"]),
            "west": min(geo, key=lambda o: o["lng"]),
        }
        extent = {k: {"location": v.get("location"), "date": v.get("date")} for k, v in picks.items()}

    active_months = [m for m in monthly if m["species"]]
    peak_month = max(active_months, key=lambda m: m["species"]) if active_months else None
    low_month = min(active_months, key=lambda m: m["species"]) if active_months else None

    # 数据截止：12 月空柱不是"没出门"，而是"还没到"，必须能一眼看出来
    data_cutoff = None
    if dates:
        last = dates[-1]
        partial = bool(year) and last < f"{year}-12-31"
        data_cutoff = {"last": last, "partial": partial}

    # 国家重点保护鸟类（用户见过的）
    protected_seen = [s for s in species_stats if s.get("protection")]
    protected = {
        "total": len(protected_seen),
        "level1": [
            {
                "species": s["species"],
                "name_zh": s.get("name_zh"),
                "name_en": s.get("name_en"),
                "first_seen": s.get("first_seen"),
                "days": s["days"],
            }
            for s in protected_seen if s["protection"] == "一级"
        ],
        "level2": [
            {
                "species": s["species"],
                "name_zh": s.get("name_zh"),
                "name_en": s.get("name_en"),
                "first_seen": s.get("first_seen"),
                "days": s["days"],
            }
            for s in protected_seen if s["protection"] == "二级"
        ],
    }

    order_set = {(o["order"] or _infer_order(o["family"])) for o in pool}
    order_count = len({x for x in order_set if x})
    family_count = len({o["family"] for o in pool if o["family"]})

    # ---- base 地与外地对比（仅当用户主动告知 base 时才有） ----
    base_prov = province_short(meta.get("base_province")) if meta.get("base_province") else None
    base_city = (meta.get("base_city") or "").strip() or None
    base_compare = None
    if base_prov and base_prov in provinces:
        def _side(items):
            if not items:
                return {"trips": 0, "species": 0, "days": 0, "hours": None}
            mins = {}
            for o in items:
                if o.get("duration"):
                    k = trip_key(o)
                    mins[k] = max(mins.get(k, 0), o["duration"])
            return {
                "trips": len({trip_key(o) for o in items}),
                "species": len({o["species"] for o in items}),
                "days": len({o["date"] for o in items if o.get("date")}),
                "hours": round(sum(mins.values()) / 60, 1) if mins else None,
            }

        home, away = [], []
        for o in pool:
            p = province_short(o.get("province"))
            at_home = p == base_prov
            if at_home and base_city and o.get("city"):
                city = str(o["city"]).strip()
                at_home = base_city in city or city.startswith(base_city)
            (home if at_home else away).append(o)

        # 最远的一次：有坐标用真实直线距离，没坐标退回省级中心点估算
        center = _PROV_CENTROID.get(base_prov)
        far_trip = None
        if center:
            best = None
            for o in away or pool:
                p = province_short(o.get("province"))
                if o.get("lat") and o.get("lng"):
                    km = haversine(center[0], center[1], o["lat"], o["lng"])
                    precise = True
                elif p in _PROV_CENTROID:
                    c2 = _PROV_CENTROID[p]
                    km = haversine(center[0], center[1], c2[0], c2[1])
                    precise = False
                else:
                    continue
                if best is None or km > best["km"]:
                    best = {
                        "km": round(km),
                        "location": o.get("location"),
                        "province": p,
                        "date": o.get("date"),
                        "precise": precise,
                    }
            far_trip = best

        base_compare = {
            "province": base_prov,
            "city": base_city,
            "home": _side(home),
            "away": _side(away),
            "away_provinces": [p for p in provinces if p != base_prov],
            "farthest": far_trip,
        }

    capabilities = {
        "has_location": bool(locations),
        "has_coordinates": any(o["lat"] for o in pool),
        "has_duration": any(o["duration"] for o in pool),
        "has_distance": any(o["distance"] for o in pool),
        "has_observers": any(o["observers"] for o in pool),
        "has_order": any(o["order"] for o in pool),
        "has_family": any(o["family"] for o in pool),
        "has_checklist": any(o["checklist"] for o in pool),
        "has_count": any(o["count"] for o in pool) or any(o["presence_only"] for o in pool),
        "has_subspecies": bool(subs),
        "has_protected": bool(protected_seen),
        "has_new_species": new_species is not None,
        "has_effort_total": total_minutes is not None or total_km is not None,
        "has_time_of_day": earliest_time is not None,
        "has_province": bool(provinces),
        "has_country": len(country_stats) > 1,
        "has_extent": extent is not None,
        "has_frequency": most_frequent is not None,
        "granularity": granularity,
    }

    return {
        "meta": meta,
        "totals": {
            "species": len(species_stats),
            "records": records,
            "records_basis": records_basis,
            "observations": len(pool),
            "date_points": date_points,
            "once_only_species": len(once_only),
            "order_count": len({st["order"] for st in species_stats if st.get("order")}),
            "family_count": len({st["family"] for st in species_stats if st.get("family")}),
        },
        "range": {
            "first": dates[0] if dates else None,
            "last": dates[-1] if dates else None,
            "span_days": span_days,
            "active_days": len(dates),
        },
        "first_bird": {
            "species": first_rec["species"],
            "name_zh": first_rec.get("name_zh"),
            "name_en": first_rec.get("name_en"),
            "date": first_rec["date"],
            "location": first_rec["location"],
            "family": first_rec["family"],
        } if first_rec else None,
        "last_bird": {
            "species": last_rec["species"],
            "name_zh": last_rec.get("name_zh"),
            "name_en": last_rec.get("name_en"),
            "date": last_rec["date"],
            "location": last_rec["location"],
        } if last_rec else None,
        "monthly": monthly,
        "best_day": {"date": best_day, "species": best_day_n} if best_day else None,
        "locations": locations[:20],
        "location_count": len(locations),
        "top_species": species_stats[:12],
        "once_only": [
            {
                "species": s["species"],
                "name_zh": s.get("name_zh"),
                "name_en": s.get("name_en"),
                "date": s["first_seen"],
                "family": s["family"],
            }
            for s in once_only
        ][:30],
        "orders": dist("order")[:10],
        "families": dist("family")[:10],
        "intensity": {
            "longest_trip": {"duration_min": longest["duration"], "date": longest["date"], "location": longest["location"], "species": longest["species"]} if longest else None,
            "farthest": {"distance_km": farthest["distance"], "date": farthest["date"], "location": farthest["location"]} if farthest else None,
            "max_observers": max_observers,
        },
        "new_species": new_species,
        "new_species_note": new_note,
        "new_species_list": new_species_list,
        "best_new_day": best_new_day,
        "most_frequent": most_frequent,
        "earliest_time": earliest_time,
        "early_trips": early_trips,
        "night_trips": night_trips,
        "earliest_trip": earliest_trip,
        "effort_total": {
            "hours": round(total_minutes / 60, 1) if total_minutes else None,
            "km": round(total_km, 1) if total_km else None,
        },
        "provinces": provinces,
        "province_species": province_species,
        "country_species": {k: v["species"] for k, v in country_stats.items()},
        "country_trips": {k: v["trips"] for k, v in country_stats.items()},
        "province_records": province_records,
        "base_compare": base_compare,
        "data_cutoff": data_cutoff,
        "abroad": abroad,
        "extent": extent,
        "history_years": history_years,
        "multi_year": multi_year,
        "peak_month": peak_month,
        "low_month": low_month,
        "capabilities": capabilities,
        "highlight_species": highlights,
        "subspecies": subspecies,
        "protected": protected,
        "warnings": warnings,
    }


_ORDER_BY_FAMILY = {
    "鸭科": "雁形目", "雉科": "鸡形目", "䴙䴘科": "䴙䴘目", "秧鸡科": "鹤形目",
    "鸠鸽科": "鸽形目", "杜鹃科": "鹃形目", "雨燕科": "雨燕目", "佛法僧科": "佛法僧目",
    "戴胜科": "犀鸟目", "啄木鸟科": "啄木鸟目", "隼科": "隼形目", "鹰科": "鹰形目",
    "鸱鸮科": "鸮形目", "翠鸟科": "佛法僧目", "鹭科": "鹈形目", "鹬科": "鸻形目",
    "鸥科": "鸻形目", "燕科": "雀形目", "鹡鸰科": "雀形目", "鹎科": "雀形目",
    "鸦科": "雀形目", "鸫科": "雀形目", "鹟科": "雀形目", "莺科": "雀形目",
    "噪鹛科": "雀形目", "莺鹛科": "雀形目", "绣眼鸟科": "雀形目", "山雀科": "雀形目",
}


_CN_PROVINCE = {
    "CN-11": "北京", "CN-12": "天津", "CN-13": "河北", "CN-14": "山西", "CN-15": "内蒙古",
    "CN-21": "辽宁", "CN-22": "吉林", "CN-23": "黑龙江", "CN-31": "上海", "CN-32": "江苏",
    "CN-33": "浙江", "CN-34": "安徽", "CN-35": "福建", "CN-36": "江西", "CN-37": "山东",
    "CN-41": "河南", "CN-42": "湖北", "CN-43": "湖南", "CN-44": "广东", "CN-45": "广西",
    "CN-46": "海南", "CN-50": "重庆", "CN-51": "四川", "CN-52": "贵州", "CN-53": "云南",
    "CN-54": "西藏", "CN-61": "陕西", "CN-62": "甘肃", "CN-63": "青海", "CN-64": "宁夏",
    "CN-65": "新疆", "CN-71": "台湾", "CN-91": "香港", "CN-92": "澳门",
    # ISO 3166-2:CN 字母代码（部分 eBird 导出用这种写法）
    "CN-BJ": "北京", "CN-TJ": "天津", "CN-HE": "河北", "CN-SX": "山西", "CN-NM": "内蒙古",
    "CN-LN": "辽宁", "CN-JL": "吉林", "CN-HL": "黑龙江", "CN-SH": "上海", "CN-JS": "江苏",
    "CN-ZJ": "浙江", "CN-AH": "安徽", "CN-FJ": "福建", "CN-JX": "江西", "CN-SD": "山东",
    "CN-HA": "河南", "CN-HB": "湖北", "CN-HN": "湖南", "CN-GD": "广东", "CN-GX": "广西",
    "CN-HI": "海南", "CN-CQ": "重庆", "CN-SC": "四川", "CN-GZ": "贵州", "CN-YN": "云南",
    "CN-XZ": "西藏", "CN-SN": "陕西", "CN-GS": "甘肃", "CN-QH": "青海", "CN-NX": "宁夏",
    "CN-XJ": "新疆", "CN-TW": "台湾", "CN-HK": "香港", "CN-MO": "澳门",
}


_COUNTRY = {
    "GE": "格鲁吉亚", "AM": "亚美尼亚", "TR": "土耳其", "JP": "日本", "TH": "泰国",
    "MY": "马来西亚", "SG": "新加坡", "AU": "澳大利亚", "US": "美国", "GB": "英国",
    "FR": "法国", "DE": "德国", "RU": "俄罗斯", "MN": "蒙古", "NP": "尼泊尔",
    "IN": "印度", "VN": "越南", "KH": "柬埔寨", "ID": "印度尼西亚", "PH": "菲律宾",
    "KR": "韩国", "NZ": "新西兰", "CA": "加拿大", "ES": "西班牙", "IT": "意大利",
    "NL": "荷兰", "SE": "瑞典", "NO": "挪威", "FI": "芬兰", "KE": "肯尼亚",
    "ZA": "南非", "BR": "巴西", "MX": "墨西哥", "AE": "阿联酋", "IL": "以色列",
    "EG": "埃及", "KZ": "哈萨克斯坦", "PK": "巴基斯坦", "BD": "孟加拉国", "LK": "斯里兰卡",
}


def _country_name(code):
    return _COUNTRY.get(str(code).upper(), str(code))


def _cn_province(value):
    """只把中国境内的记录算进省级统计。AU-VIC / ID-NU 这类不算省。

    港澳台同样是中国省级行政区：eBird 用 HK / MO / TW 作顶级代码，
    这些记录要进省级热力图，也计入中国总数。
    """
    c = str(value or "").strip()
    if not c:
        return None
    m = re.match(r"^([A-Za-z]{2})-", c)
    if m:
        code = m.group(1).upper()
        if code in _CN_SPECIAL_REGIONS:      # TW-TPE / HK-xxx / MO
            return _CN_SPECIAL_REGIONS[code]
        if code == "CN":
            return province_short(c)
        return None                          # 其他国家的 ISO 区划码
    if c.upper() in _CN_SPECIAL_REGIONS:      # 裸写的 HK / MO / TW
        return _CN_SPECIAL_REGIONS[c.upper()]
    return province_short(c) if re.search(r"[\u4e00-\u9fff]", c) else None


def _country_code(value):
    """'CN-11'->'CN'，'TW-TPE'->'CN'，'AU-VIC'->'AU'，'海南省'->'CN'，认不出返回 None。"""
    c = str(value or "").strip()
    if not c:
        return None
    m = re.match(r"^([A-Za-z]{2})-", c)
    if m:
        code = m.group(1).upper()
        return "CN" if code in _CN_SPECIAL_REGIONS else code
    if c.upper() in _CN_SPECIAL_REGIONS:
        return "CN"
    if re.search(r"[\u4e00-\u9fff]", c):
        return "CN"
    return None


def _abroad_country(value):
    """返回境外国家名；中国境内（含港澳台）或无法判定时返回 None。"""
    c = str(value or "").strip()
    if not c:
        return None
    m = re.match(r"^([A-Za-z]{2})-", c)
    if not m:
        return None                            # 中文省名，不是境外
    code = m.group(1).upper()
    if code == "CN" or code in _CN_SPECIAL_REGIONS:
        return None
    return _country_name(code)


def _province_name(code):
    if not code:
        return None
    c = str(code).strip()
    return _CN_PROVINCE.get(c.upper(), c if not c.upper().startswith("CN-") else None)


# 港澳台：eBird 用 HK / MO / TW 当顶级代码，但按中国省级行政区处理
_CN_SPECIAL_REGIONS = {"HK": "香港", "MO": "澳门", "TW": "台湾"}


def province_short(name):
    """'广西壮族自治区' / 'CN-45' / '广西' 统一成 '广西'。

    地图只用简称匹配（china-map.json 的键是全称），展示也用简称，
    否则同一份数据里会同时出现"广东"和"广东省"两种写法。
    """
    if not name:
        return None
    s = str(name).strip()
    s = _CN_PROVINCE.get(s.upper(), s)
    s = re.sub(r"(省|市|自治区|特别行政区)$", "", s)
    s = re.sub(r"(壮族|回族|维吾尔|藏族)", "", s)
    return s.strip() or None


# 省级行政中心坐标：用户没给 base 坐标时，用它算"最远去了哪"的直线距离
_PROV_CENTROID = {
    "北京": (39.90, 116.40), "天津": (39.13, 117.20), "河北": (38.04, 114.50),
    "山西": (37.87, 112.55), "内蒙古": (40.82, 111.75), "辽宁": (41.81, 123.43),
    "吉林": (43.90, 125.32), "黑龙江": (45.80, 126.53), "上海": (31.23, 121.47),
    "江苏": (32.06, 118.80), "浙江": (30.27, 120.15), "安徽": (31.86, 117.28),
    "福建": (26.07, 119.30), "江西": (28.68, 115.89), "山东": (36.65, 117.02),
    "河南": (34.76, 113.65), "湖北": (30.59, 114.30), "湖南": (28.19, 112.98),
    "广东": (23.13, 113.26), "广西": (22.82, 108.32), "海南": (20.02, 110.35),
    "重庆": (29.56, 106.55), "四川": (30.66, 104.07), "贵州": (26.58, 106.71),
    "云南": (25.04, 102.71), "西藏": (29.65, 91.13), "陕西": (34.34, 108.94),
    "甘肃": (36.06, 103.83), "青海": (36.62, 101.78), "宁夏": (38.47, 106.28),
    "新疆": (43.79, 87.62), "台湾": (25.03, 121.57), "香港": (22.32, 114.17),
    "澳门": (22.20, 113.54),
}


def haversine(lat1, lng1, lat2, lng2):
    """两点球面距离（公里）。报告只输出距离与地名，不输出坐标。"""
    import math
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(min(1.0, math.sqrt(a)))


def _infer_order(family):
    if not family:
        return None
    return _ORDER_BY_FAMILY.get(str(family).strip())


# --------------------------------------------------------------------------
# 主流程
# --------------------------------------------------------------------------

# 缺列时的口头提示。原则：报告里不体现缺了什么，但对话里要告诉用户"补上能多出什么"。
MISSING_HINTS = {
    "checklist": "没有报告编号/Submission ID，观鸟次数只能按「日期+地点」估算",
    "location": "没有地点列，鸟点排行与最爱去的鸟点会整屏跳过",
    "province": "没有省份列，中国地图那一页出不来",
    "lat": "没有经纬度，四至与「最远去了哪」只能按省级中心点估算",
    "duration": "没有时长列，全年在野外多少小时算不出来",
    "distance": "没有里程列，「最废腿的一次」算不出来",
    "time": "没有开始时间列，最早起床/夜观相关模块会跳过",
    "count": "没有数量列，只能按「有记录」统计，出不了个体数",
    "scientific": "没有学名列，中文名只能按英文名或中文名匹配",
}

# 缺了会明显损失模块的字段（其余字段缺了不影响成稿）
_IMPORTANT_FIELDS = ("checklist", "location", "province", "lat", "duration", "distance", "time")


def analyze(path, source="auto", year=None, base_province=None, base_city=None):
    rows, sheet_name, kind = read_table_file(path)
    if not rows:
        raise SystemExit(f"未能从文件中读出任何行：{path}")

    header_idx, hits = detect_header(rows)
    header_row = rows[header_idx] if header_idx < len(rows) else []
    guessed, basis = guess_source(header_row, sheet_name or "")

    resolved = guessed if source == "auto" else source
    warnings = []
    if source == "auto" and guessed == "unknown":
        resolved = "ebird" if kind == "text" else "birdreport"
        warnings.append(f"无法自动判定来源（{basis}），按 {resolved} 处理；如不符请显式指定 --source")
    elif source != "auto" and guessed not in ("unknown", source):
        warnings.append(f"你指定来源为 {source}，但表头更像 {guessed}（{basis}）")

    mapping, unmapped = map_columns(header_row)
    if "species" not in mapping:
        raise SystemExit(
            "没有识别到鸟种名称列。表头为：" + " | ".join(str(c) for c in header_row if c)
        )
    if "date" not in mapping and "start" not in mapping and "interval" not in mapping:
        warnings.append("没有识别到日期列，时间维度相关统计将为空")

    observations = normalize_rows(rows, header_idx, mapping, resolved, warnings)

    # 补双语鸟名（中文名缺失时留空，由渲染端只显示英文）
    for o in observations:
        zh, en = lookup_name(o.get("scientific"), o.get("english"), o["species"])
        o["name_zh"] = zh
        o["name_en"] = en
        o["protection"] = protection_level(o.get("scientific"), zh, o["species"])
        # 记录中心「报告记录导出」自带保护等级，比反查名录更准
        pf = (o.get("protection_file") or "").strip()
        if pf in ("一级", "二级"):
            o["protection"] = pf

    # 判定数据粒度：鸟种清单 / 按 checklist / 按明细
    hdr_norm = {_norm_header(c) for c in header_row if c}
    if any(k in h for h in hdr_norm for k in ("首次记录日期", "记录次数", "郑四")):
        granularity = "species-list"
    elif any(o["checklist"] for o in observations):
        granularity = "checklist"
    elif any(o["location"] for o in observations) and any(o["date"] for o in observations):
        granularity = "detail"
    else:
        granularity = "unknown"

    # 缺列只影响能出哪些屏，不影响出稿：这里记下来，交给对话去提示用户
    # interval 列（观测时间区间）已经同时提供日期、时刻与时长，不算缺
    has_time_source = "interval" in mapping or "start" in mapping
    missing = [
        f for f in _IMPORTANT_FIELDS
        if f not in mapping and not (has_time_source and f in ("duration", "time"))
    ]
    suggestions = [MISSING_HINTS[f] for f in missing if f in MISSING_HINTS]
    if base_province and not ({"city", "county"} & set(mapping)):
        suggestions.append("数据里没有市/县列，base 对比只能做到省级")

    meta = {
        "file": os.path.basename(path),
        # 不写绝对路径：summary.json 常被随手转发，绝对路径会带出本机用户名与目录结构。
        # 需要定位原文件时用 --dump 或直接看命令行。
        "container": kind,
        "sheet": sheet_name,
        "source": resolved,
        "source_basis": basis,
        "granularity": granularity,
        "header_row": header_idx + 1,
        "data_rows": len(observations),
        "year": year,
        "base_province": base_province,
        "base_city": base_city,
        "missing_fields": missing,
        "suggestions": suggestions,
        "columns": {k: str(header_row[v]).strip() for k, v in mapping.items() if v < len(header_row)},
        "unmapped_columns": unmapped,
        "generated_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "warnings": warnings,
    }
    summary = build_summary(observations, resolved, meta)
    return summary, observations


def main(argv=None):
    ap = argparse.ArgumentParser(description="观鸟记录解析器（零依赖）")
    ap.add_argument("input", help="xlsx / csv / tsv 文件路径")
    ap.add_argument("--source", choices=["auto", "birdreport", "ebird"], default="auto")
    ap.add_argument("--year", type=int, default=None, help="只统计该自然年")
    ap.add_argument("--nickname", default=None, help="封面昵称（用户自愿提供，不给就用「我的」）")
    ap.add_argument("--base-province", default=None, help="鸟友常驻地省份（用户自愿提供，用于 base 对比页）")
    ap.add_argument("--base-city", default=None, help="常驻地城市（可选，能细分到市级）")
    ap.add_argument("--out", default=None, help="summary.json 输出路径")
    ap.add_argument("--dump", default=None, help="逐条记录输出路径（可选）")
    ap.add_argument("--quiet", action="store_true", help="不打印摘要")
    ap.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}")
    args = ap.parse_args(argv)

    summary, observations = analyze(args.input, args.source, args.year,
                                    args.base_province, args.base_city)
    if args.nickname:
        summary["meta"]["nickname"] = args.nickname.strip()

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(summary, f, ensure_ascii=False, indent=2)
    if args.dump:
        with open(args.dump, "w", encoding="utf-8") as f:
            json.dump(observations, f, ensure_ascii=False, indent=2)

    if not args.quiet:
        t = summary.get("totals", {})
        r = summary.get("range", {})
        print(f"来源：{summary['meta']['source']}（{summary['meta']['source_basis']}）")
        print(f"表头行：{summary['meta']['header_row']}｜数据行：{summary['meta']['data_rows']}")
        rec_txt = f"{t['records']} 次" if t.get("records") is not None else "不可推算"
        print(f"鸟种 {t.get('species', 0)} 种｜记录 {rec_txt}（{t.get('records_basis','')}）｜观测条目 {t.get('observations', 0)}")
        if r.get("first"):
            # 鸟种清单（一鸟一行、日期为首见）推不出出门次数，措辞只能是「覆盖 N 天」，
            # 不能说「实际出门 N 天」，否则 Agent 会照抄进报告（SKILL.md 硬规则 5）。
            if summary["meta"].get("granularity") == "species-list":
                print(f"时间跨度：{r['first']} → {r['last']}（{r['span_days']} 天，覆盖 {r['active_days']} 个记录日期）")
            else:
                print(f"时间跨度：{r['first']} → {r['last']}（{r['span_days']} 天，实际出门 {r['active_days']} 天）")
        caps = summary.get("capabilities", {})
        print("可用维度：" + "、".join(k.replace("has_", "") for k, v in caps.items() if v is True))
        # 缺列提示只在这里说，报告里不写
        for s in summary["meta"].get("suggestions", []):
            print(f"💡 可以补：{s}")
        for w in summary.get("warnings", []):
            print(f"⚠️  {w}")
        if args.out:
            print(f"已写入：{args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
