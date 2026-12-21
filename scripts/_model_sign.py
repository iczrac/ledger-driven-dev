"""簽字的判定（純讀）：簽字只記在帳本事件裡，狀態由事件與目前摘要推算。寫入在 _model_signcmd.py。

規則：
- 每種簽字只有最新一次有效；內容改回更早簽過的版本也算待簽。
- 定版時 planned 落點已存在就拒簽；例外是更早某次定版記過同一條 (規則, ref)、當時不存在，
  且那次的 for 包含現在的 for（它是簽字之後才出現的）。
"""
from __future__ import annotations

import json
from pathlib import Path

LEDGER = Path("governance/DECISION_LEDGER.json")
SIGN = "model_sign"
TARGETS = ("charter", "blueprint")
NAMES = {"charter": "立項", "blueprint": "定版"}
DOCS = {"charter": "立項", "blueprint": "圖紙"}
DRAFT, WAITING, SIGNED = "草稿", "待簽", "已簽"


def text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def shape_problems(changes: object) -> list[str]:
    """簽字事件的 changes 缺什麼；空清單＝格式完整。版本是否遞增另由只追加檢查判。"""
    if not isinstance(changes, dict):
        return ["changes 不是物件"]
    bad = []
    if changes.get("target") not in TARGETS:
        bad.append("target")
    digest = changes.get("digest")
    if not (isinstance(digest, str) and digest.startswith("sha256:")):
        bad.append("digest")
    bad += [k for k in ("approved_by", "approval_ref") if not text(changes.get(k))]
    if changes.get("target") == "blueprint":
        version = changes.get("version")
        if not (type(version) is int and version >= 1):
            bad.append("version")
        if not isinstance(changes.get("planned_landings"), list):
            bad.append("planned_landings")
    return bad


def read_signatures(root: Path) -> tuple[dict[str, list[dict]], str]:
    """回 ({target: 依序的簽字}, 警告)。格式不完整的事件不算簽字。"""
    found: dict[str, list[dict]] = {t: [] for t in TARGETS}
    path = root / LEDGER
    if not path.is_file():
        return found, ""
    try:
        events = (json.loads(path.read_text(encoding="utf-8")).get("history") or {}
                  ).get("events") or []
        for event in events:
            if event.get("type") != SIGN or shape_problems(event.get("changes")):
                continue
            changes = event["changes"]
            found[changes["target"]].append({**changes, "signed_at": event.get("ts")})
    except (OSError, ValueError, AttributeError, TypeError, RecursionError) as exc:
        return ({t: [] for t in TARGETS},
                f"{LEDGER.as_posix()} 讀不了簽字（{type(exc).__name__}），一律視為沒簽")
    return found, ""


def document_status(target: str, history: list[dict], current: str, structure_ok: bool,
                    charter: tuple[str, str] | None = None) -> dict:
    """一份文件的簽字狀態。charter＝(立項狀態, 目前立項摘要)，只有圖紙要給。"""
    latest = history[-1] if history else None
    charter_ok = charter is None or charter[0] == SIGNED
    matches = bool(latest) and latest["digest"] == current
    status = DRAFT if not structure_ok else SIGNED if matches and charter_ok else WAITING
    out = {"status": status, "version": None, "digest": None, "approved_by": None,
           "approval_ref": None, "signed_at": None, "invalid": None}
    if latest is None:
        return out
    out.update({k: latest.get(k) for k in ("version", "digest", "approved_by", "approval_ref",
                                           "signed_at")})
    version = f" v{latest['version']} " if target == "blueprint" else ""
    head = (f"{NAMES[target]}簽字{version}失效（{latest['approved_by']}，"
            f"{latest['approval_ref']}）")
    if not matches:
        out["invalid"] = (f"{head}：簽的{DOCS[target]}摘要 {latest['digest']}，現在的"
                          f"{DOCS[target]}摘要 {current}，需重簽")
    elif not charter_ok:
        out["invalid"] = (f"{head}：簽時綁定的立項摘要 {latest.get('charter_digest')} 目前未簽"
                          f"（現在的立項摘要 {charter[1]}），先簽立項")
    return out


def blocked_planned(blueprint: dict, checks: list[dict], history: list[dict]) -> list[str]:
    """定版時不能放行的「planned 但檔案已存在」落點。history＝過去的定版簽字。"""
    wanted = {r["id"]: set(r.get("for", [])) for r in blueprint["rules"]}
    out = []
    for check in checks:
        if not (check["planned"] and check["present"]):
            continue
        rule, ref = check["rule"], check["ref"]
        absent = [set(e.get("for") or []) for s in history for e in s["planned_landings"]
                  if isinstance(e, dict) and e.get("rule") == rule and e.get("ref") == ref
                  and e.get("present") is False]
        if any(wanted[rule] <= seen for seen in absent):
            continue
        if not absent:
            out.append(f"規則 {rule} 的 planned 落點 {ref} 指向早已存在的檔案（沒有哪次定版記過"
                       f"它當時不存在）；改指一個新檔，或取消 planned")
        else:
            added = min((wanted[rule] - seen for seen in absent), key=len)
            out.append(f"規則 {rule} 的 planned 落點 {ref} 已經存在，而 for 比簽過的多了能力 "
                       f"{'、'.join(sorted(added))}；請改指一個新檔")
    return out


def planned_list(blueprint: dict, checks: list[dict]) -> list[dict]:
    wanted = {r["id"]: r.get("for", []) for r in blueprint["rules"]}
    return [{"rule": c["rule"], "ref": c["ref"], "for": list(wanted[c["rule"]]),
             "present": c["present"]} for c in checks if c["planned"]]
