# -*- coding: utf-8 -*-
"""单一版本号来源。

仓库里出现版本号的地方只有三处，`tools/verify_release.py` 会做一致性校验：

1. 本文件 `__version__`（命令行 `--version` 与发布包命名都读这里）
2. `SKILL.md` frontmatter 的 `version:`
3. `CHANGELOG.md` 的最新一条标题（`## X.Y.Z — ...`）
"""

__version__ = "2.2.0"
