"""model_core sign：全部判定通過才取寫入鎖、寫帳本；被拒絕的簽字不寫任何東西。"""
from __future__ import annotations

import fcntl
import json
import sys
from pathlib import Path

import _model_base as core
import _model_format as fmt
import _model_sign as signing


class Refused(Exception):
    def __init__(self, lines: list[str], code: int = 1):
        super().__init__(lines[0])
        self.lines, self.code = lines, code


def _gate(root: Path, target: str) -> dict | None:
    """全部判定；回要寫進事件的內容，None＝目前摘要已簽過。不通過丟 Refused。只讀。"""
    if not fmt.present(root):
        raise Refused([f"簽字只用於新格式（{fmt.CHARTER.parent.as_posix()}/）"])
    stage = "charter" if target == "charter" else "blueprint"
    report, _ = fmt.check(root, stage, drift=False)
    if not report["ok"]:
        raise Refused(["check 沒過，不能簽：", *report["errors"]])
    signatures = report["signatures"]
    if target == "blueprint" and signatures["charter"]["status"] != signing.SIGNED:
        raise Refused(["立項未簽（或簽字已失效），不能簽定版；先 sign charter"])
    if not (root / signing.LEDGER).is_file():
        raise Refused([f"找不到帳本 {signing.LEDGER.as_posix()}；簽字要記在專案的決策帳本，"
                       f"先用 init_project.py 初始化"])
    history, problem = signing.read_signatures(root)
    if problem:
        raise Refused([problem])
    if signatures[target]["status"] == signing.SIGNED:
        return None
    changes: dict = {"target": target, "digest": report[f"{target}_digest"]}
    if target == "blueprint":
        blueprint = core.load_object(root, fmt.BLUEPRINT, strict=True)
        checks, _ = fmt.landings(root, blueprint)
        blocked = signing.blocked_planned(blueprint, checks, history["blueprint"])
        if blocked:
            raise Refused(["planned 落點已經存在，不能簽定版：", *blocked])
        changes.update(
            version=max((s["version"] for s in history["blueprint"]), default=0) + 1,
            charter_digest=report["charter_digest"],
            planned_landings=signing.planned_list(blueprint, checks))
    return changes


def _append(root: Path, changes: dict) -> None:
    """帳本與看板一起寫；看板同步失敗就把帳本原位元組寫回。"""
    import _decision_record as rec
    from board_path import resolve
    from ledger_decide import atomic_write
    from ledger_io import sync_board
    path = root / signing.LEDGER
    original = path.read_bytes()
    ledger = json.loads(original.decode("utf-8"))
    if not isinstance(ledger, dict):
        raise Refused(["帳本必須是 JSON 物件"])
    rec.append_sign_event(ledger, changes)
    atomic_write(path, json.dumps(ledger, ensure_ascii=False, indent=2) + "\n")
    if resolve(path.parent).is_file() and not sync_board(path.parent, ledger):
        atomic_write(path, original.decode("utf-8"))
        raise Refused(["看板同步失敗，帳本已回復原狀"])


def _state_in_step(root: Path) -> bool:
    if not ((root / fmt.STATE).is_file() and (root / fmt.BLUEPRINT).is_file()):
        return False
    return fmt.check(root)[0]["ok"]


def sign(root: Path, target: str, approved_by: str, approval_ref: str) -> int:
    missing = [flag for flag, value in (("--approved-by", approved_by),
                                        ("--approval-ref", approval_ref)) if not signing.text(value)]
    if missing:
        print(f"[sign] 拒絕簽字：缺 {'、'.join(missing)}（批准人與出處都必填）", file=sys.stderr)
        return 2
    try:
        changes = _gate(root, target)
        if changes is not None:
            from ledger_decide import _acquire
            lock = _acquire(root)
            try:
                changes = _gate(root, target)  # 拿到鎖後重判，避免兩次同時簽
                if changes is not None:
                    refresh = _state_in_step(root)
                    changes.update(approved_by=approved_by.strip(),
                                   approval_ref=approval_ref.strip())
                    _append(root, changes)
                    if refresh:  # 原本就同步的 state.json 才跟著重算，手改過的留給 check 抓
                        fmt.write_state(root, fmt.check(root, drift=False)[1])
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
                lock.close()
    except Refused as exc:
        print(f"[sign] 拒絕簽字：{exc.lines[0]}", file=sys.stderr)
        for line in exc.lines[1:]:
            print("  ✗ " + line, file=sys.stderr)
        return exc.code
    if changes is None:
        print(f"[sign] {signing.NAMES[target]}目前的內容已經簽過，沒有寫任何東西")
        return 0
    version = f" v{changes['version']}" if target == "blueprint" else ""
    print(f"[sign] 已簽{signing.NAMES[target]}{version}（{changes['approved_by']}，"
          f"{changes['approval_ref']}）摘要 {changes['digest']}")
    return 0
