"""图系总览：把已生成的图串成一张「从哪看起、还缺什么」的入口页。

为什么需要这一层
----------------
现在 ``docs/generated/`` 下已有 6 张图，加一个看板，分散在不同的命令与文件里。
使用者（非程序员）打开仓库时最需要回答的是：**我有哪些图、每张回答什么问题、
还缺什么**。人工写一份目录会随图纸变化而过期，所以本模块从各图的**真实模型**
抽取计数，从**文件存在性**判断是否已生成——目录本身也是可复算的。

纪律（关键）
------------
* **不手写数字**：每张图的计数从该图的 build 模型里取，取不到就写「未提供」，
  绝不编一个好看的数；
* **不隐瞒缺口**：7 行 × 4 列覆盖矩阵里没有图的格子如实标缺；
* 图系结构（哪张图属于哪一行）是设计决定，作为静态声明写进 BLUEPRINTS，
  但不把「覆盖状态」写死——那由文件与模型决定；
* 某张图模型构建失败时，该项标「构建失败：原因」，总览仍生成但如实显示红，
  而不是让整个入口页消失或假装那张图是好的。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

SCHEMA = "blueprint-index/1"

#: 四图位（人定的方法方向）与七行对象维度（图系骨架）。
SLOTS: tuple[tuple[str, str, str], ...] = (
    ("goal", "目标图", "要达成什么 / 怎么算达成"),
    ("map", "架构地图", "系统长什么样 / 改这里波及谁"),
    ("evidence", "证据图", "哪个绿灯名不副实 / 靠什么撑着"),
    ("work", "工作图", "下一步做什么 / 按什么顺序 / 为什么"),
)
ROW_KEYS: tuple[str, ...] = (
    "架构", "模块", "数据流", "接口契约", "行为时序", "规则决策", "本体",
)
STATE_KEYS: tuple[str, ...] = ("goal", "current", "plan", "impact")
STATE_TITLE = {"goal": "目标", "current": "现状", "plan": "规划", "impact": "影响"}

#: 每张图的静态声明。``rows`` / ``states`` 是设计归属；``file`` 决定是否已生成。
#: ``slot`` 非空表示它同时是四图位之一。
BLUEPRINTS: tuple[dict[str, Any], ...] = (
    {"id": "goal", "name": "目标图", "file": "GOAL_SNAPSHOT.html",
     "slot": "goal", "audience": "你",
     "question": "整体目标达成了没？判据逐条实算",
     "rows": [], "states": ["goal", "current"], "model": "goal_snapshot"},
    {"id": "map", "name": "架构地图", "file": "ARCHITECTURE_MAP.html",
     "slot": "map", "audience": "开发者 / AI",
     "question": "系统长什么样、改这里波及谁",
     "rows": ["架构"], "states": ["current"], "model": ""},
    {"id": "evidence", "name": "证据图", "file": "EVIDENCE_MAP.html",
     "slot": "evidence", "audience": "审计 / 你",
     "question": "哪个绿灯名不副实、靠什么撑着",
     "rows": [], "states": ["current", "plan"], "model": "evidence_map"},
    {"id": "work", "name": "工作图（看板）", "file": "../../governance/ledger-driven-dev.html",
     "slot": "work", "audience": "AI 执行者 / 你",
     "question": "下一步做什么、今日焦点与队列",
     "rows": [], "states": ["plan"], "model": ""},
    {"id": "module", "name": "模块行", "file": "MODULE_ROW.html",
     "slot": "", "audience": "你 / 开发者",
     "question": "每个模块健康吗、四状态怎么比",
     "rows": ["模块"], "states": list(STATE_KEYS), "model": "module_row"},
    {"id": "dataflow", "name": "数据流行", "file": "DATA_FLOW.html",
     "slot": "", "audience": "你 / 开发者",
     "question": "哪个组件改了波及最广",
     "rows": ["数据流"], "states": list(STATE_KEYS), "model": "data_flow"},
    {"id": "ontology", "name": "本体行", "file": "ONTOLOGY_MAP.html",
     "slot": "", "audience": "你 / 架构师",
     "question": "本体声明的语义，图纸画得出多少",
     "rows": ["本体"], "states": ["current", "impact"], "model": "ontology_map"},
)


class BlueprintIndexError(ValueError):
    def __init__(self, problems: Any) -> None:
        self.problems = [str(p) for p in problems]
        super().__init__("；".join(self.problems))


def _extract(model_key: str, model: dict | None) -> list[dict]:
    """从图的模型抽真实计数。没有模型就返回空（渲染时写「未提供」）。"""
    if not isinstance(model, dict):
        return []
    m = SCHEMA_SUMMARIES.get(model_key)
    return m(model) if m else []


def _goal_summary(m: dict) -> list[dict]:
    v = m.get("verdict") or {}
    cur = m.get("current") or {}
    return [
        {"label": "判据达成", "value": f'{v.get("met_count", "?")}/{v.get("total", "?")}'},
        {"label": "整体完成度", "value": str(cur.get("completion", "—"))},
        {"label": "目标登记", "value": "已入账本" if m.get("registered") else "未登记"},
    ]


def _evidence_summary(m: dict) -> list[dict]:
    s = m.get("summary") or {}
    h = s.get("health") or {}
    return [
        {"label": "能力点", "value": str(s.get("total", "?"))},
        {"label": "名不副实", "value": str(h.get("attention", "?"))},
        {"label": "未进待办", "value": str(s.get("unplanned_failures", "?"))},
    ]


def _module_summary(m: dict) -> list[dict]:
    s = m.get("summary") or {}
    h = m.get("health_summary") or {}
    return [
        {"label": "模块", "value": str(s.get("modules", "?"))},
        {"label": "能力点", "value": str(s.get("capabilities", "?"))},
        {"label": "需处理", "value": str(h.get("critical", "?"))},
    ]


def _flow_summary(m: dict) -> list[dict]:
    s = m.get("summary") or {}
    return [
        {"label": "组件", "value": str(s.get("components", "?"))},
        {"label": "依赖边", "value": str(s.get("depends_edges", "?"))},
        {"label": "热点", "value": str(s.get("hotspots", "?"))},
    ]


def _onto_summary(m: dict) -> list[dict]:
    cur = m.get("cells", {}).get("current") or {}
    return [
        {"label": "实体覆盖", "value": f'{cur.get("entities_drawn", "?")}/{cur.get("entities_total", "?")}'},
        {"label": "关系覆盖", "value": f'{cur.get("relations_drawn", "?")}/{cur.get("relations_total", "?")}'},
        {"label": "失明维度", "value": str(len(m.get("blind_spots_by_bc") or []))},
    ]


SCHEMA_SUMMARIES = {
    "goal_snapshot": _goal_summary,
    "evidence_map": _evidence_summary,
    "module_row": _module_summary,
    "data_flow": _flow_summary,
    "ontology_map": _onto_summary,
}


def build_index(*, models: dict[str, dict | None] | None = None,
                files: dict[str, bool] | None = None,
                errors: dict[str, str] | None = None,
                sources: dict[str, str] | None = None) -> dict:
    """组装图系总览（``blueprint-index/1``）。

    :param models: ``{图的 model key: 该图真实模型}``；没有模型时计数写「未提供」
    :param files: ``{图 id: 文件是否已生成}``；缺省视为未生成
    :param errors: ``{图 id: 构建失败原因}``；如实展示，不隐藏
    :param sources: 输入文件摘要
    """
    models = models or {}
    files = files or {}
    errors = errors or {}

    cards: list[dict] = []
    for bp in BLUEPRINTS:
        bid = str(bp["id"])
        exists = bool(files.get(bid, False))
        model_key = str(bp.get("model") or "")
        err = str(errors.get(bid) or errors.get(model_key) or "")
        model = models.get(model_key) if model_key else None
        status = "error" if err else ("ready" if exists else "missing")
        cards.append({
            "id": bid,
            "name": str(bp["name"]),
            "file": str(bp["file"]),
            "slot": str(bp.get("slot") or ""),
            "audience": str(bp.get("audience") or ""),
            "question": str(bp.get("question") or ""),
            "rows": [str(x) for x in (bp.get("rows") or [])],
            "states": [str(x) for x in (bp.get("states") or [])],
            "status": status,
            "error": err,
            "summary": _extract(str(bp.get("model") or ""), model),
        })

    # 覆盖矩阵：哪张图覆盖了这行这列（由静态归属 ∩ 文件状态决定）。
    matrix: list[dict] = []
    for row in ROW_KEYS:
        cells: list[dict] = []
        for state in STATE_KEYS:
            hits = [c["name"] for c in cards
                    if row in c["rows"] and state in c["states"] and c["status"] == "ready"]
            cells.append({"state": state, "covered_by": hits})
        matrix.append({"row": row, "cells": cells})

    slot_cards = []
    for sid, name, question in SLOTS:
        hit = next((c for c in cards if c["slot"] == sid), None)
        slot_cards.append({
            "id": sid, "name": name, "question": question,
            "status": hit["status"] if hit else "missing",
            "file": hit["file"] if hit else "",
            "name_of": hit["name"] if hit else "",
        })

    unrepped = [r["row"] for r in matrix
                if not any(c["covered_by"] for c in r["cells"])]
    ready = len([c for c in cards if c["status"] == "ready"])
    model = {
        "schema": SCHEMA, "root": ".",
        "rows": list(ROW_KEYS), "states": list(STATE_KEYS),
        "state_title": dict(STATE_TITLE),
        "slots": slot_cards, "cards": cards, "matrix": matrix,
        "summary": {
            "blueprints": len(cards),
            "ready": ready,
            "missing": len([c for c in cards if c["status"] == "missing"]),
            "error": len([c for c in cards if c["status"] == "error"]),
            "unrepresented_rows": unrepped,
        },
        "sources": dict(sources or {}),
    }
    model["digest"] = _digest(model)
    return model


def _digest(model: dict) -> str:
    payload = {k: v for k, v in model.items() if k != "digest"}
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def file_digest(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_index(model: dict) -> list[str]:
    problems: list[str] = []
    if not isinstance(model, dict):
        return ["模型必须是对象"]
    if model.get("schema") != SCHEMA:
        problems.append(f"schema 应为 {SCHEMA}")
    s = model.get("summary") or {}
    if int(s.get("ready", -1)) + int(s.get("missing", -1)) + int(s.get("error", -1)) \
            != len(model.get("cards") or []):
        problems.append("图状态计数与卡片数对不上")
    for card in model.get("cards") or []:
        if card.get("status") not in ("ready", "missing", "error"):
            problems.append(f"{card.get('id')}: 非法状态 {card.get('status')!r}")
        if card.get("status") == "error" and not card.get("error"):
            problems.append(f"{card.get('id')}: 标了失败但没写原因")
    if len(model.get("matrix") or []) != len(ROW_KEYS):
        problems.append("覆盖矩阵行数与 7 行对象维度不一致")
    for row in model.get("matrix") or []:
        if len(row.get("cells") or []) != len(STATE_KEYS):
            problems.append(f"{row.get('row')}: 状态列数不是 4")
    if model.get("digest") != _digest(model):
        problems.append("数据摘要与模型内容对不上（模型被手改过？）")
    return problems
