#!/usr/bin/env python3
"""下游项目一键收口：把「实现写完之后」那一长串命令按固定顺序跑完。

在被治理的项目里写完实现与单测之后，要到 L4/L5 并让 verify 全绿，原来要手敲：
跑测试 → 产证 → 生成测试记录 → 同步声明 → 同步测试投影 → 重算 → 校验。顺序靠拼文档。
本命令把它们收成一条，**任何一步失败就停下，并印出下一步该做什么**。

    python3 scripts/ledger_finish.py --root <项目根> --approved-by <人>
    python3 scripts/ledger_finish.py --root <项目根> --approved-by <人> --close-decisions

步骤（顺序固定）：
  1 precheck      项目骨架与 git 检查
  1b append-only  账本只追加：沿 git 历史逐对比对相邻提交，再比对 HEAD 与工作树——既有事件
                  不得改写、转 done 必须追加结案事件、结案只看生成器算出的真实等级、旧决策
                  冻结名单不得再变（防手改的依据在 git，不在账本里）；--base 是被信任的显式起点
  2 stage         暂存（不提交）声明的实现/单测与治理文件；账本只认 git index 里的路径
  3 run_tests     跑单测并产出带源码摘要的测试报告
  4 build         用测试报告重算能力模型（产证）
  5 test-records  生成 L4 测试记录并同步 registry 声明
  6 sync-tests    把测试结果投影写回账本（需批准人）
  7 rebuild       再次重算，让等级与投影同代
  8 verify        verify_ledger --strict（账本内一致性）
  9 decisions     （--close-decisions）证据达标的决策逐条结案；未达标的只提示、不阻断

不提交、不推送；批准人由你给（--approved-by），不代签。退出码：0 全部通过；
1 某一步失败（已印下一步）；2 用法错误。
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
import re
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from _cmdline import method_cmd, quote  # noqa: E402
sys.path.insert(0, str(HERE.parent / "templates"))
from registry_codec import drift_message, registry_drift  # noqa: E402
LEDGER_REL = "governance/DECISION_LEDGER.json"
REGISTRY_REL = "governance/registry.json"
REPORT_REL = "governance/test_report.json"


class Stop(Exception):
    def __init__(self, step: str, why: str, next_step: str):
        super().__init__(why)
        self.step, self.why, self.next_step = step, why, next_step


def _run(cmd: list[str], cwd: Path) -> subprocess.CompletedProcess:
    return subprocess.run([str(c) for c in cmd], cwd=str(cwd),
                          capture_output=True, text=True)


def _tail(proc: subprocess.CompletedProcess, n: int = 8) -> str:
    lines = (proc.stdout + proc.stderr).strip().splitlines()
    return "\n".join("    " + ln for ln in lines[-n:])


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    return _run(["git", *args], root)


def _read_registry(root: Path) -> dict:
    try:
        reg = json.loads((root / REGISTRY_REL).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise Stop("precheck", f"读不到 {REGISTRY_REL}：{exc}",
                   "修好 registry.json（合法 JSON），或用 init_project.py 重新初始化")
    return reg


def _caps(reg: dict) -> list[dict]:
    projects = reg.get("projects") if isinstance(reg.get("projects"), list) else [reg]
    out: list[dict] = []
    for p in projects:
        for m in p.get("modules") or []:
            out.extend(c for c in m.get("caps") or [] if isinstance(c, dict))
    return out


def derive_dirs(reg: dict) -> tuple[str, str]:
    """(测试目录, 源码绑定目录列表)：测试目录取 unit_test_dir 的首段；源码目录取 impl/tests 首段。"""
    project = reg.get("project") or (reg.get("projects") or [{}])[0]
    unit = str(project.get("unit_test_dir") or "tests").strip("/")
    test_dir = unit.split("/")[0] or "tests"
    tops: list[str] = []
    for cap in _caps(reg):
        for p in list(cap.get("impl") or []) + list(cap.get("tests") or []):
            top = str(p).strip("/").split("/")[0]
            if top and "*" not in top and top not in tops and (
                    "/" in str(p).strip("/")):
                tops.append(top)
    if test_dir not in tops:
        tops.append(test_dir)
    return test_dir, ",".join(tops)


def step_precheck(root: Path) -> dict:
    need = ["governance/build_capability_model.py", "governance/verify_ledger.py",
            "governance/run_tests.py", REGISTRY_REL, LEDGER_REL]
    missing = [n for n in need if not (root / n).is_file()]
    if missing:
        raise Stop("precheck", "缺文件：" + "、".join(missing),
                   "先初始化：" + method_cmd("init_project", "--target", root, "--code", "<项目码>",
                                         "--name", "<名称>"))
    if _git(root, "rev-parse", "--is-inside-work-tree").returncode != 0:
        raise Stop("precheck", "项目不在 git 仓库里（账本的路径全集取自 git index）",
                   f"git -C {root} init && git -C {root} add -A")
    why = registry_drift(root, ignore_derived_records=True)  # 手改在任何写入前就拦下
    if why:
        raise Stop("precheck", drift_message(why), "按上面的指令处理后重跑本命令")
    return _read_registry(root)


def step_stage(root: Path, reg: dict) -> str:
    paths = {"governance"}
    project = reg.get("project") or (reg.get("projects") or [{}])[0]
    paths.add(str(project.get("test_record_dir") or "docs/test_records").strip("/"))
    for cap in _caps(reg):
        for p in list(cap.get("impl") or []) + list(cap.get("tests") or []):
            if "*" not in str(p):
                paths.add(str(p).strip("/"))
    test_dir, source_dirs = derive_dirs(reg)
    paths.update(source_dirs.split(","))
    existing = sorted(p for p in paths if p and (root / p).exists())
    proc = _git(root, "add", "--", *existing)
    if proc.returncode != 0:
        raise Stop("stage", "git add 失败：\n" + _tail(proc),
                   "检查 .gitignore 是否把声明的实现/测试路径忽略了，再重跑")
    return f"已暂存（未提交）{len(existing)} 个路径"


def step_run_tests(root: Path, reg: dict, test_dir: str, source_dirs: str) -> str:
    proc = _run([sys.executable, root / "governance" / "run_tests.py",
                 "--dir", test_dir, "--source-dir", source_dirs,
                 "--out", REPORT_REL], root)
    out = proc.stdout + proc.stderr
    if proc.returncode != 0 or "[FAIL]" in out:
        raise Stop("run_tests", "测试没有全部通过（或没发现用例）：\n" + _tail(proc),
                   f"先修红用例：cd {quote(root)} && python3 -m unittest discover -s {quote(test_dir)} -t . ；"
                   "确认 tests/ 下各层目录都有 __init__.py；修好后重跑本命令")
    for ln in out.splitlines():
        if ln.startswith("[WARN]"):
            print(f"[警告] run_tests：{ln[6:].strip()}")
    return (out.strip().splitlines() or [""])[0]


def step_build(root: Path, label: str) -> str:
    proc = _run([sys.executable, root / "governance" / "build_capability_model.py",
                 "--root", ".", "--test-report", REPORT_REL, "--strict-evidence"], root)
    if proc.returncode != 0:
        raise Stop(label, "重算能力模型失败：\n" + _tail(proc),
                   "按上面的 [BLOCK]/[WARN] 提示处理（多为 registry 写法或路径问题），"
                   "再重跑本命令")
    return "能力模型已重算"


def step_records(root: Path) -> str:
    gen = HERE / "gen_test_records.py"
    proc = _run([sys.executable, gen, "--root", root], root)
    if proc.returncode != 0:
        raise Stop("test-records", "生成测试记录失败：\n" + _tail(proc),
                   "按上面的 [错误] 处理；缺测试报告就先跑 run_tests")
    proc = _run([sys.executable, gen, "--root", root, "--update-registry"], root)
    if proc.returncode != 0:
        raise Stop("test-records", "同步 registry 的 test_records 声明失败：\n" + _tail(proc),
                   "修好 governance/registry.json 后重跑本命令")
    proc = _run([sys.executable, gen, "--root", root, "--check"], root)
    if proc.returncode != 0:
        raise Stop("test-records", "记录与声明核对不一致：\n" + _tail(proc),
                   method_cmd("gen_test_records", "--root", root) + " 查看详情")
    _git(root, "add", "--", "governance", "docs")
    return "测试记录已生成，registry 声明已同步"


def step_sync(root: Path, approved_by: str) -> str:
    proc = _run([sys.executable, HERE / "work_panel.py", "--target", root,
                 "sync-tests", "--apply", "--approved-by", approved_by], root)
    if proc.returncode != 0:
        raise Stop("sync-tests", "同步测试结果失败：\n" + _tail(proc),
                   "按上面的错误处理；需要 governance/test_report.json 与批准人")
    return "测试结果投影已同步"


def step_append_only(root: Path, base: str) -> str:
    """账本只追加：已提交的账本（或 --base）对工作树；防手改的依据在 git 里，不在账本里。"""
    cmd = [sys.executable, HERE / "ledger_append_only.py", "--root", root]
    if base:  # 显式起点是被信任的输入；缺省沿整段 git 历史逐对比对
        cmd += ["--base", base]
    proc = _run(cmd, root)
    if proc.returncode != 0:
        raise Stop("append-only", "账本不是只追加：\n" + _tail(proc, 12),
                   "事件只能追加、不得改写；条目转 done 必须经 ledger_decide.py done，结案只看生成器"
                   "算出的真实等级。旧账本还没冻结旧决策名单的，先 "
                   + method_cmd("ledger_append_only", "freeze", "--root", root) + " 并提交。"
                   f"用 git -C {root} log -p -- governance/DECISION_LEDGER.json 看哪一版改了什么，"
                   "还原后重跑本命令")
    out = (proc.stdout.strip().splitlines() or [""])[0]
    return out.replace("[PASS] ", "").replace("[SKIP] ", "跳过：")


def step_verify(root: Path) -> str:
    proc = _run([sys.executable, root / "governance" / "verify_ledger.py",
                 "--root", ".", "--strict"], root)
    fails = [ln for ln in proc.stdout.splitlines() if ln.startswith("[FAIL]")]
    if proc.returncode != 0 or fails:
        raise Stop("verify", "校验未通过：\n" + "\n".join("    " + f for f in fails or [""]),
                   "按失败项修复（见 skills/ledger-verify 的修复表）；"
                   "若提示投影不同步，再跑一次本命令")
    tail = [ln for ln in proc.stdout.splitlines() if "检查通过" in ln]
    return tail[-1] if tail else "校验通过"


def open_decisions(root: Path) -> list[dict]:
    try:
        led = json.loads((root / LEDGER_REL).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return [e for e in led.get("entries") or []
            if e.get("status") in ("proposed", "decided") and e.get("target_level")]


def legacy_open_decisions(root: Path) -> list[dict]:
    """没有目标等级的未结决策（旧版本写入）：--close-decisions 不会自动结案，要点名。"""
    try:
        led = json.loads((root / LEDGER_REL).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    return [e for e in led.get("entries") or []
            if e.get("status") in ("proposed", "decided") and not e.get("target_level")
            and (e.get("evidence") or [""])[0] not in ("", None)]


def step_decisions(root: Path, approved_by: str, close: bool) -> list[str]:
    notes: list[str] = []
    for e in open_decisions(root):
        if not close:
            notes.append(f"{e['id']} 待结案："
                         + method_cmd("ledger_decide", "done", "--root", root, "--id", e["id"],
                                      "--approved-by", approved_by, "--reason", "<依据>"))
            continue
        proc = _run([sys.executable, HERE / "ledger_decide.py", "done", "--root", root,
                     "--id", e["id"], "--approved-by", approved_by,
                     "--reason", "ledger_finish 收口：证据已达决策目标等级"], root)
        msg = (proc.stdout + proc.stderr).strip().splitlines()
        notes.append((f"{e['id']} 已结案" if proc.returncode == 0
                      else f"{e['id']} 未结案：{msg[-1] if msg else ''}"))
    for e in legacy_open_decisions(root):
        notes.append(
            f"{e['id']} 没有目标等级（旧决策），--close-decisions 不会自动结案；"
            "确认后手动给等级结案："
            + method_cmd("ledger_decide", "done", "--root", root, "--id", e["id"],
                         "--target-level", "L3", "--approved-by", approved_by, "--reason", "<依据>")
            + "（等级按它实际要达到的填）")
    return notes


def level_summary(root: Path) -> str:
    try:
        led = json.loads((root / LEDGER_REL).read_text(encoding="utf-8"))
        caps = [c for p in led["capability_model"]["projects"]
                for m in p["modules"] for c in m["caps"]]
    except (OSError, KeyError, json.JSONDecodeError):
        return ""
    dist: dict[str, int] = {}
    for c in caps:
        dist[f"L{c.get('level', 0)}"] = dist.get(f"L{c.get('level', 0)}", 0) + 1
    verified = sum(1 for c in caps if c.get("evidence_tier") == "verified")
    return (f"{len(caps)} 个能力点 · 等级 "
            + " ".join(f"{k}×{v}" for k, v in sorted(dist.items()))
            + f" · verified {verified}/{len(caps)}")


def finish(root: Path, approved_by: str, close_decisions: bool,
           test_dir: str | None, source_dirs: str | None, base: str = "") -> tuple[int, list[dict]]:
    steps: list[dict] = []

    def ok(name: str, detail: str) -> None:
        steps.append({"step": name, "ok": True, "detail": detail})
        print(f"[OK] {name}：{detail}")

    try:
        reg = step_precheck(root)
        ok("precheck", "骨架与 git 就绪")
        from _model_format import unsigned_warning
        warning = unsigned_warning(root)
        if warning:
            print(warning)
        ok("append-only", step_append_only(root, base))  # 先于任何写入：手改在重算前就拦下
        derived_test, derived_src = derive_dirs(reg)
        test_dir, source_dirs = test_dir or derived_test, source_dirs or derived_src
        ok("stage", step_stage(root, reg))
        ok("run_tests", step_run_tests(root, reg, test_dir, source_dirs))
        ok("build", step_build(root, "build"))
        ok("test-records", step_records(root))
        ok("sync-tests", step_sync(root, approved_by))
        ok("rebuild", step_build(root, "rebuild"))
        ok("verify", step_verify(root))
        notes = step_decisions(root, approved_by, close_decisions)
        if close_decisions and any("已结案" in n for n in notes):
            # 结案会重算投影，再校验一次，保证收口后仍然全绿。
            ok("verify", step_verify(root))
        for n in notes:
            print(f"[提示] {n}")
        summary = level_summary(root)
        if summary:
            print(f"[完成] {summary}")
        print("[下一步] 生成物（账本、看板、测试报告与记录）有变化属正常，请提交，提交之后下一次"
              f"只追加检查才有新的比对基线：git -C {quote(root)} add -A && "
              f"git -C {quote(root)} commit -m '<说明>'")
        return 0, steps
    except Stop as stop:
        steps.append({"step": stop.step, "ok": False, "detail": stop.why})
        print(f"[FAIL] {stop.step}：{stop.why}")
        print(f"[下一步] {stop.next_step}")
        return 1, steps


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", "--target", dest="root", required=True, help="下游项目根目录")
    ap.add_argument("--approved-by", default="", help="批准人（必填；同步测试投影与结案都要人批准）")
    ap.add_argument("--close-decisions", action="store_true",
                    help="校验通过后，把证据达标的决策逐条结案（未达标的只提示）")
    ap.add_argument("--test-dir", help="测试目录（缺省取 registry 的 unit_test_dir 首段）")
    ap.add_argument("--source-dir", help="逗号分隔的源码绑定目录（缺省取 registry 的 impl/tests 首段）")
    ap.add_argument("--base", default="", help="显式起点（被信任的输入，慎用；缺省沿整段 git 历史比对）")
    ap.add_argument("--json", action="store_true", help="结尾输出 JSON 摘要")
    args = ap.parse_args(argv)
    root = Path(args.root).expanduser().resolve()
    if not root.is_dir():
        print(f"项目目录不存在：{root}；先 mkdir 或用 init_project.py 初始化", file=sys.stderr)
        return 2
    if not args.approved_by.strip():
        print("缺 --approved-by：同步测试投影需要人批准（批准人不得是执行的 Agent）",
              file=sys.stderr)
        return 2
    code, steps = finish(root, args.approved_by.strip(), args.close_decisions,
                         args.test_dir, args.source_dir, args.base)
    if args.json:
        print(json.dumps({"schema": "ledger-finish/1", "ok": code == 0, "steps": steps},
                         ensure_ascii=False, indent=2))
    return code


if __name__ == "__main__":
    raise SystemExit(main())
