"""数据流行：把图纸的 depends 边做成一张能钻取、能四态对读的图。

这一行是什么
------------
对象维度 7 行里的「数据流」这一行。真实骨架来自 ``blueprint-graph/1`` 的
``depends`` 边（本仓 243 条，全是 component→component 的源码 import 依赖）。

**诚实边界**：这不是运行时的数据流，是**源码级依赖骨架**——图纸里只有这一种
依赖事实，不拿它冒充"哪个变量流到哪个函数"。页面会写明这一点。

四状态取自哪里
--------------
* 现状 (current)  = 真实 depends 边：本组件依赖谁（出边）/ 谁依赖它（入边）；
* 影响 (impact)   = 反向依赖闭包：改这个组件会波及哪些组件 / 模块 / 能力点；
* 规划 (plan)     = 它承载的能力点在 next_queue / work_items 里的条目；
* 目标 (goal)     = 账本 goals.items（当前为空 → 如实标未登记）。

**判定不在这里重造**：邻接用 :func:`blueprint.module_row._dependents`、归属用
:func:`_owning_module`、能力点载体用 :func:`_cap_components`——与模块行同一套，
改判定只改那里。

纪律：纯标准库、只读、不写盘；路径相对 root；fail-closed；确定性摘要。
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from .module_row import (  # noqa: E402  同一套邻接/归属/证据判定，不重造
    _cap_components, _dependents, _evidence_facts, _goal_facts, _owning_module,
)

SCHEMA = "blueprint-data-flow/1"

STATE_KEYS: tuple[str, ...] = ("goal", "current", "plan", "impact")
STATE_TITLE: dict[str, str] = {
    "goal": "目标", "current": "现状", "plan": "规划", "impact": "影响",
}
STATE_SOURCE: dict[str, str] = {
    "goal": "账本 goals.items",
    "current": "图纸 depends 边（源码 import 依赖）",
    "plan": "账本 next_queue + work_items（按承载的能力点）",
    "impact": "depends 反向闭包",
}

#: 健康档：颜色复用证据四态色板（module_row.HEALTH_LEVELS 同源）。
HEALTH_RULE = "data-flow-health/1"
HEALTH_ORDER: tuple[str, ...] = ("attention", "warning", "ok", "empty")
HEALTH_OF: dict[str, tuple[str, str]] = {
    "attention": ("需处理", "bound_mismatch"),
    "warning": ("需关注", "path_only"),
    "ok": ("健全", "bound_match"),
    "empty": ("无依赖", "missing"),
}

#: 被依赖达到这个数就算热点（改它波及广）。阈值写进模型供复算与测试。
HOT_DEGREE = 5


class DataFlowError(ValueError):
    """事实源不自洽时抛出——fail-closed。"""

    def __init__(self, problems: Any) -> None:
        self.problems = [str(p) for p in problems]
        super().__init__("；".join(self.problems))


def _closure(start: str, reverse: dict[str, set[str]]) -> set[str]:
    """从 start 沿反向邻接（谁依赖我）走传递闭包。"""
    seen: set[str] = set()
    frontier = set(reverse.get(start, set()))
    while frontier:
        nxt: set[str] = set()
        for node in frontier:
            if node in seen or node == start:
                continue
            seen.add(node)
            nxt.update(reverse.get(node, set()))
        frontier = nxt
    return seen


def build_data_flow(*, graph: dict, ledger: dict, registry: dict,
                    evidence: dict | None = None,
                    sources: dict[str, str] | None = None) -> dict:
    """组装「数据流」行模型（``blueprint-data-flow/1``）。

    :param graph: ``blueprint-graph/1``（``blueprint.cli scan`` 产物）
    :param ledger: 主账本
    :param registry: registry.json
    :param evidence: 证据账本（可选；给了才在现状列显示能力点四态）
    :param sources: 输入文件摘要
    """
    problems: list[str] = []
    nodes = {n["id"]: n for n in (graph or {}).get("nodes", [])
             if isinstance(n, dict) and n.get("id")}
    comps = {nid: n for nid, n in nodes.items() if n.get("type") == "component"}

    edges = [e for e in (graph or {}).get("edges", [])
             if isinstance(e, dict) and e.get("kind") == "depends"]
    forward: dict[str, set[str]] = {}   # 我依赖谁
    reverse: dict[str, set[str]] = {}   # 谁依赖我
    for e in edges:
        src, dst = str(e.get("from") or ""), str(e.get("to") or "")
        if src not in comps or dst not in comps:
            problems.append(f"depends 边端点不是组件：{src} → {dst}")
            continue
        forward.setdefault(src, set()).add(dst)
        reverse.setdefault(dst, set()).add(src)
    if problems:
        raise DataFlowError(problems)

    # 模块归属与能力点载体（复用模块行，不重造）
    gm, path_to_id = _module_tree(graph)
    module_paths = sorted(path_to_id, key=lambda p: (-p.count("/"), -len(p)))
    comp_module: dict[str, str] = {}
    for nid, node in comps.items():
        path = str(node.get("path") or "")
        comp_module[nid] = _owning_module(path, module_paths, path_to_id) if path else ""

    cap_components = _cap_components(graph)
    comp_caps: dict[str, list[str]] = {}
    for code, cids in cap_components.items():
        for cid in cids:
            comp_caps.setdefault(cid.split(":", 1)[1], []).append(code)

    # 规划索引
    model = (ledger or {}).get("capability_model") or {}
    queue = {str(q.get("code")): q for q in model.get("next_queue") or []
             if isinstance(q, dict) and q.get("code")}
    work: dict[str, list[dict]] = {}
    for w in (ledger or {}).get("work_items") or []:
        if isinstance(w, dict) and w.get("scope"):
            work.setdefault(str(w["scope"]), []).append({
                "id": str(w.get("id") or ""), "status": str(w.get("status") or ""),
                "severity": str(w.get("severity") or ""),
                "title": str(w.get("title") or ""),
            })

    goals, goal_hits = _goal_facts(ledger)
    module_of = {m["id"]: str(m.get("path") or m.get("label") or "")
                 for m in gm}

    rows: list[dict] = []
    for nid, node in comps.items():
        path = str(node.get("path") or "")
        out = sorted(forward.get(nid, set()))
        inn = sorted(reverse.get(nid, set()))
        affected = _closure(nid, reverse)
        affected_modules = sorted({comp_module[c] for c in affected
                                   if comp_module.get(c)})
        affected_caps = sorted({code for c in affected
                                for code in comp_caps.get(c, [])})
        codes = sorted(set(comp_caps.get(path, [])))
        ev_counts = {s: 0 for s in ("bound_match", "bound_mismatch", "path_only", "missing")}
        for code in codes:
            facts = _evidence_facts(evidence or {}, code)
            for state, n in (facts.get("counts") or {}).items():
                ev_counts[state] = ev_counts.get(state, 0) + int(n or 0)
        plan_q = [queue[code] for code in codes if code in queue]
        plan_w = [w for code in codes for w in work.get(code, [])]

        degree = len(inn)
        weak = ev_counts["bound_mismatch"] + ev_counts["missing"]
        if weak:
            health, why = "attention", f"承载能力点有 {weak} 条异常证据"
        elif degree >= HOT_DEGREE:
            health, why = "warning", f"被 {degree} 个组件依赖（热点）"
        elif out or inn:
            health, why = "ok", "有正常依赖"
        else:
            health, why = "empty", "图纸里没有依赖边"

        cells = {
            "goal": {
                "available": bool(goals),
                "count": len({gid for code in codes for gid in goal_hits.get(code, [])}),
                "note": "" if goals else "目标未登记（账本 goals.items 为空数组）",
            },
            "current": {"out_degree": len(out), "in_degree": degree,
                        "evidence": ev_counts},
            "plan": {"queue": plan_q, "work_items": plan_w,
                     "count": len(plan_q) + len(plan_w)},
            "impact": {
                "affected_components": len(affected),
                "affected_modules": affected_modules,
                "affected_module_paths": [module_of.get(m, m) for m in affected_modules],
                "affected_capabilities": affected_caps,
            },
        }
        rows.append({
            "id": nid, "path": path,
            "label": path.rsplit("/", 1)[-1] if path else nid,
            "module": comp_module.get(nid) or "",
            "module_path": module_of.get(comp_module.get(nid, ""), ""),
            "capability_codes": codes,
            "health": health, "health_label": HEALTH_OF[health][0],
            "color_key": HEALTH_OF[health][1], "why": why,
            "cells": cells,
            "in": [{"id": p, "path": str(comps[p].get("path") or "")} for p in inn],
            "out": [{"id": p, "path": str(comps[p].get("path") or "")} for p in out],
        })

    rank = {h: i for i, h in enumerate(HEALTH_ORDER)}
    # 同档按被依赖度降序：最热的排最前，一眼看到改哪里波及最广。
    rows.sort(key=lambda r: (rank.get(r["health"], 99),
                             -r["cells"]["current"]["in_degree"], r["path"]))

    hsum = {h: len([r for r in rows if r["health"] == h]) for h in HEALTH_ORDER}
    model = {
        "schema": SCHEMA, "root": ".",
        "rule": HEALTH_RULE, "hot_degree": HOT_DEGREE,
        "states": list(STATE_KEYS), "state_title": dict(STATE_TITLE),
        "state_source": dict(STATE_SOURCE),
        "health_order": list(HEALTH_ORDER),
        "health_levels": {h: {"label": HEALTH_OF[h][0], "key": HEALTH_OF[h][1]}
                          for h in HEALTH_ORDER},
        "health_summary": hsum,
        "rows": rows,
        "goal_registered": bool(goals),
        "summary": {
            "components": len(comps),
            "depends_edges": len(edges),
            "hotspots": hsum["warning"] + hsum["attention"],
            "with_capability": len([r for r in rows if r["capability_codes"]]),
        },
        "sources": dict(sources or {}),
    }
    model["digest"] = _digest(model)
    return model


def _module_tree(graph: dict) -> tuple[list[dict], dict[str, str]]:
    """只借模块行的树构造，不改它。"""
    from .module_row import _graph_modules
    return _graph_modules(graph)


def _digest(model: dict) -> str:
    payload = {k: v for k, v in model.items() if k != "digest"}
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def file_digest(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_data_flow(model: dict) -> list[str]:
    problems: list[str] = []
    if not isinstance(model, dict):
        return ["模型必须是对象"]
    if model.get("schema") != SCHEMA:
        problems.append(f"schema 应为 {SCHEMA}")
    seen: set[str] = set()
    for row in model.get("rows") or []:
        path = str(row.get("path") or "")
        if path in seen:
            problems.append(f"组件路径重复：{path}")
        seen.add(path)
        if path.startswith("/") or ".." in path.split("/"):
            problems.append(f"路径必须相对 root：{path!r}")
        h = row.get("health")
        if h not in HEALTH_ORDER:
            problems.append(f"{path}: 非法健康档 {h!r}")
        cur = row.get("cells", {}).get("current") or {}
        if int(cur.get("in_degree", -1)) < 0 or int(cur.get("out_degree", -1)) < 0:
            problems.append(f"{path}: 度数非法")
        if h == "warning" and int(cur.get("in_degree", 0)) < int(model.get("hot_degree", 5)):
            problems.append(f"{path}: 标了热点但被依赖数未达阈值")
    if sum((model.get("health_summary") or {}).values()) != len(model.get("rows") or []):
        problems.append("健康档计数与行数对不上")
    if model.get("digest") != _digest(model):
        problems.append("数据摘要与模型内容对不上（模型被手改过？）")
    return problems
