#!/usr/bin/env python3
"""账本「只追加」检查：防手改的依据放在 git 里，而不是 agent 自己写得到的账本里。

verify_ledger 只能查账本**内部**的一致性（抓粗心的手改）；账本里的任何摘要、标记都能被
同一个 agent 一并改掉。真正不能被悄悄改写的是 git 历史。本检查拿「起点提交里的账本」与
「现在的账本」比对，范围内要求：

  1. ``history.events`` 既有事件逐字不变，只能在尾端追加；
  2. 既有决策条目不得被删除，条目 ``target_level`` 不得改动；
  3. 条目 ``status`` 从非 done 变成 done，范围内必须追加对应的 ``decision_close`` 事件；
  4. 条目 ``target_level`` 必须等于其立项事件 ``decision_write`` 的 ``changes.target_level``。

起点（与活文档门禁同一套）：``--base`` → 环境变量 ``LDD_DOC_BASE``（CI 填 github.event.before
或 PR 的 merge-base）→ 与 origin/main 的 merge-base。下游项目的收口用 ``--base HEAD``
（已提交的账本对工作树）。找不到起点：CI 里判红，本机只警告。

边界：改写 git 历史（强推）不在保护范围内，靠分支保护。

用法：
    python3 scripts/ledger_append_only.py --root . [--base <rev>] [--json]
退出码：0 通过（含本机无起点的警告）；1 发现违规，或 CI 里没有起点；2 用法错误。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from doc_lifecycle import resolve_base  # noqa: E402

LEDGER_REL = "governance/DECISION_LEDGER.json"


def _canon(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


def compare(old: dict | None, new: dict) -> list[str]:
    """纯函数：起点账本 old（None＝起点还没有账本）对现在的账本 new。返回违规列表。"""
    problems: list[str] = []
    new_events = (new.get("history") or {}).get("events") or []
    new_entries = {e.get("id"): e for e in new.get("entries") or [] if isinstance(e, dict)}
    old_events = ((old or {}).get("history") or {}).get("events") or []

    if len(new_events) < len(old_events):
        problems.append(f"history.events 从 {len(old_events)} 条减到 {len(new_events)} 条（只能追加）")
    for i, ev in enumerate(old_events[:len(new_events)]):
        if _canon(ev) != _canon(new_events[i]):
            problems.append(f"既有事件第 {i + 1} 条（{ev.get('id') or ev.get('seq')}）被改写")
    appended = new_events[len(old_events):]
    closes = {did for ev in appended if ev.get("type") == "decision_close"
              for did in (ev.get("changes") or {}).get("decisions") or []}

    for e in (old or {}).get("entries") or []:
        did = e.get("id")
        cur = new_entries.get(did)
        if cur is None:
            problems.append(f"{did}:条目被删除")
            continue
        if e.get("target_level") != cur.get("target_level"):
            problems.append(f"{did}:target_level 被改（{e.get('target_level')!r} → "
                            f"{cur.get('target_level')!r}）")
        if e.get("status") != "done" and cur.get("status") == "done" and did not in closes:
            problems.append(f"{did}:status 转为 done，但范围内没有追加对应的 decision_close 事件")

    writes: dict[str, dict] = {}
    for ev in new_events:
        if ev.get("type") == "decision_write":
            for did in (ev.get("changes") or {}).get("decisions") or []:
                writes.setdefault(did, ev)
    for did, ev in writes.items():
        goal = (ev.get("changes") or {}).get("target_level")
        cur = new_entries.get(did)
        if goal is not None and cur is not None and cur.get("target_level") != goal:
            problems.append(f"{did}:条目 target_level {cur.get('target_level')!r} "
                            f"与立项事件 {goal!r} 不符")
    return problems


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def check_repo(root: Path, base: str = "", ledger_rel: str = LEDGER_REL) -> dict:
    """比对 base 提交里的账本与工作树里的账本。"""
    root = Path(root).resolve()
    in_ci = bool(os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"))
    path = root / ledger_rel
    if not path.is_file():
        return {"status": "skipped", "problems": [], "note": f"没有 {ledger_rel}"}
    if _git(root, "rev-parse", "--is-inside-work-tree").returncode != 0:
        return {"status": "skipped", "problems": [], "note": "不在 git 仓库里"}
    if base == "HEAD" and _git(root, "rev-parse", "--verify", "-q", "HEAD").returncode != 0:
        return {"status": "skipped", "problems": [], "note": "还没有任何提交，没有可比对的起点"}
    try:
        sha, source = resolve_base(root, base)
    except ValueError as exc:
        return {"status": "error", "problems": [str(exc)], "note": ""}
    if sha is None:
        status = "fail" if in_ci else "warn"
        return {"status": status, "problems": [f"没有可用的比对起点：{source}"]
                if in_ci else [], "note": ("CI 里必须给起点（LDD_DOC_BASE）" if in_ci
                                           else f"[警告] {source}；本机只警告，CI 会判红")}
    shown = _git(root, "show", f"{sha}:{ledger_rel}")
    old = None
    if shown.returncode == 0:
        try:
            old = json.loads(shown.stdout)
        except json.JSONDecodeError:
            return {"status": "fail", "problems": [f"起点 {sha[:10]} 的账本不是合法 JSON"], "note": ""}
    try:
        new = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return {"status": "fail", "problems": [f"现在的账本无法读取：{exc}"], "note": ""}
    problems = compare(old, new)
    return {"status": "fail" if problems else "ok", "problems": problems,
            "base": sha, "base_source": source, "note": ""}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".", help="项目根（方法仓或下游项目）")
    ap.add_argument("--base", default="", help="比对起点（提交）；下游收口用 HEAD")
    ap.add_argument("--ledger", default=LEDGER_REL, help="账本相对路径")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    root = Path(args.root).expanduser()
    if not root.is_dir():
        print(f"目录不存在：{root}", file=sys.stderr)
        return 2
    result = check_repo(root, args.base, args.ledger)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        label = {"ok": "[PASS]", "skipped": "[SKIP]", "warn": "[WARN]"}.get(result["status"], "[FAIL]")
        print(f"{label} 账本只追加（{result.get('base_source') or result['note'] or '—'}）")
        for p in result["problems"]:
            print(f"  - {p}")
        if result["status"] == "warn":
            print(f"  {result['note']}")
    return 1 if result["status"] in ("fail", "error") else 0


if __name__ == "__main__":
    raise SystemExit(main())
