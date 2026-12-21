"""M13：手写 registry → 图纸（按对照表，不猜名），附逐栏比对与等级 A/B。只读，不写任何文件。

反方向（图纸 → registry）在 templates/registry_codec.py。
"""
from __future__ import annotations

import contextlib
import copy
import hashlib
import io
import json
import os
import posixpath
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "templates"))
import registry_codec as codec  # noqa: E402

# A/B 逐能力比对的生成器结果。doc_index 含 hints／决策匹配，能照出名称与关键词的丢失。
AB_CAP_KEYS = ("name", "domain", "level", "evidence_tier", "binding_status", "evidence",
               "doc_index")


def fields_from_registry(registry: dict) -> dict:
    """单项目 registry → 图纸的 project／code_groups／capabilities；code 按现在的顺位固定下来。"""
    if not isinstance(registry, dict) or "projects" in registry or "schema" in registry:
        raise ValueError("不支持 registry/2（多项目）")
    unknown = sorted(k for k in registry
                     if not k.startswith("_") and k not in ("project", "modules"))
    if unknown:
        raise ValueError(f"registry 有图纸放不下的顶层键：{'、'.join(unknown)}")
    project, modules = registry.get("project"), registry.get("modules")
    if not isinstance(project, dict) or not isinstance(modules, list):
        raise ValueError("registry 要有 project 物件和 modules 清单")
    for module in modules:
        if not all(isinstance(c, dict) for c in module.get("caps") or []):
            raise ValueError(f"模块 {module.get('code')} 有不是物件的能力")
    codes = iter(c["code"] for c in codec.iter_caps(registry))
    groups, caps, seen = [], [], set()
    for module in modules:
        group = {k: copy.deepcopy(module[k]) for k in codec.GROUP_KEYS if k in module}
        extra = {k: v for k, v in module.items() if k not in codec.GROUP_KEYS + ("caps",)}
        if extra:
            group["extra"] = copy.deepcopy(extra)
        groups.append(group)
        for raw in module.get("caps") or []:
            code = next(codes)
            if code in seen:
                raise ValueError(f"能力 code 重复：{code}")
            seen.add(code)
            cap = {"id": "CAP-" + code.replace(".", "-"), "code": code,
                   "group": module.get("code"), "name": raw.get("name"),
                   "domain": raw.get("domain"), "source_ref": "unsourced"}
            cap.update({k: copy.deepcopy(raw[k]) for k in codec.CAP_COPY_KEYS if k in raw})
            extra = {k: v for k, v in raw.items() if k not in codec.CAP_OWN_KEYS}
            if extra:
                cap["extra"] = copy.deepcopy(extra)
            caps.append(cap)
    return {"project": copy.deepcopy(project), "code_groups": groups, "capabilities": caps}


def declared_record_digests(root: Path, registry: dict) -> dict[str, str]:
    """手写 registry 已声明且存在的规范测试记录 → 摘要。不验证内容是否产生器输出。"""
    project = registry.get("project") or {}
    base = Path(root) / str(project.get("root") or ".")
    wanted = {codec.test_record_rel(project.get("test_record_dir"), c["code"])
              for c in codec.iter_caps(registry)}
    declared = {str(p) for m in registry.get("modules") or [] for c in m.get("caps") or []
                for p in c.get("test_records") or []}
    return {rel: hashlib.sha256((base / rel).read_bytes()).hexdigest()
            for rel in sorted(wanted & declared) if (base / rel).is_file()}


def _build(root: Path, registry: dict, ledger: dict) -> dict:
    import build_capability_model as gen
    report = gen.load_test_report(gen.resolve_test_report(None, root), root)
    return gen.build(root, copy.deepcopy(registry), copy.deepcopy(ledger),
                     test_report=report, scope=gen.RepoScope(root))


def _modules(model: dict) -> list:
    return [(m["code"], m["name"], m["completion"]) for p in model["projects"]
            for m in p["modules"]]


def _caps(model: dict) -> dict:
    return {c["code"]: c for p in model["projects"] for m in p["modules"] for c in m["caps"]}


def ab_compare(root: Path, old: dict, new: dict) -> list[str]:
    """同一棵树、同一份报告，新旧 registry 各算一次；回差异清单，空＝一致。"""
    root = Path(root).resolve()
    ledger_path = root / "governance" / "DECISION_LEDGER.json"
    ledger = json.loads(ledger_path.read_text(encoding="utf-8")) if ledger_path.is_file() else {}
    a, b = _build(root, old, ledger), _build(root, new, ledger)
    out = []
    if _modules(a) != _modules(b):
        out.append(f"模块清单不同：{_modules(a)} → {_modules(b)}")
    trees = [[(m["code"], m["component_tree"]) for p in x["projects"] for m in p["modules"]]
             for x in (a, b)]
    if trees[0] != trees[1]:
        out.append("component_tree 不同（模块的 src）")
    caps_a, caps_b = _caps(a), _caps(b)
    if list(caps_a) != list(caps_b):
        out.append(f"能力顺序或集合不同：{list(caps_a)} → {list(caps_b)}")
    for code in [c for c in caps_a if c in caps_b]:
        for key in AB_CAP_KEYS:
            if caps_a[code].get(key) != caps_b[code].get(key):
                shown = (f"：{caps_a[code].get(key)} → {caps_b[code].get(key)}"
                         if key not in ("evidence", "doc_index") else "")
                out.append(f"{code} {key} 不同{shown}")
    return out


# ---------------- M13 ----------------
MAP_REL = "governance/model/code_map.json"
MAP_SCHEMA = "model-code-map/1"
# 迁移会写的模型档（registry.json 另在 upgrade 的备份清单里）。
MODEL_FILES = tuple(f"governance/model/{n}.json" for n in ("charter", "blueprint", "not_converted"))
_OLD_FILES = ("governance/system-model/goal_charter.json",
              "governance/system-model/blueprint_design.json")
_MAP_KEYS = {"bind": {"capability", "code"}, "keep": {"code", "id"},
             "new": {"capability", "code", "group", "domain", "impl", "tests"},
             "shared_tests": {"path", "reason"}}


class Refused(Exception):
    def __init__(self, lines: list[str], rows: list[dict] | None = None):
        super().__init__(lines[0])
        self.lines, self.rows = lines, rows or []


def _load(root: Path, rel: str) -> dict:
    try:
        doc = codec.read_unique(root / rel)
    except (OSError, ValueError, RecursionError) as exc:
        raise Refused([f"{rel} 读不了（{type(exc).__name__}）"]) from exc
    if not isinstance(doc, dict):
        raise Refused([f"{rel} 最外层必须是物件"])
    return doc


def migration_case(root: Path) -> str | None:
    """B＝只有旧图纸；C＝有新格式图纸但还没产生 registry；None＝没图纸或已迁移。"""
    def have(*rels):
        found = [os.path.lexists(root / r) for r in rels]
        if any(found) and not all(found):
            raise Refused([f"图纸只有一半：{'、'.join(rels)}"])
        return all(found)
    root = Path(root)
    if not (root / codec.REGISTRY_REL).is_file():
        return None
    if have("governance/model/charter.json", codec.BLUEPRINT_REL):
        return None if "project" in _load(root, codec.BLUEPRINT_REL) else "C"
    return "B" if have(*_OLD_FILES) else None


def _drawing(root: Path, case: str) -> tuple[dict, dict, list | None, str]:
    """(立项书, 图纸, 未转换清单, 对照表要记的图纸摘要)。"""
    import _model_base as base
    if case == "C":
        blueprint = _load(root, codec.BLUEPRINT_REL)
        return _load(root, "governance/model/charter.json"), blueprint, None, base.digest(blueprint)
    import _model_convert as conv
    charter, design = (_load(root, rel) for rel in _OLD_FILES)
    new_charter, blueprint, left = conv.convert(charter, design)
    return new_charter, blueprint, left, base.digest(design)


def _source(root: Path, digest: str) -> dict:
    return {"registry_sha256": hashlib.sha256((root / codec.REGISTRY_REL).read_bytes()).hexdigest(),
            "blueprint_digest": digest}


def code_map_skeleton(root: Path) -> dict:
    case = migration_case(root)
    if case is None:
        raise Refused(["没有可迁移的图纸（或已经迁移过）"])
    _charter, blueprint, _left, digest = _drawing(root, case)
    registry = _load(root, codec.REGISTRY_REL)
    return {"schema": MAP_SCHEMA, "source": _source(Path(root), digest),
            "unassigned_capabilities": [c["id"] for c in blueprint["capabilities"]],
            "unassigned_codes": [c["code"] for c in codec.iter_caps(registry)],
            "bind": [], "new": [], "keep": [], "shared_tests": [], "change": {}, "rules_for": {}}


def _map_errors(doc: dict, source: dict, blueprint: dict, old: dict, ledger: dict,
                groups: list) -> list[str]:
    allowed = {"schema", "source", "change", "rules_for", *_MAP_KEYS,
               "unassigned_capabilities", "unassigned_codes"}
    out = [f"对照表有不认得的字段：{k}" for k in sorted(set(doc) - allowed)]
    for key, fields in _MAP_KEYS.items():
        rows = doc.get(key, [])
        if not isinstance(rows, list) or not all(
                isinstance(r, dict) and set(r) <= fields for r in rows):
            out.append(f"对照表 {key} 要是清单，每项只能有 {'、'.join(sorted(fields))}")
    if out or doc.get("schema") != MAP_SCHEMA:
        return out or [f"对照表 schema 要是 {MAP_SCHEMA}"]
    if doc.get("unassigned_capabilities") or doc.get("unassigned_codes"):
        out.append("还有未分配项（unassigned_*）")
    if doc.get("source") != source:
        out.append("对照表过期：source 和现在的 registry／图纸不符")
    bind, new, keep = (doc.get(k, []) for k in ("bind", "new", "keep"))
    caps = [c["id"] for c in blueprint["capabilities"]]
    listed = [r.get("capability") for r in bind + new]
    old_codes = [c["code"] for c in codec.iter_caps(old)]
    mapped = [r.get("code") for r in bind + keep]
    out += [f"图纸能力 {i} 要在 bind 或 new 里恰好出现一次" for i in caps if listed.count(i) != 1]
    out += [f"图纸没有能力 {i}" for i in listed if i not in caps]
    out += [f"registry code {c} 要在 bind 或 keep 里恰好出现一次"
            for c in old_codes if mapped.count(c) != 1]
    out += [f"registry 没有 code {c}" for c in mapped if c not in old_codes]
    model = ledger.get("capability_model") or {}
    used = set(old_codes) | {c.get("code") for p in model.get("projects") or []
                             for m in p.get("modules") or [] for c in m.get("caps") or []}
    retired, history = codec.retirement(ledger)
    used |= retired | set(history)
    used |= {c.get("code") for s in codec._blueprint_signatures(ledger)
             for c in s.get("capabilities") or []}
    codes = [r.get("code") for r in new]
    out += [f"新编的 code {c} 已经用过（registry、账本、退役或签过字）或重复"
            for c in codes if c in used or codes.count(c) > 1]
    out += [f"new 的 group 不在 registry 模块里：{r.get('group')}"
            for r in new if r.get("group") not in groups]
    ids = set(caps) | {r.get("id") for r in keep}
    out += [f"keep 的 id 和图纸能力重复：{r.get('id')}" for r in keep if r.get("id") in caps]
    out += [f"change 不合法：{k}={v}" for k, v in (doc.get("change") or {}).items()
            if k not in ids or v not in ("new", "extend", "keep")]
    rules = {r["id"] for r in blueprint["rules"]}
    out += [f"rules_for 指向不存在的规则或能力：{k}" for k, v in (doc.get("rules_for") or {}).items()
            if k not in rules or not set(v) <= ids]
    return out


_MISSING = object()


def _conflicts(drawn: dict, given: dict, keys: tuple) -> list[str]:
    """图纸写了值、而来源（registry 或对照表）没有或不同的字段。缺席与空清单算不同。"""
    def show(value) -> str:
        return "缺" if value is _MISSING else json.dumps(value, ensure_ascii=False)
    return [f"{k} 图纸={show(drawn[k])}，registry／对照表={show(given.get(k, _MISSING))}"
            for k in keys if k in drawn and drawn[k] != given.get(k, _MISSING)]


def _compose(blueprint: dict, fields: dict, doc: dict) -> dict:
    """按对照表组出带 project 的图纸。图纸已经写了的值不静默丢掉或改掉，冲突就拒绝。"""
    design = {c["id"]: c for c in blueprint["capabilities"]}
    by_code = {c["code"]: c for c in fields["capabilities"]}
    change, rules_for = doc.get("change") or {}, doc.get("rules_for") or {}
    caps, added, clashes = {}, [], []

    def clash(cap_id, code, name, kind, found):
        if cap_id in change:
            found += _conflicts(design[cap_id], {"change": change[cap_id]}, ("change",))
        if found:
            clashes.append({"capability": cap_id, "design_name": design[cap_id].get("name"),
                            "code": code, "registry_name": name, "kind": kind,
                            "conflicts": found})

    for row in doc["bind"]:
        have, take = design[row["capability"]], by_code[row["code"]]
        given = {k: v for k, v in take.items() if k not in ("id", "name", "source_ref")}
        given["registry_name"] = take["name"]
        clash(have["id"], row["code"], take["name"], "bind", _conflicts(
            have, given, (*codec.CAP_COPY_KEYS, "extra", "code", "group", "domain",
                          "registry_name")))
        caps[row["code"]] = {**have, **given}
    for row in doc["keep"]:
        caps[row["code"]] = {**by_code[row["code"]], "id": row["id"], "change": "keep"}
    for row in doc["new"]:
        have = design[row["capability"]]
        given = {"code": row["code"], "group": row["group"], "domain": row.get("domain"),
                 "impl": list(row.get("impl") or []), "tests": list(row.get("tests") or [])}
        clash(have["id"], row["code"], have.get("registry_name") or have.get("name"), "new",
              _conflicts(have, given, tuple(given)))
        added.append({**have, **given})
    if "code_groups" in blueprint and blueprint["code_groups"] != fields["code_groups"]:
        clashes.append({"capability": "code_groups", "design_name": "", "code": "",
                        "registry_name": "", "kind": "group",
                        "conflicts": ["code_groups 和 registry 的模块不同"]})
    for rule in blueprint["rules"]:
        if rule["id"] in rules_for:
            found = _conflicts(rule, {"for": rules_for[rule["id"]]}, ("for",))
            if found:
                clashes.append({"capability": rule["id"], "design_name": rule.get("title"),
                                "code": "", "registry_name": "", "kind": "rule",
                                "conflicts": found})
    if clashes:
        raise Refused(["图纸与 registry／对照表冲突，请先改一致：", *(
            f"{r['capability']} {r['code']}：{'；'.join(r['conflicts'])}" for r in clashes)],
            clashes)
    ordered = [caps[c["code"]] for c in fields["capabilities"]] + added
    for cap in ordered:
        if cap["id"] in change:
            cap["change"] = change[cap["id"]]
    rules = [{**r, "for": rules_for[r["id"]]} if r["id"] in rules_for else r
             for r in blueprint["rules"]]
    return {**blueprint, "project": fields["project"], "code_groups": fields["code_groups"],
            "capabilities": ordered, "rules": rules}


def registry_diff(old: dict, new: dict, added: set) -> list[str]:
    """旧 registry 与产生的逐栏比；允许的差异只有：多出显式 code、``_`` 开头的键、新编能力。

    缺席与空清单算不同。
    """
    out = [f"registry 顶层多出字段：{k}" for k in new
           if not k.startswith("_") and k not in ("project", "modules")]
    if old.get("project") != new.get("project"):
        out.append("project 区块不同")

    def shape(registry):
        return [{k: v for k, v in m.items() if k != "caps"} for m in registry["modules"]]
    if shape(old) != shape(new):
        out.append("模块的 code／name／src 不同")

    def caps(registry):
        raw = [c for m in registry["modules"] for c in m.get("caps") or []]
        return {i["code"]: {k: v for k, v in c.items() if k != "code"}
                for i, c in zip(codec.iter_caps(registry), raw)}
    a, b = caps(old), caps(new)
    if list(a) != [c for c in b if c not in added]:
        out.append("能力的顺序或集合不同")
    missing = object()
    for code in [c for c in a if c in b]:
        keys = sorted(k for k in {*a[code], *b[code]}
                      if a[code].get(k, missing) != b[code].get(k, missing))
        if keys:
            out.append(f"{code} 字段不同：{'、'.join(keys)}")
    return out


def _named_files(base: Path, entry: str) -> dict:
    """一条路径实际指到哪些档：{比较键: 相对路径}。换写法、目录、glob 都归到同一批档。"""
    import _model_format as fmt
    name = posixpath.normpath(entry.split("::", 1)[0])
    found = {}
    for path in fmt.files_at(base, name):
        stat = path.stat()
        found[(stat.st_dev, stat.st_ino)] = path.relative_to(base).as_posix()
    return found or {name: name}  # 还没有档案时按正规化后的字串比


def _cap_files(base: Path, cap: dict, *keys: str) -> dict:
    out: dict = {}
    for key in keys:
        for entry in cap.get(key) or []:
            out.update(_named_files(base, entry))
    return out


def _rows(blueprint: dict, registry: dict, doc: dict, root: Path, ledger: dict) -> list[dict]:
    """逐能力并排：图纸 id＋名称 ↔ code＋registry 名称；新编的附计算等级与重叠路径。"""
    kinds = {r["code"]: k for k in ("bind", "keep", "new") for r in doc[k]}
    names = {c["code"]: c["name"] for c in codec.iter_caps(registry)}
    levels = {code: c["level_code"] for code, c in _caps(_build(root, registry, ledger)).items()}
    base = root / str(blueprint["project"].get("root") or ".")
    paths = {c["code"]: _cap_files(base, c, "impl", "tests") for c in blueprint["capabilities"]}
    rows = []
    for cap in blueprint["capabilities"]:
        code = cap["code"]
        row = {"capability": cap["id"], "design_name": cap["name"], "code": code,
               "registry_name": names[code], "kind": kinds[code]}
        if kinds[code] == "new":
            row["level"] = levels[code]
            row["overlap"] = sorted(f"{shown} ↔ {other}" for key, shown in paths[code].items()
                                    for other, theirs in paths.items()
                                    if other != code and key in theirs)
        rows.append(row)
    return rows


def _shared_errors(blueprint: dict, doc: dict, root: Path) -> list[str]:
    base = root / str(blueprint["project"].get("root") or ".")
    explained: set = set()
    bad = []
    for row in doc.get("shared_tests", []):
        path = str(row.get("path") or "")
        name = posixpath.normpath(path.split("::", 1)[0])  # 空字串与目录会变成 "." 或目录
        if (name.startswith("/") or ".." in name.split("/") or any(c in name for c in "*?[")
                or (base / name).is_dir()):
            bad.append(f"shared_tests 的 path 只能写单一档案（项目内相对路径），不能是目录或 glob："
                       f"「{path}」；要共用几个档就逐档各写一行")
        elif str(row.get("reason") or "").strip():
            explained |= set(_named_files(base, name))
    if bad:
        return bad
    new = {r["code"] for r in doc["new"]}
    tests = {c["code"]: _cap_files(base, c, "tests") for c in blueprint["capabilities"]}
    return [f"新能力 {code} 的 tests 与 {other} 重叠：{shown}（确要共用，在 shared_tests 写路径与理由）"
            for code in sorted(new) for other in sorted(tests) if other != code
            for key, shown in tests[code].items()
            if key in tests[other] and key not in explained]


def prepare(root: Path) -> dict:
    """在内存里做完整个迁移并验证；回要写的档与并排表。任何一关不过抛 Refused。"""
    with contextlib.redirect_stdout(io.StringIO()):  # 生成器的 WARN 不该混进 plan 输出
        return _prepare(Path(root).resolve())


def _prepare(root: Path) -> dict:
    import _model_export as export
    import _model_format as fmt
    from gen_test_records import build_plan
    case = migration_case(root)
    if case is None:
        raise Refused(["没有可迁移的图纸（或已经迁移过）"])
    charter, blueprint, left, digest = _drawing(root, case)
    old = _load(root, codec.REGISTRY_REL)
    ledger = _load(root, "governance/DECISION_LEDGER.json")
    if not (root / MAP_REL).is_file():
        raise Refused([f"缺对照表 {MAP_REL}；用 upgrade.py code-map 产生骨架后填写"])
    doc = _load(root, MAP_REL)
    try:
        fields = fields_from_registry(old)
        errors = _map_errors(doc, _source(root, digest), blueprint, old, ledger,
                             [g["code"] for g in fields["code_groups"]])
        if errors:
            raise Refused(["对照表不过：", *errors])
        doc = {"bind": [], "new": [], "keep": [], **doc}
        blueprint = _compose(blueprint, fields, doc)
        errors = fmt.charter_errors(charter) or fmt.blueprint_errors(charter, blueprint)[0]
        errors = errors or fmt.landings(root, blueprint)[1]
        errors = errors or _shared_errors(blueprint, doc, root)  # 路径有错就不扫档
        if errors:
            raise Refused(["图纸不过：", *errors])
        base = codec.registry_from_blueprint(blueprint, {})
        errors = codec.code_problems(base, ledger, old, unmarked=True)
        if errors:
            raise Refused(["code 不稳定：", *errors])
        records, _warnings = export._records(root, base, old,
                                             root / "governance" / "test_report.json", build_plan)
        declared = {p for m in old["modules"] for c in m.get("caps") or []
                    for p in c.get("test_records") or []}
        if declared - set(records):
            raise Refused(["registry 宣告的测试记录不是产生器的输出，先跑 gen_test_records："
                           + "、".join(sorted(declared - set(records)))])
        registry = codec.registry_from_blueprint(blueprint, records)
    except (ValueError, KeyError, TypeError) as exc:
        raise Refused([f"资料读不出来：{type(exc).__name__}: {str(exc)[:200]}"]) from exc
    added = {r["code"] for r in doc["new"]}
    errors = registry_diff(old, registry, added)
    if errors:
        raise Refused(["逐栏比对有差异：", *errors])
    trimmed = copy.deepcopy(registry)
    for module in trimmed["modules"]:
        module["caps"] = [c for c in module["caps"] if c["code"] not in added]
    errors = ab_compare(root, old, trimmed)
    if errors:
        raise Refused(["A/B 等级比对有差异：", *errors])
    out = {codec.BLUEPRINT_REL: blueprint, codec.REGISTRY_REL: registry}
    if case == "B":
        out["governance/model/charter.json"] = charter
        out["governance/model/not_converted.json"] = {"schema": "model-convert-left/1",
                                                      "not_converted": left}
    return {
        "files": {rel: json.dumps(d, ensure_ascii=False, indent=2) + "\n" for rel, d in out.items()},
        "rows": _rows(blueprint, registry, doc, root, ledger),
        "shared_tests": doc.get("shared_tests", []),
        "code_map_sha256": hashlib.sha256((root / MAP_REL).read_bytes()).hexdigest(),
    }
