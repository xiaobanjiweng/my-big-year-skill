# 架构与数据契约

给要改代码的人看的。产品口径不在这里，在 `references/questions.md`。

## 一条直线

```
原始表格 (xlsx/csv/tsv)
    │
    │  scripts/birdreport.py      识别来源 → 列映射 → 规范化 → 统计 → 缺列提示
    ▼
summary.json  (纯数据，不含 HTML)
    │
    │  scripts/render.py          只排版，不筛数据、不改口径
    ▼
my_big_year_<年>_<来源>.html  (单文件，内联 CSS 与 SVG)
    │
    │  scripts/make_gallery.py    逐屏截图（需要本机 Chrome/Edge）
    ▼
01.png … NN.png + 图集.html + 总览.png
```

三段之间只通过 `summary.json` 通信。想加一屏，正常做法是**先在解析端算出字段**，
再在渲染端读它——而不是在渲染函数里拿着原始记录现算。

## 模块职责

| 文件 | 负责 | 不负责 |
| --- | --- | --- |
| `scripts/birdreport.py` | 读表、认列、解析日期时间、双语名与保护级别、全部统计口径 | 任何 HTML |
| `scripts/render.py` | 每屏一个函数、CSS 内联、地图 SVG、年份一致性校验 | 筛数据、改口径 |
| `scripts/make_gallery.py` | 拆屏、无头截图、裁切、图集页与总览图 | 生成报告 |
| `scripts/make_cover.py` | 技能封面图（纯文字） | 参与报告渲染 |
| `scripts/_version.py` | 版本号唯一来源 | — |
| `assets/` | 数据与样式（名录、保护级别、底图、CSS） | 逻辑 |
| `tools/` | 构建期与 CI 的验收脚本 | 不进发行包 |

## `summary.json` 契约

渲染端只认这些键。改字段名等于改接口，必须同步 `render.py`、`references/questions.md`
与 `tests/`。

```
meta          file / container / sheet / source / source_basis / granularity / header_row
              data_rows / year / base_province / base_city / nickname
              missing_fields / suggestions / columns / unmapped_columns / generated_at / warnings
totals        species / records(null=不可推算) / records_basis / observations
              date_points / once_only_species / order_count / family_count
range         first / last / span_days / active_days
monthly[]     month / species / visits(0=不可推算)
locations[]   name / visits / species
capabilities  has_* 布尔量 + granularity
```

其余字段（`intensity`、`base_compare`、`protected`、`subspecies`、`new_species` …）
按需生成，缺就整屏不出。完整清单见 `references/questions.md` 第六节。

## 三条必须守住的不变量

**1. 种级集合与出行次数用不同的池子。**
`totals.species`、`monthly[].species`、`province_species`、`country_species`、`locations[].species`
全部来自「只含种级条目」的集合；`totals.records`、`province_records`、`monthly[].visits`
来自全量记录。混用会让「封面 28 种、地图 31 种」这种 bug 重现（2.2.0 修的就是它）。

**2. 筛选只发生在解析端。**
`birdreport.py --year` 决定数据范围；`render.py --year` 只决定封面与文件名写哪一年。
`render.check_year()` 会拦住「多年数据标成一年」，别绕过它。

**3. 报告里不出现坐标。**
`scientific`、`lat`、`lng` 都可以在 `summary.json` 里（供调试与计算），但渲染端不得输出。
`tests/test_render.py` 用正则扫产物，加了新的坐标类字段记得同步这条断言。

## 增加一种数据来源

1. `map_columns()` 加列同义词，`guess_source()` 加特征字段
2. `normalize_rows()` 里处理该平台特有的脏值（`Count=X`、`记录日期=-`、区间时间）
3. 在 `examples/` 放一份**合成**样例，命名 `demo_<来源>.csv`
4. `tests/test_parser.py` 加断言：来源判定、粒度、次数口径
5. `references/data-formats.md` 补一节，`README.md` 的支持表格加一行

## 增加一屏

1. `birdreport.py` 算出字段（没有数据就给 `None`，不要给 0 或估计值）
2. `render.py` 写 `render_xxx(s)`，无数据时 `return None`
3. 注册到 `build_html()` 的渲染列表里
4. `references/questions.md` 的「屏与数据依赖」表加一行
5. 卡在 430×574 里验证：`make_gallery.py` 导出一张 01.png 看看有没有溢出
