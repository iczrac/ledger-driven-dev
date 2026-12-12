"""接口契约行与行为时序行。只从 contracts/ 与 behavior/ 生成。

缺目录、缺文件、悬空实体或悬空事件都失败，不写空图。
规则决策行只收录账本里 status 为 proposed 或 decided 的条目；
没有规划态时不写 rules.json，调用方得到 status=missing。
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import re
from pathlib import Path

SCHEMA = "blueprint-row/1"
LOCAL_ID = re.compile(r"^[a-z][a-z0-9_]*$")
PLAN_STATUS = frozenset({"proposed", "decided"})
CONTRACT_KEYS = frozenset({"schema", "id", "entity", "operation", "input", "output", "errors"})
FIELD_KEYS = frozenset({"name", "type", "required"})
OUTPUT_KEYS = frozenset({"name", "type"})
ERROR_KEYS = frozenset({"id", "when"})
MACHINE_KEYS = frozenset({"schema", "id", "entity", "initial", "states", "transitions"})
TRANSITION_KEYS = frozenset({"id", "from", "to", "event"})
SEQUENCE_KEYS = frozenset({"schema", "id", "entity", "steps"})
STEP_KEYS = frozenset({"order", "actor", "action"})


def _checker():
    script = Path(__file__).resolve().parents[1] / "scripts" / "domain_check.py"
    spec = importlib.util.spec_from_file_location("domain_check", script)
    if spec is None or spec.loader is None:
        raise ValueError(f"无法加载领域校验器：{script}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_json(path: Path) -> dict:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path.name} 无法读取：{exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"{path.name} 根节点必须是对象")
    return data


def _unknown(obj: dict, allowed: frozenset[str], where: str) -> None:
    extra = sorted(set(obj) - allowed)
    if extra:
        raise ValueError(f"{where} 含未声明字段 {extra}")


def _local(value: object, where: str) -> str:
    if not isinstance(value, str) or not LOCAL_ID.fullmatch(value):
        raise ValueError(f"{where} 必须是小写标识，实际 {value!r}")
    return value


def _domain(root: Path) -> dict:
    path = root / "domain" / "DOMAIN_MODEL.json"
    if not path.is_file():
        raise ValueError("没有 domain/DOMAIN_MODEL.json，不能生成契约行或行为行")
    data = _load_json(path)
    errors = _checker().check_model(data)
    if errors:
        raise ValueError("领域模型不合法：" + "；".join(errors))
    return data


def _entities(domain: dict) -> set[str]:
    return {e["id"] for e in domain["entities"]}


def _events(domain: dict) -> set[str]:
    return {e["id"] for e in domain["events"]}


def _json_files(directory: Path) -> list[Path]:
    if not directory.is_dir():
        raise ValueError(f"缺少目录 {directory.name}/")
    files = sorted(p for p in directory.glob("*.json") if p.is_file())
    if not files:
        raise ValueError(f"{directory.as_posix()} 下没有 JSON 契约，不能生成空图")
    return files


def _check_contract(data: dict, entities: set[str], where: str) -> dict:
    _unknown(data, CONTRACT_KEYS, where)
    if data.get("schema") != "interface-contract/1":
        raise ValueError(f"{where} schema 必须是 interface-contract/1")
    cid = _local(data.get("id"), f"{where}.id")
    entity = data.get("entity")
    if entity not in entities:
        raise ValueError(f"{where} 的 entity 未在领域模型声明：{entity!r}")
    _local(data.get("operation"), f"{where}.operation")
    inputs = data.get("input")
    outputs = data.get("output")
    errors = data.get("errors")
    if not isinstance(inputs, list) or not inputs:
        raise ValueError(f"{where}.input 必须是非空数组")
    if not isinstance(outputs, list) or not outputs:
        raise ValueError(f"{where}.output 必须是非空数组")
    if not isinstance(errors, list):
        raise ValueError(f"{where}.errors 必须是数组")
    for i, field in enumerate(inputs):
        if not isinstance(field, dict):
            raise ValueError(f"{where}.input[{i}] 必须是对象")
        _unknown(field, FIELD_KEYS, f"{where}.input[{i}]")
        _local(field.get("name"), f"{where}.input[{i}].name")
        if not isinstance(field.get("type"), str) or not field["type"]:
            raise ValueError(f"{where}.input[{i}].type 必须是非空字符串")
        if not isinstance(field.get("required"), bool):
            raise ValueError(f"{where}.input[{i}].required 必须是布尔值")
    for i, field in enumerate(outputs):
        if not isinstance(field, dict):
            raise ValueError(f"{where}.output[{i}] 必须是对象")
        _unknown(field, OUTPUT_KEYS, f"{where}.output[{i}]")
        _local(field.get("name"), f"{where}.output[{i}].name")
        if not isinstance(field.get("type"), str) or not field["type"]:
            raise ValueError(f"{where}.output[{i}].type 必须是非空字符串")
    for i, err in enumerate(errors):
        if not isinstance(err, dict):
            raise ValueError(f"{where}.errors[{i}] 必须是对象")
        _unknown(err, ERROR_KEYS, f"{where}.errors[{i}]")
        _local(err.get("id"), f"{where}.errors[{i}].id")
        if not isinstance(err.get("when"), str) or not err["when"].strip():
            raise ValueError(f"{where}.errors[{i}].when 必须是非空字符串")
    return data


def _check_machine(data: dict, entities: set[str], events: set[str], where: str) -> dict:
    _unknown(data, MACHINE_KEYS, where)
    if data.get("schema") != "state-machine/1":
        raise ValueError(f"{where} schema 必须是 state-machine/1")
    _local(data.get("id"), f"{where}.id")
    if data.get("entity") not in entities:
        raise ValueError(f"{where} 的 entity 未在领域模型声明：{data.get('entity')!r}")
    states = data.get("states")
    if not isinstance(states, list) or not states or not all(isinstance(s, str) and s for s in states):
        raise ValueError(f"{where}.states 必须是非空字符串数组")
    if data.get("initial") not in states:
        raise ValueError(f"{where}.initial 不在 states 里")
    transitions = data.get("transitions")
    if not isinstance(transitions, list) or not transitions:
        raise ValueError(f"{where}.transitions 必须是非空数组")
    for i, step in enumerate(transitions):
        if not isinstance(step, dict):
            raise ValueError(f"{where}.transitions[{i}] 必须是对象")
        _unknown(step, TRANSITION_KEYS, f"{where}.transitions[{i}]")
        _local(step.get("id"), f"{where}.transitions[{i}].id")
        if step.get("from") not in states or step.get("to") not in states:
            raise ValueError(f"{where}.transitions[{i}] 的 from/to 必须是已声明状态")
        if step.get("event") not in events:
            raise ValueError(f"{where}.transitions[{i}] 的 event 未在领域模型声明：{step.get('event')!r}")
    return data


def _check_sequence(data: dict, entities: set[str], events: set[str], where: str) -> dict:
    _unknown(data, SEQUENCE_KEYS, where)
    if data.get("schema") != "sequence/1":
        raise ValueError(f"{where} schema 必须是 sequence/1")
    _local(data.get("id"), f"{where}.id")
    if data.get("entity") not in entities:
        raise ValueError(f"{where} 的 entity 未在领域模型声明：{data.get('entity')!r}")
    steps = data.get("steps")
    if not isinstance(steps, list) or not steps:
        raise ValueError(f"{where}.steps 必须是非空数组")
    orders: list[int] = []
    for i, step in enumerate(steps):
        if not isinstance(step, dict):
            raise ValueError(f"{where}.steps[{i}] 必须是对象")
        _unknown(step, STEP_KEYS, f"{where}.steps[{i}]")
        if not isinstance(step.get("order"), int):
            raise ValueError(f"{where}.steps[{i}].order 必须是整数")
        orders.append(step["order"])
        if not isinstance(step.get("actor"), str) or not step["actor"]:
            raise ValueError(f"{where}.steps[{i}].actor 必须是非空字符串")
        if step.get("action") not in events:
            raise ValueError(f"{where}.steps[{i}].action 未在领域模型声明：{step.get('action')!r}")
    if orders != list(range(1, len(orders) + 1)):
        raise ValueError(f"{where}.steps 的 order 必须从 1 连续递增")
    return data


def _digest(body: dict) -> str:
    payload = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _pack(row: str, body: dict) -> dict:
    doc = {"schema": SCHEMA, "row": row, **body}
    doc["digest"] = _digest({"row": row, **body})
    return doc


def _contracts(root: Path, domain: dict) -> list[dict]:
    entities = _entities(domain)
    docs = []
    seen: set[str] = set()
    for path in _json_files(root / "contracts"):
        doc = _check_contract(_load_json(path), entities, path.name)
        if doc["id"] in seen:
            raise ValueError(f"契约 id 重复：{doc['id']}")
        seen.add(doc["id"])
        docs.append(doc)
    return docs


def _behavior(root: Path, domain: dict) -> tuple[list[dict], list[dict]]:
    entities, events = _entities(domain), _events(domain)
    machines, sequences = [], []
    for path in _json_files(root / "behavior" / "state_machines"):
        machines.append(_check_machine(_load_json(path), entities, events, path.name))
    for path in _json_files(root / "behavior" / "sequences"):
        sequences.append(_check_sequence(_load_json(path), entities, events, path.name))
    return machines, sequences


def _rules(root: Path) -> dict:
    path = root / "governance" / "DECISION_LEDGER.json"
    if not path.is_file():
        return {"status": "missing", "reason": "没有账本，规则决策行标缺"}
    ledger = _load_json(path)
    entries = ledger.get("entries")
    planned = []
    if isinstance(entries, list):
        for entry in entries:
            if isinstance(entry, dict) and entry.get("status") in PLAN_STATUS:
                planned.append({
                    "id": entry.get("id"),
                    "status": entry.get("status"),
                    "title": entry.get("title"),
                })
    if not planned:
        return {"status": "missing", "reason": "账本没有 proposed 或 decided 决策，规则决策行标缺"}
    return {"status": "ok", "entries": planned}


def build_rows(root: Path) -> dict:
    domain = _domain(root)
    contracts = _contracts(root, domain)
    machines, sequences = _behavior(root, domain)
    rules = _rules(root)
    rows = {
        "interface": _pack("接口契约", {"contracts": contracts}),
        "behavior": _pack("行为时序", {"state_machines": machines, "sequences": sequences}),
        "rules": rules,
    }
    return rows


def _canonical(doc: dict) -> str:
    return json.dumps(doc, ensure_ascii=False, indent=2, sort_keys=True) + "\n"


def write_rows(root: Path, out_dir: Path) -> dict:
    rows = build_rows(root)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "interface.json").write_text(_canonical(rows["interface"]), encoding="utf-8")
    (out_dir / "behavior.json").write_text(_canonical(rows["behavior"]), encoding="utf-8")
    rules_path = out_dir / "rules.json"
    if rows["rules"]["status"] == "ok":
        body = {"entries": rows["rules"]["entries"]}
        rules_path.write_text(_canonical(_pack("规则决策", body)), encoding="utf-8")
    elif rules_path.is_file():
        rules_path.unlink()
    return rows


def check_rows(root: Path, out_dir: Path) -> list[str]:
    expected = build_rows(root)
    errors: list[str] = []
    for name in ("interface", "behavior"):
        path = out_dir / f"{name}.json"
        if not path.is_file():
            errors.append(f"缺少 {name}.json")
            continue
        try:
            current = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            errors.append(f"{name}.json 无法读取：{exc}")
            continue
        if current != expected[name]:
            errors.append(f"{name}.json 与事实源不一致")
    rules_path = out_dir / "rules.json"
    if expected["rules"]["status"] == "missing":
        if rules_path.is_file():
            errors.append("规则决策行没有规划态，不应存在 rules.json")
    else:
        body = {"entries": expected["rules"]["entries"]}
        wanted = _pack("规则决策", body)
        if not rules_path.is_file():
            errors.append("缺少 rules.json")
        else:
            try:
                current = json.loads(rules_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                errors.append(f"rules.json 无法读取：{exc}")
            else:
                if current != wanted:
                    errors.append("rules.json 与账本规划态不一致")
    return errors
