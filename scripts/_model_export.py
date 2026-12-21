"""export-registry：由图纸重新产生 governance/registry.json。

只看和 registry 有关的问题（字段、code 稳定），不看 state、规则落点、簽字、charter_ref。
被拒绝时一个位元组都不写。漂移判定在 templates/registry_codec.py。
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "templates"))
import registry_codec as codec  # noqa: E402

LEDGER_REL = "governance/DECISION_LEDGER.json"


class Refused(Exception):
    def __init__(self, lines: list[str]):
        super().__init__(lines[0])
        self.lines = lines


def _read(root: Path, rel: str, hint: str = "") -> dict:
    try:
        doc = codec.read_unique(root / rel)
    except (OSError, ValueError, RecursionError) as exc:
        raise Refused([f"{rel} 读不了（{type(exc).__name__}: {str(exc)[:160]}）{hint}"]) from exc
    if not isinstance(doc, dict):
        raise Refused([f"{rel} 最外层必须是物件{hint}"])
    return doc


def _generator_output(root: Path, base: dict, report: Path, build_plan) -> tuple[dict, list[str]]:
    """{纪录档相对路径: 产生器依目前报告会写出的内容}。

    ``build_plan`` 由呼叫端传入（gen_test_records.build_plan），本档不反向匯入产生器。
    """
    if not report.is_file():
        return {}, []
    try:
        plan = build_plan(root, base, report)["plan"]
    except Exception as exc:  # 报告读不了只影响新纪录的宣告
        return {}, [f"测试报告用不了（{type(exc).__name__}: {str(exc)[:120]}），只保留先前验过的纪录"]
    return {item["rel_path"]: item["content"] for item in plan if item["has_record"]}, []


def _records(root: Path, base: dict, old: dict | None, report: Path,
             build_plan) -> tuple[dict, list[str]]:
    """纪录档要嘛等于产生器输出，要嘛先前验过且没改过；否则不宣告。"""
    project = base["project"]
    folder = root / str(project.get("root") or ".")
    current, warnings = _generator_output(root, base, report, build_plan)
    marker = (old or {}).get("_generated")
    before = marker.get("records") if isinstance(marker, dict) else None
    out = dict(codec.verified_records(root, project, before))
    for code in base["_generated"]["id_map"]:
        rel = codec.test_record_rel(project.get("test_record_dir"), code)
        path = folder / rel
        if not path.is_file():
            continue
        data = path.read_bytes()
        content = current.get(rel)
        if content is not None and content.encode("utf-8") == data:
            out[rel] = hashlib.sha256(data).hexdigest()
        elif rel not in out:
            warnings.append(f"{rel} 不是产生器的输出，不宣告（跑 gen_test_records 重新产生）")
    return out, warnings


def export(root: Path, build_plan, report: Path | None = None) -> tuple[bool, list[str]]:
    """回 (有没有写, 警告)；不能产生时抛 Refused。"""
    root = Path(root).resolve()
    blueprint = _read(root, codec.BLUEPRINT_REL)
    if "project" not in blueprint:
        raise Refused([f"{codec.BLUEPRINT_REL} 没有 project；registry 仍是手写清单，不由图纸产生"])
    ledger = _read(root, LEDGER_REL) if (root / LEDGER_REL).is_file() else {}
    path = root / codec.REGISTRY_REL
    old = None
    if os.path.lexists(path):
        old = _read(root, codec.REGISTRY_REL,
                    "，无法比对 code；从 git 还原，或删掉它（改比账本）")
    try:
        base = codec.registry_from_blueprint(blueprint, {})
        problems = codec.code_problems(base, ledger, old, unmarked=not codec.has_id_map(old))
        if problems:
            raise Refused(["能力 code 不稳定，不能产生 registry：", *problems])
        records, warnings = _records(root, base, old,
                                     report or root / "governance" / "test_report.json",
                                     build_plan)
        registry = codec.registry_from_blueprint(blueprint, records)
    except ValueError as exc:
        raise Refused([str(exc)]) from exc
    data = (json.dumps(registry, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
    if path.is_file() and path.read_bytes() == data:
        return False, warnings
    tmp = path.with_name(f".{path.name}.{os.getpid()}.tmp")
    try:
        tmp.write_bytes(data)
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)
    return True, warnings


def _write_lock(root: Path):
    """和 sign、ledger_decide、upgrade 同一把写入锁；``export`` 本身不取，好让 apply 在锁内用它。"""
    from ledger_decide import _acquire
    return contextlib.closing(_acquire(root))


def detach(root: Path, approved_by: str, approval_ref: str) -> None:
    """退出图纸管理：registry 去掉 _generated、图纸去掉 project，账本记一笔决策事件。

    只在 registry 与图纸一致时放行（不让手改借退出变成合法内容）；整批写成或整批还原。
    """
    import _decision_record as rec
    from board_path import resolve
    from ledger_io import all_or_nothing, sync_board
    root = Path(root).resolve()
    with _write_lock(root):
        blueprint = _read(root, codec.BLUEPRINT_REL)
        if "project" not in blueprint:
            raise Refused([f"{codec.BLUEPRINT_REL} 没有 project，这个项目不在图纸管理中"])
        why = codec.registry_drift(root)
        if why:
            raise Refused([f"先让 registry 与图纸一致才能退出：{why}"])
        registry = _read(root, codec.REGISTRY_REL)
        ledger = _read(root, LEDGER_REL)
        registry.pop("_generated", None)
        del blueprint["project"]
        rec.append_detach_event(ledger, {"approved_by": approved_by, "approval_ref": approval_ref})
        ledger_path = root / LEDGER_REL
        board = resolve(ledger_path.parent)
        with all_or_nothing(root / codec.REGISTRY_REL, root / codec.BLUEPRINT_REL,
                            ledger_path, board):
            for path, doc in ((root / codec.REGISTRY_REL, registry),
                              (root / codec.BLUEPRINT_REL, blueprint), (ledger_path, ledger)):
                path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n",
                                encoding="utf-8")
            sync_board(ledger_path.parent, ledger)


def run_detach(root: Path, approved_by: str, approval_ref: str) -> int:
    if not (approved_by or "").strip() or not (approval_ref or "").strip():
        print("[export-registry] --detach 要同时给 --approved-by 与 --approval-ref（决策纪录出处）",
              file=sys.stderr)
        return 2
    from ledger_io import WriteAborted
    try:
        detach(root, approved_by.strip(), approval_ref.strip())
    except Refused as exc:
        print(f"[export-registry] 拒绝：{exc.lines[0]}", file=sys.stderr)
        return 1
    except WriteAborted as exc:
        print(f"[export-registry] 退出失败：{exc.why}；项目文件已还原", file=sys.stderr)
        return 2
    print("[export-registry] 已退出图纸管理：registry 改回手写清单，决策纪录已写入账本")
    return 0


def run(root: Path, check: bool, build_plan) -> int:
    """model_core export-registry 的入口：0 成功或一致；1 拒绝或漂移。"""
    if check:
        if not codec.registry_guarded(root):
            print(f"[export-registry] {codec.BLUEPRINT_REL} 没有 project，registry 是手写清单",
                  file=sys.stderr)
            return 1
        why = codec.registry_drift(root)
        if why:
            print(f"[export-registry] {codec.drift_message(why)}", file=sys.stderr)
            return 1
        print("[export-registry] registry 与图纸一致")
        return 0
    try:
        with _write_lock(root):
            wrote, warnings = export(root, build_plan)
    except Refused as exc:
        print(f"[export-registry] 拒绝：{exc.lines[0]}", file=sys.stderr)
        for line in exc.lines[1:]:
            print("  ✗ " + line, file=sys.stderr)
        return 1
    for line in warnings:
        print(f"[export-registry] 警告：{line}", file=sys.stderr)
    print(f"[export-registry] {'已写' if wrote else '无变化'} {codec.REGISTRY_REL}")
    return 0
