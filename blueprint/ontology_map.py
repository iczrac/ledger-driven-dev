"""本体行：把「本体声明了什么、图纸画得出什么」摆在一张可对账的图上。

这一行是什么
------------
7 行对象维度里的「本体」这一行。用户的核心洞察是：**图纸的词汇表比本体小得多**
——本体声明 18 实体 / 8 关系，图纸只画得出 4 实体 / 2 关系；Decision / Evidence /
Risk / Lesson 等重要语义在图上根本画不出来。

用户已拍板的定位：**本体 = 语义字典 + 对账基准**，不是普通第七行。核心机制：

    图上出现的节点/关系，本体没定义 → 判红（黑户词）
    本体声明了、图上画不出来          → 缺口清单（不是红，是能力边界）

本模块**不重造判定**：直接消费 :func:`scripts.ontology_probe.probe_ontology` 的结果，
只把每个条目附上本体里的原始定义与来源（从 ONTOLOGY.json 读），让缺口可解释。

四状态
------
* 现状 = 探针实测：绑定的 / 画不出的 / 黑户词；
* 影响 = 画不出的语义意味着哪些治理维度在图上失明（按本体声明的 bc 与 source 归类）；
* 规划 / 目标 = 如实标注未登记（没有"要画哪些"的计划，不编）。

纪律：纯标准库、只读、不写盘、fail-closed、确定性摘要。
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_ROOT), str(_ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from ontology_probe import probe_ontology  # noqa: E402  判定唯一实现处

SCHEMA = "blueprint-ontology-map/1"

STATE_TITLE = {"goal": "目标", "current": "现状", "plan": "规划", "impact": "影响"}
STATE_SOURCE = {
    "goal": "本体没有目标登记字段 → 未登记",
    "current": "ontology_probe 实测（图纸 ↔ 本体对账）",
    "plan": "没有「要画哪些语义」的计划 → 未登记",
    "impact": "本体声明的 bc / source（哪些维度在图上失明）",
}


class OntologyMapError(ValueError):
    """事实源不自洽时抛出——fail-closed。"""

    def __init__(self, problems: Any) -> None:
        self.problems = [str(p) for p in problems]
        super().__init__("；".join(self.problems))


def _defs(onto: dict, key: str) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for item in (onto or {}).get(key) or []:
        if isinstance(item, dict) and item.get("id"):
            out[str(item["id"])] = dict(item)
    return out


def build_ontology_map(*, graph: dict, onto: dict,
                       sources: dict[str, str] | None = None) -> dict:
    """组装本体行模型（``blueprint-ontology-map/1``）。

    :param graph: ``blueprint-graph/1``
    :param onto: ``verification/generated/ONTOLOGY.json``（本体派生投影）
    :param sources: 输入文件摘要
    """
    problems: list[str] = []
    try:
        probe = probe_ontology(graph, onto)
    except ValueError as exc:
        raise OntologyMapError([str(exc)]) from exc

    entity_defs = _defs(onto, "entity_types")
    relation_defs = _defs(onto, "relations")

    # 黑户词：图上用了但本体没定义——这是真正的红，不是缺口。
    for t in probe.get("undeclared_node_types") or []:
        problems.append(f"图上节点类型 {t} 在本体里没有定义（黑户词）")
    for k in probe.get("undeclared_relations") or []:
        problems.append(f"图上关系 {k} 在本体里没有定义（黑户词）")
    if problems:
        raise OntologyMapError(problems)

    def _entry(eid: str, defs: dict[str, dict], kind: str, bound: bool) -> dict:
        d = defs.get(eid) or {}
        if kind == "relation":
            detail = f"{d.get('domain', '?')} → {d.get('range', '?')}（{d.get('cardinality', '?')}）"
        else:
            detail = str(d.get("bc", "") or "")
        return {
            "id": eid, "kind": kind, "bound": bound,
            "detail": detail,
            "source": str(d.get("source") or d.get("derivation") or d.get("source_ref") or ""),
            "bc": str(d.get("bc", "") or ""),
        }

    bound_nodes = probe.get("bound_node_types") or {}
    bound_rels = probe.get("bound_relations") or []
    drawn = [_entry(eid, entity_defs, "entity", True)
             for eid in sorted(bound_nodes.values())]
    undrawn = [_entry(eid, entity_defs, "entity", False)
               for eid in probe.get("undrawable_entities") or []]
    drawn_rels = [_entry(rid, relation_defs, "relation", True)
                  for rid in sorted(bound_rels)]
    undrawn_rels = [_entry(rid, relation_defs, "relation", False)
                    for rid in probe.get("undrawable_relations") or []]

    # 影响：按 bc 归类画不出的实体——每个 bc 是一个在图上失明的治理维度。
    bc_groups: dict[str, list[str]] = {}
    for e in undrawn:
        bc = e["bc"] or "未分类"
        bc_groups.setdefault(bc, []).append(e["id"])

    counts = probe.get("counts") or {}
    summary = probe.get("summary") or {}
    model = {
        "schema": SCHEMA, "root": ".",
        "state_title": dict(STATE_TITLE), "state_source": dict(STATE_SOURCE),
        "probe": probe,                      # 原始探针报告，页脚可核
        "drawn_entities": drawn, "undrawn_entities": undrawn,
        "drawn_relations": drawn_rels, "undrawn_relations": undrawn_rels,
        "blind_spots_by_bc": [
            {"bc": bc, "entities": sorted(ids)} for bc, ids in sorted(bc_groups.items())
        ],
        "cells": {
            "goal": {"available": False, "count": 0,
                     "note": "目标未登记：本体没有目标字段（goals.items 属账本，非本体）"},
            "current": {
                "entities_total": counts.get("ontology_entity_types", 0),
                "entities_drawn": summary.get("drawable_entities", 0),
                "entities_undrawn": summary.get("undrawable_entities", 0),
                "relations_total": counts.get("ontology_relations", 0),
                "relations_drawn": summary.get("drawable_relations", 0),
                "relations_undrawn": summary.get("undrawable_relations", 0),
                "nodes_by_type": counts.get("nodes_by_type") or {},
                "edges_by_kind": counts.get("edges_by_kind") or {},
            },
            "plan": {"available": False, "count": 0,
                     "note": "没有「要画哪些语义」的计划，不编造"},
            "impact": {"blind_bc_count": len(bc_groups),
                       "groups": [{"bc": bc, "entities": sorted(ids)}
                                  for bc, ids in sorted(bc_groups.items())]},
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


def check_ontology_map(model: dict) -> list[str]:
    problems: list[str] = []
    if not isinstance(model, dict):
        return ["模型必须是对象"]
    if model.get("schema") != SCHEMA:
        problems.append(f"schema 应为 {SCHEMA}")
    cur = model.get("cells", {}).get("current") or {}
    drawn = model.get("drawn_entities") or []
    undrawn = model.get("undrawn_entities") or []
    if int(cur.get("entities_drawn", -1)) != len(drawn):
        problems.append("画得出的实体数与明细对不上")
    if int(cur.get("entities_undrawn", -1)) != len(undrawn):
        problems.append("画不出的实体数与明细对不上")
    if len(drawn) + len(undrawn) != int(cur.get("entities_total", -1)):
        problems.append("实体覆盖不完整（画得出 + 画不出 ≠ 本体总数）")
    for e in drawn + undrawn + (model.get("drawn_relations") or []) \
            + (model.get("undrawn_relations") or []):
        if not e.get("id"):
            problems.append("存在无 id 的本体条目")
    if model.get("digest") != _digest(model):
        problems.append("数据摘要与模型内容对不上（模型被手改过？）")
    return problems
