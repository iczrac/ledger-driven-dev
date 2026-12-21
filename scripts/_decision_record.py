"""决策事件的唯一写入点：ledger_decide 的立项／结案／发版与 agent_gateway 的 decide 都经这里。

格式只在这一处定义，写入点之间就不会再漂移（上一版把 audit_hash 散在各写入点，
结果 --release 与网关路径各自写坏）。

事件类型与 ``changes`` 约定：
  decision_write  立项。能力型带 ``code``、``target_level``、``closure=required``；
                  发版型带 ``release=True``，不带能力字段（落地即 done，无结案契约）。
  decision_close  结案。带 ``code``、``target_level``、``level_reached``、``evidence_tier``。
  model_sign      签立项／签定版（_model_sign）。带 ``target``、``digest``、``approved_by``、
                  ``approval_ref``；定版另带 ``version``、``charter_digest``、``planned_landings``。
  registry_detach registry 退出图纸管理（_model_export）。带 ``approved_by``、``approval_ref``。
公共字段（决策事件）：``decisions``（决策 id 列表）、``approved_by``、``reason``、``approval_ref``。

防手改的依据不放在这些事件里（agent 写得到账本，就改得到里面的任何标记）：
账本内一致性由 verify_ledger 查，只追加由 ledger_append_only.py 对照 git 历史查。
"""
from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "governance"))
from verify_ledger import fingerprint_state, snapshot_state  # noqa: E402

WRITE = "decision_write"
CLOSE = "decision_close"
SIGN = "model_sign"
DETACH = "registry_detach"


def append_event(ledger: dict, decision_id: str, who: str, why: str, ref: str | None, *,
                 event_type: str = WRITE, extra: dict | None = None) -> dict:
    """追加一条决策事件；seq 与指纹链由工具算，不手填。"""
    snap = snapshot_state(ledger.get("capability_model", {}))
    after = fingerprint_state(snap)
    events = ledger.setdefault("history", {}).setdefault("events", [])
    last = events[-1] if events else {}
    seq = int(last.get("seq", 0)) + 1
    event = {
        "id": f"EV-DEC-{seq:03d}",
        "seq": seq,
        "ts": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "type": event_type,
        "fingerprint_before": last.get("fingerprint_after") or after,
        "fingerprint_after": after,
        "state_digest": snap,
        "changes": {"decisions": [decision_id], "approved_by": who, "reason": why,
                    "approval_ref": ref, **(extra or {})},
        "note": "决策写入口（_decision_record）追加；不改写既有历史。",
    }
    events.append(event)
    return event


def append_sign_event(ledger: dict, changes: dict) -> dict:
    """追加一条签字事件。"""
    return _append_still_event(ledger, "EV-SIGN", SIGN, changes,
                               "签字写入口（model_core sign）追加；不改写既有历史。")


def append_detach_event(ledger: dict, changes: dict) -> dict:
    """registry 退出图纸管理的决策纪录。"""
    return _append_still_event(ledger, "EV-DETACH", DETACH, changes,
                               "model_core export-registry --detach 追加；不改写既有历史。")


def _append_still_event(ledger: dict, prefix: str, event_type: str, changes: dict,
                        note: str) -> dict:
    """不改能力状态的事件：沿用前一事件的模型快照与指纹。"""
    events = ledger.setdefault("history", {}).setdefault("events", [])
    last = events[-1] if events else {}
    snap = dict(last.get("state_digest") or {})
    after = last.get("fingerprint_after") or fingerprint_state(snap)
    seq = int(last.get("seq", 0)) + 1
    event = {
        "id": f"{prefix}-{seq:03d}",
        "seq": seq,
        "ts": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "type": event_type,
        "fingerprint_before": last.get("fingerprint_after") if events else None,
        "fingerprint_after": after,
        "state_digest": snap,
        "changes": dict(changes),
        "note": note,
    }
    events.append(event)
    return event


def capability_extra(code: str, target_level: str | None) -> dict:
    return {"code": code, "target_level": target_level, "closure": "required"}


def release_extra() -> dict:
    return {"release": True}
