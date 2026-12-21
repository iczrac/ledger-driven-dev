#!/usr/bin/env python3
"""model_core — 圖紙檢查核心：讀立項書與圖紙，檢查圖紙本身（構件、追溯、規則落點）。

下游專案用法（腳本留在方法倉，用 --root 指向專案）：

    python3 <方法倉>/scripts/model_core.py check --root <專案> [--json] [--stage charter]
    python3 <方法倉>/scripts/model_core.py state --root <專案> [--write]
    python3 <方法倉>/scripts/model_core.py sign charter|blueprint --root <專案> \
        --approved-by <人> --approval-ref <出處>
    python3 <方法倉>/scripts/model_core.py convert --root <專案> [--out <目錄>]
    python3 <方法倉>/scripts/model_core.py export-registry --root <專案> [--check]

有 <專案>/governance/model/（charter.json、blueprint.json）就按新格式檢查；否則讀
<專案>/governance/system-model/ 下的舊格式 goal_charter.json 與 blueprint_design.json。
check 只讀；state --write 只寫 governance/model/state.json；convert 只寫 --out 指的目錄。
sign（只用於新格式）通過全部判定後，在 governance/DECISION_LEDGER.json 追加一筆簽字事件
（看板內嵌資料一起更新；原本同步的 state.json 跟著重算）；被拒絕時不寫任何東西。
規則落點只認 test:<檔案> 與 script:<檔案>，相對專案根目錄解析；新格式的落點可標 planned。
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
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _model_base import (CHARTER, DESIGN, LANDING_KINDS, canonical, digest,  # noqa: E402,F401
                         landing_error, landing_problem, load, load_object, model_digest,
                         port_errors, source_ref_ok)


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

    for key in ("capabilities", "module_groups", "rules"):
        if not design.get(key):
            errors.append(f"blueprint.{key} 為空")
    for c in design.get("capabilities") or []:
        uniq(c, "capability")
    for r in design.get("rules") or []:
        uniq(r, "rule")
    for t in design.get("test_intents") or []:
        uniq(t, "test_intent")
    for g in groups:
        uniq(g, "module_group")
        for port in g.get("ports") or []:
            if not port.get("id"):
                errors.append(f"{g.get('id')} 的 port 缺 id")
            else:
                uniq(port, "port")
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
    orphan_errors, _ = port_errors(groups, caps)
    errors += orphan_errors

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
        "provides": "str", "requires": "str", "external": "bool"}]}],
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


def is_new_format(root: Path) -> bool:
    return _format().present(root)


def _format():
    import _model_format
    return _model_format


def check_project(root: Path, stage: str = "blueprint") -> dict:
    if is_new_format(root):
        report = _format().check(root, stage)[0]
        import registry_codec as codec  # _model_format 已把 templates/ 放进路径
        why = codec.registry_drift(root) if stage == "blueprint" else None
        if why:
            report["errors"] = report["errors"] + [codec.drift_message(why)]
            report["ok"] = False
        return report
    if stage != "blueprint":
        raise SystemExit("--stage charter 只用於新格式（governance/model/）")
    charter, design = load_object(root, CHARTER), load_object(root, DESIGN)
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


def _print(report: dict, as_json: bool) -> None:
    if as_json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
        return
    print(f"[blueprint] ok={report['ok']} charter={report['charter_digest'][:20]}")
    for e in report["errors"]:
        print("  ✗ " + e)
    for w in report["warnings"]:
        print("  ! " + w)
    for target, label in (("charter", "立項"), ("blueprint", "定版")):
        doc = (report.get("signatures") or {}).get(target)
        if doc:
            version = f" v{doc['version']}" if doc["version"] else ""
            by = (f"（{doc['approved_by']}，{doc['approval_ref']}）"
                  if doc["status"] == "已簽" else "")
            print(f"  {label}簽字：{doc['status']}{version if by else ''}{by}")
    planned = report.get("planned_missing") or []
    if planned:
        print(f"  已規劃、檔案還沒出現的落點 {len(planned)} 條（施工時必須補上）：")
        for item in planned:
            print(f"    - {item['rule']} {item['ref']}")


def _state(root: Path, write: bool) -> int:
    fmt = _format()
    report, state = fmt.check(root, drift=False)
    if not report["ok"]:
        print("[blueprint] 圖紙沒通過，狀態不重算也不寫檔", file=sys.stderr)
        for e in report["errors"]:
            print("  ✗ " + e, file=sys.stderr)
        return 1
    if write:
        fmt.write_state(root, state)
        print(f"[blueprint] 已寫 {fmt.STATE.as_posix()}")
    else:
        print(json.dumps(state, ensure_ascii=False, indent=2))
    return 0


def _convert(root: Path, out: str | None) -> int:
    import _model_convert as conv
    fmt = _format()
    old_charter, old_design = load_object(root, CHARTER), load_object(root, DESIGN)
    errors = (shape_errors(CHARTER, old_charter, CHARTER_SHAPE)
              + shape_errors(DESIGN, old_design, DESIGN_SHAPE))
    if errors:
        print("[convert] 舊模型檔型別不對，先修再轉：", file=sys.stderr)
        for e in errors:
            print("  ✗ " + e, file=sys.stderr)
        return 1
    charter, blueprint, left = conv.convert(old_charter, old_design)
    lines = [f"[convert] 沒有搬過去的內容 {len(left)} 項："] + [
        "  - " + line for line in conv.summary(left)]
    if out is None:
        print(json.dumps({"charter": charter, "blueprint": blueprint, "not_converted": left},
                         ensure_ascii=False, indent=2))
        print("\n".join(lines), file=sys.stderr)
        return 0
    targets = [(Path(out) / fmt.CHARTER.name, charter), (Path(out) / fmt.BLUEPRINT.name, blueprint),
               (Path(out) / conv.LEFT_NAME, {"schema": conv.LEFT_SCHEMA, "not_converted": left})]
    taken = [str(p) for p, _ in targets if os.path.lexists(p)]
    if taken:
        print(f"[convert] 目標已存在，不覆蓋：{'、'.join(taken)}", file=sys.stderr)
        return 2
    try:
        Path(out).mkdir(parents=True, exist_ok=True)
        for path, doc in targets:
            with path.open("x", encoding="utf-8") as fh:
                fh.write(json.dumps(doc, ensure_ascii=False, indent=2) + "\n")
    except OSError as exc:
        print(f"[convert] 寫不了 {out}（{type(exc).__name__}）", file=sys.stderr)
        return 2
    print("\n".join(lines))
    print(f"[convert] 上面是摘要（長值有截斷），完整清單在 {targets[2][0]}")
    print(f"[convert] 已寫 {targets[0][0]}、{targets[1][0]}；轉換不代表通過，請再跑 check")
    return 0


def _run(argv: list[str] | None) -> int:
    ap = argparse.ArgumentParser(
        description="圖紙檢查核心（下游專案用）",
        epilog="退出碼：0 通過；1 未通過（含模型檔缺少、讀不了、欄位型別錯）；"
               "2 用法錯誤或工具本身出錯（不是檢查結果）。")
    ap.add_argument("command", nargs="?",
                    choices=("check", "state", "sign", "convert", "export-registry"),
                    default="check",
                    help="check 只讀檢查；state 由工具算狀態；sign 記一筆簽字；"
                         "convert 舊格式轉新格式；export-registry 由圖紙產生 "
                         "governance/registry.json")
    ap.add_argument("target", nargs="?", choices=("charter", "blueprint"),
                    help="sign 用：簽立項（charter）或簽定版（blueprint）")
    ap.add_argument("--approved-by", help="sign 用：批准人（必填）")
    ap.add_argument("--approval-ref", help="sign 用：簽字出處，例如 item:<n>#<event>（必填）")
    ap.add_argument("--root", required=True, help="專案根目錄")
    ap.add_argument("--json", action="store_true", help="check 用：輸出 JSON")
    ap.add_argument("--stage", choices=("charter", "blueprint"),
                    help="check 用：只查立項書（S1）或整份圖紙（預設）")
    ap.add_argument("--write", action="store_true", help="state 用：寫 governance/model/state.json")
    ap.add_argument("--check", action="store_true",
                    help="export-registry 用：只比對，漂移退出 1，不寫檔")
    ap.add_argument("--detach", action="store_true",
                    help="export-registry 用：退出圖紙管理（要 --approved-by 與 --approval-ref）")
    ap.add_argument("--out", help="convert 用：寫 charter.json、blueprint.json、not_converted.json 的目錄")
    args = ap.parse_args(argv)
    if args.detach and args.check:
        ap.error("--detach 会写入，不能和只比对的 --check 同用")
    for flag, used, command in (("--json", args.json, "check"), ("--stage", args.stage, "check"),
                                ("--write", args.write, "state"),
                                ("--check", args.check, "export-registry"),
                                ("--detach", args.detach, "export-registry"),
                                ("--approved-by", args.approved_by is not None and not args.detach,
                                 "sign"),
                                ("--approval-ref", args.approval_ref is not None and not args.detach,
                                 "sign"),
                                ("target", args.target, "sign"),
                                ("--out", args.out is not None, "convert")):
        if used and args.command != command:
            ap.error(f"{flag} 只能和 {command} 一起用")
    if not args.root or args.out == "":  # Path("") 等於目前目錄；多半是變數沒設
        flag = "--root" if not args.root else "--out"
        print(f"[blueprint] {flag} 不能是空字串", file=sys.stderr)
        return 2
    root = Path(args.root)
    if not root.is_dir():
        ap.error(f"--root 不是目錄：{args.root}")
    if args.command == "sign":
        if not args.target:
            ap.error("sign 需要指定 charter 或 blueprint")
        import _model_signcmd
        return _model_signcmd.sign(root, args.target, args.approved_by or "",
                                args.approval_ref or "")
    if args.command == "state":
        return _state(root, args.write)
    if args.command == "export-registry":
        import _model_export
        if args.detach:
            return _model_export.run_detach(root, args.approved_by, args.approval_ref)
        from gen_test_records import build_plan
        return _model_export.run(root, args.check, build_plan)
    if args.command == "convert":
        return _convert(root, args.out)
    report = check_project(root, args.stage) if args.stage else check_project(root)
    _print(report, args.json)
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
