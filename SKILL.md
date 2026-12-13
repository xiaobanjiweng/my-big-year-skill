---
name: my-big-year
version: 2.2.0
display_name: 我的观鸟年报
display_name_en: My Birding Annual Report
description_zh: 把观鸟记录表格（中国观鸟记录中心、eBird 导出）转成一份田野手账风格的年度报告，输出单文件 HTML，可选导出逐页图片图集。缺列也能出稿：给什么用什么，缺的信息只在对话里提示补充，不写进报告。当用户提供观鸟 Excel/CSV，或要求生成观鸟年报、年度观鸟总结时使用。
description_en: Turn birding records exported from China Bird Report or eBird into a field-journal-style annual report as a single offline HTML file, gracefully degrading when privacy-sensitive columns are missing.
description: 把观鸟记录表格（中国观鸟记录中心 / eBird 导出）转成田野手账风格的年度报告单文件 HTML。缺列自动降级，不把缺失写进报告。
author: 小扳机鹟
examples_zh:
  - 用 my-big-year 把我 2026 年的 eBird 记录做成观鸟年报
  - 这份记录中心导出的表格，帮我出 2025 年的年报
  - 年报做好了，顺便把每一页导成图片
examples_en:
  - Turn my 2026 eBird export into a birding annual report
  - Make a 2025 report from this China Bird Report export
  - Export every page of the report as images
---

# 观鸟年报

把一份观鸟记录表格变成一份可以逐屏看完、逐屏截图的年度报告。

产出是**一个独立的 HTML 文件**：不联网、不加载外部资源，样式与地图全部内联，双击即可打开，手机浏览器上也按竖屏卡片流呈现。

## 硬规则（先读，不可违反）

1. **不生成鸟类图像。** 不绘制、不生成、不拼贴任何鸟类形象。装饰只用抽象元素：纸纹、手绘边框、荧光笔底纹、淡色几何标签、角落小圆点。
2. **不显示经纬度。** 坐标只用于计算四至、最远距离与活动范围，绝不写进正文、HTML 注释或图片。地点只到公园/地名粒度。
3. **数据不出本机。** 解析与渲染全部本地完成，不上传、不调用网络。不在日志或报告里写入完整原始数据。
4. **缺列不写进报告。** 用户可能为了隐私删掉了经纬度、报告编号、地点。**给什么用什么**：报告里一个字都不提"缺了什么"，只在对话里告诉用户"补上能多出哪一屏"。尾页同样只写"用了哪些口径"，不写"少了哪些字段"。
5. **口径不许混。** 鸟种清单（每鸟种一行、日期为首见）不能推算出门次数；此时只能说「覆盖 N 天」。月度分布也只能叫「加新分布」。**次数一律按 checklist/报告编号去重，绝不能拿观测行数当次数。**
6. **不编造。** 数据没有的维度直接跳过对应屏，不要用估计值填充。查不到中文名时标「名录未收录」，不要硬翻。
7. **鸟种数只算鸟种。** 亚种、形态型/家养型（Domestic/Feral）、杂交（hybrid）、未区分复合种（`A/B`）、未定种（`sp.`/`cf.`）一律不计入鸟种数，也不进「加新」名单；它们只在「亚种」页作交代。用户明确要求「把亚种也算进去」时才另算，并在正文注明口径。
8. **加新需要多年数据。** 只有数据跨 2 个以上年份才输出「今年加新」，否则该格显示「—」并注明原因。**必须主动要求用户提供全量历史导出**，只给单年数据会算不出加新。
9. **base 地不强求。** 问「你是哪里的鸟友」是可选步骤，用户不说就不出主客场那一屏，不要追问第二遍。
10. **不主动提配图。** 当前版本没有任何一屏承接照片，绝不主动问、也不主动承诺；用户问起再如实说明不支持。

## 工作流程

### 第 0 步：确认数据来源（必做，不可跳过）

先问一句，给四个选项：

> 你的观鸟记录是从哪个平台导出的？
> **A. 中国观鸟记录中心 · 报告记录导出**（列名形如「报告编号 / 观测开始时间 / 观测结束时间 / 中文名 / 拉丁名 / 国内保护等级 / 鸟种数量」）
> **B. 中国观鸟记录中心 · 定点记+随手记导出**（列名形如「报告编号 / 中文名 / 观测点名称 / 观测时间」）
> **C. 中国观鸟记录中心 · 网页版鸟种清单**
> **D. eBird**（ebird.org）

选定后**先输出该平台的导出指引并提示给全量数据**，等用户拿到文件再继续。完整话术见 [references/workflow.md](references/workflow.md)。

不要凭猜测代替这一步：四种导出的结构差异很大。用户说「我不确定」时，让他把表头前两行贴过来，按 [references/data-formats.md](references/data-formats.md) 的特征字段判断。

也可以直接拿文件跑——`birdreport.py` 会打印命中的来源与依据，看完再和用户确认。

### 第 1 步：问昵称与 base 地（可选，一次问完）

解析之前问一句，两件事一起问：

> 出报告前问两件小事，都不填也没关系：
> 1. 封面想用你的什么昵称？不给我就写「我的观鸟年度报告」。
> 2. 你是哪里的鸟友？告诉我 base 在哪个省/市，可以加一屏「主场 vs 远方」的对比。

- 昵称 → 解析时带 `--nickname 老张`，封面变成「老张的观鸟年度报告」。昵称里已经带「观鸟」的，标题自动只补「年度报告」，不会重复。
- base 地 → 带 `--base-province`（有市就再加 `--base-city`）。
- 用户不答 / 说不方便 → **不加对应内容，不解释原因，也不再问。** 报告其余部分完全不受影响。

### 第 2 步：解析

```bash
python3 scripts/birdreport.py "<用户给的文件路径>" --year <年份> --out summary.json
# 用户给了 base 地时
python3 scripts/birdreport.py "<文件>" --year <年份> --base-province 云南 --base-city 昆明 --out summary.json
```

先不带 `--year` 跑一次，看 `warnings` 里的年份分布（`meta.year` 为 `null` 就说明这份 summary 是多年度合计），再决定 `--year` 取哪一年。年份分布只出现在 `warnings` 的文本里，`meta` 下**没有** `years` 字段。

需要逐条核对时加 `--dump records.json`（体积可能较大，非必要不加）。

### 第 3 步：读告警与缺列提示

打开 `summary.json`，重点看五处：

| 字段 | 判断 |
| --- | --- |
| `meta.granularity` | `species-list` = 鸟种清单，不能算观鸟次数；`checklist` = 有报告编号；`detail` = 明细 |
| `meta.missing_fields` / `meta.suggestions` | 缺了哪些列、补上能多出什么。**这是给对话用的，不是给报告用的** |
| `multi_year` | 为 false 时「今年加新」不可用，要回头向用户要全量数据 |
| `warnings` | 日期解析失败、列名未识别、次数口径降级，都要处理 |
| `capabilities` | 决定能出哪些屏，见 [references/questions.md](references/questions.md) |

**把 `suggestions` 用一句话转述给用户**，例如「这份表没有经纬度，所以最远去了哪只能按省级估算；补上经纬度能算得更准」。转述完就继续出稿，不要停下来等。

出现「没有识别到鸟种名称列」时，说明表头行找错了：让用户确认表头在第几行，或先在 Excel 里删掉无关的前几行。

### 第 4 步：生成无图版

```bash
python3 scripts/render.py summary.json --year <年份>
```

**输出文件名由脚本按来源自动决定，不要自己起名：**

| 输入来源 | 文件名 |
| --- | --- |
| 记录中心导出 | `my_big_year_<年份>_记录中心.html` |
| eBird 导出 | `my_big_year_<年份>_ebird.html` |

需要指定路径时才加 `-o`。渲染器按 `capabilities` 与数据有无自动裁剪模块：没地点不出地点屏，没时长不出强度屏，没亚种不出亚种屏，没 base 地不出主客场屏。**屏数随数据变化是正常的，不要为了凑屏数编内容。**

**`render.py` 的 `--year` 只决定封面与尾页写哪一年，不做筛选。** 筛选发生在第 2 步的 `birdreport.py --year`。因此：

- `summary.json` 是多年度合计（`multi_year: true` 且 `meta.year` 为空）时，`render.py` 会**直接报错退出**。这是故意的——回去用 `birdreport.py --year` 重新解析，不要绕过，也不要手工改 summary。
- 传的 `--year` 与 summary 实际覆盖年份不符时，同样报错。
- 报错信息里已经写明该跑哪条命令，照做即可，不要向用户报「渲染失败」。

### 第 5 步：配图 —— 不要主动提

**当前版本不接通配图。** `render.py` 没有任何照片相关参数，也没有哪一屏承接图片，
即使传了照片也不会出现在报告里。

所以：

- **不要问用户要不要配图**，也不要提"可以加你自己的照片"这类话。
- 交付时只说屏数与数据未出本机，**不要说"这一版没有配图"**——那等于把话题挑起来。
- 用户主动问"能不能加鸟图"时，先如实说明**当前版本不支持**，不要假装能做、不要先收照片再解释。
  要做得先改渲染端（哪几屏承接照片、版式怎么排），属于下一版的事，按当时的讨论再定。

### 第 6 步：可选导出图集

用户要「每页图片」「图集」「发小红书用」时：

```bash
python3 scripts/make_gallery.py my_big_year_2026_ebird.html --out-dir figures/ebird
```

逐屏截图（每页 860×1148，2 倍图），并在 `--out-dir` 下同时产出三样东西：`01.png…NN.png`、`<报告名>_图集.html`（内嵌 base64）、`<报告名>_总览.png`（缩略图拼版）。需要浏览器（Chrome/Edge）支持无头截图；浏览器缺失或截图失败时脚本会直接报错并指出缺哪个文件，如实转达，不要假装成功。

### 第 7 步：交付

用当前环境的方式打开/展示 HTML，并说明两件事：屏数、数据未出本机。缺列的情况下额外说一句补上哪列能多出哪一屏。

## 回答用户的自由提问

用户会问「我今年最远跑到哪」「哪种鸟见得最多」这类问题。做法是查 `summary.json`：

- 有对应字段 → 直接答，并说明口径（例如「按 checklist 去重」「按鸟种首次记录日期算」）。
- 字段为空或不适用 → 明确说「这份导出里没有位置信息，回答不了」，不要估算。
- 想写进报告 → 调 `render.py` 前把答案作为自定义屏插入，或在尾页补一段说明。

常用字段对照见 [references/questions.md](references/questions.md)。

## 命令速查

```bash
# 解析（自动判定来源）
python3 scripts/birdreport.py "记录.xlsx" --year 2026 --out summary.json
# 显式指定来源
python3 scripts/birdreport.py "记录.csv" --source ebird --year 2026 --out summary.json
# 带昵称与 base 地（都可省）
python3 scripts/birdreport.py "记录.csv" --year 2026 --nickname 老张 --base-province 云南 --base-city 昆明 --out summary.json
# 无图版（文件名自动为 my_big_year_2026_ebird.html / ..._记录中心.html）
python3 scripts/render.py summary.json --year 2026
# 图集
python3 scripts/make_gallery.py my_big_year_2026_ebird.html --out-dir figures/ebird
# 可选：生成封面缩略图（纯离线素材，不参与报告渲染）
python3 scripts/make_cover.py -o cover.png --size 800
```

## 环境要求

- Python 3.9+，**只用标准库**，不需要 pip install。
- 脚本内不下载、不请求网络。
- 旧版 `.xls` **数据文件**不支持：让用户另存为 `.xlsx` 或 `.csv`。名录资产已预转 JSON，不受此限。
- 仅图集与封面生成依赖本机 Chrome/Edge；其余功能纯 Python。
- 出问题先跑自检：`python3 -m unittest discover -s tests`（脚本与资产是否完好）、
  `python3 tools/verify_maps.py`（底图口径是否被改坏）。

## 资产说明

| 文件 | 内容 | 说明 |
| --- | --- | --- |
| `assets/cbr_v12.json` | 1516 种，学名 / 中文名 / 英文名 / IUCN / 保护等级 | 由《中国观鸟年报-中国鸟类名录 v12.0》转换，**中文名主表** |
| `assets/ioc_zh.json` | 11227 种，学名 → [中文, 英文] | IOC v15.2 多语言表，**兜底**：境外 / 逃逸 / 名录未收录 |
| `assets/ioc_ssp.json` | 19797 个亚种三名法 | **判定「是不是真亚种」的唯一依据**，不再靠关键词猜 |
| `assets/ssp_zh.json` | 78 个常见亚种加词 | 亚种中文标注（海南亚种 / 指名亚种…），命不中保留拉丁加词 |
| `assets/names.json` | 1508 种（IOC 15.1） | 兜底：境外鸟种、v12.0 未收录的分类 |
| `assets/aliases.json` | eBird ↔ 名录命名差异补丁 | 只补查不到中文名的条目，如 eBird 的 Little Swift ↔ 名录的小白腰雨燕 |
| `assets/protected.json` | 国家一级 92 / 二级 302 | 《国家重点保护野生动物名录》（2021） |
| `assets/china-map.json` | 省级行政区 SVG 路径 | 中国热力图底图，示意图；省级下钻地级合并，精度约 2.3 倍 |
| `assets/world-map.json` | 236 国 SVG 路径 + 中文国名 + 所属大洲 | Natural Earth 1:50m，Miller 投影，公有领域 |

> 仓库根目录的 `_icon.png`（512×512）是技能列表图标，不属于 `assets/`。

## 数据来源与许可

| 数据 | 来源 | 许可 |
| --- | --- | --- |
| 学名 / 中文名 / 英文名 / IUCN / 保护等级 | 《中国观鸟年报-中国鸟类名录 v12.0》（2024） | 公开发布的名录，非商业引用 |
| 境外鸟种中文名 / 亚种三名法 | AviList 无中文列，故用 IOC World Bird List v15.2（Multilingual + full subspecies） | CC BY 4.0 |
| 兜底中文名 | [Chinese-bird-name-bridge](https://github.com/Niaoyouji/Chinese-bird-name-bridge)（基于 IOC World Bird List 15.1 与 Wikidata） | **CC BY-NC 4.0** |
| 国家重点保护名录 | 《国家重点保护野生动物名录》（国家林草局、农业农村部公告 2021 年第 3 号） | 政府公开信息 |
| 中国行政区划底图 | 阿里云 DataV.GeoAtlas | 示意用途，不作为版图依据 |
| 其他国家国界 | Natural Earth 1:50m admin-0 | 公有领域 |

**中文名表为 CC BY-NC 4.0：非商业使用、必须署名。** 本技能不得用于付费发布；报告尾页已自动写入署名，不可删除。

## 参考资料

| 文件 | 什么时候读 |
| --- | --- |
| [references/data-formats.md](references/data-formats.md) | 判断数据来源、列名识别失败、缺列容错、时间区间解析 |
| [references/questions.md](references/questions.md) | 决定报告出哪些屏、回答自由提问、核对指标口径 |
| [references/workflow.md](references/workflow.md) | 需要完整对话话术（导出指引、昵称与 base 地问法、异常处理） |
| [references/style-guide.md](references/style-guide.md) | 修改视觉风格、地图色阶、调整版式、换配色 |
