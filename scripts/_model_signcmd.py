"""model_core sign：全部判定通過才取寫入鎖、寫帳本。

被拒絕的簽字不寫任何東西；寫到一半任何一步失敗，帳本、看板、state.json 全部回到原位元組。
"""
from __future__ import annotations

import fcntl
import json
import os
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
        missing = signing.missing_codes(blueprint)
        if missing:
            raise Refused([f"能力缺 code，不能簽定版：{'、'.join(missing)}",
                           "code 是原能力代碼，定下後永不改、永不重用；舊能力的 code 由 R2 工作單 4 "
                           "的對照表提供，新能力在圖紙裡自己定一個。不要猜"])
        conflicts = signing.code_conflicts(blueprint, history["blueprint"])
        if conflicts:
            raise Refused(["能力的 id 和 code 與簽過的定版不一致，不能簽定版：", *conflicts])
        blocked = signing.blocked_planned(blueprint, checks, history["blueprint"])
        if blocked:
            raise Refused(["planned 落點已經存在，不能簽定版：", *blocked])
        changes.update(
            version=max((s["version"] for s in history["blueprint"]), default=0) + 1,
            charter_digest=report["charter_digest"],
            planned_landings=signing.planned_list(blueprint, checks),
            capabilities=signing.capability_list(blueprint))
    return changes


def _state_in_step(root: Path) -> bool:
    if not ((root / fmt.STATE).is_file() and (root / fmt.BLUEPRINT).is_file()):
        return False
    return fmt.check(root)[0]["ok"]


def _write(root: Path, changes: dict) -> None:
    """帳本、看板、state.json 整批寫成，或一個位元組都不變。須在寫入鎖內呼叫。"""
    import _decision_record as rec
    from board_path import resolve
    from ledger_decide import atomic_write
    from ledger_io import all_or_nothing, sync_board
    path = root / signing.LEDGER
    ledger = json.loads(path.read_bytes().decode("utf-8"))
    if not isinstance(ledger, dict):
        raise Refused(["帳本必須是 JSON 物件"])
    rec.append_sign_event(ledger, changes)
    board, state_path, staged = resolve(path.parent), root / fmt.STATE, None
    try:
        with all_or_nothing(path, board, state_path) as step:
            step[0] = "準備新的 state.json"
            if _state_in_step(root):  # 原本就同步的才跟著重算，手改過的留給 check 抓
                events = ledger["history"]["events"]
                staged = fmt.stage_state(root, fmt.check(root, drift=False, events=events)[1])
            step[0] = "寫帳本"
            atomic_write(path, json.dumps(ledger, ensure_ascii=False, indent=2) + "\n")
            if board.is_file():
                step[0] = "同步看板"
                sync_board(path.parent, ledger)
            if staged:
                step[0] = "換上 state.json"
                os.replace(staged, state_path)
    finally:
        if staged:
            staged.unlink(missing_ok=True)


def sign(root: Path, target: str, approved_by: str, approval_ref: str) -> int:
    missing = [flag for flag, value in (("--approved-by", approved_by),
                                        ("--approval-ref", approval_ref)) if not signing.text(value)]
    if missing:
        print(f"[sign] 拒絕簽字：缺 {'、'.join(missing)}（批准人與出處都必填）", file=sys.stderr)
        return 2
    from ledger_io import WriteAborted
    try:
        changes = _gate(root, target)
        if changes is not None:
            from ledger_decide import _acquire
            lock = _acquire(root)
            try:
                changes = _gate(root, target)  # 拿到鎖後重判，避免兩次同時簽
                if changes is not None:
                    changes.update(approved_by=approved_by.strip(),
                                   approval_ref=approval_ref.strip())
                    _write(root, changes)
            finally:
                fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
                lock.close()
    except Refused as exc:
        print(f"[sign] 拒絕簽字：{exc.lines[0]}", file=sys.stderr)
        for line in exc.lines[1:]:
            print("  ✗ " + line, file=sys.stderr)
        return exc.code
    except WriteAborted as exc:
        tail = (f"以下檔案沒能還原：{'、'.join(exc.left)}" if exc.left else "沒有寫入任何東西")
        print(f"[sign] 簽字失敗：在「{exc.step}」這一步出錯（{exc.why}）；{tail}", file=sys.stderr)
        return 2
    if changes is None:
        print(f"[sign] {signing.NAMES[target]}目前的內容已經簽過，沒有寫任何東西")
        return 0
    version = f" v{changes['version']}" if target == "blueprint" else ""
    print(f"[sign] 已簽{signing.NAMES[target]}{version}（{changes['approved_by']}，"
          f"{changes['approval_ref']}）摘要 {changes['digest']}")
    return 0
