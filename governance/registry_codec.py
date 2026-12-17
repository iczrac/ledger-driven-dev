#!/usr/bin/env python3
"""registry schema/2 的唯一编码与容器归一化契约（标准库、只读、确定性）。

职责
----
1. 把两种 registry 输入归一成同一组项目：
   - 旧形状：``project`` + 平坦 ``modules[]``（单项目模板、存量项目仍兼容）；
   - 新形状：``schema: registry/2`` + ``projects[]``（每个项目自带 ``modules[]``）。
2. 把项目码 / 模块码 / 域 / 序号收敛成四段能力码；
3. 为生成器、校验器、可追溯投影器提供同一份展开结果，杜绝第二套 codec；
4. 责任扩张：registry codec ＋ 投影宣告 codec——消费方可在
   ``governance_meta.projection_policy`` 显式宣告 ``test_results: opt-out``，
   唯一判据在这里，生成器 / 校验器 / 升级器 / 工作台共用，不得各写一份。
5. agent_notes 只读判据：scope 解析、confirmed 匹配、结构校验与超期判定，
   网关 / 生成器 / 校验器 / 控制入口共用。笔记只是附注，任何派生计算不得读它。

纪律：本模块只读输入、不写文件、不猜缺失证据。显式 ``caps[].code`` 只要合法
就是稳定身份；否则按列表序号派生。迁移期间不得重排 caps。
"""
from __future__ import annotations

import re
from copy import deepcopy
from datetime import date, timedelta

SCHEMA = "registry/2"
LEGACY_SCHEMA = "registry/1"
PROJECTION_POLICY_SCHEMA = "projection-policy/1"
CODE_RE = re.compile(r"^[A-Z][A-Z0-9]*\.[A-Z][A-Z0-9]*\.[A-Z][A-Z0-9]*\.\d{2}$")

PROJECT_DIRS = (
    "contracts_dir", "unit_test_dir", "test_record_dir", "docs_dir", "governance_dir",
)
DIR_DEFAULTS = {
    "contracts_dir": "src/contracts",
    "unit_test_dir": "tests/unit",
    "test_record_dir": "docs/test_records",
    "docs_dir": "docs",
    "governance_dir": "governance",
}


def policy_error(ledger: dict) -> str | None:
    """只读校验投影宣告；没有宣告返回 None（旧账本行为完全不变）。"""
    if not isinstance(ledger, dict):
        return None
    meta = ledger.get("governance_meta")
    if not isinstance(meta, dict) or "projection_policy" not in meta:
        return None
    policy = meta["projection_policy"]
    if not isinstance(policy, dict):
        return "projection_policy 必须是对象"
    if policy.get("schema") != PROJECTION_POLICY_SCHEMA:
        return f"projection_policy.schema 非法：{policy.get('schema')}"
    if policy.get("test_results") not in ("opt-out", "inherit"):
        return "projection_policy.test_results 必须是 opt-out 或 inherit"
    for field in ("reason", "approved_by"):
        if not str(policy.get(field, "")).strip():
            return f"projection_policy.{field} 缺失"
    return None


def projection_opted_out(ledger: dict, key: str = "test_results") -> bool:
    """是否显式宣告不投影该键；宣告存在但非法时 fail-closed 返回 True。"""
    if not isinstance(ledger, dict):
        return False
    meta = ledger.get("governance_meta")
    if not isinstance(meta, dict) or "projection_policy" not in meta:
        return False
    if policy_error(ledger) is not None:
        return True
    return meta["projection_policy"].get(key) == "opt-out"


def code_namespace(project_code: str, module_code: str) -> str:
    """返回四段码的前两段命名空间。

    模块码已含合法大写项目段时直接使用，避免把 monorepo 根码重复拼成五段码；
    否则补项目码前缀，保持单项目模板的双写兼容。
    """
    module_code = str(module_code or "").strip()
    project_code = str(project_code or "").strip()
    if "." in module_code:
        first = module_code.split(".", 1)[0]
        if first.isupper() and re.fullmatch(r"[A-Z][A-Z0-9]*", first):
            return module_code
    return f"{project_code}.{module_code}" if project_code else module_code


def cap_code(project_code: str, module_code: str, domain: str, index: int,
             explicit: str | None = None) -> str:
    """生成/核对四段能力码；合法显式 code 优先，保证迁移期身份稳定。"""
    value = str(explicit or "").strip()
    if value:
        if not CODE_RE.fullmatch(value):
            raise ValueError(f"非法能力码：{value}")
        return value
    value = f"{code_namespace(project_code, module_code)}.{str(domain or '').strip().upper()}.{int(index):02d}"
    if not CODE_RE.fullmatch(value):
        raise ValueError(f"无法生成合法能力码：{value}")
    return value


def _normalize_project(raw: dict, modules: list[dict], legacy: bool) -> dict:
    project = deepcopy(raw) if isinstance(raw, dict) else {}
    code = str(project.get("code", "PROJ") or "PROJ").strip().upper()
    root = str(project.get("root", ".") or ".").strip("/") or "."
    out = {
        # 归一化结果恒为 v2 契约形状；legacy 仅描述输入来源，不泄漏到下游。
        "schema": SCHEMA,
        "code": code,
        "name": project.get("name") or code,
        "root": root,
        "governance_gate": bool(project.get("governance_gate", False)),
    }
    for key in PROJECT_DIRS:
        out[key] = project.get(key, DIR_DEFAULTS[key])
    out["modules"] = deepcopy(modules)
    return out


def normalize_projects(registry: dict) -> list[dict]:
    """把 v1 单项目与 v2 多项目都归一成项目列表；不修改输入。"""
    if not isinstance(registry, dict):
        return []
    modern = registry.get("projects")
    if isinstance(modern, list):
        return [
            _normalize_project(p, list(p.get("modules") or []), legacy=False)
            for p in modern if isinstance(p, dict)
        ]
    legacy_project = registry.get("project")
    if isinstance(legacy_project, dict):
        return [_normalize_project(
            legacy_project, list(registry.get("modules") or []), legacy=True)]
    return []


def iter_caps(registry: dict) -> list[dict]:
    """按 registry 顺序展开所有能力；新旧形状返回同一结构。"""
    out: list[dict] = []
    for project in normalize_projects(registry):
        for module in project["modules"]:
            mcode = str(module.get("code", "CORE") or "CORE").strip().upper()
            for index, raw_cap in enumerate(module.get("caps") or [], 1):
                cap = raw_cap if isinstance(raw_cap, dict) else {}
                domain = str(cap.get("domain", "ITEM") or "ITEM").strip().upper()
                out.append({
                    "code": cap_code(project["code"], mcode, domain, index, cap.get("code")),
                    "schema": project["schema"],
                    "project_code": project["code"],
                    "project_name": project["name"],
                    "project_root": project["root"],
                    "module_code": mcode,
                    "module_name": module.get("name", mcode),
                    "domain": domain,
                    "index": index,
                    "name": cap.get("name", domain.title()),
                    "impl": list(cap.get("impl") or []),
                    "hints": list(cap.get("hints") or []),
                })
    return out


# ---------------- agent_notes（agent 的计划 / 观察 / 教训）----------------
NOTES_SCHEMA = "agent-notes/1"
NOTE_ID_RE = re.compile(r"^AN-\d{3,}$")
NOTE_KINDS = ("plan", "observation", "lesson")
NOTE_STATUSES = ("proposed", "confirmed", "archived")
NOTE_STALE_DAYS = 30
NOTE_CARD_KEYS = ("id", "kind", "scope", "text", "author", "confirmed_by", "date",
                  "evidence_refs")


def _rows(value) -> list[dict]:
    return [x for x in value if isinstance(x, dict)] if isinstance(value, list) else []


def note_items(ledger: dict) -> list[dict]:
    """容错读取笔记条目：任何畸形内容都当作没有，不得让消费方崩溃。"""
    block = ledger.get("agent_notes") if isinstance(ledger, dict) else None
    return _rows(block.get("items")) if isinstance(block, dict) else []


def note_scopes(ledger: dict, registry: dict | None) -> set[str]:
    """可解析的 scope：能力码、模块全码、工作项 id（账本或 registry）。

    不认项目码、``PROJECT``、两段域前缀与裸模块号；已退役能力码仍在账本登记，
    因此旧笔记不会在能力退役后变成悬空。
    """
    out = {str(x.get("code", "")) for x in _rows(ledger.get("retired_caps"))}
    model = ledger.get("capability_model")
    for p in _rows(model.get("projects") if isinstance(model, dict) else None):
        for m in _rows(p.get("modules")):
            out.add(str(m.get("code", "")))
            out.update(str(c.get("code", "")) for c in _rows(m.get("caps")))
    out.update(str(w.get("id", "")) for w in _rows(ledger.get("work_items")))
    try:
        for cap in iter_caps(registry or {}):
            out.add(cap["code"])
            out.add(code_namespace(cap["project_code"], cap["module_code"]))
    except (AttributeError, TypeError, ValueError):
        pass  # registry 坏掉由 registry 自己的校验报告，这里只认账本
    out.discard("")
    return out


def confirmed_notes(ledger: dict, scopes) -> list[dict]:
    """scope 精确命中的 confirmed 笔记（只读投影，按 id 排序）。"""
    wanted = set(scopes)
    hits = [{k: n[k] for k in NOTE_CARD_KEYS if k in n}
            for n in note_items(ledger)
            if n.get("status") == "confirmed" and isinstance(n.get("scope"), str)
            and n["scope"] in wanted]
    return sorted(hits, key=lambda n: str(n.get("id", "")))


def card_note_scopes(ledger: dict, code: str, module_code: str) -> set[str]:
    """能力任务卡的「同 scope」：该能力、其主模块、挂在该能力上的工作项。"""
    out = {code, module_code}
    out.update(str(w.get("id", "")) for w in _rows(ledger.get("work_items"))
               if w.get("scope") == code)
    out.discard("")
    return out


def _note_date(value) -> date | None:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def stale_notes(ledger: dict, today: date) -> list[dict]:
    """超过 30 天仍未确认的 proposed 笔记；只报告，归档走 note-archive。"""
    limit = today - timedelta(days=NOTE_STALE_DAYS)
    return [n for n in note_items(ledger)
            if n.get("status") == "proposed"
            and (d := _note_date(n.get("date"))) is not None and d < limit]


def note_errors(ledger: dict, registry: dict | None) -> list[str]:
    """不变量 agent_notes_valid 的判据；仅在账本存在该区时调用。"""
    block = ledger.get("agent_notes")
    if not isinstance(block, dict) or block.get("schema") != NOTES_SCHEMA:
        return [f"agent_notes.schema 必须是 {NOTES_SCHEMA}"]
    items = block.get("items")
    if not isinstance(items, list):
        return ["agent_notes.items 不是数组"]
    errors: list[str] = []
    scopes = note_scopes(ledger, registry)
    seen: set[str] = set()
    for n in items:
        if not isinstance(n, dict):
            errors.append("含非对象元素")
            continue
        nid = str(n.get("id", ""))
        if not NOTE_ID_RE.fullmatch(nid) or nid in seen:
            errors.append(f"id 非法或重复：{nid}")
        seen.add(nid)
        if n.get("kind") not in NOTE_KINDS:
            errors.append(f"{nid}: kind 非法")
        if n.get("status") not in NOTE_STATUSES:
            errors.append(f"{nid}: status 非法")
        if not isinstance(n.get("scope"), str) or n["scope"] not in scopes:
            errors.append(f"{nid}: scope 无法解析")
        for key in ("text", "author", "model"):
            if not isinstance(n.get(key), str) or not n[key].strip():
                errors.append(f"{nid}: 缺 {key}")
        if _note_date(n.get("date")) is None:
            errors.append(f"{nid}: date 非法")
        refs = n.get("evidence_refs")
        if not isinstance(refs, list) or not all(isinstance(r, str) and r for r in refs):
            errors.append(f"{nid}: evidence_refs 必须是字符串数组")
        if n.get("status") == "confirmed":
            who = str(n.get("confirmed_by") or "").strip()
            if not who or who == n.get("author"):
                errors.append(f"{nid}: confirmed 必须有 confirmed_by 且不等于 author")
    return errors
