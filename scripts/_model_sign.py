"""簽字的判定（純讀）：簽字只記在帳本事件裡，狀態由事件與目前摘要推算。寫入在 _model_signcmd.py。

規則：
- 每種簽字只有最新一次有效；內容改回更早簽過的版本也算待簽。
- 定版時 planned 落點已存在就拒簽；例外是更早某次定版記過同一條 (規則, ref)、當時不存在，
  且那次的 for 包含現在的 for（它是簽字之後才出現的），能力的 id 和 code 都相同。
- 定版時每個能力都必須有 code；code 永不改、永不重用：任一次定版記過的 id↔code 之後不得變。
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
        bad += [k for k in ("planned_landings", "capabilities")
                if not isinstance(changes.get(k), list)]
    return bad


def read_signatures(root: Path,
                    events: list | None = None) -> tuple[dict[str, list[dict]], str]:
    """回 ({target: 依序的簽字}, 警告)。格式不完整的事件不算簽字。

    events 給了就不讀帳本（簽字寫入前，用記憶體裡的新事件先算結果）。
    """
    found: dict[str, list[dict]] = {t: [] for t in TARGETS}
    path = root / LEDGER
    if events is None and not path.is_file():
        return found, ""
    try:
        if events is None:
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


def _codes(blueprint: dict) -> dict:
    return {c["id"]: c.get("code") for c in blueprint["capabilities"]}


def capability_list(blueprint: dict) -> list[dict]:
    return [{"id": i, "code": code} for i, code in _codes(blueprint).items()]


def missing_codes(blueprint: dict) -> list[str]:
    return [i for i, code in _codes(blueprint).items() if not code]


def code_conflicts(blueprint: dict, history: list[dict]) -> list[str]:
    """和過去任一次定版比：code 改了，或改給另一個 id。"""
    had, owner = {}, {}
    for signature in history:
        for cap in signature["capabilities"]:
            if isinstance(cap, dict):
                had[cap.get("id")] = cap.get("code")
                owner[cap.get("code")] = cap.get("id")
    out = []
    for cap_id, code in _codes(blueprint).items():
        if cap_id in had and code != had[cap_id]:
            out.append(f"能力 {cap_id} 簽過的 code 是 {had[cap_id]}，現在是 {code}；"
                       f"code 永不改")
        if code in owner and owner[code] != cap_id:
            out.append(f"code {code} 簽過屬於能力 {owner[code]}，不得改給 {cap_id}")
    return out


def blocked_planned(blueprint: dict, checks: list[dict], history: list[dict]) -> list[str]:
    """定版時不能放行的「planned 但檔案已存在」落點。history＝過去的定版簽字。"""
    wanted = {r["id"]: set(r.get("for", [])) for r in blueprint["rules"]}
    codes = _codes(blueprint)
    out = []
    for check in checks:
        if not (check["planned"] and check["present"]):
            continue
        rule, ref = check["rule"], check["ref"]
        absent = [{c.get("id"): c.get("code") for c in e.get("for") or [] if isinstance(c, dict)}
                  for s in history for e in s["planned_landings"]
                  if isinstance(e, dict) and e.get("rule") == rule and e.get("ref") == ref
                  and e.get("present") is False]
        gaps = [(sorted(wanted[rule] - set(seen)),
                 sorted(i for i in wanted[rule] & set(seen) if seen[i] != codes.get(i)))
                for seen in absent]
        if ([], []) in gaps:
            continue
        if not gaps:
            out.append(f"規則 {rule} 的 planned 落點 {ref} 指向早已存在的檔案（沒有哪次定版記過"
                       f"它當時不存在）；改指一個新檔，或取消 planned")
            continue
        added, recoded = min(gaps, key=lambda g: len(g[0]) + len(g[1]))
        why = [f"for 比簽過的多了能力 {'、'.join(added)}"] if added else []
        why += [f"能力 {'、'.join(recoded)} 的 code 和簽過的不同"] if recoded else []
        out.append(f"規則 {rule} 的 planned 落點 {ref} 已經存在，而{'，'.join(why)}；"
                   f"請改指一個新檔")
    return out


def planned_list(blueprint: dict, checks: list[dict]) -> list[dict]:
    wanted = {r["id"]: r.get("for", []) for r in blueprint["rules"]}
    codes = _codes(blueprint)
    return [{"rule": c["rule"], "ref": c["ref"],
             "for": [{"id": i, "code": codes.get(i)} for i in wanted[c["rule"]]],
             "present": c["present"]} for c in checks if c["planned"]]
