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
     新追加的签字事件（model_sign）字段必须齐全，定版版本号必须大于此前所有定版；
     合并提交不得丢掉任一父提交的签字；
  6. 旧决策冻结名单 ``governance/LEGACY_DECISIONS.json``：一经提交不得再变（不得增、删、改），
     只有名单上的旧条目能免除来历要求。名单首次出现时，里面的 id 必须是上一版账本里已有的条目。

范围：默认从**冻结名单首次提交**起（该版是信任锚点，需分支保护/评审把关），没有名单则从账本
第一次出现的那一版起；起点那一版也要过第 4、5 条（没有名单就按空名单算）。
账本删掉再加回不算第一次出现：和历史上最后一版账本（连同那一版的冻结名单）比。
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
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "templates"))
sys.path.insert(0, str(HERE))
from _cmdline import method_cmd  # noqa: E402
from _model_sign import SIGN, shape_problems  # noqa: E402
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

    top = 0  # 已见过的最大定版版本号
    for i, ev in enumerate(new_events):
        if ev.get("type") != SIGN:
            continue
        ch = ev.get("changes") or {}
        version = ch.get("version") if ch.get("target") == "blueprint" else None
        if i >= len(old_events):
            bad = shape_problems(ch)
            if type(version) is int and version <= top:
                bad.append(f"version（须大于 {top}）")
            if bad:
                problems.append(f"签字事件 {ev.get('id') or ev.get('seq')} 字段缺失或不对："
                                f"{'、'.join(bad)}")
        if type(version) is int:
            top = max(top, version)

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


def _semantic_key(ev: dict) -> tuple | None:
    """决策事件的语义键：合并时对方分支的决策可能被正规工具重写、换了 id/seq，语义不变。"""
    ch = ev.get("changes") or {}
    if ev.get("type") == SIGN:
        return ("sign", ch.get("target"), ch.get("digest"), ch.get("approved_by"),
                ch.get("approval_ref"))
    if ev.get("type") == "decision_write":
        return ("write", ch.get("code"), ch.get("target_level"), bool(ch.get("release")))
    if ev.get("type") == "decision_close":
        return ("close", ch.get("code"))
    return None


def _decision_keys(ledger: dict | None, skip: int) -> dict:
    out: dict = {}
    for ev in ((ledger or {}).get("history") or {}).get("events", [])[skip:]:
        k = _semantic_key(ev)
        if k is not None:
            out[k] = out.get(k, 0) + 1
    return out


def compare_merge(base: dict | None, parents: list[dict | None], new: dict,
                  base_freeze: str | None, new_freeze: str | None, *, label: str = "") -> list[str]:
    """合并提交的判定：对合并基线（merge-base）做三方比较。

    取舍（二选一，选三方判定）：「对每个父提交都满足只追加」对正规合并必然误报——两条分支各自在
    同一位置追加了事件，合并结果不可能同时是两边的尾端延伸。所以：
      1. 合并基线的既有事件在结果里逐字不变（compare(base → 结果)：既有事件不得改写、条目不得
         删除、转 done 要有结案事件、每一版过真实等级判定）；
      2. 每个父提交相对基线新增的决策事件（立项、结案）必须在结果里仍然存在——用语义键
         （类型、能力码、目标等级）对账，容许正规工具解冲突时重写 id/seq。丢掉一条分支的决策判红。
    """
    problems = compare(base, new, base_freeze, new_freeze, label=label)
    base_n = len(((base or {}).get("history") or {}).get("events") or [])
    have = _decision_keys(new, base_n)
    for i, parent in enumerate(parents, 1):
        for key, n in _decision_keys(parent, base_n).items():
            if have.get(key, 0) < n:
                problems.append(f"{label}：合并丢掉了第 {i} 个父提交新增的决策／签字事件 {key}")
    return problems


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)


def _show(root: Path, rev: str, rel: str) -> str | None:
    proc = _git(root, "show", f"{rev}:./{rel}")  # ./＝相对项目目录；不加则相对仓库根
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

    note = ""
    shallow = False
    problems: list[str] = []
    cache: dict[tuple[str, str], str | None] = {}

    def texts(rev: str) -> tuple[str | None, str | None]:
        out = []
        for rel in (ledger_rel, freeze_rel):
            key = (rev, rel)
            if key not in cache:
                cache[key] = _show(root, rev, rel)
            out.append(cache[key])
        return out[0], out[1]

    def previous(rev: str) -> tuple[str | None, str | None]:
        """账本在 rev 及其祖先里最后一次存在的那一版；从没有过则 (None, None)。"""
        hits = _git(root, "log", "--topo-order", "--full-history", "-m", "--diff-filter=d",
                    "--format=%H", rev, "--", ledger_rel).stdout.split()
        return texts(hits[0]) if hits else (None, None)

    def parsed(text: str | None, label: str):
        try:
            return _load(text)
        except json.JSONDecodeError:
            problems.append(f"{label}：账本不是合法 JSON")
            return None

    if base:
        if _git(root, "rev-parse", "--verify", "-q", f"{base}^{{commit}}").returncode != 0:
            return {"status": "error", "problems": [f"--base {base!r} 不是本仓的提交"], "note": ""}
        bl, bf = texts(base)
        old = parsed(bl, f"--base {base[:10]}")
        if old is not None:  # 起点那一版也要过检查（第一次出现的版本同样要过真实等级与来历）
            problems.extend(compare(None, old, None, bf, label=f"--base {base[:10]}"))
        problems.extend(compare(old, work, bf, work_freeze, label="工作树"))
        note = f"--base {base[:10]}（被信任的起点）"
    else:
        shallow = _git(root, "rev-parse", "--is-shallow-repository").stdout.strip() == "true"
        head_ok = _git(root, "rev-parse", "--verify", "-q", "HEAD").returncode == 0
        steps = 0
        if head_ok:
            anchor = ""
            added = _git(root, "log", "--reverse", "--diff-filter=A", "--format=%H", "--",
                         freeze_rel).stdout.split()
            if added:  # 从冻结名单首次提交起；那一版是信任锚点
                anchor = added[0]
            rows = _git(root, "rev-list", "--reverse", "--topo-order", "--parents",
                        "HEAD").stdout.splitlines()
            if anchor:  # 只要锚点及其后代
                keep = set(_git(root, "rev-list", "--ancestry-path", f"{anchor}..HEAD").stdout.split())
                keep.add(anchor)
                rows = [r for r in rows if r.split()[0] in keep]
            if work_freeze is not None and not added:
                # 名单刚创建、还没提交：以 HEAD 的账本为基线（不对它自己做检查），
                # 只检查 HEAD → 工作树这一步（名单里的 id 必须是 HEAD 账本里已有的条目）。
                rows = []
            for row in rows:
                parts = row.split()
                c, parents = parts[0], parts[1:]
                if anchor and c == anchor and any(texts(p)[0] is not None for p in parents):
                    parents = []  # 信任锚点按「第一次出现」对待：这一版自身也要过检查
                cur_l, cur_f = texts(c)
                par = [texts(p) for p in parents]
                if cur_l is None:
                    continue
                if parents and all((cur_l, cur_f) == t for t in par):
                    continue  # 与所有父提交相同：没改账本
                cur = parsed(cur_l, c[:10])
                if cur is None:
                    continue
                steps += 1
                if parents and all(t[0] is None for t in par):  # 删掉再加回：比历史上最后一版
                    par = [previous(p) for p in parents]
                have = [(parsed(t[0], p[:10]), t[1]) for p, t in zip(parents, par) if t[0] is not None]
                if len(parents) >= 2 and have:
                    mb = _git(root, "merge-base", "--octopus", *parents).stdout.split()
                    bl, bf = texts(mb[0]) if mb else (None, None)
                    problems.extend(compare_merge(parsed(bl, "merge-base") if bl else None,
                                                  [h[0] for h in have], cur, bf, cur_f,
                                                  label=f"合并 {c[:10]}"))
                elif have:
                    problems.extend(compare(have[0][0], cur, have[0][1], cur_f, label=c[:10]))
                else:  # 账本第一次出现（或冻结锚点）：从空开始，这一版自己要过检查
                    problems.extend(compare(None, cur, None, cur_f, label=c[:10]))
            head_l, head_f = texts("HEAD")
            if (head_l, head_f) != (work_ledger_text, work_freeze) and head_l is not None:
                hp = parsed(head_l, "HEAD")
                if hp is not None:
                    problems.extend(compare(hp, work, head_f, work_freeze, label="工作树"))
                steps += 1
            elif head_l is None:
                last_l, last_f = previous("HEAD")
                problems.extend(compare(parsed(last_l, "删除前"), work, last_f, work_freeze,
                                        label="工作树"))
                steps += 1
        else:
            problems.extend(compare(None, work, None, work_freeze, label="工作树"))
            steps = 1
        note = f"git 历史 {steps} 个版本" if steps else "账本还没有提交过"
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
    titles = {e["id"]: (e.get("title"), e.get("status")) for e in ledger.get("entries") or []
              if isinstance(e, dict)}
    return {"path": str(fpath), "ids": ids,
            "taken": [{"id": i, "title": titles.get(i, ("", ""))[0],
                       "status": titles.get(i, ("", ""))[1]} for i in ids]}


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
        print(f"已冻结 {len(res['ids'])} 条旧决策 → {res['path']}")
        for row in res["taken"]:
            print(f"  - {row['id']} [{row['status']}] {row['title']}")
        print("请人工核对：上面每一条确实都是引入本工具之前就有的旧决策，而不是别的写入路径刚加进来的；"
              "名单一经提交不得再改，之后名单外没有来历的新条目一律判红。\n"
              "确认后把它和账本一起提交。")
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
            print("  提示：旧账本先冻结名单再提交——"
                  + method_cmd("ledger_append_only", "freeze", "--root", root))
    return 1 if result["status"] in ("fail", "error") else 0


if __name__ == "__main__":
    raise SystemExit(main())
