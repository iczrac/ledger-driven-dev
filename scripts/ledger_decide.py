#!/usr/bin/env python3
"""从 next_queue 生成一条 proposed 决策写入账本。

纪律由代码保证：目标必须在任务队列中、同一能力不得重复立项、只写 proposed、
不改能力状态、不手改完成度。仅供 ledger-decide skill 调用。
"""
from __future__ import annotations

import argparse
import json
import re
from datetime import date
from pathlib import Path

OPEN_STATUS = {"proposed", "decided"}


def next_id(entries: list[dict]) -> str:
    nums = [
        int(m.group(1)) for e in entries
        if (m := re.match(r"^D-(\d+)$", str(e.get("id", ""))))
    ]
    return f"D-{max(nums, default=0) + 1:03d}"


def _repo_uses_three_part(entries: list[dict]) -> bool:
    """本仓是否遵守「三段式标题」约定——**看已有条目**推断，不硬编码项目名单。

    三段式（``项目短名 · 类型 · 简述``）是 ledger-driven-dev / julia-dev-squad
    两个仓的约定（``tests/meta/test_system_board.py`` 只检查这两个仓）；
    ``examples/demo-shop`` 的决策标题并不是三段式（「订单领域纳入 L5 生产闭环」）。
    2026-12-01 实测踩到：一刀切校验把 demo 项目的 decide 全部拒了。

    所以判据是**跟随本仓既有约定**：账本里已有的条目若全是三段式，新条目也
    必须三段式；否则不强加。空账本无从推断 → 不校验（宽松起步）。
    """
    titles = [str(e.get("title") or "") for e in entries if isinstance(e, dict)]
    if not titles:
        return False
    return all(len(str(t).split("·")) == 3 for t in titles)


def _check_title(title: str) -> None:
    """决策标题必须是三段式：**项目短名 · 类型 · 简述**。

    这是 ledger-driven-dev / julia-dev-squad 两仓的既有契约
    （``tests/meta/test_system_board.py`` 遍历账本全部条目逐条断言：段数 == 3、
    段段非空、首段 == 本仓短名）。此前这个契约只由「人工写的时候记住」保证
    ——写错不会被任何写入路径拦下。

    2026-12-01 实测踩到：新写的发版决策标题少了「LEDGER · 」前缀 →
    产证时那条断言红 → 决策已写进账本却不合规。写路径必须自己守住契约，
    不能指望人记得。

    只对**遵守该约定**的仓生效（见 :func:`_repo_uses_three_part`）。
    """
    parts = [p.strip() for p in str(title).split("·")]
    if len(parts) != 3 or not all(parts):
        raise ValueError(
            "决策标题必须是三段式「项目短名 · 类型 · 简述」"
            f"（三段均非空），实际 {title!r}")


def decide(ledger: dict, code: str, title: str, rationale: str,
           category: str = "能力建设", scope: str | None = None,
           confidence: str = "medium") -> dict:
    """写入一条 proposed 决策；失败抛 ValueError，账本不变。"""
    tasks = ledger.get("capability_model", {}).get("next_queue", [])
    task = next((t for t in tasks if t.get("code") == code), None)
    if task is None:
        raise ValueError(f"能力 {code} 不在 next_queue；请先重跑生成器确认它未完成")
    if not title or not rationale:
        raise ValueError("title 与 rationale 不得为空")

    entries = ledger.setdefault("entries", [])
    if _repo_uses_three_part(entries):
        _check_title(title)
    conflict = [
        e.get("id") for e in entries
        if code in (e.get("evidence") or [])
        and e.get("status") in OPEN_STATUS
    ]
    if conflict:
        raise ValueError(f"能力 {code} 已有未结决策 {conflict}，不得重复立项")

    docs = task.get("docs", {})
    evidence = [code] + [p for k in ("plans", "impl", "unit_tests")
                         for p in docs.get(k, [])][:2]
    entry = {
        "id": next_id(entries),
        "date": date.today().isoformat(),
        "title": title,
        "category": category,
        "scope": scope or task.get("project", ""),
        "status": "proposed",
        "supersedes": None,
        "decision": f"{title}：{task.get('action', '')}",
        "rationale": rationale,
        "evidence": evidence,
        "confidence": confidence,
    }
    entries.append(entry)
    return entry


def decide_release(ledger: dict, title: str, rationale: str,
                   evidence: list[str], *, category: str = "发版",
                   scope: str = "METHOD", confidence: str = "high",
                   supersedes: str | None = None) -> dict:
    """写入一条**发版型**决策（scope=METHOD，落地即 done）。

    为什么要有这条路径
    ------------------
    :func:`decide` 强绑定 ``next_queue`` 里的能力码——那是「某个能力还没达标，
    先立个案」的语义。而**发版决策绑定的是方法论本身**，不绑定任何能力点
    （账本里 D-002..D-014 十三条发版决策的 scope 全是 METHOD）。

    2026-12-01 实测：既有发版决策**全部是手工写进账本的**（git diff 里就是
    ``+ "id": "D-014"``）——绕过了网关的单写者 + CAS + 人批准 + 审计链。
    本函数把这条路径补成正规通道，让发版决策也能走网关。

    与 :func:`decide` 的三点不同
    --------------------------
    1. **不要求 code 在 next_queue**：发版决策的对象是方法论版本，不是能力点；
    2. **落地即 done**：发版提交时东西已经落地了，写 proposed 是假的
       （而且 ``proposed`` 无实效——关不掉风险信号）；
    3. **evidence 必须给**：发版决策的依据是交付卡 + 判据文档 + 实现/测试
       路径，护栏 ``decision_refs_valid`` 要求引用真实存在。
    """
    if not title or not rationale:
        raise ValueError("title 与 rationale 不得为空")
    if not evidence:
        raise ValueError("发版决策必须给出 evidence（交付卡 / 判据文档 / 实现与测试路径）")
    # 空串回落默认值——调用方（网关 CLI）传空串时不该产生 category="" 的条目。
    category = category or "发版"
    scope = scope or "METHOD"
    confidence = confidence or "high"

    entries = ledger.setdefault("entries", [])
    if _repo_uses_three_part(entries):
        _check_title(title)
    if supersedes:
        if not any(e.get("id") == supersedes for e in entries):
            raise ValueError(f"被取代的决策 {supersedes} 不存在")

    entry = {
        "id": next_id(entries),
        "date": date.today().isoformat(),
        "title": title,
        "category": category,
        "scope": scope,
        "status": "done",
        "supersedes": supersedes,
        "decision": title,
        "rationale": rationale,
        "evidence": list(evidence),
        "confidence": confidence,
    }
    entries.append(entry)
    if supersedes:
        # supersede 链必须双向一致（护栏 supersede_chain_consistent）。
        for prev in entries:
            if prev.get("id") == supersedes:
                prev["superseded_by"] = entry["id"]
    return entry


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--ledger", required=True, help="DECISION_LEDGER.json 路径")
    ap.add_argument("--code", help="next_queue 中的能力编码（能力型决策必填）")
    ap.add_argument("--title", required=True, help="决策标题")
    ap.add_argument("--rationale", required=True, help="为什么现在做，引用证据")
    ap.add_argument("--category", default="能力建设")
    ap.add_argument("--scope", help="项目代码；默认取任务卡的 project")
    ap.add_argument("--confidence", default="medium", choices=["high", "medium", "low"])
    ap.add_argument("--release", action="store_true",
                    help="发版型决策：scope 默认 METHOD，落地即 done，"
                         "evidence 用 --evidence 逐条给出")
    ap.add_argument("--evidence", action="append", default=[],
                    help="发版型决策的依据路径（可多次）")
    ap.add_argument("--supersedes", help="被本决策取代的决策 id")
    args = ap.parse_args()

    path = Path(args.ledger)
    ledger = json.loads(path.read_text())
    try:
        if args.release:
            entry = decide_release(
                ledger, args.title, args.rationale, args.evidence,
                category=args.category,
                scope=args.scope or "METHOD",
                confidence=args.confidence,
                supersedes=args.supersedes)
        else:
            if not args.code:
                raise SystemExit("拒绝写入：能力型决策需要 --code")
            entry = decide(ledger, args.code, args.title, args.rationale,
                           args.category, args.scope, args.confidence)
    except ValueError as exc:
        raise SystemExit(f"拒绝写入：{exc}")
    path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2))
    if args.release:
        print(f"已写入 {entry['id']} done（发版型，scope={entry['scope']}）")
    else:
        print(f"已写入 {entry['id']} proposed → {args.code}")
        print("下一步：执行证据补齐后重跑生成器，达标再把状态流转为 done。")


if __name__ == "__main__":
    main()
