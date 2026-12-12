"""从领域模型切出 C4 视图。只在存在 domain/DOMAIN_MODEL.json 时有意义。

三份视图都是图纸的切片，写到 blueprints/views/ 下的
context.json、container.json、component.json。digest 是节点与边的内容摘要。
手改视图后，摘要或内容对不上重算结果，即判漂移。
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .graph import build_from_source

SCHEMA = "blueprint-view/1"
VIEW_NAMES = ("context", "container", "component")
VIEW_FILES = {
    "context": "context.json",
    "container": "container.json",
    "component": "component.json",
}


def _digest(view: str, nodes: list[dict], edges: list[dict]) -> str:
    payload = json.dumps(
        {"edges": edges, "nodes": nodes, "view": view},
        ensure_ascii=False, sort_keys=True, separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _pack(view: str, nodes: list[dict], edges: list[dict]) -> dict:
    ordered_nodes = sorted(nodes, key=lambda n: n["id"])
    ordered_edges = sorted(edges, key=lambda e: (e["from"], e["to"], e["kind"]))
    return {
        "schema": SCHEMA,
        "view": view,
        "digest": _digest(view, ordered_nodes, ordered_edges),
        "nodes": ordered_nodes,
        "edges": ordered_edges,
    }


def slice_views(graph: dict) -> dict[str, dict]:
    """context=系统与领域实体，container=模块，component=实现了领域实体的能力与组件。"""
    nodes = [n for n in graph.get("nodes", []) if isinstance(n, dict)]
    edges = [e for e in graph.get("edges", []) if isinstance(e, dict)]
    by_id = {n["id"]: n for n in nodes}

    domain_ids = {n["id"] for n in nodes if n.get("type") == "domain"}
    system_ids = {n["id"] for n in nodes if n.get("type") == "system"}
    context_ids = domain_ids | system_ids
    context = _pack(
        "context",
        [by_id[i] for i in sorted(context_ids)],
        [e for e in edges if e.get("kind") == "contains"
         and e.get("from") in context_ids and e.get("to") in context_ids],
    )

    module_ids = {n["id"] for n in nodes if n.get("type") == "module"} | system_ids
    container = _pack(
        "container",
        [by_id[i] for i in sorted(module_ids)],
        [e for e in edges if e.get("kind") == "contains"
         and e.get("from") in module_ids and e.get("to") in module_ids],
    )

    realizing = {e["from"] for e in edges if e.get("kind") == "realizes" and e.get("to") in domain_ids}
    components = {e["to"] for e in edges
                  if e.get("kind") == "contains" and e.get("from") in realizing}
    component_ids = realizing | components | domain_ids
    component = _pack(
        "component",
        [by_id[i] for i in sorted(component_ids) if i in by_id],
        [e for e in edges if e.get("kind") in {"contains", "realizes"}
         and e.get("from") in component_ids and e.get("to") in component_ids],
    )
    return {"context": context, "container": container, "component": component}


def build_views(root: Path, registry: Path | None = None) -> dict[str, dict]:
    model = root / "domain" / "DOMAIN_MODEL.json"
    if not model.is_file():
        raise ValueError("没有 domain/DOMAIN_MODEL.json，不能切架构视图")
    graph = build_from_source(root, registry)
    views = slice_views(graph)
    if not any(n["type"] == "domain" for n in views["context"]["nodes"]):
        raise ValueError("领域模型没有切出领域节点")
    return views


def _canonical(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def write_views(root: Path, registry: Path | None, out_dir: Path) -> dict[str, dict]:
    views = build_views(root, registry)
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, doc in views.items():
        (out_dir / VIEW_FILES[name]).write_text(_canonical(doc), encoding="utf-8")
    return views


def check_views(root: Path, registry: Path | None, out_dir: Path) -> list[str]:
    """重算视图并与磁盘比较。返回错误列表，空列表表示同代。"""
    expected = build_views(root, registry)
    errors: list[str] = []
    for name, doc in expected.items():
        path = out_dir / VIEW_FILES[name]
        if not path.is_file():
            errors.append(f"缺少 {path.as_posix()}")
            continue
        try:
            current = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"{VIEW_FILES[name]} 无法读取：{exc}")
            continue
        if current != doc:
            errors.append(f"{VIEW_FILES[name]} 与领域模型切片不一致")
    return errors
