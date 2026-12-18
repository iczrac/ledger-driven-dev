#!/usr/bin/env python3
"""本体对账探针：图纸上出现的词汇，本体里没定义 → 判红（零成本只读检查）。

第一性原理
----------
本体（``verification/generated/ONTOLOGY.json``，``ledger-ontology/1``）已经声明了
**16 个实体类型**与 **7 个关系**，但图纸（``blueprint-graph/1``）只画
**4 种节点类型**与 **2 种关系**。深層矛盾是：**图纸的词汇表比本体的
词汇表小得多**——Decision / Evidence / Risk / Action / Outcome / Lesson
等重要维度在图上根本画不出来。

用户确认的方案：**本体 = 语义字典 + 对账基准**，不是普通第七行。核心机制：

> 图上出现的节点/关系，本体里没定义 → 判红

本探针就是那个「判红」的机器检查。它**不画新图、不造新数据**——本体数据
与图纸数据都已存在，它只做对账。

双向对账（一类都不静默吞掉）
--------------------------
- ``undeclared_node_types``：图上用了、本体没定义的**节点类型**（红）；
- ``undeclared_relations``：图上用了、本体没定义的**关系**（红）；
- ``undrawable_entities``：本体声明了、图上**画不出来**的实体（信息项，
  不是红——这是「画不出」的缺口清单，回答「还有多少语义上不了图」）；
- ``undrawable_relations``：同理，本体声明了、图上没有的关系（信息项）。

判定规则只有一条，不复刻：节点类型按**大小写不敏感的精确名匹配**对到本体
实体（module↔Module、capability↔Capability）；关系按**精确名匹配**对到
本体关系（contains↔contains）。没有别名表、没有「看着像就算」——对账基准
必须可复算，模糊匹配就是给谎留门。

诊断版定位（与证据强度诊断版同一纪律）
------------------------------------
默认**只报告、不拦门禁**（退出 0），因为现状预期就是红的——图纸词汇
（system / component / depends）确实不在本体里，这正是要暴露的缺口。
``--strict`` 时发现未声明词汇 → 退出 2（留给将来接门禁用，接不接由人拍板）。

纯只读：不写任何文件、不改本体、不改图纸。

用法
----
    python3 scripts/ontology_probe.py --graph <graph.json> [--onto <ONTOLOGY.json>] [--json]
    python3 scripts/ontology_probe.py --graph <graph.json> --strict [--json]

退出码：0 对账完成（无论红绿，诊断版不拦）/ 1 参数错 / 2 --strict 且发现未声明词汇。
"""
from __future__ import annotations

import sys as _sys  # ldd-pycheck：入口版本检查（tests/adoption 逐脚本核对）
if _sys.version_info < (3, 10):
    import os as _os
    _found = {}
    for _d in _os.environ.get("PATH", "").split(_os.pathsep):
        try:
            _names = _os.listdir(_d)
        except OSError:
            continue
        for _f in _names:
            _v = _f[8:]
            if (_f.startswith("python3.") and _v.isdigit() and int(_v) >= 10
                    and _os.access(_os.path.join(_d, _f), _os.X_OK)):
                _found.setdefault(int(_v), _os.path.join(_d, _f))
    _alts = [_found[_k] for _k in sorted(_found, reverse=True)]
    _sys.stderr.write(
        "[python] FAIL: 需要 Python ≥ 3.10，当前 %d.%d（%s）。%s用环境变量指定解释器："
        "PYTHON=<解释器路径>，并用它运行本脚本（例如 $PYTHON %s ...）。\n"
        % (_sys.version_info[0], _sys.version_info[1], _sys.executable,
           ("本机找得到：" + "、".join(_alts) + "。") if _alts else "", __file__))
    raise SystemExit(2)

import argparse
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

SCHEMA = "ontology-probe/1"
GRAPH_SCHEMA = "blueprint-graph/1"
ONTO_SCHEMA = "ledger-ontology/1"
DEFAULT_ONTO = _ROOT / "verification" / "generated" / "ONTOLOGY.json"

EXIT_OK = 0
EXIT_USAGE = 1
EXIT_STRICT = 2


def _norm(name: object) -> str:
    """对账用的规范形：去空白 + 小写。没有别的变换——变换越多谎越多。"""
    return str(name or "").strip().lower()


def probe_ontology(graph: dict, onto: dict) -> dict:
    """图纸 + 本体 → 对账报告（纯函数，不读文件不写盘）。

    结构不对 → 抛 ValueError（调用方 fail-closed），绝不输出一份
    「没对上账也报绿」的报告。
    """
    if not isinstance(graph, dict) or graph.get("schema") != GRAPH_SCHEMA:
        raise ValueError(f"图纸 schema 应为 {GRAPH_SCHEMA}，实际 {graph.get('schema')!r}")
    if not isinstance(onto, dict) or onto.get("schema") != ONTO_SCHEMA:
        raise ValueError(f"本体 schema 应为 {ONTO_SCHEMA}，实际 {onto.get('schema')!r}")

    nodes = graph.get("nodes")
    if not isinstance(nodes, list):
        raise ValueError("图纸 nodes 必须是数组")
    edges = graph.get("edges")
    if not isinstance(edges, list):
        raise ValueError("图纸 edges 必须是数组")
    entity_types = onto.get("entity_types")
    if not isinstance(entity_types, list) or not entity_types:
        raise ValueError("本体 entity_types 必须是非空数组")
    relations = onto.get("relations")
    if not isinstance(relations, list) or not relations:
        raise ValueError("本体 relations 必须是非空数组")

    entity_ids = {str(e.get("id") or "").strip() for e in entity_types
                  if isinstance(e, dict) and e.get("id")}
    relation_ids = {str(r.get("id") or "").strip() for r in relations
                    if isinstance(r, dict) and r.get("id")}
    entity_lower = {_norm(x): x for x in entity_ids}

    graph_node_types = sorted({str(n.get("type") or "") for n in nodes
                               if isinstance(n, dict) and n.get("type")})
    graph_edge_kinds = sorted({str(e.get("kind") or "") for e in edges
                               if isinstance(e, dict) and e.get("kind")})

    # 红一：图上用了、本体没定义的节点类型
    undeclared_nodes = [t for t in graph_node_types if _norm(t) not in entity_lower]
    bound_nodes = {t: entity_lower[_norm(t)] for t in graph_node_types
                   if _norm(t) in entity_lower}

    # 红二：图上用了、本体没定义的关系
    undeclared_rels = [k for k in graph_edge_kinds if k not in relation_ids]
    bound_rels = [k for k in graph_edge_kinds if k in relation_ids]

    # 缺口清单：本体声明了、图上画不出来的（信息项，不是红）
    bound_entity_set = set(bound_nodes.values())
    undrawable_entities = sorted(entity_ids - bound_entity_set)
    undrawable_relations = sorted(relation_ids - set(bound_rels))

    counts = {
        "graph_node_types": len(graph_node_types),
        "graph_edge_kinds": len(graph_edge_kinds),
        "ontology_entity_types": len(entity_ids),
        "ontology_relations": len(relation_ids),
        "nodes_by_type": {
            t: sum(1 for n in nodes if isinstance(n, dict)
                   and str(n.get("type") or "") == t)
            for t in graph_node_types
        },
        "edges_by_kind": {
            k: sum(1 for e in edges if isinstance(e, dict)
                   and str(e.get("kind") or "") == k)
            for k in graph_edge_kinds
        },
    }

    return {
        "schema": SCHEMA,
        "generated_by": "scripts/ontology_probe.py",
        "source": "图纸与本体都是既有事实源，本探针只读对账，不是第二事实源",
        "ok": not undeclared_nodes and not undeclared_rels,
        "undeclared_node_types": undeclared_nodes,
        "undeclared_relations": undeclared_rels,
        "bound_node_types": {k: bound_nodes[k] for k in sorted(bound_nodes)},
        "bound_relations": bound_rels,
        "undrawable_entities": undrawable_entities,
        "undrawable_relations": undrawable_relations,
        "counts": counts,
        "summary": {
            "undeclared": len(undeclared_nodes) + len(undeclared_rels),
            "drawable_entities": len(bound_entity_set),
            "undrawable_entities": len(undrawable_entities),
            "drawable_relations": len(bound_rels),
            "undrawable_relations": len(undrawable_relations),
        },
    }


def _load(path: Path, label: str) -> dict:
    if not path.is_file():
        raise FileNotFoundError(f"{label}不存在：{path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{label}顶层必须是对象：{path}")
    return data


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="本体对账探针：图上出现、本体没定义的词汇 → 判红（只读）")
    ap.add_argument("--graph", required=True, help="图纸 JSON（blueprint-graph/1）")
    ap.add_argument("--onto", default=str(DEFAULT_ONTO),
                    help=f"本体 JSON（{ONTO_SCHEMA}）；默认 {DEFAULT_ONTO}")
    ap.add_argument("--strict", action="store_true",
                    help="发现未声明词汇 → 退出 2（默认诊断版只报告不拦）")
    ap.add_argument("--json", action="store_true", help="stdout 输出 JSON 报告")
    args = ap.parse_args(argv)

    try:
        graph = _load(Path(args.graph), "图纸")
        onto = _load(Path(args.onto), "本体")
        report = probe_ontology(graph, onto)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"参数错误：{exc}", file=sys.stderr)
        return EXIT_USAGE

    if args.json:
        sys.stdout.write(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    else:
        s = report["summary"]
        print(f"本体对账：实体 {report['counts']['ontology_entity_types']} 个 · "
              f"关系 {report['counts']['ontology_relations']} 条  vs  "
              f"图纸类型 {report['counts']['graph_node_types']} 种 · "
              f"关系 {report['counts']['graph_edge_kinds']} 种")
        if report["undeclared_node_types"]:
            print("未声明节点类型（图上用了、本体没定义）：")
            for t in report["undeclared_node_types"]:
                print(f"  [红] {t} · 图上 {report['counts']['nodes_by_type'][t]} 个节点")
        if report["undeclared_relations"]:
            print("未声明关系（图上用了、本体没定义）：")
            for k in report["undeclared_relations"]:
                print(f"  [红] {k} · 图上 {report['counts']['edges_by_kind'][k]} 条边")
        if not (report["undeclared_node_types"] or report["undeclared_relations"]):
            print("对账通过：图上每个词汇本体都有定义。")
        print(f"画不出来的语义：实体 {s['undrawable_entities']}/"
              f"{report['counts']['ontology_entity_types']} · "
              f"关系 {s['undrawable_relations']}/{report['counts']['ontology_relations']}"
              f"（缺口清单见 --json 的 undrawable_* 字段）")
        if not report["ok"]:
            print("诊断版不拦门禁；接门禁用 --strict。", file=sys.stderr)

    if args.strict and not report["ok"]:
        return EXIT_STRICT
    return EXIT_OK


if __name__ == "__main__":
    raise SystemExit(main())
