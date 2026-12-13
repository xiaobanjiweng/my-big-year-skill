# my-big-year · 我的观鸟年报

把一份观鸟记录表格，变成一份可以逐屏看完、逐屏截图的**田野手账风年度报告**。

单文件 HTML，不联网、不加载任何外部资源，双击就能看；手机上是一屏一屏的卡片流。

<p>
  <img alt="Python 3.9+" src="https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white">
  <img alt="零依赖" src="https://img.shields.io/badge/dependencies-0-brightgreen">
  <img alt="离线" src="https://img.shields.io/badge/offline-single%20HTML-8a9a5b">
  <img alt="许可" src="https://img.shields.io/badge/license-MIT%20%2B%20CC%20BY--NC%204.0-blue">
</p>

<table>
  <tr>
    <td width="33%"><img src="screenshots/cover.png" alt="封面"></td>
    <td width="33%"><img src="screenshots/overview.png" alt="总览"></td>
    <td width="33%"><img src="screenshots/heatmap.png" alt="观鸟热力图"></td>
  </tr>
  <tr>
    <td align="center"><sub>封面 · 昵称与年度速写</sub></td>
    <td align="center"><sub>总览 · 四格随数据变化</sub></td>
    <td align="center"><sub>热力图 · 内置省级底图</sub></td>
  </tr>
</table>

<p align="center"><sub>截图来自 <code>examples/</code> 的合成数据，不对应任何真实记录 ·
<a href="screenshots/contact-sheet.png">全部 13 屏总览</a></sub></p>

---

## 目录

- [它是什么](#它是什么)
- [安装](#安装)
- [快速开始](#快速开始)
- [支持哪些表格](#支持哪些表格)
- [报告里有什么](#报告里有什么)
- [几个最容易错的口径](#几个最容易错的口径)
- [缺列也能出稿](#缺列也能出稿)
- [命令行](#命令行)
- [项目结构](#项目结构)
- [开发与测试](#开发与测试)
- [数据来源与许可](#数据来源与许可)
- [已知限制](#已知限制)

English: [README.en.md](README.en.md)

---

## 它是什么

输入一份 eBird 导出（或中国观鸟记录中心的三种导出），输出一份 7–16 屏的年度报告：
这一年出门几次、见过多少种鸟、哪个月最肝、最爱去哪个鸟点、去过几个省、
见过哪些国保鸟、今年加了多少新。

设计上做了几个取舍，都是刻意的：

| 取舍 | 原因 |
| --- | --- |
| **不生成鸟类图像** | 装饰只用纸纹、胶带、印章、荧光笔底纹这类抽象元素。鸟的形象留给用户自己的照片，AI 画的鸟一眼假 |
| **不显示经纬度** | 坐标只用来算四至、最远距离与活动范围。报告里只到公园/地名粒度 |
| **不联网** | 解析与渲染全在本机，不上传、不请求 API、不加载 CDN 字体 |
| **缺列不抱怨** | 用户常为隐私删列。给什么用什么，缺的信息只在对话里提一句，报告正文一个字不提 |
| **口径不混** | 鸟种清单推不出出门次数，就只说「覆盖 N 天」，不硬凑一个数字 |

## 安装

### 作为 AI Agent 技能

```bash
git clone https://github.com/xiaobanjiweng/my-big-year-skill.git ~/.workbuddy/skills/my-big-year
```

Claude Code 放 `~/.claude/skills/my-big-year`，其他宿主按各自的 skills 目录来。
装好后直接用自然语言：

> 用 my-big-year 把我 2026 年的 eBird 记录做成观鸟年报

Agent 会读 `SKILL.md`，按里面的流程问来源、要文件、出稿。

### 作为独立脚本

```bash
git clone https://github.com/xiaobanjiweng/my-big-year-skill.git
cd my-big-year
python3 scripts/birdreport.py examples/demo_record_center_report.csv --year 2025 --out /tmp/s.json
python3 scripts/render.py /tmp/s.json --year 2025 -o /tmp/demo.html
open /tmp/demo.html          # Windows: start /tmp/demo.html
```

只需要 Python 3.9+，**零依赖**，不用 `pip install`。整个仓库约 3 MB，大头是名录、底图与截图。

### 用发行包

到 [Releases](../../releases) 下载 `my-big-year-<版本>.zip`，解压后顶层目录就是
`my-big-year/`，直接放进 skills 目录即可。包里不含测试与构建工具。

## 快速开始

```bash
# 1. 解析（自动识别来源；昵称与 base 地都可省）
python3 scripts/birdreport.py "我的记录.xlsx" --year 2026 \
    --nickname 老张 --base-province 云南 --base-city 昆明 --out summary.json

# 2. 渲染（文件名按来源自动决定）
python3 scripts/render.py summary.json --year 2026
#   → my_big_year_2026_ebird.html
#   → my_big_year_2026_记录中心.html

# 3. 可选：逐屏导出图片（860×1148，2 倍图）+ 图集页 + 缩略图总览
python3 scripts/make_gallery.py my_big_year_2026_ebird.html --out-dir figures/2026
```

第 1 步不带 `--year` 时会打印年份分布；数据跨年时**必须**指定年份再解析——
`render.py` 的 `--year` 只改封面文案，不做筛选，多年度合计的 summary 会被直接拦下。

`make_gallery.py` 与 `make_cover.py` 需要本机装有 Chrome / Edge；其余功能纯 Python。

## 支持哪些表格

| 来源 | 特征列 | 能算 | 算不出 |
| --- | --- | --- | --- |
| 记录中心 · **报告记录导出** | 报告编号、观测开始/结束时间、中文名、拉丁名、国内保护等级、鸟种数量 | 次数、时长、鸟点、省份、保护级别 | 经纬度、里程 |
| 记录中心 · **定点记 + 随手记** | 报告编号、中文名、观测点名称、观测时间（区间）、类型 | 次数、时长、鸟点、省份 | 经纬度、学名 |
| 记录中心 · **网页版鸟种清单** | 序号、编号、中文名、首次记录日期、记录数量、目、科 | 鸟种数、目科构成、加新 | **出门次数**、地点 |
| **eBird** 导出 | Submission ID、Common Name、Scientific Name、Taxonomic Order、Protocol… | 次数、地点、省份、时长、里程、国家 | — |

列名对不上时不会瞎猜：`birdreport.py` 会打印命中的来源与依据，以及没识别到的列。
格式细节见 [references/data-formats.md](references/data-formats.md)。

## 报告里有什么

13 屏左右，随数据增减（`capabilities` 决定出哪些）：

| 屏 | 依赖 | 缺了就 |
| --- | --- | --- |
| 封面 | 鸟种数、次数、月度分布 | 总有 |
| 这一年里，你： | 四格总览 | 总有 |
| 这个月你看了多少次鸟 | 月度次数 | 鸟种清单时不出 |
| 你的鸟运曲线 | 月度鸟种数 | 总有 |
| 今年我见到的第一只鸟 / 最后一只 | 首末记录 | 无日期则不出 |
| 见过最多次的鸟 | 清单内出现次数 | 鸟种清单时不出 |
| 这一年你去过 N 个鸟点 | 地点列 | 无地点则整屏不出 |
| 观鸟热力图 | 省份 + 内置底图 | 无省份则不出 |
| 世界观鸟热力图 | ≥2 个国家 | 只在国内则不出 |
| 你的主场，和你的远方 | 用户给的 base 地 | 没给则不出 |
| 你下的功夫 | 时长 / 里程 / 时刻 | 逐项有则出 |
| 你见过哪些稀罕鸟？ | 《国家重点保护野生动物名录》 | 一条未命中则不出 |
| 今年加了多少新？ | 跨年数据 | 单年时显示「—」 |
| N 年的你 | 规则拼装的关键词 | 总有 |
| 尾页 | 来源、口径、署名 | 总有 |

**屏数随数据变化是正常现象**，不要为了凑屏数编内容。完整对照表见
[references/questions.md](references/questions.md)。

## 几个最容易错的口径

- **一次出门 = 同一天 + 同一地点。** eBird 的随手记（Casual Observation）每记一种就单开一个
  Submission ID，按清单号去重会把一次出行算成很多次。
- **单次超过 16 小时视为跨天记录**，不计入单次时长与全年小时数。
- **鸟种清单推不出次数。** 只有「覆盖 N 个记录日期」和月度加新分布。
- **鸟种数只算种级。** 亚种、形态型/家养型、杂交、未区分复合种、未定种（`sp.`/`cf.`）
  一律不计入。这也是它和 eBird 页面数字对不上的原因。
- **加新需要跨年数据。** 只有单年数据时该格显示「—」，因为单年里每只鸟看起来都是新的。
- **同一份数据，各处鸟种数必须一致。** 热力图、月度曲线、鸟点排行都走同一个种级集合。

## 缺列也能出稿

用户常为隐私删列。删掉报告编号、经纬度、地点、时长，对应模块自动跳过，
**报告正文一个字不提缺失**——只在命令行里提示「补上哪一列能多出哪一屏」。

| 删掉的列 | 结果 |
| --- | --- |
| 报告编号 / Submission ID | 次数改用「同一天 + 同一地点」去重 |
| 经纬度 | 四至与「最远去了哪」降为省级估算 |
| 地点 | 鸟点榜与「最爱去的地方」整屏不出 |
| 时长 / 里程 | 对应强度卡片消失 |

## 命令行

```bash
# 解析：xlsx / xlsm / csv / tsv / txt
python3 scripts/birdreport.py <文件> [--source auto|birdreport|ebird] [--year 2026]
        [--nickname 老张] [--base-province 云南] [--base-city 昆明]
        [--out summary.json] [--dump records.json] [--quiet]

# 渲染：summary.json -> 单文件 HTML
python3 scripts/render.py summary.json [--year 2026] [-o 输出.html]

# 图集：需要本机 Chrome / Edge
python3 scripts/make_gallery.py report.html [--out-dir figures/x]
        [--gallery 图集.html] [--contact 总览.png] [--cols 5]

# 技能封面
python3 scripts/make_cover.py -o cover.png --size 800
```

四个脚本都支持 `-V / --version`。旧版 `.xls` 不支持，请另存为 `.xlsx` 或 `.csv`。

## 项目结构

```
my-big-year/
├── SKILL.md                 技能入口（Agent 读这个）
├── scripts/
│   ├── birdreport.py        解析：表格 → summary.json（识别来源、口径、缺列提示）
│   ├── render.py            summary.json → 单文件 HTML（一屏一个函数）
│   ├── make_gallery.py      逐屏截图 + 图集页 + 缩略图总览
│   ├── make_cover.py        技能封面
│   └── _version.py          版本号唯一来源
├── assets/                  纯数据层
│   ├── cbr_v12.json         鸟类名录主表（1516 种）
│   ├── ioc_zh.json          IOC v15.2 中英名（11227 种，兜底境外）
│   ├── ioc_ssp.json         亚种三名法（19797 条，判定真亚种的唯一依据）
│   ├── names.json           兜底中文名（1508 种，CC BY-NC 4.0）
│   ├── protected.json       国家重点保护名录（394 种）
│   ├── china-map.json       省级 SVG 底图
│   ├── world-map.json       236 国 SVG 底图
│   └── journal.css          手账样式
├── references/              Agent 用的参考资料（格式 / 口径 / 话术 / 样式）
├── examples/                三份合成示例
├── tests/                   标准库 unittest
├── tools/                   验收与打包脚本（不进发行包）
└── docs/                    架构、发布清单
```

## 开发与测试

```bash
python3 -m unittest discover -s tests    # 57 个用例
python3 tools/verify_maps.py             # 底图 12 项：检查点、十段线、体积
python3 tools/verify_release.py          # 版本号一致、关键文件、无本机路径
python3 tools/check_links.py             # 文档相对链接
python3 tools/make_release.py            # dist/my-big-year-<版本>.zip
```

CI 在 Linux / macOS / Windows × Python 3.9 / 3.12 / 3.13 上跑全量测试，
外加底图验收、文档检查与三份示例的端到端渲染。

改代码前请读 [CONTRIBUTING.md](CONTRIBUTING.md) 与 [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)。
底图为什么长这样、为什么不具备审图号，见 [NOTICE.md](NOTICE.md)。

## 数据来源与许可

**代码 MIT，数据不是。** 内置中文名表为 CC BY-NC 4.0，因此
**整个项目不得用于商业用途或付费分发**。逐项的商用可否见 [LICENSE-DATA](LICENSE-DATA)。

| 数据 | 来源 | 许可 |
| --- | --- | --- |
| 名录主表 | 《中国观鸟年报-中国鸟类名录 v12.0》 | 非商业引用 |
| 境外中文名 / 亚种三名法 | [IOC World Bird List v15.2](https://www.worldbirdnames.org/) | CC BY 4.0 |
| 兜底中文名 | [Chinese-bird-name-bridge](https://github.com/Niaoyouji/Chinese-bird-name-bridge) | **CC BY-NC 4.0** |
| 国家重点保护名录 | 2021 年第 3 号公告 | 政府公开信息 |
| 中国省界 | 阿里云 DataV.GeoAtlas（省级下钻地级合并） | 示意用途 |
| 其他国家国界 | [Natural Earth](https://www.naturalearthdata.com/) 1:50m | 公有领域 |

> **底图声明**：内置底图只用于示意「去过哪些省份 / 国家」。世界图中的中国轮廓与十段线按我国官方口径绘制
> （含台湾、港澳、南海诸岛），但**整体不具备审图号**，不得作为版图依据，不得用于测绘、导航、出版或
> 任何正式地图用途。正式发布请换用自然资源部标准地图服务（`bzdt.ch.mnr.gov.cn`）的审图通过地图。
>
> 底图口径由 `tools/verify_maps.py` 自动验收（8 个经纬度检查点做点在多边形判定、十段线 10 段、
> 台湾主岛顶点数、体积预算），CI 每次都会跑。

报告尾页会**自动写入署名**，这是 CC BY-NC 4.0 的许可条件，请勿删除。

## 已知限制

- 旧版 `.xls` 数据文件不支持，请另存为 `.xlsx` 或 `.csv`
- 不支持配图：当前版本没有任何一屏承接照片
- 世界地图需要境外记录（≥2 个国家）才会出现
- 世界图上台湾只有约 5.5 × 10.1 像素 —— 这个尺寸由视口宽度与地球周长决定，
  换更高精度的数据也不会变大，原因见 [NOTICE.md](NOTICE.md) §6.1
- 底图不具备审图号，仅作示意

## 致谢

鸟类名录与分类体系来自《中国观鸟年报》编辑部与 IOC World Bird List 维护团队；
兜底中文名来自 [Chinese-bird-name-bridge](https://github.com/Niaoyouji/Chinese-bird-name-bridge)；
底图来自阿里云 DataV.GeoAtlas 与 Natural Earth。
没有这些公开数据，这个项目只能是一堆排版代码。

---

<sub>本项目的示例数据全部为合成数据。请勿在 issue 或 PR 中上传真实观鸟记录。</sub>
