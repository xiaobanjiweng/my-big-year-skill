# my-big-year · Birding Annual Report

Turn a birding records spreadsheet into a **field-journal-style annual report** — a single
self-contained HTML file you can flip through screen by screen, or export as images.

No network, no external assets, no third-party Python packages. Runs offline, on your machine.

<p>
  <img alt="Python 3.9+" src="https://img.shields.io/badge/Python-3.9%2B-3776AB?logo=python&logoColor=white">
  <img alt="zero dependencies" src="https://img.shields.io/badge/dependencies-0-brightgreen">
  <img alt="offline" src="https://img.shields.io/badge/offline-single%20HTML-8a9a5b">
  <img alt="license" src="https://img.shields.io/badge/license-MIT%20%2B%20CC%20BY--NC%204.0-blue">
</p>

<table>
  <tr>
    <td width="33%"><img src="screenshots/cover.png" alt="cover"></td>
    <td width="33%"><img src="screenshots/overview.png" alt="overview"></td>
    <td width="33%"><img src="screenshots/heatmap.png" alt="province heatmap"></td>
  </tr>
  <tr>
    <td align="center"><sub>Cover · nickname and year at a glance</sub></td>
    <td align="center"><sub>Overview · four cells that follow the data</sub></td>
    <td align="center"><sub>Heatmap · bundled province outlines</sub></td>
  </tr>
</table>

<p align="center"><sub>Screenshots generated from the synthetic data in <code>examples/</code> ·
<a href="screenshots/contact-sheet.png">all 13 screens</a></sub></p>

> 中文说明见 [README.md](README.md)。All report text is in Chinese; the code, data contract
> and docs are documented in both languages.

## What it does

Input: an eBird export, or one of the three exports from China Bird Report (birdreport.cn).
Output: a 7–16 screen report covering trips, species, best month, favourite sites,
provinces visited, nationally protected species, and life-list additions for the year.

| Decision | Why |
| --- | --- |
| **No generated bird imagery** | Decoration is paper texture, tape, stamps, highlighter rules. Bird photos belong to the birder |
| **No coordinates in the report** | Lat/lng are used only to compute extent and distance; the report shows site names |
| **No network** | Parsing and rendering are local. No uploads, no APIs, no CDN fonts |
| **Missing columns are not a blocker** | People delete columns for privacy. Use what's there; mention gaps only in the terminal, never in the report |
| **No mixed units** | A species list cannot yield trip counts, so it says "covered N days" instead of inventing a number |

## Install

```bash
# as an agent skill (WorkBuddy / Claude Code / any host with a skills directory)
git clone https://github.com/xiaobanjiweng/my-big-year-skill.git ~/.claude/skills/my-big-year

# or run the scripts directly
git clone https://github.com/xiaobanjiweng/my-big-year-skill.git
cd my-big-year
python3 scripts/birdreport.py examples/demo_ebird.csv --year 2026 --out /tmp/s.json
python3 scripts/render.py /tmp/s.json --year 2026 -o /tmp/demo.html
```

Requires Python 3.9+. No `pip install`. Only the image-export step (`make_gallery.py`)
needs a local Chrome or Edge.

## Commands

```bash
# parse: xlsx / xlsm / csv / tsv / txt -> summary.json
python3 scripts/birdreport.py <file> [--year 2026] [--source auto|birdreport|ebird]
        [--nickname NAME] [--base-province PROV] [--base-city CITY]
        [--out summary.json] [--dump records.json] [--quiet]

# render: summary.json -> single-file HTML (filename derived from source)
python3 scripts/render.py summary.json [--year 2026] [-o out.html]

# optional: per-screen PNGs (860×1148 @2x) + gallery page + contact sheet
python3 scripts/make_gallery.py report.html --out-dir figures/2026
```

`render.py --year` only changes cover text; it never filters. Multi-year summaries are
rejected on purpose — filtering happens once, in `birdreport.py --year`.

## Supported inputs

| Source | Signature columns | Can compute | Cannot |
| --- | --- | --- | --- |
| China Bird Report · report export | 报告编号, 观测开始/结束时间, 中文名, 拉丁名, 国内保护等级, 鸟种数量 | trips, duration, sites, provinces, protection level | coordinates, distance |
| China Bird Report · point/casual records | 报告编号, 中文名, 观测点名称, 观测时间 (interval) | trips, duration, sites, provinces | coordinates, scientific name |
| China Bird Report · web species list | 序号, 编号, 中文名, 首次记录日期, 目, 科 | species count, order/family mix, lifers | **trip count**, sites |
| eBird export | Submission ID, Common Name, Scientific Name, Taxonomic Order, Protocol … | trips, sites, provinces, duration, distance, countries | — |

Details: [references/data-formats.md](references/data-formats.md).

## Statistics that are easy to get wrong

- **One trip = same day + same site.** eBird casual observations create one Submission ID per
  species; deduplicating by checklist ID inflates trip counts.
- **A single checklist over 16 hours is treated as a multi-day record** and excluded from
  duration totals.
- **Species-level only.** Subspecies, domestic/feral forms, hybrids, slash species and
  `sp.`/`cf.` are excluded from species counts — which is why numbers differ from eBird's page.
- **Lifers need multi-year data.** With one year only, every bird looks new, so the cell shows "—".
- **Every screen uses the same species set.** Heatmap, monthly curve and site ranking must agree
  with the cover number.

## Privacy

Everything runs locally; nothing is uploaded. Coordinates never reach the report, and
`summary.json` deliberately omits local absolute paths. See [SECURITY.md](SECURITY.md).

## Project layout

```
scripts/birdreport.py   parse → summary.json (source detection, units, missing-column hints)
scripts/render.py       summary.json → single-file HTML (one function per screen)
scripts/make_gallery.py per-screen screenshots + gallery + contact sheet
assets/                 bird names, protection list, SVG maps, CSS
references/             agent-facing docs (formats, units, phrasing, style)
tests/                  stdlib unittest
tools/                  verification & packaging (not shipped)
```

Architecture and data contract: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## License

**Code is MIT; data is not.** The bundled Chinese-name table is CC BY-NC 4.0, so the project as a
whole may not be used commercially or redistributed for a fee. Per-asset terms:
[LICENSE-DATA](LICENSE-DATA). Sources and processing: [NOTICE.md](NOTICE.md).

The bundled maps are schematic only, carry no Chinese map-approval number (审图号), and must not
be used for surveying, navigation, publishing or any official cartographic purpose.

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) first. The two hard constraints: zero runtime
dependencies, and no real birding records in issues or pull requests.
