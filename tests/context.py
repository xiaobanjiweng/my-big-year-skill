# -*- coding: utf-8 -*-
"""测试公共设施：把 scripts/ 与 tools/ 入栈，提供临时目录与 xlsx 构造器。

测试全部用标准库 unittest，不引 pytest —— 与「零依赖」的承诺保持一致：
`python3 -m unittest discover -s tests` 在任意一台装了 Python 3.9+ 的机器上都该跑得通。
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SCRIPTS = os.path.join(ROOT, "scripts")
TOOLS = os.path.join(ROOT, "tools")
EXAMPLES = os.path.join(ROOT, "examples")

for p in (SCRIPTS, TOOLS):
    if p not in sys.path:
        sys.path.insert(0, p)


class TempDirCase(unittest.TestCase):
    """每个用例一个临时目录，用完即删，不往仓库里写东西。"""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def path(self, *parts):
        return os.path.join(self.tmp, *parts)


def write_min_xlsx(path, rows, date_style_cols=()):
    """手搓一个最小 xlsx：验证 XlsxReader 不依赖 openpyxl，并且真的认日期样式。

    rows 里的值：str 走 inlineStr，int/float 走数值；date_style_cols 里的列下标
    会套用 numFmtId=14（日期），值按 Excel 序列号写入（真实导出的起止时间两列都是日期样式）。
    """
    def col(i):
        s = ""
        i += 1
        while i:
            i, r = divmod(i - 1, 26)
            s = chr(65 + r) + s
        return s

    sheet_rows = []
    for r, row in enumerate(rows, 1):
        cells = []
        for c, v in enumerate(row):
            ref = f"{col(c)}{r}"
            if v is None:
                continue
            if isinstance(v, str):
                cells.append(f'<c r="{ref}" t="inlineStr"><is><t>{v}</t></is></c>')
            else:
                style = ' s="1"' if c in date_style_cols else ""
                cells.append(f'<c r="{ref}"{style}><v>{v}</v></c>')
        sheet_rows.append(f'<row r="{r}">{"".join(cells)}</row>')

    ns = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    sheet = f'<?xml version="1.0"?><worksheet {ns}><sheetData>{"".join(sheet_rows)}</sheetData></worksheet>'
    workbook = (
        f'<?xml version="1.0"?><workbook {ns} '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<sheets><sheet name="Sheet1" sheetId="1" r:id="rId1"/></sheets></workbook>'
    )
    rels = (
        '<?xml version="1.0"?><Relationships '
        'xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" '
        'Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" '
        'Target="worksheets/sheet1.xml"/></Relationships>'
    )
    styles = (
        f'<?xml version="1.0"?><styleSheet {ns}>'
        '<cellXfs count="2"><xf numFmtId="0"/><xf numFmtId="14"/></cellXfs>'
        '</styleSheet>'
    )
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/_rels/workbook.xml.rels", rels)
        zf.writestr("xl/worksheets/sheet1.xml", sheet)
        zf.writestr("xl/styles.xml", styles)
