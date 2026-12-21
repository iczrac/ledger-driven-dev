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
6. 由图纸产生 registry（``registry_from_blueprint``）：图纸是手写来源时 registry 是产物。
5. agent_notes 只读判据：scope 解析、confirmed 匹配、结构校验与超期判定，
   网关 / 生成器 / 校验器 / 控制入口共用。笔记只是附注，任何派生计算不得读它。

纪律：本模块只读输入、不写文件、不猜缺失证据。显式 ``caps[].code`` 只要合法
就是稳定身份；否则按列表序号派生。迁移期间不得重排 caps。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path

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


# ---------------- 由图纸产生 registry ----------------
BLUEPRINT_REL = "governance/model/blueprint.json"
GENERATED_SCHEMA = "registry-generated/1"
# 图纸能力与 registry cap 同名搬移的字段；缺席与空清单原样区分。
CAP_PATH_KEYS = ("impl", "tests")
CAP_COPY_KEYS = ("impl", "tests", "serves", "hints", "committed", "target_level", "depends_on")
# registry cap 里由固定字段产生的键；``extra`` 不得盖掉它们。
CAP_OWN_KEYS = ("code", "name", "domain", "test_records") + CAP_COPY_KEYS
GROUP_KEYS = ("code", "name", "src")


def test_record_rel(test_record_dir: str, code: str) -> str:
    """生成器唯一认可的测试记录路径（相对项目根）。"""
    return f"{str(test_record_dir or 'docs/test_records').strip('/')}/{code}_TEST_RECORD.md"


def _blueprint_digest(blueprint: dict) -> str:
    """和 scripts/_model_base.digest 同一口径（本文件要下发，不能依赖方法仓脚本）。"""
    payload = {k: v for k, v in blueprint.items() if k != "model_digest"}
    text = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def _need(condition, why: str) -> None:
    if not condition:
        raise ValueError(f"{BLUEPRINT_REL}：{why}")


def _text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _with_extra(out: dict, extra, own: tuple, who: str) -> dict:
    _need(isinstance(extra, dict), f"{who} 的 extra 要是物件")
    clash = sorted(set(extra) & set(own))
    _need(not clash, f"{who} 的 extra 不得带 {'、'.join(clash)}")
    out.update(deepcopy(extra))
    return out


def _generated_cap(cap: dict, groups: dict) -> tuple[str, str, dict]:
    """图纸能力 → (code, group, registry cap)；只查和 registry 有关的部分。"""
    who = f"能力 {cap.get('id')}"
    for key in ("code", "group", "domain", "name"):
        _need(_text(cap.get(key)), f"{who} 缺 {key}")
    code, group = cap["code"], cap["group"]
    _need(CODE_RE.fullmatch(code), f"{who} 的 code 不合法：{code}")
    _need(group in groups, f"{who} 的 group 不在 code_groups 里：{group}")
    _need("test_records" not in cap, f"{who} 不得手写 test_records（由工具产生）")
    for key in CAP_PATH_KEYS:
        if key not in cap:
            continue
        paths = cap[key]
        _need(isinstance(paths, list) and all(_text(x) for x in paths), f"{who} 的 {key} 要是路径清单")
        bad = [x for x in paths if x.startswith("/") or ".." in x.split("/")]
        _need(not bad, f"{who} 的 {key} 路径要在项目内：{'、'.join(bad)}")
    for key in ("hints", "serves", "depends_on"):
        _need(key not in cap or _strings(cap[key]), f"{who} 的 {key} 要是字符串清单")
    out = {"name": cap.get("registry_name") or cap["name"], "domain": cap["domain"], "code": code}
    out.update({k: deepcopy(cap[k]) for k in CAP_COPY_KEYS if k in cap})
    return code, group, _with_extra(out, cap.get("extra", {}), CAP_OWN_KEYS, who)


def _strings(value) -> bool:
    return isinstance(value, list) and all(_text(x) for x in value)


def _check_project(project) -> None:
    _need(isinstance(project, dict), "缺 project（没有它就不由图纸产生 registry）")
    _need(_text(project.get("code")), "缺 project.code")
    for key in ("root", "test_record_dir"):
        value = project.get(key, ".")
        _need(isinstance(value, str) and not value.startswith("/") and ".." not in value.split("/"),
              f"project.{key} 要是项目内的相对路径：{value!r}")


def registry_from_blueprint(blueprint: dict, records: dict) -> dict:
    """图纸 → registry 内容。纯函数：不读盘、不改输入；和 registry 有关的问题抛 ValueError。

    ``records`` 是已经验证过的测试记录 {相对项目根的路径: sha256}；能力的 test_records
    只从这里声明，且只认该能力的规范记录路径。
    """
    project = blueprint.get("project")
    _check_project(project)
    raw_groups = blueprint.get("code_groups")
    _need(isinstance(raw_groups, list), "缺 code_groups")
    groups: dict[str, dict] = {}
    for raw in raw_groups:
        _need(isinstance(raw, dict) and _text(raw.get("code")) and _text(raw.get("name")),
              "code_groups 每一项都要有 code 和 name")
        _need(raw["code"] not in groups, f"code_groups 的 code 重复：{raw['code']}")
        module = {k: deepcopy(raw[k]) for k in GROUP_KEYS if k in raw}
        module = _with_extra(module, raw.get("extra", {}), GROUP_KEYS + ("caps",),
                             f"code_groups {raw['code']}")
        groups[raw["code"]] = {**module, "caps": []}
    id_map: dict[str, dict] = {}
    seen: set = set()
    declared: dict[str, str] = {}
    caps = blueprint.get("capabilities")
    _need(isinstance(caps, list) and all(isinstance(c, dict) for c in caps), "缺 capabilities")
    for cap in caps:
        _need(_text(cap.get("id")), "能力缺 id")
        _need(cap["id"] not in seen, f"能力 id 重复：{cap['id']}")
        seen.add(cap["id"])
        code, group, entry = _generated_cap(cap, groups)
        _need(code not in id_map, f"能力 code 重复：{code}")
        id_map[code] = {"id": cap["id"], "group": group}
        record = test_record_rel(project.get("test_record_dir"), code)
        if record in records:
            entry["test_records"] = [record]
            declared[record] = records[record]
        groups[group]["caps"].append(entry)
    return {
        "_generated": {
            "schema": GENERATED_SCHEMA, "source": BLUEPRINT_REL,
            "blueprint_digest": _blueprint_digest(blueprint),
            "id_map": id_map, "records": declared,
        },
        "project": deepcopy(project),
        "modules": list(groups.values()),
    }


# ---------------- 漂移闸与 code 稳定 ----------------
REGISTRY_REL = "governance/registry.json"


def read_unique(path: Path):
    """读 JSON；同一物件里重复的键一律拒绝（默认是后者悄悄盖前者）。"""
    def unique(pairs):
        doc: dict = {}
        for key, value in pairs:
            if key in doc:
                raise ValueError(f"重复的键：{key}")
            doc[key] = value
        return doc
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)


def managed_by_blueprint(root: Path) -> bool:
    """registry 是不是产物：看图纸有没有 project；图纸读不了时按「是」处理。"""
    path = Path(root) / BLUEPRINT_REL
    if not os.path.lexists(path):
        return False
    try:
        blueprint = read_unique(path)
    except (OSError, ValueError, RecursionError):
        return True
    return isinstance(blueprint, dict) and "project" in blueprint


def _registry_marked(root: Path) -> bool:
    """磁盘上的 registry 是否自称是产物；读不出唯一内容而文字里带标记时也算。"""
    path = Path(root) / REGISTRY_REL
    try:
        doc = read_unique(path)
    except (ValueError, RecursionError):
        return '"_generated"' in path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return isinstance(doc, dict) and "_generated" in doc


def registry_guarded(root: Path) -> bool:
    """要不要守这份 registry：图纸产生它，或它自己带着产物标记。"""
    return managed_by_blueprint(root) or _registry_marked(root)


def is_default_registry(root: Path, path: Path) -> bool:
    return Path(path).resolve() == (Path(root) / REGISTRY_REL).resolve()


def code_conflicts(codes: dict, signatures: list[dict]) -> list[str]:
    """和过去任一次定版比：code 改了，或改给另一个 id。``codes`` 是 {能力 id: code}。"""
    had, owner = {}, {}
    for signature in signatures:
        for cap in signature.get("capabilities") or []:
            if isinstance(cap, dict):
                had[cap.get("id")] = cap.get("code")
                owner[cap.get("code")] = cap.get("id")
    out = []
    for cap_id, code in codes.items():
        if cap_id in had and code != had[cap_id]:
            out.append(f"能力 {cap_id} 簽過的 code 是 {had[cap_id]}，現在是 {code}；"
                       f"code 永不改")
        if code in owner and owner[code] != cap_id:
            out.append(f"code {code} 簽過屬於能力 {owner[code]}，不得改給 {cap_id}")
    return out


def _blueprint_signatures(ledger: dict) -> list[dict]:
    history = ledger.get("history") if isinstance(ledger.get("history"), dict) else {}
    return [e["changes"] for e in _rows(history.get("events"))
            if e.get("type") == "model_sign" and isinstance(e.get("changes"), dict)
            and e["changes"].get("target") == "blueprint"]


def _previous_codes(old: dict) -> dict:
    """旧 registry 里出现过的 code → {group, id?}；手写版没有 id。"""
    found = {c["code"]: {"group": c["module_code"]} for c in iter_caps(old)}
    marker = old.get("_generated")
    id_map = marker.get("id_map") if isinstance(marker, dict) else None
    for code, info in (id_map if isinstance(id_map, dict) else {}).items():
        found[code] = dict(info)
    return found


def retirement(ledger: dict) -> tuple[set, dict]:
    """(现在算退役的 code, {退役过的 code: 退役时记下的能力 id})。

    只清空 retired_caps 不算撤销：lifecycle.log 最后一个动作是 retire 的仍算退役。
    """
    lc = ledger.get("lifecycle")
    ids: dict[str, set] = {}
    last: dict[str, str] = {}
    for row in _rows((lc if isinstance(lc, dict) else {}).get("log")):
        action = row.get("action")
        code = str(row.get("code") or str(row.get("reason") or "").partition(":")[0]).strip()
        if action not in ("retire", "restore") or not CODE_RE.fullmatch(code):
            continue
        last[code] = action
        if action == "retire":
            ids.setdefault(code, set())
            if row.get("capability_id"):
                ids[code].add(row["capability_id"])
    retired = {str(x.get("code")) for x in _rows(ledger.get("retired_caps"))}
    return retired | {c for c, action in last.items() if action == "retire"}, ids


def _previous_names(ledger: dict, old: dict | None) -> tuple[dict, dict]:
    """(账本 capability_model, 旧 registry) 各自的 code → 名称；两边分开比。"""
    names: dict[str, set] = {}
    before: dict[str, set] = {}
    model = ledger.get("capability_model")
    for p in _rows((model if isinstance(model, dict) else {}).get("projects")):
        for module in _rows(p.get("modules")):
            for cap in _rows(module.get("caps")):
                names.setdefault(cap.get("code"), set()).add(cap.get("name"))
    for cap in iter_caps(old) if old is not None else []:
        before.setdefault(cap["code"], set()).add(cap["name"])
    return names, before


def has_id_map(registry: dict | None) -> bool:
    marker = (registry or {}).get("_generated")
    return isinstance(marker, dict) and bool(marker.get("id_map"))


def code_problems(generated: dict, ledger: dict, old: dict | None = None,
                  unmarked: bool = False) -> list[str]:
    """code 永不改、不消失（退役除外）、不换 id 或 group，退役的永不再用。

    ``old`` 是磁盘上的旧 registry。``unmarked`` 用于旧 registry 不存在或没有 id_map 时：
    没有 id 可比，改拿账本与旧 registry 的名称对 code，旧 registry 不在时再比模块。
    """
    new = generated["_generated"]["id_map"]
    out = code_conflicts({v["id"]: code for code, v in new.items()},
                         _blueprint_signatures(ledger))
    retired, history = retirement(ledger)
    out += [f"code {code} 已登记退役，不得再用" for code in new if code in retired]
    previous = _previous_codes(old) if old is not None else {}
    signed = [c for s in _blueprint_signatures(ledger) for c in s.get("capabilities") or []
              if isinstance(c, dict)]
    for code in [c for c in new if c in history and c not in retired]:  # restore 只给原能力
        original = history[code] | {c.get("id") for c in signed if c.get("code") == code}
        original |= {previous.get(code, {}).get("id")} - {None}
        if new[code]["id"] not in original:
            out.append(f"code {code} 退役过，只有原来的能力可以用回来（原 id："
                       f"{'、'.join(sorted(map(str, original))) or '没有记录，无法确认'}）")
    if unmarked:
        for names in _previous_names(ledger, old):
            for module in generated["modules"]:
                for cap in module["caps"]:
                    before = names.get(cap["code"])
                    if before and cap["name"] not in before and cap["code"] not in retired:
                        out.append(f"code {cap['code']} 的名称从「"
                                   f"{'、'.join(sorted(map(str, before)))}」变成「{cap['name']}」；"
                                   f"没有 id_map 时改名无法和对调区分")
    if unmarked and old is None:
        project = str(generated["project"].get("code") or "PROJ").strip().upper()
        model = ledger.get("capability_model")
        for p in _rows((model if isinstance(model, dict) else {}).get("projects")):
            for module in _rows(p.get("modules")):
                for cap in _rows(module.get("caps")):
                    previous[cap.get("code")] = {"module": module.get("code")}
    for code, info in previous.items():
        if code not in new:
            if code not in retired:
                out.append(f"code {code} 消失了（只有登记退役的能力才可拿掉）")
            continue
        group = str(new[code]["group"]).strip().upper()
        if info.get("id") and info["id"] != new[code]["id"]:
            out.append(f"code {code} 的能力 id 从 {info['id']} 换成 {new[code]['id']}")
        moved = ("group" in info and str(info["group"]).strip().upper() != group) or (
            "module" in info and info["module"] != code_namespace(project, group))
        if moved:
            out.append(f"code {code} 换了 group（现在是 {group}）")
    return out


def verified_records(root: Path, project: dict, recorded) -> dict:
    """``_generated.records`` 里档案还在、摘要没变的那些。"""
    base = Path(root) / str(project.get("root") or ".")
    out = {}
    for rel, sha in (recorded if isinstance(recorded, dict) else {}).items():
        path = base / rel
        if path.is_file() and hashlib.sha256(path.read_bytes()).hexdigest() == sha:
            out[rel] = sha
    return out


def _without_derived_records(registry: dict, derived: set) -> dict:
    out = deepcopy(registry)
    if isinstance(out.get("_generated"), dict):
        out["_generated"].pop("records", None)
    for module in _rows(out.get("modules")):
        for cap in _rows(module.get("caps")):
            declared = cap.get("test_records")
            if isinstance(declared, list) and all(x in derived for x in declared):
                del cap["test_records"]
    return out


def registry_drift(root: Path, ignore_derived_records: bool = False) -> str | None:
    """磁盘 registry 和图纸产生的不一致时回原因；一致或 registry 是手写的回 None。

    ``ignore_derived_records`` 给 gen_test_records：它自己刚重写过纪录档时，
    那些由 export 宣告的 test_records 不算漂移。
    """
    root = Path(root)
    if not managed_by_blueprint(root):
        if not _registry_marked(root):
            return None
        return (f"{REGISTRY_REL} 带 _generated，但图纸已经不是它的来源（没有 project、图纸不见或改坏了）。"
                "要退出图纸管理只能用 export-registry --detach")
    try:
        blueprint = read_unique(root / BLUEPRINT_REL)
        if not isinstance(blueprint, dict):
            return f"{BLUEPRINT_REL} 最外层必须是物件"
        if not (root / REGISTRY_REL).is_file():
            return f"{REGISTRY_REL} 不存在"
        actual = read_unique(root / REGISTRY_REL)
        if not isinstance(actual, dict):
            return f"{REGISTRY_REL} 最外层必须是物件"
        marker = actual.get("_generated")
        recorded = marker.get("records") if isinstance(marker, dict) else None
        project = blueprint.get("project") if isinstance(blueprint.get("project"), dict) else {}
        expected = registry_from_blueprint(blueprint, verified_records(root, project, recorded))
        ledger_path = root / "governance" / "DECISION_LEDGER.json"
        ledger = read_unique(ledger_path) if ledger_path.is_file() else {}
        problems = code_problems(expected, ledger if isinstance(ledger, dict) else {})
        if problems:
            return "；".join(problems)
        if ignore_derived_records:
            derived = set(recorded) if isinstance(recorded, dict) else set()
            actual = _without_derived_records(actual, derived)
            expected = _without_derived_records(expected, derived)
        same = (json.dumps(actual, sort_keys=True) == json.dumps(expected, sort_keys=True))
    except (OSError, ValueError, TypeError, KeyError, AttributeError, RecursionError) as exc:
        return f"读不了（{type(exc).__name__}: {str(exc)[:160]}）"
    return None if same else f"{REGISTRY_REL} 和图纸产生的内容不一致（手改过，或纪录档被改动）"


def drift_message(why: str) -> str:
    return (f"registry 漂移：{why}。手改内容会被盖掉，先把改动搬进图纸，再跑 "
            "python3 <方法仓>/scripts/model_core.py export-registry --root <项目>")


# ---------------- agent_notes（agent 的计划 / 观察 / 教训）----------------
NOTES_SCHEMA = "agent-notes/1"
NOTE_ID_RE = re.compile(r"^AN-\d{3,}$")
NOTE_KINDS = ("plan", "observation", "lesson")
NOTE_STATUSES = ("proposed", "confirmed", "archived")
NOTE_STALE_DAYS = 30
NOTE_CARD_KEYS = ("id", "kind", "scope", "title", "text", "action", "author",
                  "confirmed_by", "date", "evidence_refs")
# scope 两种形状：字符串（能力码 / 模块码 / 工作项 id）或 match 对象（任一维度命中；
# 全空 = 全局）。所有 kind 通用。
NOTE_MATCH_KEYS = ("capabilities", "projects", "domains", "levels")
NOTE_OPTIONAL_TEXT_KEYS = ("title", "action", "from_candidate")
MIGRATED_ID_RE = re.compile(r"^L-\d{3,}$")  # 旧经验条目迁入后保留原 id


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


def is_match_scope(scope) -> bool:
    return (isinstance(scope, dict) and set(scope) <= set(NOTE_MATCH_KEYS)
            and all(isinstance(v, list) and all(isinstance(x, str) for x in v)
                    for v in scope.values()))


def scope_applies(scope, wanted: set[str], context: dict | None = None) -> bool:
    """字符串 scope 精确命中 wanted；match 对象按任务卡上下文匹配。

    没有任务卡上下文时（控制面），项目与能力域从 wanted 里的四段式能力码推得；
    等级无从推得，不参与匹配。
    """
    if isinstance(scope, str):
        return scope in wanted
    if not is_match_scope(scope):
        return False
    if not any(scope.values()):
        return True
    if context is None:
        parts = [code.split(".") for code in wanted]
        context = {"capabilities": wanted,
                   "projects": {p[0] for p in parts if len(p) == 4},
                   "domains": {p[2] for p in parts if len(p) == 4},
                   "levels": set()}
    return any(set(scope.get(k) or []) & set(context.get(k) or [])
               for k in NOTE_MATCH_KEYS)


def confirmed_notes(ledger: dict, scopes, context: dict | None = None) -> list[dict]:
    """scope 命中的 confirmed 笔记（只读投影，按 id 排序）。"""
    wanted = set(scopes)
    hits = [{k: n[k] for k in NOTE_CARD_KEYS if k in n}
            for n in note_items(ledger)
            if n.get("status") == "confirmed"
            and scope_applies(n.get("scope"), wanted, context)]
    return sorted(hits, key=lambda n: str(n.get("id", "")))


def lesson_notes(ledger: dict) -> list[dict]:
    return [n for n in note_items(ledger) if n.get("kind") == "lesson"]


def lesson_view(note: dict) -> dict:
    """任务卡 / 看板用的经验形状。text 存「insight＋action」，这里拆回 insight。"""
    text, action = str(note.get("text") or ""), str(note.get("action") or "")
    insight = text[:-len(action)].rstrip() if action and text.endswith(action) else text
    return {"id": note.get("id"), "title": note.get("title") or insight,
            "insight": insight, "action": action}


def lesson_text(insight: str, action: str) -> str:
    return "\n".join(x for x in (str(insight or "").strip(), str(action or "").strip()) if x)


def migrate_lesson_items(ledger: dict, approved_by: str) -> int:
    """把旧 lessons.items 搬进 agent_notes（kind=lesson）并删掉该键；返回条数。

    不丢数据：原 id 保留；match 语义之外的 scope.decisions 进 evidence_refs；
    其余未认得的字段原样带上。
    """
    lessons = ledger.get("lessons")
    if not isinstance(lessons, dict) or "items" not in lessons:
        return 0
    rows = lessons.get("items") or []
    if not isinstance(rows, list) or not all(isinstance(r, dict) for r in rows):
        raise ValueError("lessons.items 结构非法，拒绝迁移（避免丢数据）")
    block = ledger.get("agent_notes")
    if block is None:
        block = {"schema": NOTES_SCHEMA, "items": []}
    if (not isinstance(block, dict) or block.get("schema") != NOTES_SCHEMA
            or not isinstance(block.get("items"), list)):
        raise ValueError("账本 agent_notes 结构非法，拒绝迁移")
    status_map = {"confirmed": "confirmed", "retired": "archived", "draft": "proposed"}
    taken = {str(n.get("id")) for n in _rows(block["items"])}
    moved: list[dict] = []
    for row in rows:
        old_scope = row.get("scope") or {}
        if not isinstance(old_scope, dict):
            raise ValueError(f"{row.get('id')}: scope 不是对象，拒绝迁移（避免丢数据）")
        scope = {k: [str(x) for x in (v if isinstance(v, list) else [v])]
                 for k, v in old_scope.items() if k in NOTE_MATCH_KEYS and v is not None}
        rest = {k: v for k, v in old_scope.items()
                if k not in NOTE_MATCH_KEYS and k != "decisions"}
        note = {k: v for k, v in row.items()
                if k not in ("insight", "scope", "status") and v is not None}
        if "action" in note:
            note["action"] = str(note["action"]).strip()
        nid = str(row.get("id") or "")
        if not MIGRATED_ID_RE.fullmatch(nid) or nid in taken:
            raise ValueError(f"经验 id 非法或与笔记冲突，拒绝迁移：{nid!r}")
        taken.add(nid)
        created = str(row.get("created_ts") or "")[:10]
        own = row.get("evidence_refs") or []
        refs = [str(x) for x in [*(own if isinstance(own, list) else [own]),
                                 *(old_scope.get("decisions") or [])] if x]
        filled = {
            "id": nid, "kind": "lesson", "scope": scope,
            "text": lesson_text(row.get("insight"), row.get("action"))
                    or str(row.get("title") or nid),
            "author": "migration", "model": "migration",
            "date": created if _note_date(created) else date.today().isoformat(),
            "status": status_map.get(row.get("status"), "proposed"),
            "evidence_refs": list(dict.fromkeys(refs)),
        }
        if row.get("status") not in status_map:
            note["legacy_status"] = row.get("status")
        # 旧条目自带的同名字段不静默覆盖：另存为 legacy_<字段>。
        for key in ("kind", "author", "model", "date", "confirmed_by"):
            if note.get(key) not in (None, filled.get(key)):
                note[f"legacy_{key}"] = note.pop(key)
        note.update(filled)
        if rest:
            note["legacy_scope"] = rest
        if note["status"] == "confirmed":
            note["confirmed_by"] = approved_by
        moved.append(note)
    if moved:
        block["items"].extend(moved)
        ledger["agent_notes"] = block
    del lessons["items"]
    return len(moved)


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
        if not (NOTE_ID_RE.fullmatch(nid) or MIGRATED_ID_RE.fullmatch(nid)) or nid in seen:
            errors.append(f"id 非法或重复：{nid}")
        seen.add(nid)
        if n.get("kind") not in NOTE_KINDS:
            errors.append(f"{nid}: kind 非法")
        if n.get("status") not in NOTE_STATUSES:
            errors.append(f"{nid}: status 非法")
        scope = n.get("scope")
        if not (is_match_scope(scope) or (isinstance(scope, str) and scope in scopes)):
            errors.append(f"{nid}: scope 无法解析")
        for key in NOTE_OPTIONAL_TEXT_KEYS:
            if key in n and not isinstance(n[key], str):
                errors.append(f"{nid}: {key} 必须是字符串")
        if "source_events" in n and not isinstance(n["source_events"], list):
            errors.append(f"{nid}: source_events 必须是数组")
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


# ---------------------------------------------------------------------------
# L5 运行证据契约（生成器、verify、ledger_runtime.py 共用一份）
#
# L5 不再等于「有 governance 目录 + 开关」。它要求：在真实环境里实际运行过该能力的实现，
# 留下一份与实现版本（source digest）绑定的记录，且这份证据不是 L3/L4 已经用过的测试证据。
# 记录是仓库里的 JSON 文件（<governance_dir>/runtime/<能力码>.json），只由
# scripts/ledger_runtime.py 写入；生成器只认「最近一次通过、且 source_digest 等于当前实现」的那条。
# ---------------------------------------------------------------------------
RUNTIME_SCHEMA = "ledger-runtime-evidence/1"
RUNTIME_RUN_FIELDS = ("command", "started_at", "finished_at", "exit_code", "result", "env",
                      "source_digest", "output_summary", "approved_by", "reason")
# 测试运行不是运行证据：它们是 L3/L4 已经用过的那一类证据。
# 注意：这条正则只防误用（把测试命令当成运行命令），**不是安全检查**——换个写法就能绕过。
# 真正的把关是人签核：记录里的 approved_by 要确认这个命令确实执行了该能力。
TEST_RUN_RE = re.compile(r"unittest|pytest|py\.test|nosetests|tox\b|run_tests|check\.sh",
                         re.I)


def runtime_record_rel(gov_dir: str, code: str) -> str:
    return f"{str(gov_dir).strip('/')}/runtime/{code}.json"


def runtime_source_digest(rows: list[tuple[str, str]]) -> str:
    """实现文件（相对路径, 内容 sha256）→ 版本摘要；与顺序无关。"""
    import hashlib
    payload = "".join(f"{rel}:{sha}\n" for rel, sha in sorted(rows))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def validate_runtime_record(record, code: str, test_paths: list[str] | None = None) -> list[str]:
    """记录结构与「独立性」检查；返回问题清单（空＝合法）。"""
    if not isinstance(record, dict):
        return ["运行证据记录必须是 JSON 对象"]
    problems: list[str] = []
    if record.get("schema") != RUNTIME_SCHEMA:
        problems.append(f"schema 必须是 {RUNTIME_SCHEMA}")
    if record.get("code") != code:
        problems.append(f"code {record.get('code')!r} 与能力码 {code} 不一致")
    runs = record.get("runs")
    if not isinstance(runs, list) or not runs:
        return problems + ["runs 必须是非空数组"]
    for i, run in enumerate(runs, 1):
        tag = f"runs[{i}]"
        if not isinstance(run, dict):
            problems.append(f"{tag} 必须是对象")
            continue
        for field in RUNTIME_RUN_FIELDS:
            if field not in run or run[field] in (None, "") or (
                    field in ("approved_by", "reason") and not str(run[field]).strip()):
                if field == "output_summary" and run.get(field) == "":
                    continue  # 没有输出是合法的
                problems.append(f"{tag} 缺 {field}")
        if not isinstance(run.get("exit_code"), int) or isinstance(run.get("exit_code"), bool):
            problems.append(f"{tag}.exit_code 必须是整数")
        if run.get("result") not in ("pass", "fail") or \
                (run.get("result") == "pass") != (run.get("exit_code") == 0):
            problems.append(f"{tag}.result 必须与 exit_code 一致（0＝pass）")
        env = run.get("env")
        if not isinstance(env, dict) or not env.get("python") or not env.get("platform"):
            problems.append(f"{tag}.env 须含 python 与 platform（环境指纹）")
        cmd = str(run.get("command") or "")
        if TEST_RUN_RE.search(cmd) or any(t and t in cmd for t in (test_paths or [])):
            problems.append(f"{tag}.command 是测试运行，属于 L3/L4 证据，不是运行证据")
        art = run.get("artifact")
        if art is not None and (not isinstance(art, dict) or not art.get("path")
                                or not art.get("sha256")):
            problems.append(f"{tag}.artifact 须含 path 与 sha256")
    return problems


def current_runtime_run(record: dict, source_digest: str) -> dict | None:
    """最近一次「通过且与当前实现版本同代」的运行；没有则 None。"""
    for run in reversed(record.get("runs") or []):
        if isinstance(run, dict) and run.get("result") == "pass" \
                and run.get("source_digest") == source_digest:
            return run
    return None


# ---------------------------------------------------------------------------
# 决策结案的判定（verify、ledger_append_only、ledger_decide done 共用一份）
#
# 原则：结案与否只看**生成器从程式与证据重算出的等级**（capability_model 里的实际等级）。
# 账本里自己填的字段（decision_close 的 level_reached 等）一律不采信。
# 立项同理：write 事件的目标等级必须高于立项当时的真实等级，立项当时的等级取自工具记录的
# 模型快照（事件的 state_digest，受历史指纹链保护），不是手填字段。
# ---------------------------------------------------------------------------
DECISION_STATUSES = frozenset({"proposed", "decided", "done", "superseded", "deferred"})
LEGACY_FREEZE_REL = "LEGACY_DECISIONS.json"
LEGACY_FREEZE_SCHEMA = "legacy-decisions/1"
_LEVEL_RE = re.compile(r"^L([0-5])$")


def level_num(raw) -> int | None:
    m = _LEVEL_RE.match(str(raw or "").strip().upper())
    return int(m.group(1)) if m else None


def closure_gap(level: int, tier: str | None, target: int) -> str | None:
    """能力的真实等级／证据层级能不能撑起这个决策目标；够了返回 None，不够返回缺什么。

    tier=None 表示只看等级（verify 用：证据层级会随测试报告新鲜度波动，不该让历史结案变红）；
    结案当下（ledger_decide done）传真实的 evidence_tier。
    """
    if level < target:
        return f"当前真实等级 L{level}，低于目标 L{target}"
    if tier is not None and target >= 3 and tier != "verified":
        return f"目标 L{target} 需要 verified 证据（通过的测试报告且与源码绑定），当前是 {tier}"
    return None


def legacy_freeze_ids(data) -> set[str] | None:
    """冻结名单文件内容 → id 集合；文件不存在（None）表示尚未冻结。"""
    if data is None:
        return None
    if not isinstance(data, dict) or data.get("schema") != LEGACY_FREEZE_SCHEMA:
        raise ValueError(f"{LEGACY_FREEZE_REL} 必须是 {LEGACY_FREEZE_SCHEMA}")
    ids = data.get("ids")
    if not isinstance(ids, list) or not all(isinstance(x, str) for x in ids):
        raise ValueError(f"{LEGACY_FREEZE_REL} 的 ids 必须是字符串数组")
    return set(ids)


def _model_caps(ledger: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for p in ((ledger.get("capability_model") or {}).get("projects") or []):
        for m in p.get("modules") or []:
            for c in m.get("caps") or []:
                out[c.get("code")] = c
    return out


GENERATOR_EVENT_TYPES = frozenset({"genesis", "change"})


def _formally_regressed(events: list[dict], gen_events: list[dict], close_seq: int,
                        code: str, target: int) -> bool:
    """结案之后，生成器是否真的把该能力从 ≥目标降到了 <目标（转移纪录 + 前后快照等级差都对得上）。"""
    for ev in gen_events:
        eseq = int(ev.get("seq", 0) or 0)
        if eseq <= close_seq:
            continue
        before = [g for g in events if isinstance(g.get("state_digest"), dict)
                  and int(g.get("seq", 0) or 0) < eseq]
        before.sort(key=lambda g: int(g.get("seq", 0) or 0))
        if not before:
            continue
        for t in (ev.get("changes") or {}).get("level_transitions") or []:
            if t.get("code") != code:
                continue
            frm, to = level_num(t.get("from")), level_num(t.get("to"))
            if frm is None or to is None or frm < target or to >= target:
                continue
            was = int(((before[-1]["state_digest"]).get(code) or {}).get("l", -1))
            now = int(((ev["state_digest"]).get(code) or {}).get("l", -1))
            if was == frm and now == to:
                return True
    return False


def decision_problems(ledger: dict, freeze_ids: set[str] | None) -> tuple[list[str], list[str]]:
    """决策的账本内一致性 + 真实等级检查。返回 (问题, 提示)。

    freeze_ids=None：还没冻结旧决策名单，不判「无来历的条目」（宽松模式）；
    给了集合：名单外、没有目标等级、也没有任何 decision_write 事件的条目一律判红。
    """
    problems: list[str] = []
    notes: list[str] = []
    entries = [e for e in ledger.get("entries") or [] if isinstance(e, dict)]
    events = [ev for ev in (ledger.get("history") or {}).get("events") or [] if isinstance(ev, dict)]
    caps = _model_caps(ledger)
    cap_writes: dict[str, dict] = {}
    any_write: set[str] = set()
    closes: dict[str, dict] = {}
    for ev in events:
        ch = ev.get("changes") or {}
        if ev.get("type") == "decision_write":
            for did in ch.get("decisions") or []:
                any_write.add(did)
                if not ch.get("release") and (ch.get("target_level") is not None
                                              or ch.get("code") in caps):
                    cap_writes.setdefault(did, ev)
        elif ev.get("type") == "decision_close":
            for did in ch.get("decisions") or []:
                closes.setdefault(did, ev)

    # 立项当时的等级快照只认工具写的 decision_write，且它的模型快照必须和紧邻的前一个
    # 生成器事件一致（ledger_decide 写入时的模型就是上一次生成器写下的那份）。
    gen_events = sorted((ev for ev in events if ev.get("type") in GENERATOR_EVENT_TYPES
                         and isinstance(ev.get("state_digest"), dict)),
                        key=lambda ev: int(ev.get("seq", 0) or 0))
    for did, w in cap_writes.items():
        prior = [g for g in gen_events if int(g.get("seq", 0) or 0) < int(w.get("seq", 0) or 0)]
        if prior and w.get("state_digest") != prior[-1].get("state_digest"):
            problems.append(f"{did}:立项事件的模型快照与前一个生成器事件不一致")

    for e in entries:
        did = e.get("id")
        if e.get("status") not in DECISION_STATUSES:
            problems.append(f"{did}:状态 {e.get('status')!r} 不在 {sorted(DECISION_STATUSES)}")
        w = cap_writes.get(did)
        goal = e.get("target_level")
        if goal is None and w is None:
            if freeze_ids is not None and did not in any_write and did not in freeze_ids:
                problems.append(f"{did}:不在旧决策冻结名单，没有目标等级，也没有任何写入事件"
                                "（手动新增？新决策请用 ledger_decide.py 写入）")
            continue
        wch = (w or {}).get("changes") or {}
        recorded = wch.get("target_level")
        if w is not None and recorded is not None and goal != recorded:
            problems.append(f"{did}:条目目标等级 {goal!r} 与立项事件 {recorded!r} 不一致")
        target = level_num(goal if goal is not None else recorded)
        code = wch.get("code") or ((e.get("evidence") or [""])[0])
        if target is None:
            problems.append(f"{did}:目标等级 {goal!r} 不是 L0..L5")
            continue
        if w is not None:  # B：立项目标必须高于立项当时的真实等级（取自工具记录的模型快照）
            row = (w.get("state_digest") or {}).get(code)
            if not isinstance(row, dict):
                problems.append(f"{did}:立项事件的模型快照里没有能力 {code}")
            elif target <= int(row.get("l", 0) or 0):
                problems.append(f"{did}:立项目标 L{target} 没有高于立项时的真实等级 L{row.get('l')}")
        if e.get("status") != "done":
            continue
        c = closes.get(did)
        if c is None:
            problems.append(f"{did}:status=done 但无 decision_close 结案事件（手动修改？）")
            continue
        seq = int(c.get("seq", 0) or 0)
        cap = caps.get(code)
        if cap is None:
            # 能力经正式退役或从 registry 移除后不在模型里：生成器写了「removed」纪录、或账本里有
            # 退役登记（lifecycle retired_caps）才算；已结案的决策降为提示，不永久判红。
            removed = any(
                ev.get("type") in GENERATOR_EVENT_TYPES and int(ev.get("seq", 0) or 0) > seq
                and code in ((ev.get("changes") or {}).get("removed") or [])
                for ev in events)
            retired = any(isinstance(r, dict) and r.get("code") == code
                          for r in (ledger.get("retired_caps") or []))
            if removed or retired:
                notes.append(f"{did}:已结案但能力 {code} 之后已{'退役' if retired else '从 registry 移除'}")
            else:
                problems.append(f"{did}:结案的能力 {code} 不在能力模型里，也没有移除或退役纪录")
            continue
        gap = closure_gap(int(cap.get("level", 0) or 0), None, target)
        if gap is None:
            continue
        # 结案后能力经 --allow-regress 正式降级：不追溯翻红，列为提示。认定条件：生成器写的事件
        # （genesis/change，不是任意带 level_transitions 的事件），其转移纪录与前后两次模型快照
        # 的等级差对得上。
        if _formally_regressed(events, gen_events, seq, code, target):
            notes.append(f"{did}:已结案但 {code} 之后经 --allow-regress 降级，目前{gap}")
        else:
            problems.append(f"{did}:status=done 但{code} {gap}（结案只看生成器算出的真实等级）")
    for did in cap_writes:
        if did not in {e.get("id") for e in entries}:
            problems.append(f"{did}:条目被删除")
    return problems, notes
