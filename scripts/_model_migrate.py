"""手写 registry → 图纸字段，以及新旧 registry 的等级 A/B 对照。只读，不写任何文件。

反方向（图纸 → registry）在 templates/registry_codec.py。
"""
from __future__ import annotations

import copy
import hashlib
import json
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
