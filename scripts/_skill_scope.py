"""技能的下发范围：SKILL.md 头部 ``metadata.scope`` 声明。

判准（owner 拍板，item 122）：一个技能只有在它引用的每个指令、路径在下游项目
（init_project 建出来的项目 + 安装流程）里都存在且能跑，才是核心、可下发（``downstream``）。
只依赖方法仓脚本的技能留在方法仓（``method-repo``），不进可安装清单。
缺声明按 ``method-repo`` 处理（fail-closed：不声明就不下发）。
"""
from __future__ import annotations

import re

DOWNSTREAM = "downstream"
METHOD_REPO = "method-repo"
_SCOPE = re.compile(r"^\s+scope:\s*([A-Za-z-]+)\s*$", re.M)


def skill_scope(text: str) -> str:
    head = text.split("---", 2)
    block = head[1] if len(head) >= 3 else ""
    m = _SCOPE.search(block)
    return m.group(1) if m and m.group(1) == DOWNSTREAM else METHOD_REPO
