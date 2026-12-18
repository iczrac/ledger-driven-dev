#!/usr/bin/env python3
"""账本「只追加」检查：防手改的依据放在 git 历史里，不放在 agent 写得到的账本里。

verify_ledger 只能查账本**内部**的一致性。真正不能被悄悄改写的是 git 历史，所以这里沿
``git log -- <账本>`` 逐对比对相邻提交里的账本，最后再比对 HEAD 与工作树：

  1. ``history.events`` 既有事件逐字不变，只能在尾端追加；
  2. 既有决策条目不得删除、``target_level`` 不得改动；
  3. 条目 ``status`` 转为 done，这一对提交里必须追加对应的 ``decision_close``；
  4. 每一版都要过「真实等级」判定（registry_codec.decision_problems，与 verify 共用）：
     结案看生成器算出的能力等级，不采信账本里自填的字段；立项目标须高于立项当时的真实等级；
  5. 新条目必须有来历：带 target_level 的能力型决策，或有 decision_write 事件；
     都没有的手动新增条目判红；
  6. 旧决策冻结名单 ``governance/LEGACY_DECISIONS.json``：一经提交不得再变（不得增、删、改），
     只有名单上的旧条目能免除来历要求。名单首次出现时，里面的 id 必须是上一版账本里已有的条目。

范围：默认从**冻结名单首次提交**起（该版是信任锚点，需分支保护/评审把关），没有名单则从账本
第一次出现的那一版起；起点那一版也要过第 4、5 条（没有名单就按空名单算）。
``--base <提交>`` 是显式覆盖：只比对「该提交的账本 vs 工作树」，**--base 是被信任的输入**——
给一个已经含有竄改的提交当起点，竄改就被当成基线放行，所以收口与 CI 不应使用它。
浅克隆拿不到完整历史：CI 里判红，本机只警告。

不在保护范围的只有两项：伪造证据本身（例如 CI 也会跑的假测试），和改写 git 历史（强推，
靠分支保护）。

用法：
    python3 scripts/ledger_append_only.py --root . [--base <rev>] [--json]
    python3 scripts/ledger_append_only.py freeze --root .   # 为已有账本冻结旧决策名单
退出码：0 通过（含本机的警告）；1 发现违规，或 CI 里拿不到完整历史；2 用法错误。
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "templates"))
from registry_codec import (LEGACY_FREEZE_REL, LEGACY_FREEZE_SCHEMA,  # noqa: E402
                            decision_problems, legacy_freeze_ids)

LEDGER_REL = "governance/DECISION_LEDGER.json"
FREEZE_REL = f"governance/{LEGACY_FREEZE_REL}"


def _canon(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True)


def _ids(ledger: dict | None) -> set[str]:
    return {e.get("id") for e in (ledger or {}).get("entries") or [] if isinstance(e, dict)}


def _freeze(text: str | None) -> set[str] | None:
    if text is None:
        return None
    try:
        return legacy_freeze_ids(json.loads(text))
    except (ValueError, json.JSONDecodeError) as exc:
        raise ValueError(str(exc)) from exc


def compare(old: dict | None, new: dict, old_freeze: str | None = None,
            new_freeze: str | None = None, *, label: str = "") -> list[str]:
    """纯函数：上一版（None＝这是第一版）对这一版。返回违规列表。"""
    pre = f"{label}：" if label else ""
    problems: list[str] = []
    new_events = (new.get("history") or {}).get("events") or []
    old_events = (old or {}).get("history") or {}
    old_events = old_events.get("events") or []
    new_entries = {e.get("id"): e for e in new.get("entries") or [] if isinstance(e, dict)}

    if old is not None:
        if len(new_events) < len(old_events):
            problems.append(f"history.events 从 {len(old_events)} 条减到 {len(new_events)} 条（只能追加）")
        for i, ev in enumerate(old_events[:len(new_events)]):
            if _canon(ev) != _canon(new_events[i]):
                problems.append(f"既有事件第 {i + 1} 条（{ev.get('id') or ev.get('seq')}）被改写")
        appended = new_events[len(old_events):]
        closes = {did for ev in appended if ev.get("type") == "decision_close"
                  for did in (ev.get("changes") or {}).get("decisions") or []}
        for e in old.get("entries") or []:
            did = e.get("id")
            cur = new_entries.get(did)
            if cur is None:
                problems.append(f"{did}:条目被删除")
                continue
            if e.get("target_level") != cur.get("target_level"):
                problems.append(f"{did}:target_level 被改（{e.get('target_level')!r} → "
                                f"{cur.get('target_level')!r}）")
            if e.get("status") != "done" and cur.get("status") == "done" and did not in closes:
                problems.append(f"{did}:status 转为 done，但这一版没有追加对应的 decision_close 事件")

    # 冻结名单：一经提交不得再变
    if old_freeze is not None and new_freeze != old_freeze:
        problems.append(f"{LEGACY_FREEZE_REL} 被改动或删除（冻结名单一经提交不得再变）")
    if old is not None and old_freeze is None and new_freeze is not None:
        try:
            extra = (_freeze(new_freeze) or set()) - _ids(old)
        except ValueError as exc:
            problems.append(str(exc))
            extra = set()
        if extra:
            problems.append(f"{LEGACY_FREEZE_REL} 首次出现，却列了上一版账本里没有的决策：{sorted(extra)}")

    # 这一版自身：真实等级、立项目标、条目来历（没有名单按空名单算 = 严格）
    try:
        ids = _freeze(new_freeze)
    except ValueError as exc:
        problems.append(str(exc))
        ids = set()
    found, _notes = decision_problems(new, ids if ids is not None else set())
    if old is not None:
        seen, _ = decision_problems(old, _freeze(old_freeze) if old_freeze else set())
        found = [p for p in found if p not in set(seen)]
    problems.extend(found)
    return [pre + p for p in problems]


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def _show(root: Path, rev: str, rel: str) -> str | None:
    proc = _git(root, "show", f"{rev}:{rel}")
    return proc.stdout if proc.returncode == 0 else None


def _load(text: str | None):
    return json.loads(text) if text is not None else None


def check_repo(root: Path, base: str = "", ledger_rel: str = LEDGER_REL) -> dict:
    root = Path(root).resolve()
    in_ci = bool(os.environ.get("CI") or os.environ.get("GITHUB_ACTIONS"))
    path = root / ledger_rel
    freeze_rel = str(Path(ledger_rel).parent / LEGACY_FREEZE_REL)
    if not path.is_file():
        return {"status": "skipped", "problems": [], "note": f"没有 {ledger_rel}"}
    if _git(root, "rev-parse", "--is-inside-work-tree").returncode != 0:
        return {"status": "skipped", "problems": [], "note": "不在 git 仓库里"}
    work_ledger_text = path.read_text(encoding="utf-8")
    fpath = root / freeze_rel
    work_freeze = fpath.read_text(encoding="utf-8") if fpath.is_file() else None
    try:
        work = json.loads(work_ledger_text)
    except json.JSONDecodeError as exc:
        return {"status": "fail", "problems": [f"现在的账本无法读取：{exc}"], "note": ""}

    versions: list[tuple[str, str | None, str | None]] = []  # (标签, 账本文本, 名单文本)
    unvalidated: set[str] = set()  # 只当基线用、不对它自己做检查的版本标签
    note = ""
    shallow = False
    if base:
        if _git(root, "rev-parse", "--verify", "-q", f"{base}^{{commit}}").returncode != 0:
            return {"status": "error", "problems": [f"--base {base!r} 不是本仓的提交"], "note": ""}
        versions.append((f"--base {base[:10]}", _show(root, base, ledger_rel),
                         _show(root, base, freeze_rel)))
        note = f"--base {base[:10]}（被信任的起点）"
    else:
        shallow = _git(root, "rev-parse", "--is-shallow-repository").stdout.strip() == "true"
        head_ok = _git(root, "rev-parse", "--verify", "-q", "HEAD").returncode == 0
        commits: list[str] = []
        if head_ok:
            commits = _git(root, "log", "--reverse", "--format=%H", "--", ledger_rel,
                           freeze_rel).stdout.split()
            added = _git(root, "log", "--reverse", "--diff-filter=A", "--format=%H", "--",
                         freeze_rel).stdout.split()
            if added:  # 从冻结名单首次提交起；那一版是信任锚点
                anchor = added[0]
                later = [c for c in commits if _git(root, "merge-base", "--is-ancestor",
                                                    anchor, c).returncode == 0 and c != anchor]
                commits = [anchor] + later
            elif work_freeze is not None and commits:
                # 名单刚创建、还没提交：以 HEAD 的账本为基线（不对它自己做检查），
                # 只检查 HEAD → 工作树这一步（名单里的 id 必须是 HEAD 账本里已有的条目）。
                commits = commits[-1:]
                unvalidated.add(commits[0][:10])
        for c in commits:
            versions.append((c[:10], _show(root, c, ledger_rel), _show(root, c, freeze_rel)))
        note = (f"git 历史 {len(commits)} 个版本" if commits else "账本还没有提交过")
    versions.append(("工作树", work_ledger_text, work_freeze))

    problems: list[str] = []
    prev: tuple[dict | None, str | None] = (None, None)
    last_texts: tuple[str | None, str | None] | None = None
    for label, ltext, ftext in versions:
        if label == "工作树" and last_texts == (ltext, ftext):
            continue  # 工作树与最近一版相同，不重复比
        try:
            cur = _load(ltext)
        except json.JSONDecodeError:
            problems.append(f"{label}：账本不是合法 JSON")
            continue
        last_texts = (ltext, ftext)
        if cur is None:  # 该提交里没有账本（例如只有名单），略过
            continue
        if label not in unvalidated:
            problems.extend(compare(prev[0], cur, prev[1], ftext, label=label))
        prev = (cur, ftext)
    if shallow and not base:
        msg = "浅克隆拿不到完整历史，只检查了可见的部分"
        if in_ci:
            problems.append(msg + "（CI 里要 fetch-depth: 0）")
            return {"status": "fail", "problems": problems, "note": note}
        note += f"；[警告] {msg}"
        if not problems:
            return {"status": "warn", "problems": [], "note": note}
    return {"status": "fail" if problems else "ok", "problems": problems, "note": note}


def freeze(root: Path, ledger_rel: str = LEDGER_REL) -> dict:
    """为已有账本冻结旧决策名单：列出现在没有来历的条目（无 target_level、无写入事件）。"""
    root = Path(root).resolve()
    fpath = root / Path(ledger_rel).parent / LEGACY_FREEZE_REL
    if fpath.exists():
        raise ValueError(f"{fpath.name} 已存在；冻结名单一经提交不得再变")
    ledger = json.loads((root / ledger_rel).read_text(encoding="utf-8"))
    written = {did for ev in (ledger.get("history") or {}).get("events") or []
               if isinstance(ev, dict) and ev.get("type") == "decision_write"
               for did in (ev.get("changes") or {}).get("decisions") or []}
    ids = sorted(e["id"] for e in ledger.get("entries") or []
                 if isinstance(e, dict) and e.get("target_level") is None and e["id"] not in written)
    fpath.write_text(json.dumps({"schema": LEGACY_FREEZE_SCHEMA, "ids": ids,
                                 "note": "旧决策冻结名单：一经提交不得再变；只有名单上的条目免除"
                                         "「目标等级／写入事件」要求。由 ledger_append_only.py freeze 生成。"},
                                ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"path": str(fpath), "ids": ids}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", nargs="?", choices=["freeze"],
                    help="省略＝检查；freeze＝为已有账本冻结旧决策名单")
    ap.add_argument("--root", default=".", help="项目根（方法仓或下游项目）")
    ap.add_argument("--base", default="", help="显式起点（被信任的输入；缺省沿 git 历史逐对比对）")
    ap.add_argument("--ledger", default=LEDGER_REL, help="账本相对路径")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    root = Path(args.root).expanduser()
    if not root.is_dir():
        print(f"目录不存在：{root}", file=sys.stderr)
        return 2
    if args.action == "freeze":
        try:
            res = freeze(root, args.ledger)
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            print(f"[拒绝] {exc}", file=sys.stderr)
            return 2
        print(f"已冻结 {len(res['ids'])} 条旧决策：{', '.join(res['ids']) or '（无）'} → {res['path']}\n"
              "请把它和账本一起提交；名单提交后不得再改。")
        return 0
    result = check_repo(root, args.base, args.ledger)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        label = {"ok": "[PASS]", "skipped": "[SKIP]", "warn": "[WARN]"}.get(result["status"], "[FAIL]")
        print(f"{label} 账本只追加（{result['note'] or '—'}）")
        for p in result["problems"]:
            print(f"  - {p}")
        if any("冻结名单" in p or "没有来历" in p or "不在旧决策冻结名单" in p
               for p in result["problems"]):
            print("  提示：旧账本先冻结名单再提交——python3 scripts/ledger_append_only.py "
                  "freeze --root <项目>")
    return 1 if result["status"] in ("fail", "error") else 0


if __name__ == "__main__":
    raise SystemExit(main())
