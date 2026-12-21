"""新圖紙格式（governance/model/）的格式檢查與狀態層。由 model_core.py 呼叫，不是入口。

三層：charter.json（立項，手寫）、blueprint.json（圖紙，手寫）、state.json（全部工具算）。
摘要只算前兩份。圖紙裡不得手寫 state／status。
"""
from __future__ import annotations

import json
import os
import sys
from fnmatch import fnmatchcase
from pathlib import Path

import _model_base as core
import _model_sign as signing

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "templates"))
import registry_codec as codec  # noqa: E402

CHARTER = Path("governance/model/charter.json")
BLUEPRINT = Path("governance/model/blueprint.json")
STATE = Path("governance/model/state.json")
LEDGER = Path("governance/DECISION_LEDGER.json")
CHARTER_SCHEMA = "model-charter/1"
BLUEPRINT_SCHEMA = "model-blueprint/1"
STATE_SCHEMA = "model-state/1"
UNKNOWN = "未知"
PLANNED, BUILDING, PROVEN = "已規劃", "施工中", "已有證據"
COMPUTED_KEYS = ("state", "status")
SIGN_KEYS = ("signed", "signed_by", "signed_at", "signature", "approval", "approval_ref",
             "approved", "approved_by", "approved_at", "approved_version")


class F:
    """一個欄位的規格：kind、是否必填、子規格。"""

    def __init__(self, kind: str, required: bool = False, sub: object = None):
        self.kind, self.required, self.sub = kind, required, sub


def req(kind: str, sub: object = None) -> F:
    return F(kind, True, sub)


def opt(kind: str, sub: object = None) -> F:
    return F(kind, False, sub)


_NAMES = {"str": "非空字串", "text": "字串", "scalar": "字串或數字", "int": "整數",
          "bool": "布林值（true／false）", "list": "清單", "nonempty": "至少一項的清單",
          "dict": "物件", "map": "物件", "enum": "固定值之一", "any": "任意值"}
_ACTUAL = {str: "字串", int: "整數", float: "小數", bool: "布林值", list: "清單",
           dict: "物件", type(None): "null"}

_STRS = F("list", sub=F("str"))
_NOTE = opt("text")
_METRIC = opt("scalar")
_SOURCE = opt("str")

CHARTER_FIELDS = {
    "schema": req("enum", (CHARTER_SCHEMA,)), "id": req("str"), "title": req("str"),
    "problem": req("str"),
    "scope": req("dict", {"in": req("nonempty", F("str")), "out": req("nonempty", F("str"))}),
    "success_criteria": req("nonempty", F("dict", sub={
        "id": req("str"), "metric": req("scalar"), "target": req("scalar"),
        "baseline": opt("scalar"), "how_to_measure": req("str")})),
    "principles": opt("list", F("dict", sub={"id": req("str"), "text": req("str")})),
    "assumptions": opt("list", F("str")),
    "abandon_condition": req("nonempty", F("str")),
    "versions": opt("list", F("dict", sub={
        "version": req("scalar"), "date": req("str"), "note": _NOTE})),
}

_PORT = F("dict", sub={
    "id": req("str"), "direction": req("enum", ("in", "out")), "type": req("str"),
    "provides": opt("str"), "requires": opt("str"), "external": opt("bool"),
    "source_ref": _SOURCE, "metric": _METRIC, "note": _NOTE})
_FIELD = F("dict", sub={"name": req("str"), "type": req("str"), "required": opt("bool"),
                        "note": _NOTE})
_PARAM = F("dict", sub={"name": req("str"), "type": req("str"), "required": opt("bool"),
                        "default": opt("any"), "note": _NOTE})

BLUEPRINT_FIELDS = {
    "schema": req("enum", (BLUEPRINT_SCHEMA,)), "id": req("str"), "version": req("scalar"),
    "charter_ref": req("dict", {"id": req("str"), "digest": req("str")}),
    "capabilities": req("nonempty", F("dict", sub={
        "id": req("str"), "code": opt("str"), "name": req("str"), "source_ref": req("str"),
        "change": opt("enum", ("new", "extend", "keep")), "impl": opt("list", F("str")),
        "tests": opt("list", F("str")), "test_records": opt("list", F("str")),
        "serves": opt("list", F("str")), "rationale": _NOTE, "metric": _METRIC,
        # 以下只在圖紙有 project（由它產生 registry）時用得到
        "group": opt("str"), "domain": opt("str"), "registry_name": opt("str"),
        "hints": opt("list", F("str")), "committed": opt("any"), "target_level": opt("any"),
        "depends_on": opt("list", F("str")), "extra": opt("map")})),
    "project": opt("map"),
    "code_groups": opt("list", F("dict", sub={
        "code": req("str"), "name": req("str"), "src": opt("list", F("str")),
        "extra": opt("map")})),
    "modules": req("nonempty", F("dict", sub={
        "id": req("str"), "code": opt("str"), "name": req("str"), "realizes": opt("list", F("str")),
        "depends_on": opt("list", F("str")),
        "files": opt("list", F("dict", sub={
            "path": req("str"), "change": opt("enum", ("new", "extend", "keep")), "note": _NOTE})),
        "write_scope": opt("list", F("str")), "ports": opt("list", _PORT),
        "source_ref": _SOURCE, "metric": _METRIC, "note": _NOTE})),
    "data": opt("list", F("dict", sub={
        "id": req("str"), "name": req("str"), "fields": req("nonempty", _FIELD),
        "storage": opt("str"), "note": _NOTE})),
    "interfaces": opt("list", F("dict", sub={
        "id": req("str"), "kind": req("enum", ("cli", "function", "json")),
        "signature": req("str"), "params": opt("list", _PARAM), "outputs": opt("any"),
        "exit_codes": opt("list", F("dict", sub={"code": req("int"), "meaning": req("str")})),
        "owner_module": req("str"), "note": _NOTE})),
    "rules": req("nonempty", F("dict", sub={
        "id": req("str"), "title": req("str"), "for": opt("list", F("str")),
        "thresholds": opt("list", F("dict", sub={
            "name": req("str"), "value": req("any"), "note": _NOTE})),
        "checked_by": req("nonempty", F("dict", sub={"ref": req("str"), "planned": opt("bool")})),
        "source_ref": _SOURCE, "metric": _METRIC, "note": _NOTE})),
    "test_intents": opt("list", F("dict", sub={
        "id": req("str"), "for": req("str"), "what": req("str"),
        "source_ref": _SOURCE, "metric": _METRIC})),
    "dependencies": opt("list", F("dict", sub={"name": req("str"), "version": req("scalar")})),
}


def _error(rel: Path, field: str, expected: str, actual: str) -> str:
    return f"{rel.as_posix()} 的欄位 {field}：期望{expected}，實際是{actual}"


def _validate(rel: Path, value: object, spec: F, field: str) -> list[str]:
    kind = spec.kind
    ok = {"str": lambda: isinstance(value, str) and bool(value.strip()),
          "text": lambda: isinstance(value, str),
          "scalar": lambda: (isinstance(value, (int, float)) and not isinstance(value, bool))
          or (isinstance(value, str) and bool(value.strip())),
          "int": lambda: isinstance(value, int) and not isinstance(value, bool),
          "bool": lambda: isinstance(value, bool),
          "list": lambda: isinstance(value, list),
          "nonempty": lambda: isinstance(value, list) and bool(value),
          "dict": lambda: isinstance(value, dict),
          "map": lambda: isinstance(value, dict),  # 內容原樣搬進 registry，不逐欄查
          "enum": lambda: isinstance(value, str) and value in spec.sub,
          "any": lambda: True}[kind]()
    if not ok:
        expected = _NAMES[kind]
        if kind == "enum":
            expected = "／".join(spec.sub) + " 其中之一"
        actual = _ACTUAL.get(type(value), type(value).__name__)
        if value == "" or value == []:
            actual = "空的" + actual
        elif kind == "enum" and isinstance(value, str):
            actual = f"「{value[:60]}」"
        return [_error(rel, field, expected, actual)]
    if kind == "dict":
        return _validate_object(rel, value, spec.sub, field)
    errors = []
    if kind in ("list", "nonempty"):
        for i, item in enumerate(value):
            errors += _validate(rel, item, spec.sub, f"{field}[{i}]")
    return errors


def _validate_object(rel: Path, value: dict, fields: dict, field: str) -> list[str]:
    errors = []
    prefix = f"{field}." if field else ""
    for key in value:
        if key in fields:
            continue
        if key in COMPUTED_KEYS:
            errors.append(f"{rel.as_posix()} 的欄位 {prefix}{key} 不可手寫：期望沒有這個欄位，"
                          f"實際寫了值。狀態由狀態層（state.json）算，請刪掉它")
        elif key in SIGN_KEYS:
            errors.append(f"{rel.as_posix()} 的欄位 {prefix}{key} 不可手寫：簽字只認決策帳本"
                          f"事件（model_core sign），請刪掉它")
        else:
            errors.append(_error(rel, prefix + key, "沒有這個欄位（不認得的欄位）", "寫了值"))
    for key, spec in fields.items():
        if key not in value:
            if spec.required:
                errors.append(_error(rel, prefix + key, _NAMES[spec.kind], "缺少"))
            continue
        errors += _validate(rel, value[key], spec, prefix + key)
    return errors


def _source_ref_ok(ref: str, charter: dict) -> bool:
    return core.source_ref_ok(ref, charter, CHARTER)


def _path_problem(path: str) -> bool:
    return Path(path).is_absolute() or ".." in path.split("/")


def _unique(errors: list[str], seen: set, kind: str, value: object) -> None:
    if value in seen:
        errors.append(f"{kind} 重複：{value}")
    seen.add(value)


def charter_errors(charter: dict) -> list[str]:
    errors = _validate_object(CHARTER, charter, CHARTER_FIELDS, "")
    if errors:
        return errors
    seen: set = set()
    for item in charter["success_criteria"] + charter.get("principles", []):
        _unique(errors, seen, "立項書 id", item["id"])
    return errors


def blueprint_errors(charter: dict, blueprint: dict) -> tuple[list[str], list[str]]:
    """格式過了才做內容檢查；回 (errors, warnings)。落點另查。"""
    errors = _validate_object(BLUEPRINT, blueprint, BLUEPRINT_FIELDS, "")
    if errors:
        return errors, []
    warnings: list[str] = []
    if "project" in blueprint:  # 由圖紙產生 registry：每個能力要有 code、group、domain
        try:
            codec.registry_from_blueprint(blueprint, {})
        except ValueError as exc:
            errors.append(str(exc))
    ref, want = blueprint["charter_ref"], core.digest(charter)
    if ref["digest"] != want:
        errors.append(_error(BLUEPRINT, "charter_ref.digest", f" {want}", ref["digest"]))
    if ref["id"] != charter.get("id"):
        errors.append(_error(BLUEPRINT, "charter_ref.id", f" {charter.get('id')}", ref["id"]))

    modules = blueprint["modules"]
    caps = {c["id"] for c in blueprint["capabilities"]}
    module_ids = {m["id"] for m in modules}
    ports = [p for m in modules for p in m.get("ports", [])]
    seen: set = set()
    codes: set = set()
    for item in (blueprint["capabilities"] + modules + ports + blueprint.get("data", [])
                 + blueprint.get("interfaces", []) + blueprint["rules"]
                 + blueprint.get("test_intents", [])):
        _unique(errors, seen, "圖紙 id", item["id"])
    for cap in blueprint["capabilities"]:
        if "code" in cap:
            _unique(errors, codes, "能力 code", cap["code"])

    def dangling(who: str, field: str, values: list, known: set) -> None:
        errors.extend(f"{who} 的 {field} 指向不存在的 id：{v}" for v in values if v not in known)

    paths: list[tuple[str, str]] = []
    for cap in blueprint["capabilities"]:
        for key in ("impl", "tests", "test_records"):
            paths += [(f"capability {cap['id']} 的 {key}", p) for p in cap.get(key, [])]
    for m in modules:
        dangling(f"module {m['id']}", "realizes", m.get("realizes", []), caps)
        dangling(f"module {m['id']}", "depends_on", m.get("depends_on", []), module_ids)
        paths += [(f"module {m['id']} 的 files", f["path"]) for f in m.get("files", [])]
        paths += [(f"module {m['id']} 的 write_scope", p) for p in m.get("write_scope", [])]
    errors += [f"{who} 路徑要在專案內（相對路徑、不含 ..）：{p}"
               for who, p in paths if _path_problem(p)]
    for r in blueprint["rules"]:
        dangling(f"rule {r['id']}", "for", r.get("for", []), caps)
        if not r.get("for") and any(e.get("planned") for e in r["checked_by"]):
            errors.append(f"規則 {r['id']} 有 planned 落點，欄位 for 必填且不得為空"
                          f"（否則算不出是哪個能力還沒做完）")
    for t in blueprint.get("test_intents", []):
        dangling(f"test_intent {t['id']}", "for", [t["for"]], caps)
    for i in blueprint.get("interfaces", []):
        dangling(f"interface {i['id']}", "owner_module", [i["owner_module"]], module_ids)

    nodes = (blueprint["capabilities"] + modules + ports + blueprint["rules"]
             + blueprint.get("test_intents", []))
    for item in nodes:
        sr = item.get("source_ref")
        if sr and not _source_ref_ok(sr, charter):
            errors.append(f"{item['id']} 的 source_ref 無法解析到立項書：{sr}"
                          f"（寫 {CHARTER.as_posix()}#success_criteria.<id> 或 unsourced）")

    for p in ports:
        key = "provides" if p["direction"] == "out" else "requires"
        if not p.get(key):
            errors.append(f"port {p['id']} direction={p['direction']} 必須寫 {key}")
    port_errors, port_warnings = core.port_errors(modules, caps)
    return errors + port_errors, warnings + port_warnings


def landings(root: Path, blueprint: dict) -> tuple[list[dict], list[str]]:
    """每條規則落點的 planned 與 present；沒標 planned 又不成立的是錯。"""
    checks, errors = [], []
    for r in blueprint["rules"]:
        for entry in r["checked_by"]:
            ref, planned = entry["ref"], entry.get("planned", False)
            missing, why = core.landing_problem(root, ref)
            checks.append({"rule": r["id"], "ref": ref, "planned": planned, "present": not why})
            if why and not (planned and missing):
                errors.append(f"規則 {r['id']} 的{why}")
    return checks, errors


def capability_levels(root: Path) -> tuple[dict, list[str]]:
    """下游能力模型裡的 code → (level, evidence_tier)；讀不到就什麼都不猜。"""
    path = root / LEDGER
    if not path.is_file():
        return {}, []
    try:
        ledger = json.loads(path.read_text(encoding="utf-8"))
        found = {}
        for project in (ledger.get("capability_model") or {}).get("projects") or []:
            for module in project.get("modules") or []:
                for cap in module.get("caps") or []:
                    found[cap.get("code")] = (cap.get("level_code") or UNKNOWN,
                                              cap.get("evidence_tier") or UNKNOWN)
    except (OSError, ValueError, AttributeError, TypeError, RecursionError) as exc:
        return {}, [f"{LEDGER.as_posix()} 讀不了能力模型（{type(exc).__name__}），等級一律標未知"]
    return found, []


def files_at(root: Path, path: str) -> list[Path]:
    """路径、目录或 glob 指到的实际档案；展开时多出来的点档与 __pycache__ 不算。"""
    if _path_problem(path):  # 项目外的一律不扫
        return []
    # 路径里字面写出的点段（.github、.env*）是指名要的，不滤
    named = [s for s in path.split("/") if s.startswith(".") or s == "__pycache__"]
    if any(c in path for c in "*?["):
        base, hits = root, list(root.glob(path))
    else:
        base = root / path
        if base.is_file():
            return [base]
        hits = [base]
    found = [f for h in hits for f in ([h] if h.is_file() else h.rglob("*"))]
    return [f for f in found if f.is_file() and not any(
        (x.startswith(".") or x == "__pycache__") and not any(fnmatchcase(x, s) for s in named)
        for x in f.relative_to(base).parts)]


def _progress(root: Path, cap: dict, blueprint: dict, checks: list[dict]) -> tuple[str, str]:
    """這一版要做的事做了沒；回 (progress, warning)。沒做完的絕不能算已有證據，寧可少報。

    項目＝for 含本能力的規則落點、本能力模組的 files、本能力的 impl／tests。
    待做項＝planned 落點、change=new 的檔案、新能力的 impl／tests。有 extend（能力或任一檔案）
    的能力，只有自己 change=new 時，new 檔才算它的待做項（不借用共用模組裡別人的新檔）。依序套用：
    1. planned 落點的規則必須寫 for（在 blueprint_errors 檢查）。
    2. 能力是 new／extend，或任一檔案是 new／extend，卻沒有待做項：已規劃並警告。
    3. 有待做項但一個都還沒出現：已規劃。
    4. 有項目且全部都在：已有證據。
    5. 其他：施工中；沒有任何項目：已規劃。
    最後加上限：有 extend 卻沒有屬於自己的 planned 落點，已有證據降為施工中並警告。
    """
    def there(path: str) -> bool:
        if any(c in path for c in "*?[") or (root / path).is_dir():
            return bool(files_at(root, path))  # glob、目录要至少指到一个档案
        return not core.landing_error(root, f"script:{path}")

    rules = {r["id"] for r in blueprint["rules"] if cap["id"] in r.get("for", [])}
    mine = [c for c in checks if c["rule"] in rules]
    files = [f for m in blueprint["modules"] if cap["id"] in m.get("realizes", [])
             for f in m.get("files", [])]
    declared = cap.get("impl", []) + cap.get("tests", [])
    extended = [f"檔案 {f['path']} 標 extend" for f in files if f.get("change") == "extend"]
    if cap.get("change") == "extend":
        extended.insert(0, "能力標 extend")
    own_planned = [c["present"] for c in mine if c["planned"]]
    todo = list(own_planned)
    if not extended or cap.get("change") == "new":
        todo += [there(f["path"]) for f in files if f.get("change") == "new"]
    if cap.get("change") == "new":
        todo += [there(p) for p in declared]
    items = ([c["present"] for c in mine] + [there(f["path"]) for f in files]
             + [there(p) for p in declared])

    changed = [f"能力標 {cap['change']}"] if cap.get("change") in ("new", "extend") else []
    changed += [f"檔案 {f['path']} 標 {f['change']}" for f in files
                if f.get("change") in ("new", "extend")]
    add_planned = (f"請為這次改動補一個 planned 落點（通常是新測試），for 寫 {cap['id']}")
    if changed and not todo:
        fix = add_planned if extended else (
            f"請補 planned 落點（該規則的 for 要含 {cap['id']}），或把要新建的檔案標 change=new")
        return PLANNED, (
            f"能力 {cap['id']} 不能算{PROVEN}，進度記{PLANNED}：有改動（{'、'.join(changed)}），"
            f"但沒有任何待做項，只看舊檔案在不在分不出這一版做了沒。{fix}")
    if todo and not any(todo):
        return PLANNED, ""
    if items and all(items):
        if extended and not own_planned:
            return BUILDING, (
                f"能力 {cap['id']} 有擴充（{'、'.join(extended)}），但沒有屬於它的 planned 落點，"
                f"只看檔案在不在無法證明這次改動做了，進度記{BUILDING}；{add_planned}")
        if not cap.get("tests") and not any(
                c["present"] and c["ref"].startswith("test:") for c in mine):
            return BUILDING, (
                f"能力 {cap['id']} 没有任何测试项目（tests 或已存在的 test: 落点），"
                f"进度最多记{BUILDING}")
        return PROVEN, ""
    if items and not changed and not todo and not any(items):
        return BUILDING, (
            f"能力 {cap['id']} 沒有標任何改動，但它的項目一個都不在，進度記{BUILDING}："
            f"可能是舊檔被刪了，或要新建的檔案忘了標 change=new")
    return (BUILDING if items else PLANNED), ""


def compute_state(root: Path, charter: dict, blueprint: dict, checks: list[dict],
                  approved_version: int | None) -> tuple[dict, list[str]]:
    levels, warnings = capability_levels(root)
    capabilities = []
    for cap in blueprint["capabilities"]:
        level, tier = levels.get(cap.get("code"), (UNKNOWN, UNKNOWN))
        progress, warning = _progress(root, cap, blueprint, checks)
        warnings += [warning] if warning else []
        capabilities.append({"id": cap["id"], "code": cap.get("code"), "level": level,
                             "evidence_tier": tier, "progress": progress})
    return {"schema": STATE_SCHEMA, "charter_digest": core.digest(charter),
            "blueprint_digest": core.digest(blueprint), "approved_version": approved_version,
            "capabilities": capabilities, "checks": checks}, warnings


def _drift(root: Path, state: dict) -> list[str]:
    path = root / STATE
    if not os.path.lexists(path):
        return []
    fix = "（跑 model_core state --root <專案> --write 重算；不要手改）"
    try:
        stored = json.loads(path.read_text(encoding="utf-8"),
                            object_pairs_hook=core.unique_keys)
        same = core.canonical(stored) == core.canonical(state)
    except ValueError as exc:  # 含重複鍵：後者蓋前者，人讀到的可能是假值
        return [f"{STATE.as_posix()} 與重算結果不一致：讀不出唯一的內容（{exc}）{fix}"]
    except (OSError, RecursionError) as exc:
        return [f"{STATE.as_posix()} 讀不了（{type(exc).__name__}）{fix}"]
    return [] if same else [f"{STATE.as_posix()} 與重算結果不一致：手改過，或檔案／能力模型"
                            f"變了還沒重算{fix}"]


def check(root: Path, stage: str = "blueprint", drift: bool = True,
          events: list | None = None) -> tuple[dict, dict | None]:
    """回 (report, state)；state 只在圖紙通過時有值。events 給了就用它取代帳本裡的事件。"""
    charter = core.load_object(root, CHARTER, strict=True)
    report = {"schema": "model-core-check/1", "format": "model/1", "stage": stage,
              "charter_digest": core.digest(charter)}
    errors = charter_errors(charter)
    warnings: list[str] = []
    state = None
    history, ledger_problem = signing.read_signatures(root, events)
    signed_charter = signing.document_status("charter", history["charter"],
                                             report["charter_digest"], not errors)
    report["signatures"] = {"charter": signed_charter}
    if stage == "blueprint":
        blueprint = core.load_object(root, BLUEPRINT, strict=True)
        report["blueprint_digest"] = core.digest(blueprint)
        report["model_digest"] = core.model_digest(charter, blueprint)
        planned_missing: list[dict] = []
        if not errors:
            errors, warnings = blueprint_errors(charter, blueprint)
        if not errors:
            checks, errors = landings(root, blueprint)
            planned_missing = [{"rule": c["rule"], "ref": c["ref"]} for c in checks
                               if c["planned"] and not c["present"]]
        signed = signing.document_status(
            "blueprint", history["blueprint"], report["blueprint_digest"], not errors,
            (signed_charter["status"], report["charter_digest"]))
        report["signatures"]["blueprint"] = signed
        if not errors:
            approved = signed["version"] if signed["status"] == signing.SIGNED else None
            state, more = compute_state(root, charter, blueprint, checks, approved)
            warnings += more
            # 簽字有效時這裡必然是空的：剛簽的那筆記錄本身就放行之後出現的檔案
            warnings += signing.blocked_planned(blueprint, checks, history["blueprint"])
            if drift:
                errors = _drift(root, state)
            modules = blueprint["modules"]
            report["counts"] = {
                "capabilities": len(blueprint["capabilities"]), "modules": len(modules),
                "ports": sum(len(m.get("ports", [])) for m in modules),
                "data": len(blueprint.get("data", [])),
                "interfaces": len(blueprint.get("interfaces", [])),
                "rules": len(blueprint["rules"]),
                "test_intents": len(blueprint.get("test_intents", []))}
        report["planned_missing"] = planned_missing
    warnings += [s["invalid"] for s in report["signatures"].values() if s["invalid"]]
    warnings += [ledger_problem] if ledger_problem else []
    report.update(errors=errors, warnings=warnings, ok=not errors)
    return report, state


def unsigned_warning(root: Path) -> str:
    """定版簽字不是「已簽」时给结案与收口印的一行；没有图纸回空字串。"""
    if not (root / BLUEPRINT).is_file():
        return ""
    try:
        status = check(root, drift=False)[0]["signatures"]["blueprint"]["status"]
    except (Exception, SystemExit) as exc:  # 只是提醒，读不了也不能挡结案
        status = f"无法确认（{type(exc).__name__}）"
    return "" if status == signing.SIGNED else (
        f"[警告] 图纸定版簽字：{status}；本次结案依据的能力清单还没有定版决策纪录")


def present(root: Path) -> bool:
    return any(os.path.lexists(root / p) for p in (CHARTER, BLUEPRINT, STATE))


def stage_state(root: Path, state: dict) -> Path:
    """把新的 state 內容寫進同目錄暫存檔，回暫存檔路徑；呼叫端用 os.replace 換上。"""
    path = root / STATE
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    tmp.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return tmp


def write_state(root: Path, state: dict) -> None:
    os.replace(stage_state(root, state), root / STATE)
