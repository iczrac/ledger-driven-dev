"""模块图样板行：把「模块」这一行图纸放进四个状态列，做成一张能对读的图。

这一行是什么
------------
对象维度有 7 行（架构 / 模块 / 数据流 / 接口契约 / 行为时序 / 规则决策 / 本体），
状态维度有 4 列（目标 / 现状 / 规划 / 影响）。本模块只做其中**「模块」这一行**，
并且只做这一行的样板——目的是先验证「版面统一 + 四状态可比」能不能让非程序员看懂，
不是把 28 格全铺开。

一行四列怎么排
--------------
行轴 = 图纸里的模块树（``blueprint-graph/1`` 的 ``module`` 节点，按 ``contains``
父子关系成树）；列轴 = 四个状态。**同一个模块在四列里必须落在同一行**——这是
「能拿眼睛比」的前提，所以版面坐标只算一次：

* :func:`build_module_row` 先算出**唯一的行清单**（模块树展平后的顺序）；
* 每个模块的四个状态格由同一次赋值拿到坐标（:func:`_assign_grid`），四个格子
  共用同一个行号，只有列号不同；
* HTML 侧用**一个** CSS 网格承载，行高由浏览器一次性解算，四列因此天然等高对齐。

四列各自的数据来自哪里
----------------------
======================  ====================================================
列                      事实源
======================  ====================================================
目标 (goal)             账本 ``goals.items``（``goals/1``）
                        —— **当前是空数组**，因此该列如实显示「目标未登记」，
                        不拿别的东西冒充目标（见 :func:`_goal_facts`）
现状 (current)          账本 ``capability_model`` + ``registry.json``
                        + 证据账本冻结的**证据四态**
规划 (plan)             账本 ``capability_model.next_queue`` + ``work_items``
影响 (impact)           图纸的 ``depends`` 反向邻接（谁依赖本模块）
======================  ====================================================

四态的判定**不在这里重造**：状态值取自证据账本冻结的 ``state`` 字段，旧账本缺该
字段时由 :func:`evidence.ledger.resolve_state` 用同一套判定补齐——本模块只消费，
不实现判定分支。

纪律
----
* 纯标准库、零三方依赖；只读输入，不写任何文件。
* 路径一律相对 root 的 posix 路径，不泄露机器绝对路径。
* 同一输入必得同一输出（:func:`_digest` 给出可复算摘要）。
* **fail-closed**：四份事实源（图纸 / 账本 / registry / 证据账本）互相矛盾时
  抛 :class:`ModuleRowError`，绝不画一张看着自洽其实掺了假的图。
"""

from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Iterable

# 仓库根（blueprint/ 的上一级）：本模块要读 evidence/ 与 governance/ 两个同级包。
# evidence.ledger 是**证据四态的唯一实现处**，必须读它而不是复制一份判定。
_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from evidence.ledger import (  # noqa: E402  （四态的唯一定义处）
    ALL_STATES,
    KIND_LABEL,
    STATE_LABEL,
    STATE_TAG,
    resolve_state,
)

SCHEMA = "blueprint-module-row/1"

#: 四个状态列的固定顺序。列序变了就等于换了图纸，故集中定义。
STATE_KEYS: tuple[str, ...] = ("goal", "current", "plan", "impact")

#: 列 → 中文主标签。
STATE_TITLE: dict[str, str] = {
    "goal": "目标",
    "current": "现状",
    "plan": "规划",
    "impact": "影响",
}

#: 列 → 数据来自哪个文件的哪个字段（页面上要写给读者看，不能含糊）。
STATE_SOURCE: dict[str, str] = {
    "goal": "账本 goals.items",
    "current": "账本 capability_model + registry + 证据账本四态",
    "plan": "账本 capability_model.next_queue + work_items",
    "impact": "图纸 depends 反向邻接",
}

#: 证据四态的固定配色。**不另发明一套**：色值全部取自 blueprint/render.py 既有
#: 色板（_GREEN / _RED / _YELLOW / _MUTED，以及 render_diff 三列的淡底与
#: _CONTAINER_FILL），测试 test_blueprint_module_row.py 会锁住它们不许漂移。
STATE_COLOR: dict[str, tuple[str, str]] = {
    "bound_match": ("#2e7d32", "#e8f5e9"),      # 绿＝有摘要且匹配
    "bound_mismatch": ("#c62828", "#ffebee"),    # 红＝摘要不符
    "path_only": ("#ef6c00", "#fff8e1"),        # 黄＝仅路径
    "missing": ("#5c6b7a", "#f3f7fb"),           # 灰＝缺失
}

#: 差异视图的语义色，沿用 render_diff 的既有约定：绿＝新增 / 红＝删除 / 黄＝修改。
DIFF_COLOR: dict[str, tuple[str, str]] = {
    "added": ("#2e7d32", "#e8f5e9"),
    "removed": ("#c62828", "#ffebee"),
    "changed": ("#ef6c00", "#fff8e1"),
}

#: 差异类型的中文说法。
DIFF_TITLE: dict[str, str] = {
    "added": "新增",
    "removed": "消失",
    "level": "级别变化",
    "evidence": "证据态变化",
}

#: 聚焦钻取视图的「模块健康度」规则版本。
#: **颜色不另发明**：四档直接复用证据四态色板——
#: 需处理＝摘要不符(红) / 需关注＝仅路径(黄) / 健全＝匹配(绿) / 无登记＝缺失(灰)。
#: 规则版本写进模型，页面与测试都按它复核，防止「换个颜色就是另一套结论」。
HEALTH_RULE = "health-rule/1"
HEALTH_LEVELS: dict[str, dict[str, str]] = {
    "critical": {"label": "需处理", "fg": STATE_COLOR["bound_mismatch"][0],
                 "bg": STATE_COLOR["bound_mismatch"][1]},
    "warning": {"label": "需关注", "fg": STATE_COLOR["path_only"][0],
                "bg": STATE_COLOR["path_only"][1]},
    "ok": {"label": "健全", "fg": STATE_COLOR["bound_match"][0],
           "bg": STATE_COLOR["bound_match"][1]},
    "empty": {"label": "无登记", "fg": STATE_COLOR["missing"][0],
              "bg": STATE_COLOR["missing"][1]},
}
#: 首屏排序：最该看的排最前。
HEALTH_ORDER: tuple[str, ...] = ("critical", "warning", "ok", "empty")
#: 信号严重度。只有 critical / warning 决定档位；info 只作事实展示。
SEVERITY_RANK: dict[str, int] = {"critical": 3, "warning": 2, "info": 1}

#: 网格列宽（px）。版面坐标只在这里定一次，渲染时不再各算各的。
LABEL_COL_WIDTH = 340
STATE_COL_WIDTH = 300
COL_GAP = 12
GRID_COLUMNS = 5  # 1 列模块名 + 4 列状态


class ModuleRowError(ValueError):
    """四份事实源互相矛盾时抛出——**fail-closed，不画图**。

    ``problems`` 列出全部矛盾项，便于一次报全（人不用来回试）。
    """

    def __init__(self, problems: Iterable[str]) -> None:
        self.problems = [str(p) for p in problems]
        super().__init__("；".join(self.problems))


# --------------------------------------------------------------------------- #
# 输入读取（registry / 账本 / 证据账本）
# --------------------------------------------------------------------------- #
def _registry_caps(registry: dict) -> list[dict]:
    """按 registry 声明展开能力点。

    能力码的生成规则**只有一个地方**定义（``governance/registry_codec.cap_code``）：
    显式 ``code`` 优先，否则按 ``{project}.{module}.{DOMAIN}.{序号:02d}`` 派生。
    registry 的 caps 条目多数**没有** ``code`` 字段，必须按位置派生——所以这里
    复用 codec 而不是自己拼字符串。

    同时带上 registry 原始声明里的 ``tests`` / ``test_records``（钻取要用）。
    """
    from governance.registry_codec import cap_code, normalize_projects

    out: list[dict] = []
    for project in normalize_projects(registry or {}):
        for module in project.get("modules") or []:
            mcode = str(module.get("code", "CORE") or "CORE").strip().upper()
            for index, raw in enumerate(module.get("caps") or [], 1):
                cap = raw if isinstance(raw, dict) else {}
                domain = str(cap.get("domain", "ITEM") or "ITEM").strip().upper()
                code = cap_code(project["code"], mcode, domain, index, cap.get("code"))
                out.append({
                    "code": code,
                    "name": str(cap.get("name") or domain),
                    "domain": domain,
                    "module_code": mcode,
                    "module_name": str(module.get("name") or mcode),
                    "impl": [str(x) for x in (cap.get("impl") or [])],
                    "tests": [str(x) for x in (cap.get("tests") or [])],
                    "test_records": [str(x) for x in (cap.get("test_records") or [])],
                })
    return out


def _ledger_caps(ledger: dict) -> dict[str, dict]:
    """账本 ``capability_model`` 里的能力点 → {code: cap}。

    账本里的能力点是**判据与现状**的权威（等级 / 完成度 / 分层 / 绑定态）；
    registry 里的那份是**声明**。两者按能力码对齐，对不上的部分算矛盾。
    """
    model = (ledger or {}).get("capability_model") or {}
    out: dict[str, dict] = {}
    for project in model.get("projects") or []:
        for module in project.get("modules") or []:
            for cap in module.get("caps") or []:
                if not isinstance(cap, dict):
                    continue
                code = str(cap.get("code") or "")
                if not code:
                    continue
                out[code] = dict(cap)
    return out


def _ledger_modules(ledger: dict) -> list[dict]:
    """账本登记的模块（模块维度的既有事实源）→ [{code, name, caps}]。"""
    model = (ledger or {}).get("capability_model") or {}
    out: list[dict] = []
    for project in model.get("projects") or []:
        for module in project.get("modules") or []:
            codes = [str(c.get("code")) for c in (module.get("caps") or [])
                     if isinstance(c, dict) and c.get("code")]
            out.append({
                "code": str(module.get("code") or ""),
                "name": str(module.get("name") or module.get("code") or ""),
                "project": str(project.get("code") or ""),
                "cap_count": len(codes),
                "completion": module.get("completion"),
            })
    return out


def _graph_modules(graph: dict) -> tuple[list[dict], dict[str, list[str]]]:
    """图纸里的模块节点 → (展平的有序模块树, 路径 → 模块 id)。

    展平顺序 = 树的先序遍历（父在前、子按路径排序），这是**唯一一份行清单**，
    四个状态列都用它，保证同模块同落点。
    """
    nodes = {n["id"]: n for n in (graph or {}).get("nodes", [])
             if isinstance(n, dict) and n.get("id")}
    children: dict[str, list[str]] = {}
    parent_of: dict[str, str] = {}
    for edge in (graph or {}).get("edges", []):
        if not isinstance(edge, dict) or edge.get("kind") != "contains":
            continue
        src, dst = str(edge.get("from") or ""), str(edge.get("to") or "")
        if src not in nodes or dst not in nodes:
            continue
        if nodes[dst].get("type") != "module":
            continue
        children.setdefault(src, []).append(dst)
        parent_of[dst] = src

    # 顶层模块挂在系统节点（``system`` 类型）下，不挂在任何模块下——所以
    # 「父不是模块」才算根，否则根会被算成空，树整个塌掉。
    roots = sorted(nid for nid, n in nodes.items()
                   if n.get("type") == "module"
                   and (parent_of.get(nid) not in nodes
                        or nodes[parent_of[nid]].get("type") != "module"))
    ordered: list[dict] = []
    stack = [(rid, 0) for rid in reversed(roots)]
    while stack:
        nid, depth = stack.pop()
        node = nodes[nid]
        ordered.append({
            "id": nid,
            "path": str(node.get("path") or ""),
            "label": str(node.get("label") or ""),
            "depth": depth,
            "parent": parent_of.get(nid) or "",
            "children": sorted(children.get(nid, [])),
        })
        for child in sorted(children.get(nid, []), reverse=True):
            stack.append((child, depth + 1))
    path_to_id = {m["path"]: m["id"] for m in ordered if m["path"]}
    return ordered, path_to_id


def _cap_components(graph: dict) -> dict[str, list[str]]:
    """图纸里能力点 → 它承载的组件（``capability contains component``）。

    **没有实现载体的能力点也必须在册**（如已声明但尚未落地的能力点）：它没有
    ``contains`` 边，光扫边会把它漏掉，误报成「不在图纸里」。所以先按能力点
    节点建全表，再挂组件。
    """
    nodes = {n["id"]: n for n in (graph or {}).get("nodes", [])
             if isinstance(n, dict) and n.get("id")}
    out: dict[str, list[str]] = {
        nid.split(":", 1)[1]: []
        for nid, node in nodes.items() if node.get("type") == "capability"
    }
    for edge in (graph or {}).get("edges", []):
        if not isinstance(edge, dict) or edge.get("kind") != "contains":
            continue
        src, dst = str(edge.get("from") or ""), str(edge.get("to") or "")
        if src not in nodes or dst not in nodes:
            continue
        if nodes[src].get("type") != "capability" or nodes[dst].get("type") != "component":
            continue
        out.setdefault(src.split(":", 1)[1], []).append(dst)
    return out


def _dependents(graph: dict) -> dict[str, set[str]]:
    """反向邻接：谁依赖我（``depends`` 边的反向）。

    ``depends`` 边是「依赖方 → 被依赖方」，所以反向邻接表就是「被依赖方 → 依赖方」。
    这正是「改这里会波及谁」要的那张表。
    """
    out: dict[str, set[str]] = {}
    for edge in (graph or {}).get("edges", []):
        if not isinstance(edge, dict) or edge.get("kind") != "depends":
            continue
        src, dst = str(edge.get("from") or ""), str(edge.get("to") or "")
        if src and dst:
            out.setdefault(dst, set()).add(src)
    return out


# --------------------------------------------------------------------------- #
# 四个状态列的事实抽取
# --------------------------------------------------------------------------- #
def _goal_facts(ledger: dict) -> tuple[list[dict], dict[str, list[str]]]:
    """目标列 → (目标清单, 能力码 → 命中它的目标 id)。

    目标来自账本 ``goals/1`` 的 ``items``。**当前 items 为空数组**，此时目标列
    没有真实数据——如实显示「目标未登记」，不拿 next_queue 之类的东西冒充目标
    （那是规划，不是目标）。

    目标与能力点的关联键：``success_criteria`` 里 ``metric`` 为 ``cap_level``
    或 ``level_progress`` 的判据，其 ``target`` 就是能力码（与
    ``planner/goal_loop.py`` 的取法一致）。
    """
    goals = (ledger or {}).get("goals") or {}
    items = goals.get("items") if isinstance(goals, dict) else None
    items = items if isinstance(items, list) else []
    out: list[dict] = []
    hit: dict[str, list[str]] = {}
    for goal in items:
        if not isinstance(goal, dict):
            continue
        gid = str(goal.get("goal_id") or "")
        criteria = goal.get("success_criteria") or []
        targets: list[str] = []
        for item in criteria:
            if not isinstance(item, dict):
                continue
            if str(item.get("metric") or "") not in ("cap_level", "level_progress"):
                continue
            target = str(item.get("target") or "")
            if target:
                targets.append(target)
                hit.setdefault(target, []).append(gid)
        out.append({
            "id": gid,
            "description": str(goal.get("description") or ""),
            "status": str(goal.get("status") or ""),
            "targets": sorted(set(targets)),
            "criteria": [
                {"id": str(c.get("id") or ""), "metric": str(c.get("metric") or ""),
                 "target": str(c.get("target") or ""), "op": str(c.get("op") or ""),
                 "value": c.get("value"), "baseline": c.get("baseline")}
                for c in criteria if isinstance(c, dict)
            ],
        })
    return out, hit


def _evidence_facts(evidence: dict, code: str) -> dict:
    """某能力点的证据四态事实。

    四态**只读不判**：优先用证据账本冻结的 ``state``；旧账本没有该字段时由
    :func:`evidence.ledger.resolve_state` 用同一套判定补齐（与 ``planner/plan.py``
    同一口径）。``missing`` 里的路径按缺失态计入，同一路径不重复计。
    """
    caps = (evidence or {}).get("capabilities") or {}
    cap = caps.get(code) if isinstance(caps, dict) else None
    cap = cap if isinstance(cap, dict) else {}
    sources = (evidence or {}).get("sources") or {}
    counts = {state: 0 for state in ALL_STATES}
    items: list[dict] = []
    seen: set[str] = set()
    for raw in cap.get("evidence") or []:
        if not isinstance(raw, dict):
            continue
        state = resolve_state(raw, sources)
        path = str(raw.get("path") or "")
        counts[state] = counts.get(state, 0) + 1
        seen.add(path)
        items.append({
            "path": path,
            "kind": str(raw.get("kind") or ""),
            "state": state,
            "label": STATE_LABEL.get(state, state),
            "tag": STATE_TAG.get(state, state),
            "kind_label": KIND_LABEL.get(str(raw.get("kind") or ""), str(raw.get("kind") or "")),
            "bound": raw.get("sha256") is not None,
        })
    for path in cap.get("missing") or []:
        key = str(path)
        if key in seen:
            continue
        counts["missing"] = counts.get("missing", 0) + 1
        items.append({
            "path": key, "kind": "", "state": "missing",
            "label": STATE_LABEL["missing"], "tag": STATE_TAG["missing"],
            "kind_label": "", "bound": False,
        })
    return {"counts": counts, "items": items, "total": sum(counts.values())}


def _plan_facts(ledger: dict) -> tuple[list[dict], list[dict]]:
    """规划列 → (下一轮队列, 工作项)。两者都按能力码索引。"""
    model = (ledger or {}).get("capability_model") or {}
    queue: list[dict] = []
    for item in model.get("next_queue") or []:
        if not isinstance(item, dict):
            continue
        queue.append({
            "code": str(item.get("code") or ""),
            "name": str(item.get("name") or ""),
            "level": str(item.get("level") or ""),
            "target_level": str(item.get("target_level") or ""),
            "action": str(item.get("action") or ""),
            "missing_evidence": [str(x) for x in (item.get("missing_evidence") or [])],
            "rank": item.get("rank"),
        })
    work: list[dict] = []
    for item in (ledger or {}).get("work_items") or []:
        if not isinstance(item, dict):
            continue
        work.append({
            "id": str(item.get("id") or ""),
            "scope": str(item.get("scope") or ""),
            "status": str(item.get("status") or ""),
            "severity": str(item.get("severity") or ""),
            "title": str(item.get("title") or ""),
            "detail": str(item.get("detail") or ""),
        })
    return queue, work


def _capability_view(code: str, reg_cap: dict, ledger_cap: dict, evidence: dict,
                     plan: dict) -> dict:
    """一个能力点的四态视图（供模块行展开与钻取用）。"""
    ev = _evidence_facts(evidence, code)
    queue_item = plan["queue_by_code"].get(code)
    work_items = plan["work_by_code"].get(code, [])
    return {
        "code": code,
        "name": str(ledger_cap.get("name") or reg_cap.get("name") or code),
        "domain": str(ledger_cap.get("domain") or reg_cap.get("domain") or ""),
        "level": str(ledger_cap.get("level_code") or ""),
        "level_code": ledger_cap.get("level"),
        "completion": ledger_cap.get("completion"),
        "tier": str(ledger_cap.get("evidence_tier") or ""),
        "binding_status": str(ledger_cap.get("binding_status") or ""),
        "status": str(ledger_cap.get("status") or ""),
        "next_level": ledger_cap.get("next_level"),
        "next_action": str(ledger_cap.get("next_action") or ""),
        "impl": list(reg_cap.get("impl") or []),
        "tests": list(reg_cap.get("tests") or []),
        "test_records": list(reg_cap.get("test_records") or []),
        "evidence": ev,
        "queue": queue_item,
        "work_items": work_items,
        "goals": plan["goal_hits"].get(code, []),
    }


# --------------------------------------------------------------------------- #
# 版面：行清单只算一次
# --------------------------------------------------------------------------- #
def _assign_grid(module_ids: list[str]) -> dict[str, dict[str, dict[str, int]]]:
    """**版面只算这一次**：给每个模块的四个状态格发坐标。

    返回 ``{module_id: {state: {"row": 行号, "column": 列号}}}``。同一模块的四个
    格子共用同一个 ``row``——这就是「同一模块在四列里行对齐」的实现，四个状态
    不会各自算各自的坐标。行号从 1 起（表头占第 1 行），列号 2..5（1 列是模块名）。
    """
    grid: dict[str, dict[str, dict[str, int]]] = {}
    for index, mid in enumerate(module_ids):
        row = index + 2          # 表头行是第 1 行
        grid[mid] = {
            state: {"row": row, "column": col}
            for col, state in enumerate(STATE_KEYS, start=2)
        }
    return grid


# --------------------------------------------------------------------------- #
# 组装
# --------------------------------------------------------------------------- #
def build_module_row(*, graph: dict, ledger: dict, registry: dict, evidence: dict,
                     sources: dict[str, str] | None = None) -> dict:
    """组装「模块行」数据模型（``blueprint-module-row/1``）。

    :param graph: ``blueprint-graph/1``（``python3 -m blueprint.cli scan`` 的产物）
    :param ledger: 主账本 ``DECISION_LEDGER.json``
    :param registry: ``registry.json``
    :param evidence: 证据账本 ``EVIDENCE_LEDGER.json``
    :param sources: 输入文件摘要（{相对路径: sha256}），供页脚标可复算信息
    :raises ModuleRowError: 四份事实源互相矛盾时（fail-closed，不画图）
    """
    problems: list[str] = []

    reg_caps = _registry_caps(registry)
    reg_by_code = {c["code"]: c for c in reg_caps}
    ledger_by_code = _ledger_caps(ledger)
    ledger_modules = _ledger_modules(ledger)

    graph_modules, path_to_id = _graph_modules(graph)
    graph_caps = _cap_components(graph)
    graph_cap_codes = set(graph_caps)

    ev_caps = (evidence or {}).get("capabilities") or {}
    ev_cap_codes = set(ev_caps) if isinstance(ev_caps, dict) else set()

    # ---- 一致性核对（fail-closed）----
    reg_codes, ledger_codes = set(reg_by_code), set(ledger_by_code)
    for code in sorted(reg_codes - ledger_codes):
        problems.append(f"registry 声明了能力点 {code}，账本 capability_model 里没有")
    for code in sorted(ledger_codes - reg_codes):
        problems.append(f"账本 capability_model 有能力点 {code}，registry 里没有声明")
    for code in sorted(ledger_codes - graph_cap_codes):
        problems.append(
            f"能力点 {code} 不在图纸里：请重跑 "
            f"`python3 -m blueprint.cli scan --root . --registry governance/registry.json`")
    for code in sorted(ev_cap_codes - ledger_codes):
        problems.append(f"证据账本里有能力点 {code}，账本 capability_model 里没有")
    for code in sorted(ledger_codes - ev_cap_codes):
        problems.append(f"能力点 {code} 没有证据账本记录：请重跑证据账本 build")
    if problems:
        raise ModuleRowError(problems)

    # ---- 规划与目标的事实 ----
    goals, goal_hits = _goal_facts(ledger)
    queue, work_items = _plan_facts(ledger)
    plan = {
        "queue": queue,
        "work_items": work_items,
        "queue_by_code": {q["code"]: q for q in queue if q["code"]},
        "work_by_code": {},
        "goal_hits": goal_hits,
    }
    for item in work_items:
        if item["scope"]:
            plan["work_by_code"].setdefault(item["scope"], []).append(item)

    # ---- 能力点 → 模块（按实现载体的目录归属，最深的模块优先）----
    module_paths = sorted(path_to_id, key=lambda p: (-p.count("/"), -len(p)))
    cap_modules: dict[str, list[str]] = {}
    for code, cap in reg_by_code.items():
        homes: list[str] = []
        for impl in cap["impl"]:
            owner = _owning_module(impl, module_paths, path_to_id)
            if owner and owner not in homes:
                homes.append(owner)
        cap_modules[code] = sorted(homes)
    caps_by_module: dict[str, list[str]] = {}
    for code, homes in cap_modules.items():
        for home in homes:
            caps_by_module.setdefault(home, []).append(code)

    # ---- 能力点 → 它被测到的模块（测试文件所在目录）----
    # 「改这个模块会波及谁」落到能力点上，靠的就是这条：模块 A 改了，A 里
    # 能力点的**测试**住在受影响的模块 B 里 → 那些能力点受影响。
    cap_test_modules: dict[str, list[str]] = {}
    for code, cap in reg_by_code.items():
        homes: list[str] = []
        for path in list(cap["tests"]) + list(cap["test_records"]):
            owner = _owning_module(path, module_paths, path_to_id)
            if owner and owner not in homes:
                homes.append(owner)
        cap_test_modules[code] = sorted(homes)

    # ---- 影响：谁依赖本模块 ----
    dependents = _dependents(graph)
    module_components: dict[str, list[str]] = {}
    for edge in (graph or {}).get("edges", []):
        if not isinstance(edge, dict) or edge.get("kind") != "contains":
            continue
        src, dst = str(edge.get("from") or ""), str(edge.get("to") or "")
        if src.startswith("module:") and dst.startswith("component:"):
            module_components.setdefault(src, []).append(dst)
    comp_owner: dict[str, str] = {}
    for mid, comps in module_components.items():
        for comp in comps:
            comp_owner.setdefault(comp, mid)
    module_path_of = {m["id"]: m["path"] for m in graph_modules}

    # ---- 未归属目录模块的能力点 ----
    # 有些能力点**已声明但还没有实现载体**（如尚未开工的能力点）：图纸里没有
    # 它的组件，它就没有目录模块可归。这类能力点若直接丢掉，恰恰会丢掉规划
    # 队列里最该被看见的那一条。所以单开一行如实标出，而不是让它消失。
    unmapped = sorted(code for code in reg_by_code if not cap_modules.get(code))
    if unmapped:
        graph_modules.append({
            "id": "module:(unassigned)",
            "path": "",
            "label": "（尚未归属目录模块）",
            "depth": 0,
            "parent": "",
            "children": [],
        })

    # ---- 版面：行清单只算一次 ----
    # 四列共用这一份行号——同一模块在四列里落在同一行，是「能拿眼睛比」的前提。
    module_ids = [m["id"] for m in graph_modules]
    grid = _assign_grid(module_ids)

    rows: list[dict] = []
    for module in graph_modules:
        mid = module["id"]
        codes = sorted(caps_by_module.get(mid, [])) or (
            unmapped if mid == "module:(unassigned)" else [])
        cap_views = [_capability_view(code, reg_by_code[code], ledger_by_code[code],
                                      evidence, plan) for code in codes]
        goal_ids = sorted({gid for code in codes for gid in goal_hits.get(code, [])})
        impact = _impact_of_module(mid, module_components, dependents,
                                   comp_owner, caps_by_module, cap_test_modules,
                                   module_path_of)
        rows.append({
            "id": mid,
            "path": module["path"],
            "label": module["label"],
            "depth": module["depth"],
            "parent": module["parent"],
            "children": module["children"],
            "grid": grid[mid],
            "component_count": len(module_components.get(mid, [])),
            "capability_codes": codes,
            "capabilities": cap_views,
            "cells": {
                "goal": {
                    "available": bool(goals),
                    "goal_ids": goal_ids,
                    "count": len(goal_ids),
                    "note": "" if goals else "目标未登记（账本 goals.items 为空数组）",
                },
                "current": {
                    "count": len(cap_views),
                    "level_max": _max_level(cap_views),
                    "states": _state_rollup(cap_views),
                    "tiers": _tier_rollup(cap_views),
                },
                "plan": {
                    "queue": [q for q in queue if q["code"] in codes],
                    "work_items": [w for w in work_items if w["scope"] in codes],
                    "count": len([q for q in queue if q["code"] in codes])
                             + len([w for w in work_items if w["scope"] in codes]),
                },
                "impact": impact,
            },
        })

    # ---- 健康度：从上面已算好的同源事实推导，不新增任何事实 ----
    for row in rows:
        row["health"] = _health_of(row)

    unmapped = sorted(code for code in reg_by_code if not cap_modules.get(code))
    diff = _diff_of_rows(rows, plan)

    model = {
        "schema": SCHEMA,
        "root": ".",
        "states": list(STATE_KEYS),
        "state_title": dict(STATE_TITLE),
        "state_source": dict(STATE_SOURCE),
        "state_color": {k: {"fg": v[0], "bg": v[1]} for k, v in STATE_COLOR.items()},
        "diff_color": {k: {"fg": v[0], "bg": v[1]} for k, v in DIFF_COLOR.items()},
        "diff_title": dict(DIFF_TITLE),
        "state_label": dict(STATE_LABEL),
        "state_tag": dict(STATE_TAG),
        "label_col_width": LABEL_COL_WIDTH,
        "state_col_width": STATE_COL_WIDTH,
        "col_gap": COL_GAP,
        "columns": [
            {"key": "label", "title": "模块", "width": LABEL_COL_WIDTH, "index": 1},
            *[{"key": s, "title": STATE_TITLE[s], "width": STATE_COL_WIDTH,
               "index": i + 2, "source": STATE_SOURCE[s]} for i, s in enumerate(STATE_KEYS)],
        ],
        "ledger_modules": ledger_modules,
        "goals": goals,
        "rows": rows,
        "unmapped_capabilities": unmapped,
        "diff": diff,
        "health_rule": HEALTH_RULE,
        "health_order": list(HEALTH_ORDER),
        "health_levels": {k: dict(v) for k, v in HEALTH_LEVELS.items()},
        "health_summary": {
            level: len([r for r in rows if r["health"]["level"] == level])
            for level in HEALTH_ORDER
        },
        "summary": _summary(rows, goals, queue, work_items, unmapped),
        "sources": dict(sources or {}),
    }
    model["digest"] = _digest(model)
    return model


def _owning_module(path: str, module_paths: list[str], path_to_id: dict[str, str]) -> str:
    """实现载体属于哪个模块（最深的模块优先）。

    目录可能落在多级目录下（如 ``templates/index.html.template`` 属于
    ``templates``，``examples/demo-shop/src/api/x.py`` 属于最深的
    ``examples/demo-shop/src/api``）。
    """
    normalized = str(path or "").replace("\\", "/")
    for module_path in module_paths:
        if normalized == module_path or normalized.startswith(module_path + "/"):
            return path_to_id[module_path]
    return ""


def _impact_of_module(mid: str, module_components: dict[str, list[str]],
                      dependents: dict[str, set[str]], comp_owner: dict[str, str],
                      caps_by_module: dict[str, list[str]],
                      cap_test_modules: dict[str, list[str]],
                      module_path_of: dict[str, str]) -> dict:
    """影响列：改这个模块会波及哪些模块与能力点。

    口径：``depends`` 边的**反向邻接**——本模块的组件被谁依赖，就波及谁。
    自身与祖先模块不算「波及」（那是包含关系，不是影响）。

    受影响的能力点 = 两种来源去重合并：

    * 实现住在受影响模块里的能力点（改那边 → 这边的实现要跟着改）；
    * **测试**住在受影响模块里的能力点（改这边 → 那边的测试会红 → 那些能力点
      的验证受影响）。
    """
    own = set(module_components.get(mid, []))
    affected_components: set[str] = set()
    frontier = set(own)
    while frontier:
        nxt: set[str] = set()
        for comp in frontier:
            for dep in dependents.get(comp, set()):
                if dep in affected_components or dep in own:
                    continue
                affected_components.add(dep)
                nxt.add(dep)
        frontier = nxt
    affected_modules = sorted({comp_owner[c] for c in affected_components
                                if c in comp_owner and comp_owner[c] != mid})
    affected_caps: set[str] = set()
    for other in affected_modules:
        affected_caps.update(caps_by_module.get(other, []))
        for code, homes in cap_test_modules.items():
            if other in homes:
                affected_caps.add(code)
    affected_caps.discard("")
    return {
        "affected_modules": affected_modules,
        "affected_module_paths": [module_path_of.get(m, m) for m in affected_modules],
        "affected_module_count": len(affected_modules),
        "affected_capabilities": sorted(affected_caps),
        "affected_capability_count": len(affected_caps),
        "affected_component_count": len(affected_components),
    }


def _max_level(caps: list[dict]) -> str:
    levels = [str(c.get("level") or "") for c in caps if str(c.get("level") or "")]
    return max(levels) if levels else ""


def _state_rollup(caps: list[dict]) -> dict[str, int]:
    out = {state: 0 for state in ALL_STATES}
    for cap in caps:
        for state, count in (cap["evidence"]["counts"] or {}).items():
            out[state] = out.get(state, 0) + int(count or 0)
    return out


def _tier_rollup(caps: list[dict]) -> dict[str, int]:
    out: dict[str, int] = {}
    for cap in caps:
        tier = str(cap.get("tier") or "")
        if tier:
            out[tier] = out.get(tier, 0) + 1
    return out


def _diff_of_rows(rows: list[dict], plan: dict) -> list[dict]:
    """差异列：只列状态真正变了的能力点。

    四类（与 ``render_diff`` 的新增 / 删除 / 修改同一套语义）：

    * ``added`` 新增 —— 规划里有、但现状还没有实现载体（计划中的新能力点）；
    * ``removed`` 消失 —— 现状声明了实现载体、但证据判定为缺失（载体已不在）；
    * ``level`` 级别变化 —— 规划的目标等级与现状等级不同；
    * ``evidence`` 证据态变化 —— 证据四态里存在非 ``bound_match`` 的状态
      （证据与「已绑定且匹配」的期望态有差距）。
    """
    out: list[dict] = []
    for row in rows:
        entries: list[dict] = []
        for cap in row["capabilities"]:
            code = cap["code"]
            queue = cap.get("queue")
            states = cap["evidence"]["counts"] or {}
            if queue and not cap["impl"]:
                entries.append({"kind": "added", "code": code, "name": cap["name"],
                                "detail": f"规划中，尚未有实现载体（目标 {queue['target_level'] or queue['level']}）"})
            if cap["impl"] and states.get("missing"):
                entries.append({"kind": "removed", "code": code, "name": cap["name"],
                                "detail": f"{states['missing']} 条实现载体已被判为缺失"})
            if queue and queue.get("target_level") and queue["target_level"] != cap["level"]:
                entries.append({"kind": "level", "code": code, "name": cap["name"],
                                "detail": f"现状 {cap['level']} → 规划 {queue['target_level']}"})
            weak = {s: n for s, n in states.items() if s != "bound_match" and n}
            if weak:
                detail = "、".join(
                    f"{STATE_LABEL.get(s, s)} {n}" for s, n in sorted(weak.items()))
                entries.append({"kind": "evidence", "code": code, "name": cap["name"],
                                "detail": detail})
        if entries:
            out.append({"module_id": row["id"], "path": row["path"], "entries": entries})
    return out


def _summary(rows: list[dict], goals: list[dict], queue: list[dict],
             work_items: list[dict], unmapped: list[str]) -> dict:
    """页眉的一行统计。

    能力点**按能力码去重**——一个能力点的实现可能跨两个目录（如同时在
    ``scripts/`` 与 ``templates/``），它在模块树上出现两次，但**它是一个能力点**。
    """
    caps = [c for row in rows for c in row["capabilities"]]
    unique = {c["code"]: c for c in caps}
    return {
        "modules": len([r for r in rows if r["id"] != "module:(unassigned)"]),
        "capabilities": len(unique),
        "capability_placements": len(caps),
        "goals": len(goals),
        "goal_registered": bool(goals),
        "queue": len(queue),
        "work_items": len(work_items),
        "unmapped_capabilities": len(unmapped),
        "evidence_total": sum(c["evidence"]["total"] for c in unique.values()),
    }


def _health_of(row: dict) -> dict:
    """从**同源事实**推导一个模块的健康度（聚焦钻取首屏的排序依据）。

    纪律：这里不产生任何新事实，只把 row 里已有的四态计数 / 规划 / 影响 /
    未归属状态翻译成人能一眼看懂的信号与档位。每条信号都带 ``fact``（数字），
    测试可逐条回算；档位 = 最高严重度信号，不靠人工指定颜色。

    为什么 ``path_only`` 不决定档位：它是「有路径但没绑摘要」的弱证据态，
    在本仓 22 个能力点里普遍存在（scripts 79/101、templates 36/47），若把它
    判成警告，所有有数据的模块会同色，首屏反而看不出谁不对劲。所以降级为
    info，只在卡片上显示比例，档位留给真正的硬伤与规划积压。
    """
    cur = row["cells"]["current"]
    states = {str(k): int(v or 0) for k, v in (cur.get("states") or {}).items()}
    ncap = int(cur.get("count") or 0)
    total = int(sum(states.values()))
    plan = row["cells"]["plan"]
    impact = row["cells"]["impact"]

    signals: list[dict] = []

    def signal(sid: str, severity: str, label: str, fact: int) -> None:
        signals.append({"id": sid, "severity": severity,
                        "label": label, "fact": int(fact)})

    # ---- 硬伤（红）：这些才是「不对劲」，必须一眼看到 ----
    if states.get("bound_mismatch"):
        signal("evidence_mismatch", "critical",
               f"{states['bound_mismatch']} 条证据摘要不符", states["bound_mismatch"])
    if states.get("missing"):
        signal("evidence_missing", "critical",
               f"{states['missing']} 条声明载体缺失", states["missing"])
    if ncap and total == 0:
        signal("capability_without_evidence", "critical",
               f"{ncap} 个能力点没有任何证据记录", ncap)
    if row["id"] == "module:(unassigned)" and ncap:
        signal("unmapped_capability", "critical",
               f"{ncap} 个能力点尚未归属目录模块", ncap)

    # ---- 关注（黄）：规划积压 ----
    high = [w for w in (plan.get("work_items") or [])
            if str(w.get("severity") or "") == "high"]
    if high:
        signal("work_high", "warning", f"{len(high)} 条高优先级工作项", len(high))
    if plan.get("count"):
        signal("plan_pending", "warning", f"{plan['count']} 条规划待办", plan["count"])

    # ---- 事实信息（不决定档位，只让卡片可解释）----
    weak = int(states.get("path_only") or 0)
    if weak and total:
        signal("evidence_weak", "info", f"{weak}/{total} 条证据仅路径未绑摘要", weak)
    blast = int(impact.get("affected_module_count") or 0)
    if blast:
        signal("impact_blast", "info", f"波及 {blast} 个模块", blast)

    # ---- 档位 = 最高严重度信号；空模块单列灰档，不冒充健康 ----
    if ncap == 0:
        level = "empty"
        signal("no_capability", "info", "未登记能力点", 0)
    else:
        ranked = [s["severity"] for s in signals if s["severity"] != "info"]
        level = ("critical" if "critical" in ranked
                 else "warning" if "warning" in ranked else "ok")

    meta = HEALTH_LEVELS[level]
    return {
        "rule": HEALTH_RULE,
        "level": level,
        "level_label": meta["label"],
        "color": {"fg": meta["fg"], "bg": meta["bg"]},
        "signals": signals,
        "facts": {
            "capability_count": ncap,
            "evidence_counts": {s: states.get(s, 0) for s in ALL_STATES},
            "evidence_total": total,
            "plan_count": int(plan.get("count") or 0),
            "impact_module_count": blast,
        },
    }


def _digest(model: dict) -> str:
    """数据摘要（sha256）：同输入必得同摘要，页脚用它标「这批数出自哪一版」。

    摘要算在**除 digest 自身以外**的全部模型内容上，所以它同时是「模型内容
    是否变过」的判据。
    """
    payload = {k: v for k, v in model.items() if k != "digest"}
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def file_digest(path: str | Path) -> str:
    """输入文件的 sha256（页脚的可复算信息）。"""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


# --------------------------------------------------------------------------- #
# 自检（CLI --check 用）
# --------------------------------------------------------------------------- #
def check_module_row(model: dict) -> list[str]:
    """模型自检：返回问题清单，空列表＝通过。

    查的是「模型内部是否自洽」——坐标是否唯一、每行是否都有四列、状态取值是否
    在合法集合内、路径是否相对 root。
    """
    problems: list[str] = []
    if not isinstance(model, dict):
        return ["模型必须是对象"]
    if model.get("schema") != SCHEMA:
        problems.append(f"schema 应为 {SCHEMA}，实际 {model.get('schema')!r}")
    if model.get("root") != ".":
        problems.append(f"root 应为 '.'，实际 {model.get('root')!r}")

    seen_rows: dict[int, str] = {}
    for row in model.get("rows") or []:
        mid = str(row.get("id") or "")
        grid = row.get("grid") or {}
        rows_used = {cell.get("row") for cell in grid.values()}
        if len(rows_used) != 1:
            problems.append(f"{mid}: 四个状态格没有共用同一个行号（{sorted(rows_used)}）")
        for state in STATE_KEYS:
            if state not in grid:
                problems.append(f"{mid}: 缺少 {state} 列的坐标")
        for cell in grid.values():
            row_no = cell.get("row")
            # 同一模块的四个状态格**共用一个行号**（这正是行对齐的实现），
            # 所以只有「不同模块抢同一个行号」才是冲突。
            owner = seen_rows.setdefault(row_no, mid)
            if owner != mid:
                problems.append(f"{mid}: 行号 {row_no} 已被 {owner} 占用")
        for path in [str(row.get("path") or "")]:
            if path.startswith("/") or ".." in path.split("/"):
                problems.append(f"{mid}: 路径必须是 root 相对路径：{path!r}")

    for cap in [c for row in (model.get("rows") or []) for c in (row.get("capabilities") or [])]:
        for item in cap.get("evidence", {}).get("items", []):
            if str(item.get("state") or "") not in ALL_STATES:
                problems.append(f"{cap.get('code')}: 非法证据状态 {item.get('state')!r}")
            path = str(item.get("path") or "")
            if path.startswith("/"):
                problems.append(f"{cap.get('code')}: 证据路径泄露绝对路径：{path!r}")

    # 健康度必须能从同源事实复算：档位、配色、规则版本都不许手改。
    for row in model.get("rows") or []:
        mid = str(row.get("id") or "")
        health = row.get("health")
        if not isinstance(health, dict):
            problems.append(f"{mid}: 缺少健康度字段")
            continue
        if health.get("rule") != HEALTH_RULE:
            problems.append(f"{mid}: 健康度规则版本不符（{health.get('rule')!r}）")
        level = health.get("level")
        if level not in HEALTH_LEVELS:
            problems.append(f"{mid}: 非法健康档位 {level!r}")
            continue
        meta = HEALTH_LEVELS[level]
        if health.get("color") != {"fg": meta["fg"], "bg": meta["bg"]}:
            problems.append(f"{mid}: 健康度配色不是复用的证据四态色板")
        try:
            recomputed = _health_of(row)
        except (KeyError, TypeError) as exc:
            problems.append(f"{mid}: 健康度无法复算（{exc}）")
            continue
        if health != recomputed:
            problems.append(f"{mid}: 健康度与事实对不上（档位/信号被手改？）")

    if model.get("digest") != _digest(model):
        problems.append("数据摘要与模型内容对不上（模型被手改过？）")
    return problems
