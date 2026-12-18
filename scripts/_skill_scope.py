"""技能的下发范围：SKILL.md 头部 ``metadata.scope`` 声明。

判准（owner 拍板并修正，item 122）：一个技能可以下发（``downstream``），条件是它引用的每个
指令在下游都解析得到——要么是下游 ``governance/`` 里的副本，要么是**方法仓里对下游项目也能跑**
的脚本（``DOWNSTREAM_CALLABLE``：接受 ``--target``/``--root`` 指向下游项目，用方法仓绝对路径
调用；安装时把方法仓路径记进 ``governance/ASSET_MANIFEST.json`` 的 ``method_repo``）——
并且它是下游完整循环（立项 → 实现 → 收口 → 结案 → 运行证据 → 经验）用得到的。
只服务方法仓自己的技能（引用 ``check.sh``、``doc_lifecycle``、``rebuild_docs`` 等只对方法仓
有意义的脚本）留在方法仓（``method-repo``），不进可安装清单。
缺声明按 ``method-repo`` 处理（fail-closed：不声明就不下发）。
"""
from __future__ import annotations

import re

DOWNSTREAM = "downstream"

# 方法仓里「对下游项目也能跑」的脚本（用绝对路径调用，参数里给下游项目根）。
# 不在这里的脚本（check.sh、doc_lifecycle、rebuild_docs、file_layout、scale_*、board_contract、
# test_modules、compare_graphs、trace_git 等）只服务方法仓自己。
DOWNSTREAM_CALLABLE = frozenset({
    "ledger_decide", "ledger_finish", "ledger_runtime", "ledger_append_only", "ledger_lesson",
    "ledger_control", "agent_gateway", "asset_bundle", "upgrade", "work_panel", "init_project",
    "discover_project", "intent_restate", "lifecycle", "scenario_guard",
})
# 下游循环每一步必须被至少一个已下发技能覆盖（该步骤的指令 → 步骤名）。
LOOP_STEPS = (
    ("立项", "ledger_decide.py"),
    ("实现", "execution"),
    ("收口", "ledger_finish.py"),
    ("结案", "ledger_decide.py done"),
    ("运行证据", "ledger_runtime.py"),
    ("经验", "ledger_lesson.py"),
)
METHOD_REPO = "method-repo"
_SCOPE = re.compile(r"^\s+scope:\s*([A-Za-z-]+)\s*$", re.M)


def skill_scope(text: str) -> str:
    head = text.split("---", 2)
    block = head[1] if len(head) >= 3 else ""
    m = _SCOPE.search(block)
    return m.group(1) if m and m.group(1) == DOWNSTREAM else METHOD_REPO
