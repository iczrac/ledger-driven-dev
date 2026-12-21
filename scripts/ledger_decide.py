#!/usr/bin/env python3
"""从 next_queue 生成一条 proposed 决策写入账本。

纪律由代码保证：目标必须在任务队列中、同一能力不得重复立项、只写 proposed、
不改能力状态、不手改完成度。仅供 ledger-decide skill 调用。

两个入口：

    # 立项（写 proposed）。标题必须是三段式「项目短名 · 类型 · 简述」，
    # 例如  "NOTES · 能力建设 · 实现存储"。
    python3 scripts/ledger_decide.py --ledger L --code CODE --title T --rationale R \\
        --target-level L3 --approved-by 人 --reason 理由

    # 结案（proposed → done）。只认证据：对应能力达到决策目标等级才放行，
    # 否则拒绝并说明缺什么；放行时追加一条 decision_close 审计事件。
    # 手改状态：verify 只查账本内一致性；是否悄悄改写，由 ledger_append_only.py 对照 git 历史抓。
    python3 scripts/ledger_decide.py done --ledger L --id D-002 \\
        --approved-by 人 --reason 理由

写入决策或结案后，下游项目会自动重算投影（不必再手动跑生成器）。
"""
from __future__ import annotations

import sys as _sys  # ldd-pycheck：入口版本检查（tests/adoption 逐脚本核对）
if _sys.version_info < (3, 10):
    import os as _os
    _found = {}
    for _d in _os.environ.get("PATH", "").split(_os.pathsep):
        try:
            _names = _os.listdir(_d)
        except OSError:
            continue
        for _f in _names:
            _v = _f[8:]
            if (_f.startswith("python3.") and _v.isdigit() and int(_v) >= 10
                    and _os.access(_os.path.join(_d, _f), _os.X_OK)):
                _found.setdefault(int(_v), _os.path.join(_d, _f))
    _alts = [_found[_k] for _k in sorted(_found, reverse=True)]
    _sys.stderr.write(
        "[python] FAIL: 需要 Python ≥ 3.10，当前 %d.%d（%s）。%s用环境变量指定解释器："
        "PYTHON=<解释器路径>，并用它运行本脚本（例如 $PYTHON %s ...）。\n"
        % (_sys.version_info[0], _sys.version_info[1], _sys.executable,
           ("本机找得到：" + "、".join(_alts) + "。") if _alts else "", __file__))
    raise SystemExit(2)

import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
import tempfile
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOV = ROOT / "governance"
sys.path.insert(0, str(GOV))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import _decision_record as rec  # noqa: E402
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "templates"))
from registry_codec import closure_gap  # noqa: E402
from ledger_io import (WriteAborted, all_or_nothing, regenerate_projection,  # noqa: E402
                       sync_board)
from board_path import resolve  # noqa: E402

OPEN_STATUS = {"proposed", "decided"}
LOCK_NAME = ".ledger-write.lock"
EXIT_GATE = 2
EXIT_LOCK = 3
EXIT_EVIDENCE = 5
LEVEL_RE = re.compile(r"^L([0-5])$")
TITLE_EXAMPLE = "「NOTES · 能力建设 · 实现存储」（项目短名 · 类型 · 简述）"


def parse_level(raw) -> int | None:
    m = LEVEL_RE.match(str(raw or "").strip().upper())
    return int(m.group(1)) if m else None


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
    别的目标项目的决策标题未必是三段式（如「订单领域纳入 L5 生产闭环」）。
    2026-12-01 实测踩到：一刀切校验把那类项目的 decide 全部拒了。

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
            f"（三段均非空），实际 {title!r}；示例：{TITLE_EXAMPLE}")


def decide(ledger: dict, code: str, title: str, rationale: str,
           category: str = "能力建设", scope: str | None = None,
           confidence: str = "medium", target_level: str | None = None,
           who: str = "", why: str = "", ref: str | None = None) -> dict:
    """写入一条 proposed 决策；失败抛 ValueError，账本不变。

    target_level 是结案的证据门槛（如 "L3"）；缺省取任务卡的 target_level。
    """
    tasks = ledger.get("capability_model", {}).get("next_queue", [])
    task = next((t for t in tasks if t.get("code") == code), None)
    if task is None:
        raise ValueError(f"能力 {code} 不在 next_queue；请先重跑生成器确认它未完成")
    if not title or not rationale:
        raise ValueError("title 与 rationale 不得为空")
    goal = str(target_level or task.get("target_level") or "").strip().upper() or None
    if goal is not None and parse_level(goal) is None:
        raise ValueError(f"--target-level 必须是 L0..L5，实际 {target_level!r}")
    current = parse_level(task.get("level"))
    if goal is not None and current is not None and parse_level(goal) <= current:
        raise ValueError(
            f"目标等级 {goal} 必须高于能力 {code} 当前的 {task.get('level')}；"
            "否则立项即可结案，等于没有证据门槛")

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
    if goal:
        entry["target_level"] = goal
    entries.append(entry)
    rec.append_event(ledger, entry["id"], who, why, ref,
                     extra=rec.capability_extra(code, entry.get("target_level")))
    return entry


def decide_release(ledger: dict, title: str, rationale: str,
                   evidence: list[str], *, category: str = "发版",
                   scope: str = "METHOD", confidence: str = "high",
                   supersedes: str | None = None,
                   who: str = "", why: str = "", ref: str | None = None) -> dict:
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
    rec.append_event(ledger, entry["id"], who, why, ref, extra=rec.release_extra())
    return entry


def approval_fields(args) -> tuple[str, str, str | None]:
    """最小 guard：批准人＋理由必填；approval_ref 可選，不偽造人簽。"""
    who = str(getattr(args, "approved_by", "") or "").strip()
    why = str(getattr(args, "reason", "") or "").strip()
    ref = str(getattr(args, "approval_ref", "") or "").strip() or None
    return who, why, ref


def append_decision_event(ledger: dict, decision_id: str, who: str, why: str,
                          ref: str | None, *, event_type: str = rec.WRITE,
                          extra: dict | None = None) -> dict:
    """兼容旧名；事件格式的唯一定义在 _decision_record。"""
    return rec.append_event(ledger, decision_id, who, why, ref,
                            event_type=event_type, extra=extra)


def atomic_write(path: Path, text: str, backup: bytes | None = None) -> None:
    """同目錄 temp file＋os.replace；失敗時呼叫方以 backup 還原。"""
    fd, tmp = tempfile.mkstemp(prefix=path.name + ".", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def find_cap(ledger: dict, code: str) -> dict | None:
    for proj in ledger.get("capability_model", {}).get("projects", []) or []:
        for mod in proj.get("modules", []) or []:
            for cap in mod.get("caps", []) or []:
                if cap.get("code") == code:
                    return cap
    return None


def check_closable(ledger: dict, decision_id: str,
                   level_override: str | None = None) -> tuple[dict, dict, int]:
    """结案的证据检查；不满足抛 ValueError（说明缺什么），账本不动。

    返回 (决策条目, 能力点, 目标等级数字)。
    """
    entries = ledger.get("entries") or []
    entry = next((e for e in entries if e.get("id") == decision_id), None)
    if entry is None:
        known = "、".join(str(e.get("id")) for e in entries) or "（账本里还没有决策）"
        raise ValueError(f"找不到决策 {decision_id}；现有：{known}")
    status = entry.get("status")
    if status == "done":
        raise ValueError(f"{decision_id} 已经是 done，无需重复结案")
    if status not in OPEN_STATUS:
        raise ValueError(f"{decision_id} 当前状态是 {status!r}，只有 proposed / decided 能结案")
    evidence = entry.get("evidence") or []
    code = str(evidence[0]) if evidence else ""
    cap = find_cap(ledger, code)
    if cap is None:
        raise ValueError(
            f"{decision_id} 不是绑定能力点的决策（evidence[0]={code!r} 不是账本里的能力码），"
            "没有可核对的证据；发版类决策请用 --release 一次写成 done")
    # 目标等级以立项事件为准（事件有摘要保护）；条目上的 target_level 必须与之一致。
    # --target-level 只在没有任何记录（旧决策）时当作目标，已有记录时只许调高、不许调低。
    write_ev = next((ev for ev in (ledger.get("history") or {}).get("events") or []
                     if ev.get("type") == "decision_write"
                     and decision_id in ((ev.get("changes") or {}).get("decisions") or [])), None)
    recorded = (write_ev or {}).get("changes", {}).get("target_level") if write_ev else None
    on_entry = entry.get("target_level")
    if recorded and on_entry and recorded != on_entry:
        raise ValueError(
            f"{decision_id} 条目上的目标等级 {on_entry} 与立项事件记录的 {recorded} 不一致"
            "（条目被手动修改？）；不予结案，请核对账本")
    goal = recorded or on_entry
    if level_override:
        if parse_level(level_override) is None:
            raise ValueError(f"--target-level 必须是 L0..L5，实际 {level_override!r}")
        if goal and parse_level(level_override) < parse_level(goal):
            raise ValueError(
                f"{decision_id} 立项时记录的目标是 {goal}，结案不能用 --target-level "
                f"{level_override} 调低")
        goal = level_override if not goal or parse_level(level_override) > parse_level(goal) else goal
    target = parse_level(goal)
    if target is None:
        raise ValueError(
            f"{decision_id} 没有记录目标等级；请显式给 --target-level L0..L5，"
            "例如 --target-level L3")
    level = int(cap.get("level", 0))
    tier = cap.get("evidence_tier", "declared")
    gap = closure_gap(level, tier, target)  # 与 verify、只追加检查同一个判定函数
    if gap is not None:
        task = next((t for t in ledger.get("capability_model", {}).get("next_queue", [])
                     if t.get("code") == code), None)
        missing = list((task or {}).get("missing_evidence") or cap.get("missing_evidence") or [])
        hint = (task or {}).get("action") or cap.get("next_action") or ""
        raise ValueError(
            f"{decision_id} 的目标是让 {code} 达到 L{target}，不能结案：{gap}。"
            + (f"缺：{'、'.join(missing)}；" if missing else "")
            + (f"下一步：{hint}" if hint else "")
            + "。补齐后重跑收口（ledger_finish.py --root <项目> --approved-by <人>）再结案")
    return entry, cap, target


def close_decision(ledger: dict, decision_id: str, who: str, why: str,
                   ref: str | None = None,
                   level_override: str | None = None) -> tuple[dict, dict]:
    """proposed → done，并追加 decision_close 审计事件。返回 (条目, 事件)。"""
    entry, cap, target = check_closable(ledger, decision_id, level_override)
    entry["status"] = "done"
    event = append_decision_event(
        ledger, decision_id, who, why, ref, event_type="decision_close",
        extra={"code": cap.get("code"), "target_level": f"L{target}",
               "level_reached": f"L{int(cap.get('level', 0))}",
               "evidence_tier": cap.get("evidence_tier", "declared")})
    entry["closed_event"] = event["id"]
    return entry, event


def _read_ledger(path: Path) -> tuple[bytes, dict]:
    try:
        original = path.read_bytes()
        ledger = json.loads(original.decode("utf-8"))
    except FileNotFoundError:
        raise SystemExit(f"拒绝写入：找不到账本 {path}；请确认 --ledger 路径，"
                         "或先用 init_project.py 初始化")
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SystemExit(f"拒绝写入：账本无法读取（{exc}）；请先修复 JSON，不要在坏账本上写入")
    if not isinstance(ledger, dict):
        raise SystemExit("拒绝写入：账本必须是 JSON 对象")
    return original, ledger


def _acquire(root: Path):
    if fcntl is None:
        raise SystemExit("拒绝写入：本平台无 fcntl，无法取得写入锁")
    lock_path = root / LOCK_NAME
    lh = lock_path.open("a+")
    try:
        fcntl.flock(lh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        lh.close()
        print(f"拒绝写入：写入锁忙碌 {lock_path}；稍后重试", file=sys.stderr)
        raise SystemExit(EXIT_LOCK)
    return lh


def _report_aborted(what: str, exc: WriteAborted) -> int:
    tail = (f"以下文件没能还原：{'、'.join(exc.left)}" if exc.left else "没有写入任何东西")
    print(f"{what}失败：在「{exc.step}」这一步出错（{exc.why}）；{tail}", file=sys.stderr)
    return EXIT_GATE


def preview_close(root: Path, path: Path, decision_id: str, who: str, why: str,
                  ref: str | None, level_override: str | None,
                  regen: bool) -> tuple[int, str]:
    """在账本副本上重算并判定能否结案；不动项目里任何文件。回 (退出码, 拒绝原因)。"""
    original, _ = _read_ledger(path)
    with tempfile.TemporaryDirectory(prefix="ldd-close-") as tmp:
        copy = Path(tmp) / path.name
        copy.write_bytes(original)
        if regen:
            ok, msg = regenerate_projection(root, copy)  # 先把证据重算到最新再判
            if not ok and msg != "skipped":
                return EXIT_EVIDENCE, f"重算投影失败（{msg}）；先修好再结案"
        _, ledger = _read_ledger(copy)
        try:
            close_decision(ledger, decision_id, who, why, ref, level_override)
        except ValueError as exc:
            return EXIT_EVIDENCE, str(exc)
    return 0, ""


def main_done(args: argparse.Namespace, ap: argparse.ArgumentParser) -> int:
    """决策结案：proposed → done。只认证据；放行时追加 decision_close 审计事件。"""
    if not args.id:
        ap.error("done 需要 --id（要结案的决策 id，例如 D-002）")
    if bool(args.ledger) == bool(args.root):
        ap.error("done 需要 --ledger 或 --root（二选一）")
    path = (Path(args.ledger) if args.ledger
            else Path(args.root) / "governance" / "DECISION_LEDGER.json")
    gov, root = path.parent, path.parent.parent
    who, why = args.approved_by.strip(), args.reason.strip()
    if not who or not why:
        print("拒绝结案：缺 --approved-by 或 --reason；结案是人的决定，不能省略批准人与理由",
              file=sys.stderr)
        return 2
    from _model_format import unsigned_warning
    warning = unsigned_warning(root)
    if warning:
        print(warning, file=sys.stderr)
    lh = _acquire(root)
    try:
        rc, refusal = preview_close(root, path, args.id, who, why,
                                    args.approval_ref.strip() or None, args.target_level,
                                    not args.no_regen)
        if rc:
            print(f"拒绝结案：{refusal}", file=sys.stderr)
            return rc
        board = resolve(gov)
        try:
            with all_or_nothing(path, board) as step:  # 判定通过才写；任何一步失败整批还原
                regen_note = "未重算"
                if not args.no_regen:
                    step[0] = "写账本前重算投影"
                    ok, msg = regenerate_projection(root)
                    if not ok and msg != "skipped":
                        raise RuntimeError(msg)
                step[0] = "写账本"
                _, ledger = _read_ledger(path)
                entry, event = close_decision(ledger, args.id, who, why,
                                              args.approval_ref.strip() or None,
                                              args.target_level)
                atomic_write(path, json.dumps(ledger, ensure_ascii=False, indent=2) + "\n")
                if board.is_file():
                    step[0] = "同步看板"
                    sync_board(gov, ledger)
                if not args.no_regen:
                    step[0] = "写账本后重算投影"
                    ok, msg = regenerate_projection(root)
                    if not ok and msg != "skipped":
                        raise RuntimeError(msg)
                    regen_note = "已重算投影" if ok else "方法仓自身请跑 rebuild_all"
        except WriteAborted as exc:
            return _report_aborted("结案", exc)
        result = {"closed": True, "id": entry["id"], "event_ref": event["id"],
                  "projection": regen_note}
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else
              f"已结案 {entry['id']}（事件 {event['id']}；{regen_note}）")
        return 0
    finally:
        fcntl.flock(lh.fileno(), fcntl.LOCK_UN)
        lh.close()


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("action", nargs="?", choices=["done"],
                    help="省略＝立项（写 proposed）；done＝结案（proposed → done，"
                         "只认证据：能力达到决策目标等级才放行）")
    ap.add_argument("--ledger", help="DECISION_LEDGER.json 路径（done 也可用 --root）")
    ap.add_argument("--root", help="done 专用：下游项目根（等价于 <root>/governance/DECISION_LEDGER.json）")
    ap.add_argument("--id", help="done 专用：要结案的决策 id，例如 D-002")
    ap.add_argument("--code", help="next_queue 中的能力编码（能力型决策必填）")
    ap.add_argument("--title",
                    help="决策标题。账本里已有决策是三段式时必须三段式："
                         "「项目短名 · 类型 · 简述」，例如「NOTES · 能力建设 · 实现存储」")
    ap.add_argument("--rationale", help="为什么现在做，引用证据（立项必填）")
    ap.add_argument("--category", default="能力建设")
    ap.add_argument("--scope", help="项目代码；默认取任务卡的 project")
    ap.add_argument("--confidence", default="medium", choices=["high", "medium", "low"])
    ap.add_argument("--target-level", help="立项：结案的证据门槛 L0..L5（缺省取任务卡的下一级，"
                                           "「实现并有单测」用 L3）；done：旧决策没记录目标等级时显式给出")
    ap.add_argument("--release", action="store_true",
                    help="发版型决策：scope 默认 METHOD，落地即 done，"
                         "evidence 用 --evidence 逐条给出")
    ap.add_argument("--evidence", action="append", default=[],
                    help="发版型决策的依据路径（可多次）")
    ap.add_argument("--supersedes", help="被本决策取代的决策 id")
    ap.add_argument("--approved-by", default="", help="批准人（最小 guard；需與 --reason 同時給）")
    ap.add_argument("--reason", default="", help="批准理由／依據")
    ap.add_argument("--approval-ref", default="", help="可選：批准事件引用（item:<n>#<event>）")
    ap.add_argument("--enforce", action="store_true",
                    help="fail-closed：缺批准即拒絕；預設 shadow 只警告")
    ap.add_argument("--no-regen", action="store_true",
                    help="写入后不自动重算投影（下游项目默认自动重算）")
    ap.add_argument("--json", action="store_true", help="輸出 JSON 摘要")
    args = ap.parse_args()
    if args.action == "done":
        return main_done(args, ap)
    if not args.ledger or not args.title or not args.rationale:
        ap.error("立项需要 --ledger、--title、--rationale（结案用：ledger_decide.py done --id D-NNN）")

    path = Path(args.ledger)
    gov, root = path.parent, path.parent.parent
    who, why, ref = approval_fields(args)
    missing = [n for n, v in (("approved_by", who), ("reason", why)) if not v]
    mode = "enforce" if args.enforce else "shadow"
    if missing and args.enforce:
        raise SystemExit(f"拒絕寫入[{mode}]：最小 guard 缺欄位：" + "、".join(missing))

    lh = _acquire(root)
    try:
        _, ledger = _read_ledger(path)
        try:
            if args.release:
                entry = decide_release(
                    ledger, args.title, args.rationale, args.evidence,
                    category=args.category, scope=args.scope or "METHOD",
                    confidence=args.confidence, supersedes=args.supersedes,
                    who=who, why=why, ref=ref)
            else:
                if not args.code:
                    raise SystemExit("拒絕寫入：能力型決策需要 --code")
                entry = decide(ledger, args.code, args.title, args.rationale,
                               args.category, args.scope, args.confidence,
                               args.target_level, who=who, why=why, ref=ref)
        except ValueError as exc:
            raise SystemExit(f"拒絕寫入：{exc}")
        event = ledger["history"]["events"][-1]
        board = resolve(gov)
        try:
            with all_or_nothing(path, board) as step:
                step[0] = "写账本"
                atomic_write(path, json.dumps(ledger, ensure_ascii=False, indent=2) + "\n")
                if board.is_file():
                    step[0] = "同步看板"
                    sync_board(gov, ledger)
        except WriteAborted as exc:
            return _report_aborted("写入决策", exc)
        # 校验全部通过、已确定写入之后才提示 shadow：提示与结果一致。
        if missing:
            print("[GATE][SHADOW] 最小 guard 缺欄位：" + "、".join(missing)
                  + f"；{entry['id']} 已寫入（shadow 模式不阻擋），請補欄位後再升 --enforce",
                  file=sys.stderr)
        # 回填執行覆蓋層：讓 owner_approval／last_event_ref 由單一源重算，不手填。
        if path.resolve() == (GOV / "DECISION_LEDGER.json").resolve():
            subprocess.run([sys.executable, str(Path(__file__).parent / "system_model.py"),
                            "execution", "--apply", "--approved-by", who or "shadow"],
                           capture_output=True, text=True, check=False)
        regen_note = "未重算"
        if not args.no_regen:
            ok, msg = regenerate_projection(root)
            if ok:
                regen_note = "已重算投影"
            elif msg == "skipped":
                regen_note = "方法仓自身请跑 rebuild_all"
            else:
                regen_note = f"重算失敗：{msg}；請手動跑 governance/build_capability_model.py --root ."
        result = {"written": True, "id": entry["id"], "mode": mode,
                  "event_ref": event["id"], "board_synced": bool(board.is_file()),
                  "missing_fields": missing, "projection": regen_note}
        print(json.dumps(result, ensure_ascii=False, indent=2) if args.json else
              f"已寫入 {entry['id']}（{mode}，事件 {event['id']}；{regen_note}）")
        return 0
    finally:
        fcntl.flock(lh.fileno(), fcntl.LOCK_UN)
        lh.close()


if __name__ == "__main__":
    raise SystemExit(main())
