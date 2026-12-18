#!/usr/bin/env python3
"""领域模型只读校验：schema domain-model/1。

事实源是目标项目的 domain/DOMAIN_MODEL.json。文件不存在视为尚未建模（退出 0）；
文件存在则必须满足本 schema，未知字段、悬空引用、重复 id 一律失败。
不写账本、不改能力等级、不解释规则表达式。

用法
----
    python3 scripts/domain_check.py --target <project> [--json]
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
import re
import sys
from pathlib import Path

SCHEMA = "domain-model/1"
MODEL_REL = "domain/DOMAIN_MODEL.json"
ATTR_TYPES = frozenset({"string", "number", "boolean"})
CARDINALITIES = frozenset({"one_to_one", "one_to_many", "many_to_one", "many_to_many"})
ENTITY_ID = re.compile(r"^[A-Z][A-Za-z0-9]*$")
LOCAL_ID = re.compile(r"^[a-z][a-z0-9_]*$")
TOP_KEYS = frozenset({"schema", "entities", "relations", "constraints", "rules", "events"})
ENTITY_KEYS = frozenset({"id", "attributes", "realized_by"})
DOMAIN_CODE = re.compile(r"^[A-Z][A-Z0-9]*$")
ATTR_KEYS = frozenset({"name", "type", "required"})
RELATION_KEYS = frozenset({"id", "from", "to", "cardinality"})
CONSTRAINT_KEYS = frozenset({"id", "entity", "expr"})
RULE_KEYS = frozenset({"id", "entity", "statement"})
EVENT_KEYS = frozenset({"id", "entity"})


def _unknown(obj: dict, allowed: frozenset[str], where: str, errors: list[str]) -> None:
    extra = sorted(set(obj) - allowed)
    if extra:
        errors.append(f"{where} 含未声明字段 {extra}")


def _local_id(value: object, where: str, errors: list[str]) -> None:
    if not isinstance(value, str) or not LOCAL_ID.fullmatch(value):
        errors.append(f"{where} 的 id 必须是小写标识 {value!r}")


def _dupes(ids: list[str], where: str, errors: list[str]) -> None:
    seen: set[str] = set()
    for item in ids:
        if item in seen:
            errors.append(f"{where} id 重复：{item}")
        seen.add(item)


def check_model(data: object) -> list[str]:
    """校验一份已解析的领域模型。返回错误列表，空列表表示通过。"""
    errors: list[str] = []
    if not isinstance(data, dict):
        return ["根节点必须是对象"]
    _unknown(data, TOP_KEYS, "根", errors)
    if data.get("schema") != SCHEMA:
        errors.append(f"schema 必须是 {SCHEMA}，实际 {data.get('schema')!r}")
    entities = data.get("entities")
    if not isinstance(entities, list) or not entities:
        errors.append("entities 必须是非空数组")
        entities = []
    relations = data.get("relations")
    constraints = data.get("constraints")
    rules = data.get("rules")
    events = data.get("events")
    for name, value in (
        ("relations", relations), ("constraints", constraints),
        ("rules", rules), ("events", events),
    ):
        if not isinstance(value, list):
            errors.append(f"{name} 必须是数组")
    if not isinstance(relations, list):
        relations = []
    if not isinstance(constraints, list):
        constraints = []
    if not isinstance(rules, list):
        rules = []
    if not isinstance(events, list):
        events = []

    entity_ids: list[str] = []
    attrs: dict[str, set[str]] = {}
    for i, ent in enumerate(entities):
        where = f"entities[{i}]"
        if not isinstance(ent, dict):
            errors.append(f"{where} 必须是对象")
            continue
        _unknown(ent, ENTITY_KEYS, where, errors)
        eid = ent.get("id")
        if not isinstance(eid, str) or not ENTITY_ID.fullmatch(eid):
            errors.append(f"{where} 的 id 必须是大写开头的标识 {eid!r}")
            continue
        entity_ids.append(eid)
        raw_attrs = ent.get("attributes")
        if not isinstance(raw_attrs, list) or not raw_attrs:
            errors.append(f"{where} attributes 必须是非空数组")
            continue
        names: list[str] = []
        for j, attr in enumerate(raw_attrs):
            aw = f"{where}.attributes[{j}]"
            if not isinstance(attr, dict):
                errors.append(f"{aw} 必须是对象")
                continue
            _unknown(attr, ATTR_KEYS, aw, errors)
            name = attr.get("name")
            if not isinstance(name, str) or not LOCAL_ID.fullmatch(name):
                errors.append(f"{aw} 的 name 必须是小写标识 {name!r}")
            else:
                names.append(name)
            if attr.get("type") not in ATTR_TYPES:
                errors.append(f"{aw} 的 type 必须是 {sorted(ATTR_TYPES)}")
            if not isinstance(attr.get("required"), bool):
                errors.append(f"{aw} 的 required 必须是布尔值")
        _dupes(names, f"{eid} 属性", errors)
        attrs[eid] = set(names)
        if "realized_by" in ent:
            codes = ent.get("realized_by")
            if not isinstance(codes, list) or not codes:
                errors.append(f"{where} 的 realized_by 必须是非空数组")
            else:
                for code in codes:
                    if not isinstance(code, str) or not DOMAIN_CODE.fullmatch(code):
                        errors.append(f"{where} 的 realized_by 含非法领域码 {code!r}")
    _dupes(entity_ids, "实体", errors)
    known = set(entity_ids)

    rel_ids: list[str] = []
    for i, rel in enumerate(relations):
        where = f"relations[{i}]"
        if not isinstance(rel, dict):
            errors.append(f"{where} 必须是对象")
            continue
        _unknown(rel, RELATION_KEYS, where, errors)
        _local_id(rel.get("id"), where, errors)
        if isinstance(rel.get("id"), str):
            rel_ids.append(rel["id"])
        for end in ("from", "to"):
            if rel.get(end) not in known:
                errors.append(f"{where} 的 {end} 未声明实体 {rel.get(end)!r}")
        if rel.get("cardinality") not in CARDINALITIES:
            errors.append(f"{where} 的 cardinality 必须是 {sorted(CARDINALITIES)}")
    _dupes(rel_ids, "关系", errors)

    def _bound(items: list, keys: frozenset[str], label: str, text_field: str) -> None:
        ids: list[str] = []
        for i, item in enumerate(items):
            where = f"{label}[{i}]"
            if not isinstance(item, dict):
                errors.append(f"{where} 必须是对象")
                continue
            _unknown(item, keys, where, errors)
            _local_id(item.get("id"), where, errors)
            if isinstance(item.get("id"), str):
                ids.append(item["id"])
            ent = item.get("entity")
            if ent not in known:
                errors.append(f"{where} 的 entity 未声明 {ent!r}")
            text = item.get(text_field)
            if not isinstance(text, str) or not text.strip():
                errors.append(f"{where} 的 {text_field} 必须是非空字符串")
        _dupes(ids, label, errors)

    _bound(constraints, CONSTRAINT_KEYS, "constraints", "expr")
    _bound(rules, RULE_KEYS, "rules", "statement")

    event_ids: list[str] = []
    for i, event in enumerate(events):
        where = f"events[{i}]"
        if not isinstance(event, dict):
            errors.append(f"{where} 必须是对象")
            continue
        _unknown(event, EVENT_KEYS, where, errors)
        _local_id(event.get("id"), where, errors)
        if isinstance(event.get("id"), str):
            event_ids.append(event["id"])
        if event.get("entity") not in known:
            errors.append(f"{where} 的 entity 未声明 {event.get('entity')!r}")
    _dupes(event_ids, "事件", errors)
    return errors


def check_target(root: Path) -> dict:
    """读取目标项目的领域模型。缺文件为 absent，不视为失败。"""
    path = root / MODEL_REL
    if not path.is_file():
        return {"schema": "domain-check/1", "status": "absent", "path": MODEL_REL, "errors": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"schema": "domain-check/1", "status": "invalid", "path": MODEL_REL,
                "errors": [f"无法读取 JSON：{exc}"]}
    errors = check_model(data)
    return {
        "schema": "domain-check/1",
        "status": "ok" if not errors else "invalid",
        "path": MODEL_REL,
        "errors": errors,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--target", required=True, help="被治理项目根目录")
    ap.add_argument("--json", action="store_true", help="输出 domain-check/1 JSON")
    args = ap.parse_args(argv)
    root = Path(args.target)
    if not root.is_dir():
        print(f"目标目录不存在：{args.target}", file=sys.stderr)
        return 2
    report = check_target(root)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    elif report["status"] == "absent":
        print(f"[domain] 尚未建模：{MODEL_REL}")
    elif report["status"] == "ok":
        print(f"[domain] 通过：{MODEL_REL}")
    else:
        print(f"[domain] 失败：{MODEL_REL}")
        for err in report["errors"]:
            print(f"  - {err}")
    return 0 if report["status"] in {"ok", "absent"} else 1


if __name__ == "__main__":
    sys.exit(main())
