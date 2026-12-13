# 贡献指南

这个项目有两条底线，改动前请先确认自己不会踩到：

1. **零依赖。** 运行时不装任何第三方包，不用 pandas、openpyxl、requests。数据资产是预转好的 JSON。
2. **数据不出本机。** 不联网、不上传、不把用户记录写进日志或示例。

## 先跑起来

```bash
git clone https://github.com/xiaobanjiweng/my-big-year-skill.git
cd my-big-year

# 三份合成示例，几十毫秒出稿
python3 scripts/birdreport.py examples/demo_ebird.csv --year 2026 --out /tmp/s.json
python3 scripts/render.py /tmp/s.json --year 2026 -o /tmp/demo.html
open /tmp/demo.html          # Windows: start /tmp/demo.html
```

只用 Python 3.9+ 的标准库。跑图集（`make_gallery.py`）另外需要本机有 Chrome 或 Edge。

## 提交前必跑

```bash
python3 -m unittest discover -s tests    # 57 个用例，秒级
python3 tools/verify_maps.py             # 底图口径 12 项
python3 tools/verify_release.py          # 版本号 / 关键文件 / 无本机路径
python3 tools/check_links.py             # 文档相对链接
```

CI 在 Linux / macOS / Windows × Python 3.9 / 3.12 / 3.13 上把这些都跑一遍。
**任何一条红着都别提交** —— 尤其是 `verify_maps.py`，它挡的是「地图看着正常、其实少了一块」这类问题。

## 代码结构

```
scripts/     运行时代码，按路径直接运行，不打包成包
  birdreport.py   xlsx/csv → summary.json（解析、口径、名称映射）
  render.py       summary.json → 单文件 HTML（每屏一个函数）
  make_gallery.py 逐屏截图 + 图集页 + 缩略图总览
  make_cover.py   技能封面图
  _version.py     版本号唯一来源
assets/      纯数据层：名录、保护级别、底图、样式
references/  Agent 用的参考资料（话术、口径、格式、样式）
tools/       构建与验收脚本，不进发行包
tests/       标准库 unittest
docs/        面向贡献者与发布者的文档
```

数据流是单向的，别自己绕：

```
原始表格 ──birdreport.py──▶ summary.json ──render.py──▶ report.html ──make_gallery.py──▶ PNG/图集
            (筛选与口径都在这里)        (只排版，不筛数据)
```

**`render.py --year` 只改封面文案，不筛数据。** 这是刻意的设计：筛选只能有一个入口，
否则很容易产出「标题写 2026、内容是三年合计」的报告。别为了「顺手」在渲染端加筛选。

## 改统计口径

会改变输出数字的改动（去重规则、时长上限、亚种判定、加新算法）请按这个顺序做：

1. 先说清**为什么现在的口径是错的**，附一份能复现的数据（脱敏）
2. 改 `birdreport.py`，并在 `warnings` 里保留可解释的痕迹
3. 在 `tests/test_parser.py` 加一条能挡住回归的断言
4. 更新 `references/questions.md` 的口径表与 `CHANGELOG.md`
5. 如果影响了报告文案，同步更新 `references/workflow.md` 的说法

只改代码不改文档的 PR 会被打回：这个项目的文档是 Agent 的输入，文档错了 Agent 就会说错话。

## 改版式

`render.py` 里一屏一个函数，`assets/journal.css` 管样式。请注意：

- 屏数随数据增减是特性，不是 bug。不要为了「页面好看」编造不存在的维度。
- 每屏都要能在 430×574 的卡片里装下，且不依赖任何外部字体与图片。
- 纸纹、胶带、分隔线都由 CSS 生成，**不要引入图片素材**，更不要生成鸟类图像。

改完用图集导出看一眼实际效果：

```bash
python3 scripts/make_gallery.py /tmp/demo.html --out-dir /tmp/figs
open /tmp/figs/01.png
```

## 改数据资产

- 名录、IOC、保护级别的来源与许可写在 [NOTICE.md](NOTICE.md)，换数据源必须同步更新它和 [LICENSE-DATA](LICENSE-DATA)。
- 底图改动必须跑 `tools/verify_maps.py`：8 个检查点、十段线、台湾顶点数、体积预算，任何一项都不能松。
- 不要把带版权争议的数据「先提交再说」。`assets/cbr_v12.json` 目前就是「非商业引用、未获明示再分发授权」，权利人提出异议时会移除。

## 提交信息

不用严格遵循 Conventional Commits，但请让标题能独立看懂：

```
修复省份排行末尾的假条目
图集截图失败时给出具体页号
新增 tools/verify_maps.py
```

## 报问题

- 解析错误、数字对不上 → [Bug 报告](.github/ISSUE_TEMPLATE/bug_report.yml)
- 中文名、保护级别、地图口径 → [数据与口径问题](.github/ISSUE_TEMPLATE/data_issue.yml)
- 新功能 → [功能建议](.github/ISSUE_TEMPLATE/feature_request.yml)

**任何情况下都不要上传真实记录文件。** 表头 + 两行脱敏数据足够定位绝大多数问题。
