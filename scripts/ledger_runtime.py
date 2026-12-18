#!/usr/bin/env python3
"""L5 运行证据：在真实环境实际运行一次能力，留下与实现版本绑定的记录。

L5（生产闭环）不再等于「有 governance 目录 + governance_gate 开关」。它要求一份**独立的
运行证据**：命令、起止时间、环境指纹、退出码与结果、输出摘要（可选产物路径与摘要），
并绑定该能力实现文件的版本摘要（source digest）。这份证据不能是 L3/L4 已经用过的测试
运行（unittest / pytest / run_tests / check.sh 一律拒收）。实现一变，摘要不再相符，
生成器下一次重算就把该能力降回 L4——必须重新运行、重新记录。

**人签核**：``--approved-by`` 与 ``--reason`` 必填，记录里写入签核人与理由。签核人要确认这个命令
确实在真实环境里执行了该能力——这是真正的把关。「测试类命令拒收」的正则只防误用（把测试命令
当运行命令），不是安全检查，换个写法就能绕过。蓄意手写这份 JSON 不在工具防范范围内，交给
git 审查与 CI。输出只留摘要（``output_summary``），不保存也不宣称输出哈希。

补证据只有这一个受支持的写入口，不要手改 ``<治理目录>/runtime/<能力码>.json``。

用法：
    python3 scripts/ledger_runtime.py record --root P --code NOTES.CORE.STORE.01 \\
        --run "python3 -m notes.cli --file /tmp/n.json list" --approved-by <人> --reason <理由> \\
        [--artifact out/report.txt] [--timeout 300] [--no-regen]
    python3 scripts/ledger_runtime.py status --root P [--json]

``record`` 会先在项目根真实执行 ``--run``（不经 shell，用 ``shlex.split`` 切词），把结果追加进记录文件
（失败的运行也如实记录，但不授予 L5），再 ``git add`` 记录文件并重算投影。
退出码：0 记录成功且命令通过；1 命令失败（已如实记录）；2 用法错误或被拒收。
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
import hashlib
import json
import platform
import shlex
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "templates"))
sys.path.insert(0, str(HERE))
from build_capability_model import (RepoScope, glob_files, impl_source_digest,  # noqa: E402
                                    judge_runtime_evidence)
from ledger_io import regenerate_projection  # noqa: E402
from registry_codec import (RUNTIME_SCHEMA, TEST_RUN_RE, cap_code, iter_caps,  # noqa: E402
                            normalize_projects, runtime_record_rel, validate_runtime_record)


def _find_cap(root: Path, code: str) -> tuple[dict, dict, dict]:
    """返回 (项目配置, registry 里的 cap 原始声明, 含 impl 的条目)。"""
    registry = json.loads((root / "governance" / "registry.json").read_text(encoding="utf-8"))
    known: list[str] = []
    for project in normalize_projects(registry):
        for module in project["modules"]:
            mcode = str(module.get("code", "CORE") or "CORE").strip().upper()
            for idx, raw in enumerate(module.get("caps") or [], 1):
                if not isinstance(raw, dict):
                    continue
                domain = str(raw.get("domain", "ITEM") or "ITEM").strip().upper()
                this = cap_code(project["code"], mcode, domain, idx, raw.get("code"))
                known.append(this)
                if this == code:
                    return project, raw, {"code": this, "impl": [str(x) for x in raw.get("impl") or []]}
    raise ValueError(f"registry 里没有能力 {code}；现有：{'、'.join(known) or '（还没有能力点）'}")


def _env_fingerprint() -> dict:
    return {"python": platform.python_version(), "platform": platform.platform(),
            "machine": platform.machine()}


def record(root: Path, code: str, command: str, approved_by: str, reason: str = "", *,
           artifact: str | None = None, timeout: int = 300, regen: bool = True) -> dict:
    root = Path(root).resolve()
    if not approved_by.strip():
        raise ValueError("记录运行证据必须有 --approved-by（人批准；批准人不得是执行的 Agent）")
    if not reason.strip():
        raise ValueError("记录运行证据必须有 --reason（签核人确认该命令确实执行了该能力的依据）")
    if not command.strip():
        raise ValueError("--run 不能为空")
    project, raw_cap, cap = _find_cap(root, code)
    tests = [str(t) for t in (raw_cap.get("tests") or [])]
    if TEST_RUN_RE.search(command) or any(t in command for t in tests):
        raise ValueError("该命令是测试运行，属于 L3/L4 证据，不能当运行证据；"
                         "请运行能力本身（例如调用它的入口命令）")
    proj_root = (root / project["root"]).resolve()
    scope = RepoScope(root)
    digest = impl_source_digest(root, proj_root, cap["impl"], scope)
    if not glob_files(proj_root, cap["impl"], scope):
        raise ValueError(f"{code} 在 git 里没有任何实现文件（impl={cap['impl']}），无从绑定版本")

    art = None
    started = datetime.now(timezone.utc).astimezone()
    t0 = time.monotonic()
    try:
        proc = subprocess.run(shlex.split(command), cwd=str(proj_root), capture_output=True,
                              text=True, timeout=timeout)
        code_, out = proc.returncode, (proc.stdout + proc.stderr)
    except FileNotFoundError as exc:
        code_, out = 127, f"命令找不到：{exc}"
    except subprocess.TimeoutExpired:
        code_, out = 124, f"超时（{timeout}s）"
    finished = datetime.now(timezone.utc).astimezone()
    if artifact:
        ap = proj_root / artifact
        if not ap.is_file():
            raise ValueError(f"产物不存在：{artifact}（命令跑完后应已生成）")
        art = {"path": artifact, "sha256": hashlib.sha256(ap.read_bytes()).hexdigest()}

    run = {
        "command": command,
        "started_at": started.isoformat(timespec="seconds"),
        "finished_at": finished.isoformat(timespec="seconds"),
        "duration_seconds": round(time.monotonic() - t0, 2),
        "exit_code": code_,
        "result": "pass" if code_ == 0 else "fail",
        "env": _env_fingerprint(),
        "source_digest": digest,
        "output_summary": out.strip()[-800:],
        "artifact": art,
        "approved_by": approved_by.strip(),
        "reason": reason.strip(),
    }
    rel = runtime_record_rel(project.get("governance_dir", "governance"), code)
    path = proj_root / rel
    existing = {"schema": RUNTIME_SCHEMA, "code": code, "runs": []}
    if path.is_file():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise ValueError(f"已有记录 {rel} 不是合法 JSON（{exc}）；请从 git 还原后再记录")
        probs = validate_runtime_record(existing, code, tests)
        if probs:
            raise ValueError(f"已有记录 {rel} 不合格（{probs[0]}）；请从 git 还原后再记录")
    existing["runs"].append(run)
    probs = validate_runtime_record(existing, code, tests)
    if probs:
        raise ValueError("新记录不合格：" + "；".join(probs[:3]))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(existing, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(root), "add", "--", rel], capture_output=True, text=True)
    note = "未重算"
    if regen:
        ok, msg = regenerate_projection(root)
        note = "已重算投影" if ok else (
            "方法仓自身请跑 rebuild_all" if msg == "skipped" else f"重算失败：{msg}")
    return {"code": code, "record": rel, "result": run["result"], "exit_code": code_,
            "source_digest": digest, "projection": note}


def status(root: Path) -> list[dict]:
    root = Path(root).resolve()
    registry = json.loads((root / "governance" / "registry.json").read_text(encoding="utf-8"))
    projects = {p["code"]: p for p in normalize_projects(registry)}
    scope = RepoScope(root)
    rows = []
    for c in iter_caps(registry):
        project = projects[c["project_code"]]
        proj_root = (root / project["root"]).resolve()
        hit, gap = judge_runtime_evidence(
            root, proj_root, project.get("governance_dir", "governance"), c["code"],
            c["impl"], [], scope)
        rows.append({"code": c["code"], "gate": bool(project.get("governance_gate")),
                     "runtime_evidence": "ok" if hit else "missing", "gap": gap})
    return rows


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="command")
    r = sub.add_parser("record", help="运行并记录一次运行证据")
    r.add_argument("--root", required=True, help="下游项目根")
    r.add_argument("--code", required=True, help="能力码")
    r.add_argument("--run", required=True, help="在项目根执行的命令（不经 shell）；不能是测试运行")
    r.add_argument("--approved-by", required=True, help="签核人（必填）：确认命令确实执行了该能力")
    r.add_argument("--reason", required=True, help="签核理由（必填）")
    r.add_argument("--artifact", help="可选：命令产出的文件（相对项目根），记录其 sha256")
    r.add_argument("--timeout", type=int, default=300)
    r.add_argument("--no-regen", action="store_true", help="不自动重算投影")
    s = sub.add_parser("status", help="列出每个能力的运行证据状态")
    s.add_argument("--root", required=True)
    s.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    if args.command not in ("record", "status"):
        ap.print_usage(sys.stderr)
        return 2
    try:
        if args.command == "record":
            res = record(Path(args.root), args.code, args.run, args.approved_by, args.reason,
                         artifact=args.artifact, timeout=args.timeout, regen=not args.no_regen)
            print(f"已记录 {res['code']} 的运行证据（{res['result']}，exit {res['exit_code']}，"
                  f"版本 {res['source_digest']}；{res['projection']}）→ {res['record']}")
            return 0 if res["result"] == "pass" else 1
        rows = status(Path(args.root))
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(f"[拒绝] {exc}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(rows, ensure_ascii=False, indent=2))
    else:
        for row in rows:
            print(f"{row['code']}  门禁{'开' if row['gate'] else '关'}  运行证据 "
                  f"{row['runtime_evidence']}" + (f"（{row['gap']}）" if row["gap"] else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
