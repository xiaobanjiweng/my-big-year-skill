## 这个 PR 做了什么

<!-- 一句话说清。修 bug 的话，指向对应 issue。 -->

## 改了哪一层

- [ ] 解析（`scripts/birdreport.py`）
- [ ] 渲染（`scripts/render.py`）
- [ ] 图集 / 封面（`scripts/make_gallery.py`、`make_cover.py`）
- [ ] 数据资产（`assets/`）
- [ ] 文档（`README*`、`SKILL.md`、`references/`、`docs/`）
- [ ] 工程（CI、测试、工具）

## 自查清单

- [ ] `python -m unittest discover -s tests` 通过
- [ ] `python tools/verify_maps.py` 通过（没动 `assets/*map.json` 也要跑，防止误提交）
- [ ] `python tools/verify_release.py` 通过（改了版本号的话）
- [ ] `python tools/check_links.py` 通过（改了文档的话）
- [ ] 三份 `examples/` 都能出稿，且屏数没有异常增减
- [ ] 没有把任何真实观鸟记录、真实坐标、本机绝对路径带进仓库

## 会改变数字吗

<!-- 统计口径的任何改动都会让同一份数据算出不同结果。有的话请写明：改了什么、为什么、影响哪些字段。 -->

## 与硬规则的关系

<!-- 项目有 10 条硬规则（SKILL.md 开头）。若本次改动触及其中任何一条（不生成鸟类图像、不显示经纬度、
     缺列不写进报告、口径不许混、鸟种数只算种级……），请说明为什么仍然符合。 -->

## 截图 / 产物

<!-- 改版式的话，贴一张导出图；改数据的话，贴改动前后的数字对比。 -->
