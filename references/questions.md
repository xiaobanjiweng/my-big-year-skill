# 题库与口径

报告出哪些屏、某个问题能不能答，取决于 `capabilities` 与 `granularity`。本文件是「问题 → 字段 → 口径」的对照表，也是改版式的依据。

## 一、屏与数据依赖

| 屏 | 依赖 | 缺失时 |
| --- | --- | --- |
| 封面 | 鸟种数 + 记录次数 + 月度分布 | always |
| 这一年里，你： | 见下「总览四格」 | always |
| 这个月你看了多少次鸟 | `monthly[].visits` | 无 checklist 时退化为按日期计次，仍出 |
| 你的鸟运曲线 | `monthly[].species` | always |
| 今年我见到的第一只鸟 | `first_bird` / `last_bird` | 缺则不出一整屏 |
| 见过最多次的鸟 | `most_frequent`（前五） | 鸟种清单无此屏 |
| 这一年你去过 N 个鸟点 | `locations` | 无地点列则不出 |
| 观鸟热力图 | `provinces` + `province_species` + 内置地图 | 无省份/坐标则不出（只统计中国境内）；有境外数据时标题变「中国观鸟热力图」 |
| 世界观鸟热力图 | `country_species` + 内置世界地图 | 只有 1 个国家时不出（即没出过国） |
| 你的自留地，和你的远方 | `base_compare` | 用户没给 base 地则不出 |
| 你下的功夫 | `intensity` / `effort_total` / `earliest_trip` | 逐项有则出，全无则不出；不足 4 块转单列 |
| 你见过哪些稀罕鸟？ | `protected`（内置保护名录） | 一条未命中则不出 |
| 见过的亚种 | `subspecies`（仅真亚种） | 无则不出 |
| 今年加了多少新？ | `new_species`（需 `multi_year`） | 单年数据时显示「—」 |
| N 年的你 | 规则拼装 | always |
| 尾页 | 数据来源 + 署名 | always |

## 二、总览四格（随粒度切换）

| 粒度 | 第 1 格 | 第 2 格 | 第 3 格 | 第 4 格 |
| --- | --- | --- | --- | --- |
| eBird / 明细 | 出门观鸟 `totals.records` 次 | 记录到的鸟种 `totals.species` 种 | 今年加新了 `new_species` 种 | 去过的鸟点 `location_count` 个 |
| 鸟种清单 | 有记录的日子 `totals.date_points` 天 | 今年加新了 `totals.species` 种 | 已覆盖 `totals.order_count` 目 | 包括了 `totals.family_count` 科 |

鸟种清单的第 2 格与「今年加新」等价（清单本身按首见日期筛选），所以不能重复展示两遍。

## 三、题库（用户可直接勾选或提问）

### A 时间与总量

| 问题 | 字段 | 口径 |
| --- | --- | --- |
| 今年观了几次鸟 | `totals.records` | 按 `Submission ID` / `报告编号` 去重；同一次多鸟种只算一次；没有清单编号时退化为「日期+地点」去重（会告警）；鸟种清单为 `null`，改答「有记录的日子 N 天」 |
| 这个月看了多少次鸟 | `monthly[].visits` | 每月的清单数；无清单编号时为当月不同「日期+地点」数 |
| 今年记录了多少种鸟 | `totals.species` | 按鸟种名称去重，**不含亚种/形态型条目** |
| 今年我见到的第一只鸟 | `first_bird` | 当年日期最早的一条，附日期与地点 |
| 今年我见到的最后一只鸟 | `last_bird` | 当年日期最晚的一条 |
| 哪天加新最多 | `best_new_day` | 按「鸟种全局首见日期」落在哪一天统计 |
| 你的鸟运曲线 | `monthly[].species` | eBird 为当月鸟种数；鸟种清单为当月**加新数** |
| N 月最肝，N 月最躺 | `peak_month` / `low_month` | 月度分布的最大与最小月 |
| 今年加了多少新 | `new_species` | 每个鸟种的**全局首见日期**落在目标年；需 `multi_year`；家养型/杂交已剔除 |
| 数据是不是还没到年底 | `data_cutoff` | `partial=true` 时所有月度图必须带「数据截至 X 月 X 日」注记 |

> 「加新」只有拿到跨年全量数据才算得准。单年数据里所有鸟种都会被判成新种，此时该指标不可用。

### B 地点

| 问题 | 字段 | 口径 |
| --- | --- | --- |
| 跑了多少个地方观鸟 | `location_count` | 不同地点名去重数；记录中心随手记只到区县粒度，此时叫「区县」不叫「鸟点」 |
| 最爱去的观鸟地 | `locations[0]` | 按出现次数降序，同次数比鸟种数 |
| 去过哪些省份观鸟 | `provinces` | 由 `State/Province` 或省市列归一为**省级简称**（广西壮族自治区 → 广西） |
| 每个省看到多少种 | `province_species` | 该省记录到的鸟种去重数，用于中国热力图着色 |
| 每个国家看到多少种 | `country_species` / `country_trips` | 以 `State/Province` 前两位国家码分组；中国按境内合计 |
| 去过几个大洲 | 由 `world-map.json` 的 `c` 字段汇总 | 只作汇总行，不单独成屏 |
| 境外记录 | `abroad` | 省份代码非 `CN-` 时按国家名列出 |
| 最北 / 最南 / 最东 / 最西 | `extent` | 按经纬度取极值点的**地名**，不展示坐标；无坐标则不出 |
| 自留地和外地差多少 | `base_compare.home` / `.away` | `trips` / `species` / `days` / `hours` 四项对比；需用户主动给 base 省 |
| 最远跑到哪 | `base_compare.farthest` | 有坐标=真实直线距离（`precise=true`）；无坐标=省级中心点估算（`precise=false`，措辞要说明） |

### C 强度

| 问题 | 字段 | 口径 |
| --- | --- | --- |
| 最肝的一次观鸟（小时） | `intensity.longest_trip.duration_min` | 单次 checklist 时长，换算为小时 |
| 最废腿的一次观鸟（公里） | `intensity.farthest.distance_km` | 单次行程距离 |
| 最早几点起床观鸟 | `earliest_trip` + `early_trips` | **按 checklist 取最早时刻，不按观测行**（一天几十条记录会算成几十次早起）；`is_night=true`（04:00 前）要改口径，说「最黑的一次」而不是「最早起床」 |
| 夜观几次 | `night_trips` | 开始时间早于 04:00 的出门次数 |
| 全年在野外多少小时 | `effort_total.hours` | 全部 checklist 时长求和 |
| 全年走了多少公里 | `effort_total.km` | 全部行程距离求和 |
| 最多几个人一起 | `intensity.max_observers` | `Number of Observers` 最大值 |

### D 鸟种

| 问题 | 字段 | 口径 |
| --- | --- | --- |
| 见过最多次的鸟 | `most_frequent`（前五） | 按 checklist 出现次数，同一次只记一次 |
| 见过哪些稀罕鸟 | `protected.level1` / `level2` | 命中《国家重点保护野生动物名录》(2021)，一级 92 种、二级 302 种 |
| 见过的亚种 | `subspecies` | 只认真亚种：排除 Domestic/Feral、hybrid、`A/B` 复合种；**保留括号里的亚种名** |
| 目科构成 | `orders` / `families` | 仅记录中心数据有；eBird 无目/科字段，不出此维度 |
| N 年的你 | 规则拼装 | 见第四节 |

## 四、年度关键词（规则生成，不调用模型）

| 标签示例 | 触发条件 |
| --- | --- |
| 高产出型选手 / 稳定输出 / 细水长流 | 鸟种数 ≥300 / ≥150 / 其他 |
| 迁徙季战士 / 盛夏不歇 / 越冷越出门 | 峰值月落在 4-5、9-10 / 7-8 / 1-2、12 |
| 几乎住在野外 / 周末出走派 / 偶尔出门 | 出门天数 ≥60 / ≥24 / 其他 |
| 一路都在加新 | 加新数 / 鸟种数 > 0.6 |
| 一看一个准 | 仅见一次鸟种占比 > 0.5 |
| 天没亮就出门 | 最早记录早于 06:00 |
| 一蹲一整天 | 单次时长 ≥ 480 分钟 |
| 腿力惊人 | 全年里程 ≥ 300 km |
| 跨国观鸟 | 存在境外记录 |
| 每次出门看 N 种 | 鸟种数 / 记录日数 |
| 跑了 N 个省 | 省级行政区数 ≥ 3 |
| 见过 N 种国一 | 国家一级保护鸟命中数 |

## 五、常见追问的答法

| 用户问 | 答 |
| --- | --- |
| 为什么和 eBird 上的鸟种数不一样 | eBird 把亚种、家养型、未区分复合种都当独立条目；本报告只算种级，所以数字会小一些，差额在亚种屏有交代 |
| 我今年一共见过多少种 | 鸟种清单只能回答「今年第一次见到多少种」，2025 年见过、2026 年又见的鸟看不出来 |
| 最罕见的一只 | 数据里没有出现频率或 IUCN 等级，只能用国家重点保护名录代替，且要说明这是「保护级别」不是「稀有度」 |
| 和去年比多了多少 | 需要同一份文件覆盖两年以上；`history_years` 可查 |
| 心愿单完成度 | 数据里没有心愿单，需要用户额外提供清单 |

## 六、字段速查

```
totals:      species / records / records_basis / observations / date_points
             once_only_species / order_count / family_count
range:       first / last / span_days / active_days
data_cutoff: last / partial          # partial=true 时月度图必须注明截至日期
first_bird:  species / name_zh / name_en / date / location
last_bird:   同上
best_day:    date / species
best_new_day: date / species
peak_month / low_month:  month / species
monthly:     [{month, species, visits}]   # visits = 当月出门次数
locations:   [{name, visits, species}]
location_count / provinces / abroad / extent{north,south,east,west}
province_species: {省简称: 种数}     # 地图分级着色
province_records: {省简称: 次数}
base_compare: province / city / home{trips,species,days,hours}
              / away{同上} / away_provinces[] / farthest{km,location,province,date,precise}
intensity:   longest_trip{duration_min,date,location} / farthest{distance_km,...} / max_observers
effort_total: hours / km
most_frequent: [{species, name_zh, name_en, count}]  # 前五
protected:   total / level1[] / level2[]
subspecies:  count / observations / items[{species,name_zh,first_seen}]
new_species / new_species_list / multi_year / history_years
orders / families: [{name, count}]   # 仅记录中心
earliest_time / early_trips / night_trips / earliest_trip{time,date,location,is_night}
capabilities:has_location / has_duration / has_subspecies / has_protected / granularity
meta.missing_fields / meta.suggestions   # 缺列提示，只给对话用，不进报告
```
