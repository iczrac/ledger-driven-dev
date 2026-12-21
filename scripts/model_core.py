#!/usr/bin/env python3
"""model_core — 圖紙檢查核心：讀立項書與圖紙，檢查圖紙本身（構件、追溯、規則落點）。

下游專案用法（只讀，不寫任何檔；腳本留在方法倉，用 --root 指向專案）：

    python3 <方法倉>/scripts/model_core.py check --root <專案> [--json]

讀 <專案>/governance/system-model/ 下的 goal_charter.json 與 blueprint_design.json。
規則落點只認 test:<檔案> 與 script:<檔案>，相對專案根目錄解析。
退出碼：0 通過；1 未通過（含模型檔缺少、讀不了、欄位型別錯）；2 用法錯誤或工具本身出錯
（不是檢查結果）。

方法倉自己的投影與治理規則不在這裡，在 system_model.py（它重用本檔的檢查）。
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
import hashlib
import json
import os
import sys
from pathlib import Path

CHARTER = Path("governance/system-model/goal_charter.json")
DESIGN = Path("governance/system-model/blueprint_design.json")
LANDING_KINDS = ("test", "script")


def canonical(obj: object) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(obj: dict) -> str:
    payload = {k: v for k, v in obj.items() if k != "model_digest"}
    return "sha256:" + hashlib.sha256(canonical(payload).encode("utf-8")).hexdigest()


def model_digest(charter: dict, design: dict) -> str:
    """兩份模型的共同摘要；任一模型改動都會讓五張視圖漂移。"""
    return digest({"charter": digest(charter), "design": digest(design)})


def load(root: Path, rel: Path) -> dict:
    p = root / rel
    if not p.is_file():
        raise SystemExit(f"缺少模型檔：{rel}")
    return json.loads(p.read_text(encoding="utf-8"))


def iter_nodes(design: dict):
    """所有可檢查的圖節點：能力／模組／端口／規則／測試意圖。"""
    for c in design.get("capabilities") or []:
        yield "capability", c
    for g in design.get("module_groups") or []:
        yield "module_group", g
        for p in g.get("ports") or []:
            yield "port", p
    for r in design.get("rules") or []:
        yield "rule", r
    for t in design.get("test_intents") or []:
        yield "test_intent", t


def source_ref_ok(ref: object, charter: dict) -> bool:
    """source_ref 只能指向人批准的 charter 內部路徑，或明確 unsourced。"""
    if ref == "unsourced" or (isinstance(ref, str) and ref.startswith("unsourced:")):
        return True
    if not isinstance(ref, str):
        return False
    path, sep, frag = ref.partition("#")
    if not sep or path != CHARTER.as_posix() or not frag:
        return False
    obj: object = charter
    for part in frag.split("."):
        if isinstance(obj, list):
            obj = next((x for x in obj if isinstance(x, dict) and x.get("id") == part), None)
        elif isinstance(obj, dict):
            obj = obj.get(part)
        else:
            return False
        if obj is None:
            return False
    return True


def check_blueprint(charter: dict, design: dict,
                    review_rule: str = "") -> tuple[list[str], list[str]]:
    """立項書與圖紙本身的檢查；回 (errors, warnings)。規則落點由呼叫端另查。

    review_rule 是呼叫端給「圖紙須人審」這條規則的代號，沒有就不掛代號。
    """
    tag = f"{review_rule}：" if review_rule else ""
    errors: list[str] = []
    warnings: list[str] = []

    # 立項：必填與可量測判準
    for key in ("schema", "id", "title", "problem", "scope", "assumptions",
                "success_criteria", "abandon_condition", "approval"):
        if not charter.get(key):
            errors.append(f"charter 缺 {key}")
    if charter.get("state") not in ("signed", "approved"):
        errors.append(f"charter.state 非 signed/approved：{charter.get('state')}")
    for key in ("in", "out"):
        if not (charter.get("scope") or {}).get(key):
            errors.append(f"charter.scope.{key} 為空")
    sc = charter.get("success_criteria") or []
    if not sc:
        errors.append("charter.success_criteria 為空")
    for c in sc:
        if not c.get("metric") or not c.get("target") or not c.get("how_to_measure"):
            errors.append(f"charter 判準 {c.get('id')} 缺 metric/target/how_to_measure")

    # 圖紙：綁定、ID 唯一、source_ref、端口配對
    cd = digest(charter)
    ref = design.get("goal_ref") or {}
    if ref.get("digest") != cd:
        errors.append(f"blueprint.goal_ref.digest 未綁定：{ref.get('digest')} != {cd}")
    if ref.get("id") != charter.get("id"):
        errors.append("blueprint.goal_ref.id 與 charter.id 不符")
    if design.get("state") == "approved" and design.get("provenance") == "ai-inferred":
        errors.append(tag + "ai-inferred 圖紙不得直接 approved")
    if design.get("state") == "reviewed":
        rv = design.get("review") or {}
        if design.get("provenance") == "ai-inferred":
            errors.append(tag + "reviewed 圖紙不得仍標 ai-inferred")
        for key in ("reviewed_by", "at", "findings"):
            if not rv.get(key):
                errors.append(f"reviewed 圖紙缺 review.{key}")

    ids: set[str] = set()
    groups = design.get("module_groups") or []

    def uniq(item: dict, kind: str):
        i = item.get("id")
        if not i:
            errors.append(f"{kind} 缺 id")
        elif i in ids:
            errors.append(f"{kind} id 重複：{i}")
        else:
            ids.add(i)

    for c in design.get("capabilities") or []:
        uniq(c, "capability")
    for g in groups:
        uniq(g, "module_group")
        for port in g.get("ports") or []:
            if not port.get("id"):
                errors.append(f"{g.get('id')} 的 port 缺 id")
            else:
                ids.add(port["id"])
            if port.get("direction") not in ("in", "out"):
                errors.append(f"port {port.get('id')} direction 非法")
            if not port.get("type"):
                errors.append(f"port {port.get('id')} 缺 type")
            if not (port.get("provides") or port.get("requires")):
                warnings.append(f"port {port.get('id')} 未綁 capability")

    # M0 出口：每個節點都能答「型別／狀態／source_ref／指標（或 unknown）」
    for kind, item in iter_nodes(design):
        who = f"{kind} {item.get('id')}"
        for field in ("state", "source_ref", "metric"):
            if not item.get(field):
                errors.append(f"{who} 缺 {field}（應填值、unknown 或 unsourced）")
        sr = item.get("source_ref")
        if sr and (sr == DESIGN.as_posix() or sr == DESIGN.name):
            errors.append(f"{who} 的 source_ref 自指圖紙，無上游背書")
        elif sr and not source_ref_ok(sr, charter):
            errors.append(f"{who} 的 source_ref 無法解析到 charter：{sr}")

    caps = {c.get("id") for c in design.get("capabilities") or []}
    provides = [p for g in groups for p in (g.get("ports") or []) if p.get("direction") == "out"]
    requires = [p for g in groups for p in (g.get("ports") or []) if p.get("direction") == "in"]
    for p in provides:
        match = [r for r in requires if r.get("type") == p.get("type")]
        if not match:
            errors.append(f"孤端口（out 無 in 配對）：{p.get('id')} type={p.get('type')}")
        elif p.get("provides") not in caps:
            errors.append(f"端口 {p.get('id')} provides 未宣告能力：{p.get('provides')}")
        elif any(r.get("requires") != p.get("provides") for r in match):
            errors.append(f"端口語意錯配：{p.get('id')} provides={p.get('provides')} "
                          f"但 {match[0].get('id')} requires={match[0].get('requires')}")
    for r in requires:
        if not any(p.get("type") == r.get("type") for p in provides):
            errors.append(f"孤端口（in 無 out 配對）：{r.get('id')} type={r.get('type')}")
        elif r.get("requires") not in caps:
            errors.append(f"端口 {r.get('id')} requires 未宣告能力：{r.get('requires')}")

    # 可達性：所有 module 的 realizes 必須指向已宣告能力
    for g in groups:
        for cap_id in g.get("realizes") or []:
            if cap_id not in caps:
                errors.append(f"{g.get('id')} realizes 懸空：{cap_id}")
    for ti in design.get("test_intents") or []:
        if ti.get("for") not in caps:
            errors.append(f"test_intent {ti.get('id')} 指向不存在能力 {ti.get('for')}")

    for r in design.get("rules") or []:
        if not r.get("title"):
            errors.append(f"rule {r.get('id')} 缺 title")
    return errors, warnings


# 核心會讀的欄位與期望型別。字串是型別名（多個以 | 分隔）；dict 是物件；[x] 是元素為 x 的清單。
# 沒寫或寫 null 的欄位不在這裡管，由內容檢查報缺；清單元素不可以是 null。
_TEXT_OR_NUMBER = "str|int|float"
_NODE = {"id": "str", "state": "str", "source_ref": "str", "metric": _TEXT_OR_NUMBER}
CHARTER_SHAPE = {
    "schema": "str", "id": "str", "title": "str", "problem": "str", "state": "str",
    "scope": {"in": "list", "out": "list"}, "assumptions": "list",
    "success_criteria": [{"id": "str", "metric": _TEXT_OR_NUMBER,
                          "target": _TEXT_OR_NUMBER, "how_to_measure": "str"}],
    "abandon_condition": "str|list", "approval": "dict",
}
DESIGN_SHAPE = {
    "state": "str", "provenance": "str",
    "goal_ref": {"id": "str", "digest": "str"},
    "review": {"reviewed_by": "str", "at": "str", "findings": "list"},
    "capabilities": [_NODE],
    "module_groups": [{**_NODE, "realizes": ["str"], "ports": [{
        **_NODE, "type": "str", "direction": "str",
        "provides": "str", "requires": "str"}]}],
    "rules": [{**_NODE, "title": "str", "checked_by": ["str"]}],
    "test_intents": [{**_NODE, "for": "str"}],
}
_TYPE_NAMES = {"str": "字串", "int": "數字", "float": "數字", "bool": "布林值",
               "list": "清單", "dict": "物件", "NoneType": "null"}


def shape_errors(rel: Path, value: object, shape: object, field: str = "") -> list[str]:
    wanted = ["dict"] if isinstance(shape, dict) else (
        ["list"] if isinstance(shape, list) else shape.split("|"))
    actual = type(value).__name__
    if actual not in wanted:
        names = "或".join(dict.fromkeys(_TYPE_NAMES[w] for w in wanted))
        return [f"{rel.as_posix()} 的欄位 {field} 型別不對：期望{names}，"
                f"實際是{_TYPE_NAMES.get(actual, actual)}"]
    errors = []
    if isinstance(shape, dict):
        for key, sub_shape in shape.items():
            if value.get(key) is not None:
                errors += shape_errors(rel, value[key], sub_shape,
                                       f"{field}.{key}" if field else key)
    elif isinstance(shape, list):
        for i, item in enumerate(value):
            errors += shape_errors(rel, item, shape[0], f"{field}[{i}]")
    return errors


def _spelling_error(base: Path, parts: list[str]) -> str:
    """逐段對目錄列表：大小寫不分的檔案系統會放行寫錯的名字，到 Linux 才紅。"""
    cur = base
    for i, part in enumerate(parts):
        if part == "..":
            cur = cur.resolve().parent
            continue
        try:
            names = os.listdir(cur)
        except (FileNotFoundError, NotADirectoryError):
            return ""
        if part not in names:
            close = [n for n in names if n.casefold() == part.casefold()]
            return (f"大小寫不符，正確寫法是 {'/'.join(parts[:i] + close[:1])}"
                    if close else "")
        cur = cur / part
    return ""


def landing_error(root: Path, ref: object) -> str:
    """一個落點在專案裡是否成立；成立回空字串，否則回原因。"""
    kind, _, name = str(ref).partition(":")
    if kind not in LANDING_KINDS or not name:
        return f"落點寫法不支援：{ref}（只認 test:<檔案>、script:<檔案>）"
    if Path(name).is_absolute():
        return f"落點指到專案外：{ref}"
    parts = name.split("/")
    if "" in parts or "." in parts:
        return f"落點路徑寫法不對：{ref}（不可以 / 結尾，也不可有空的或 . 的路徑段）"
    try:
        base = root.resolve()
        target = (base / name).resolve()
        if not target.is_relative_to(base):
            return f"落點指到專案外：{ref}"
        why = _spelling_error(base, parts)
        if why:
            return f"落點{why}：{ref}"
        if not target.is_file():
            return f"落點不存在：{ref}（專案裡找不到 {name}）"
    except (OSError, ValueError, RuntimeError) as exc:
        return f"落點路徑不合法：{str(ref)[:80]!r}（{type(exc).__name__}）"
    return ""


def landing_errors(root: Path, design: dict) -> list[str]:
    """逐條規則查落點；不按 id 合併，同號規則不會互相遮住。"""
    errors = []
    for r in design.get("rules") or []:
        refs = r.get("checked_by")
        if not isinstance(refs, list) or not refs:
            errors.append(f"規則 {r.get('id')} 沒有 checked_by 落點清單")
            continue
        errors += [f"規則 {r.get('id')} 的{why}"
                   for why in (landing_error(root, ref) for ref in refs) if why]
    return errors


def check_project(root: Path) -> dict:
    docs = []
    for rel in (CHARTER, DESIGN):
        try:
            doc = load(root, rel)
            if isinstance(doc, dict):
                canonical(doc).encode("utf-8")  # 摘要算不出來的內容在這裡就點名
        except RecursionError:
            raise SystemExit(f"模型檔讀不了：{rel}（巢狀太深）")
        except (OSError, ValueError) as exc:
            raise SystemExit(f"模型檔讀不了：{rel}（{exc}）")
        if not isinstance(doc, dict):
            raise SystemExit(f"模型檔讀不了：{rel}（最外層必須是物件）")
        docs.append(doc)
    charter, design = docs
    errors = (shape_errors(CHARTER, charter, CHARTER_SHAPE)
              + shape_errors(DESIGN, design, DESIGN_SHAPE))
    warnings: list[str] = []
    counts: dict[str, int] = {}
    if not errors:  # 型別不對時，內容檢查的結果沒有意義，先修型別
        errors, warnings = check_blueprint(charter, design)
        errors += landing_errors(root, design)
        groups = design.get("module_groups") or []
        counts = {
            "capabilities": len(design.get("capabilities") or []),
            "module_groups": len(groups),
            "ports": sum(len(g.get("ports") or []) for g in groups),
            "rules": len(design.get("rules") or []),
            "test_intents": len(design.get("test_intents") or []),
        }
    return {
        "schema": "model-core-check/1",
        "charter_digest": digest(charter),
        "design_digest": digest(design),
        "model_digest": model_digest(charter, design),
        "counts": counts,
        "errors": errors,
        "warnings": warnings,
        "ok": not errors,
    }


def _run(argv: list[str] | None) -> int:
    ap = argparse.ArgumentParser(
        description="圖紙檢查核心（下游專案用）",
        epilog="退出碼：0 通過；1 未通過（含模型檔缺少、讀不了、欄位型別錯）；"
               "2 用法錯誤或工具本身出錯（不是檢查結果）。")
    ap.add_argument("command", nargs="?", choices=("check",), default="check",
                    help="只讀檢查立項書與圖紙")
    ap.add_argument("--root", required=True, help="專案根目錄")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if not args.root:  # Path("") 等於目前目錄；多半是變數沒設，不能默默當成專案
        print("[blueprint] --root 不能是空字串", file=sys.stderr)
        return 2
    root = Path(args.root)
    if not root.is_dir():
        ap.error(f"--root 不是目錄：{args.root}")
    report = check_project(root)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"[blueprint] ok={report['ok']} charter={report['charter_digest'][:20]}")
        for e in report["errors"]:
            print("  ✗ " + e)
        for w in report["warnings"]:
            print("  ! " + w)
    return 0 if report["ok"] else 1


def main(argv: list[str] | None = None) -> int:
    try:
        return _run(argv)
    except Exception as exc:  # 保底：工具壞了不能看起來像「檢查沒過」
        why = " ".join(str(exc).split())[:200]
        print(f"[blueprint] 工具出錯（不是檢查結果）：{type(exc).__name__}: {why}",
              file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
