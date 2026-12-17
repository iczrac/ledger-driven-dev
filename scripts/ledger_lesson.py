#!/usr/bin/env python3
"""把 lessons.candidates 确认成 agent_notes 的 lesson 笔记，或写明理由驳回。

纪律由代码保证：候选必须存在、confirmed 必须有 insight 与 action 且有批准人、
驳回必须给理由。确认后须重跑生成器，任务卡才会携带新经验。
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "templates"))
from registry_codec import (NOTES_SCHEMA, NOTE_MATCH_KEYS, lesson_text,  # noqa: E402
                            note_items)


def next_id(items: list[dict]) -> str:
    nums = [
        int(m.group(1)) for x in items
        if (m := re.match(r"^AN-(\d+)$", str(x.get("id", ""))))
    ]
    return f"AN-{max(nums, default=0) + 1:03d}"


def _find(lessons: dict, cand_id: str) -> dict:
    cand = next((c for c in lessons.get("candidates", []) if c.get("id") == cand_id), None)
    if cand is None:
        raise ValueError(f"候选 {cand_id} 不存在；请先重跑生成器刷新候选")
    return cand


def confirm_lesson(ledger: dict, cand_id: str, title: str,
                   insight: str, action: str, scope: dict | None = None, *,
                   approved_by: str = "", author: str = "derive",
                   model: str = "") -> dict:
    """候选 → agent_notes 里的 confirmed lesson 笔记（经验的唯一存放处）。"""
    if not insight or not action:
        raise ValueError("confirmed 经验必须同时提供 insight（为什么）与 action（下次怎么做）")
    if not approved_by or approved_by == author:
        raise ValueError("确认经验须人批准（--approved-by），且批准人不得是作者")
    lessons = ledger.setdefault("lessons", {"spec": {}, "candidates": []})
    cand = _find(lessons, cand_id)
    block = ledger.setdefault("agent_notes", {"schema": NOTES_SCHEMA, "items": []})
    if (not isinstance(block, dict) or block.get("schema") != NOTES_SCHEMA
            or not isinstance(block.get("items"), list)):
        raise ValueError("账本 agent_notes 结构非法，拒绝写入")
    suggested = dict(cand.get("suggested_scope") or {}) if scope is None else dict(scope)
    item = {
        "id": next_id(note_items(ledger)),
        "kind": "lesson",
        "status": "confirmed",
        "confirmed_by": approved_by,
        "author": author,
        "model": model or "unspecified",
        "date": datetime.now(timezone.utc).date().isoformat(),
        "title": title,
        "text": lesson_text(insight, action),
        "action": action,
        "scope": {k: v for k, v in suggested.items() if k in NOTE_MATCH_KEYS},
        "evidence_refs": [str(x) for x in suggested.get("decisions") or [] if x],
        "source_events": list(cand.get("source_events") or []),
        "from_candidate": cand_id,
    }
    block["items"].append(item)
    return item


def dismiss_lesson(ledger: dict, cand_id: str, reason: str) -> dict:
    if not reason:
        raise ValueError("驳回候选必须写明理由，否则同一信号会反复打扰")
    lessons = ledger.setdefault("lessons", {"spec": {}, "candidates": []})
    cand = _find(lessons, cand_id)
    cand["status"] = "dismissed"
    cand["dismiss_reason"] = reason
    return cand


def scope_from_args(args) -> dict | None:
    parts = {
        "capabilities": args.scope_capabilities,
        "projects": args.scope_projects,
        "domains": args.scope_domains,
        "levels": args.scope_levels,
    }
    result = {
        k: [x.strip() for x in v.split(",") if x.strip()]
        for k, v in parts.items() if v
    }
    return result or None


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ledger", required=True)
    ap.add_argument("--candidate", required=True, help="候选 id，如 LC-C1CDBB")
    group = ap.add_mutually_exclusive_group(required=True)
    group.add_argument("--confirm", action="store_true", help="确认成经验条目")
    group.add_argument("--dismiss", action="store_true", help="驳回候选")
    ap.add_argument("--title")
    ap.add_argument("--insight")
    ap.add_argument("--action")
    ap.add_argument("--reason")
    ap.add_argument("--approved-by", default="", help="批准人（确认经验必填）")
    ap.add_argument("--scope-capabilities")
    ap.add_argument("--scope-projects")
    ap.add_argument("--scope-domains")
    ap.add_argument("--scope-levels")
    args = ap.parse_args()

    path = Path(args.ledger)
    ledger = json.loads(path.read_text())
    try:
        if args.confirm:
            if not args.title:
                raise ValueError("确认经验需要 --title")
            item = confirm_lesson(ledger, args.candidate, args.title,
                                  args.insight or "", args.action or "",
                                  scope_from_args(args),
                                  approved_by=args.approved_by)
            message = f"已确认 {item['id']} ← {args.candidate}（scope={item['scope']}）"
        else:
            dismiss_lesson(ledger, args.candidate, args.reason or "")
            message = f"已驳回 {args.candidate}"
    except ValueError as exc:
        raise SystemExit(f"拒绝写入：{exc}")

    path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2))
    print(message)
    print("下一步：重跑生成器让任务卡携带新经验，再做 verify --strict。")


if __name__ == "__main__":
    main()
