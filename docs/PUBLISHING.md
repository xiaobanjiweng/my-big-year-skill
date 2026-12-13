# 发布清单

从「本地能跑」到「GitHub 上别人能装」，按这份清单走一遍即可。分成三块：
仓库设置（一次性）、每次发版、技能市场上架。

---

## 一、仓库设置（一次性）

### 1. 确认地址与联系方式

克隆地址、issue 模板链接目前统一写的是 `xiaobanjiweng/my-big-year-skill`。换账号或换仓库名时
一次性替换掉：

```bash
grep -rn "my-big-year-skill" --include="*.md" --include="*.yml" .
```

**仓库名与技能名是两件事，不必相同**：

| 名字 | 出现在哪里 | 能不能改 |
| --- | --- | --- |
| 技能名 `my-big-year` | `SKILL.md` 的 `name`、发行包顶层目录、默认输出文件名 | ❌ 别改，宿主按它识别技能 |
| 仓库名 `my-big-year-skill` | GitHub URL、克隆地址 | ✅ 随意，改完记得同步上面的 grep 结果 |
| 本地目录名 | `~/.workbuddy/skills/` 下叫什么 | ✅ 随意，只要里面有 `SKILL.md` |

`SECURITY.md` 默认只给 GitHub Security Advisory 渠道，没有写邮箱——公开仓库里放一个
没人看的邮箱比不放更糟。想让别人用邮件联系你，就自己加一条；不加也能用。

### 2. 仓库描述与话题

**Description**（GitHub 仓库头部，一句话）：

> 把观鸟记录表格变成一份田野手账风格的年度报告：单文件 HTML、离线可看、零依赖。

**Topics**（最多 20 个，直接影响被搜到的概率）：

```
birding  ebird  birdreport  birdwatching  annual-report  data-visualization
html  python  zero-dependency  offline  privacy  chinese  field-journal  skill
ai-agent  claude-skill  workbuddy-skill  birding-china  csv  matplotlib-free
```

前 6 个是主流量，中间几项是差异化（离线 / 隐私 / 零依赖），后面是宿主生态。
`matplotlib-free` 这类不要硬凑，仓库确实没有绘图库依赖才写。

### 3. 分支保护

`Settings → Branches → Add branch protection rule`，目标 `main`：

- Require a pull request before merging（1 个 approve，自己单人开发可关）
- Require status checks：勾 `测试 · ubuntu-latest · py3.12`、`底图与文档校验`
- Require branches to be up to date before merging
- Do not allow bypassing（单人项目建议保留 bypass 给自己）

### 4. 其他开关

| 位置 | 设置 | 理由 |
| --- | --- | --- |
| Settings → General | 关掉 Wiki、Projects | 文档都在 `docs/` 与 `references/`，双份会分叉 |
| Settings → General | Issues 打开 | 模板已就绪 |
| Settings → Security | 打开 Dependabot alerts、Secret scanning | CI 用的是官方 action，仍建议开 |
| Settings → Pages | 关 | 报告是本地单文件，不需要托管 |
| 仓库 About | 勾 Releases、Packages 关 | 发版产物走 Release |

### 5. 社交预览图

`Settings → General → Social preview` 上传 1280×640 的图。用 `screenshots/cover.png`
居中放在米色背景上即可，别放鸟的照片（本项目不生成、不使用鸟类图像）。

---

## 二、每次发版

```bash
# 1. 改版本号（三处必须同步）
#    scripts/_version.py  __version__
#    SKILL.md             frontmatter 的 version:
#    CHANGELOG.md         新增 `## X.Y.Z — YYYY-MM-DD · 一句话`
python3 tools/verify_release.py      # 会替你检查这三处是否一致

# 2. 全量校验
python3 -m unittest discover -s tests
python3 tools/verify_maps.py
python3 tools/check_links.py

# 3. 打本地包看一眼
python3 tools/make_release.py        # dist/my-big-year-X.Y.Z.zip

# 4. 提交与打 tag
git add -A && git commit -m "release: vX.Y.Z"
git tag -a vX.Y.Z -m "vX.Y.Z"
git push origin main --tags
```

tag 推上去后 `.github/workflows/release.yml` 会：校验 tag 与代码版本一致 →
跑全量检查 → 打包 → 用 CHANGELOG 当前条目作为 Release 说明 → 上传 zip。

**版本号语义**：

| 变化 | 版本位 | 例子 |
| --- | --- | --- |
| 统计口径改了、同一份数据算出不同数字 | minor | 2.1.0 → 2.2.0（鸟种数跨屏不一致） |
| 新增一屏、新增数据来源 | minor | 2.0.0 → 2.1.0 |
| 只改文案、修错别字、补文档 | patch | 2.2.0 → 2.2.1 |
| 数据契约不兼容（`summary.json` 字段改名） | major | 2.x → 3.0 |

**口径变化一律写进 CHANGELOG 的「修复（会影响数字）」小节。** 用户升级后发现数字变了，
必须能在 CHANGELOG 里找到原因。

---

## 三、技能市场上架

发行包就是技能包，不是 Python 包。上架前确认：

- [ ] `SKILL.md` frontmatter 的 `name` / `version` / `display_name` / `description` 齐全
- [ ] `_icon.png` 为 512×512，无鸟的形象（只有文字）
- [ ] 包内**不含** `tests/`、`tools/`、`docs/`、`.github/`（`make_release.py` 已保证）
- [ ] 包内**不含** `__pycache__`（同上）
- [ ] 双击解压后顶层目录是 `my-big-year/`，`SKILL.md` 在其根部
- [ ] 解压到一个干净的 skills 目录后，用自然语言能触发：「把我 2026 年的 eBird 记录做成观鸟年报」

本地验证技能可用：

```bash
mkdir -p /tmp/skills && cd /tmp/skills
unzip ~/path/to/my-big-year-X.Y.Z.zip
python3 my-big-year/scripts/birdreport.py my-big-year/examples/demo_ebird.csv --year 2026 --out /tmp/s.json
python3 my-big-year/scripts/render.py /tmp/s.json --year 2026 -o /tmp/s.html
```

两条命令都成功，说明包是完整的（资产没漏、`scripts/../assets` 相对路径成立）。

---

## 四、发完之后

- Release 里贴一张 `screenshots/contact-sheet.png`，别人一眼能看懂产出是什么
- 如果改了许可相关的内容（`LICENSE-DATA`、`NOTICE.md`），在 Release 说明里显式提一句，
  不要指望用户去 diff
- 底图有改动时，Release 说明里注明「`verify_maps.py` 12 项通过」，这是唯一能证明
  地图没画错的凭据
