"""统一 CLI 的第二层：只读清单驱动的薄分发器。

事实源边界
----------
唯一事实源是仓库根的 ``cli_manifest.json``，它由
``scripts/gen_cli_manifest.py`` 从 ``scripts/*.py`` + ``governance/*.py`` 的 AST 派生。
本模块只做三件事，绝不重写任何治理逻辑：

  1. ``ledger --list [--json]``：列出清单；``--json`` 原样输出清单文件字节；
  2. ``ledger <command> [args...]``：把参数交给清单登记的子脚本（只有相对的 --root 会按
     调用者目录转成绝对路径，其余原样）；
  3. 子进程的退出码原样返回，不重映射、不吞输出。

因此本包只允许标准库 + subprocess，不 import 任何领域模块
（verify_ledger / build_capability_model / ledger_io / doc_lifecycle 等）。
命令名、脚本路径、是否支持 --json、是否写盘全部来自清单，不在本文件再抄一份。
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_NAME = "cli_manifest.json"
SCHEMA = "cli-manifest/1"

# 仅用于 --help 文案；实际解析刻意手写，避免 argparse 吞掉子命令的 --json。
# v2.36.0：首次使用者只需知道三条元命令；详细黄页见生成的单页指南。
_HELP_EPILOG = (
    "第一次用？三步：\n"
    "  ./ledger --list                 看全部登记命令（按场景分组）\n"
    "  ./ledger <command> --help       看某条命令的全部参数\n"
    "  打开 verification/generated/CLI_GUIDE.html  看单页上手指南（从清单派生）\n"
    "子命令参数原样透传（含 --json）；只有 `ledger --list --json` 的 --json 属于本命令。"
)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="ledger",
        description="ledger-driven-dev 统一 CLI：清单驱动，只分发不做判断",
        epilog=_HELP_EPILOG,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--list", action="store_true", help="列出清单登记的命令")
    ap.add_argument("--json", action="store_true", help="与 --list 合用时输出原始清单 JSON")
    ap.add_argument("command", nargs="?", help="清单中的命令名")
    ap.add_argument("args", nargs=argparse.REMAINDER, help="透传给子命令的参数")
    return ap


def load_manifest(root: Path | None = None) -> dict:
    """只读加载清单；schema 不符即 fail-closed。"""
    base = root or ROOT
    try:
        data = json.loads((base / MANIFEST_NAME).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"无法读取 CLI 清单：{exc}") from exc
    if data.get("schema") != SCHEMA:
        raise RuntimeError(f"CLI 清单 schema 不受支持：{data.get('schema')!r}")
    if not isinstance(data.get("commands"), list):
        raise RuntimeError("CLI 清单缺少 commands 数组")
    return data


def _manifest_text(root: Path | None = None) -> str:
    """--list --json 直接吐清单文件字节，保证与门禁比对逐字节一致。"""
    base = root or ROOT
    try:
        return (base / MANIFEST_NAME).read_text(encoding="utf-8")
    except OSError as exc:
        raise RuntimeError(f"无法读取 CLI 清单：{exc}") from exc


def _print_human(data: dict) -> None:
    """按场景分组列命令；分组映射与 HTML 指南共用 ledger_cli/guide_groups.py。"""
    from .guide_groups import grouped, validate  # 延迟导入：保持静态门只认自身包

    rows = data["commands"]
    names = [r["command"] for r in rows]
    errors = validate(names)
    if errors:
        # 分组映射落后于清单时 fail-closed，不静默把命令藏起来。
        print(f"ledger: 命令分组不完整：{'；'.join(errors)}", file=sys.stderr)
        raise SystemExit(1)
    by_name = {r["command"]: r for r in rows}
    print(f"ledger：{len(rows)} 条登记命令（来源：cli_manifest.json）\n")
    width = max((len(n) for n in names), default=8)
    for group, commands in grouped(names):
        if not commands:
            continue
        print(f"[{group}]")
        for name in commands:
            r = by_name[name]
            marks = ["json" if r.get("supports_json") else "no-json",
                     "writes" if r.get("writes") else "readonly"]
            if r.get("tier") == "deployed":
                marks.append("deployed")
            tag = "/".join(marks)
            print(f"  {name:<{width}}  {r['source']:<10}  {tag:<20}  {r.get('summary', '')}")
        print()
    print("用法：ledger <command> [args...]；ledger <command> --help 看子命令用法。")


def _is_new_enough(path: str) -> bool:
    try:
        out = subprocess.run([path, "-c", "import sys;print(sys.version_info >= (3, 10))"],
                             capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return False
    return out.returncode == 0 and out.stdout.strip() == "True"


def newer_pythons(path_env: str) -> list[str]:
    """PATH 上所有 python3.X（X ≥ 10）的绝对路径，版本从高到低。"""
    found: dict[int, str] = {}
    for d in path_env.split(os.pathsep):
        try:
            names = os.listdir(d)
        except OSError:
            continue
        for name in names:
            minor = name[8:]
            full = os.path.join(d, name)
            if (name.startswith("python3.") and minor.isdigit() and int(minor) >= 10
                    and os.access(full, os.X_OK)):
                found.setdefault(int(minor), full)
    return [found[k] for k in sorted(found, reverse=True)]


def preferred_pythons(path_env: str) -> list[str]:
    """候选顺序：先 3.13 → 3.10，都没有才往更高版本（升序）找；和 select_python.sh 一致。"""
    by_minor = {int(os.path.basename(p)[8:]): p for p in newer_pythons(path_env)}
    order = [13, 12, 11, 10] + sorted(k for k in by_minor if k > 13)
    return [by_minor[k] for k in order if k in by_minor]


def pick_interpreter(environ, version_info, current: str, path_env: str):
    """子命令用哪个解释器：返回 (解释器路径, 错误文案)。

    顺序：设了 PYTHON 就只认它（找不到或版本不够是错误）；没设时，当前解释器够新就用当前的，
    不够新才在 PATH 上先找 3.13→3.10、再找更高版本。
    """
    want = (environ.get("PYTHON") or "").strip()
    if want:
        path = shutil.which(want) or (want if os.path.isfile(want) else "")
        if path and _is_new_enough(path):
            return path, ""
        return "", f"PYTHON={want} 不存在或版本低于 3.10"
    if tuple(version_info[:2]) >= (3, 10):
        return current, ""
    for cand in preferred_pythons(path_env):
        if _is_new_enough(cand):
            return cand, ""
    return "", (f"需要 Python ≥ 3.10，当前 {version_info[0]}.{version_info[1]}，PATH 上也找不到 "
                "python3.X（X ≥ 10）；请安装或用 PYTHON=<解释器路径> 指定")


def _fail(message: str) -> int:
    print(f"ledger: {message}", file=sys.stderr)
    return 2


def absolutize_root(args: list[str]) -> list[str]:
    """子脚本固定在本仓目录里跑：相对的 --root 要先按调用者的目录转成绝对路径。

    只认名字恰好是 --root 的选项（含 --root=X）；"--" 之后原样保留。空字符串抛 ValueError：
    多半是变量没设，放行会查到（或写到）本仓自己。
    """
    out, pending, literal = [], False, False
    for arg in args:
        if not literal:
            if (pending and not arg) or arg == "--root=":
                raise ValueError("--root 不能是空字串")
            if pending and not arg.startswith("-"):
                arg = str(Path.cwd() / arg)
            elif arg.startswith("--root="):
                arg = "--root=" + str(Path.cwd() / arg[len("--root="):])
        pending = not literal and arg == "--root"
        literal = literal or arg == "--"
        out.append(arg)
    return out


def main(argv: list[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    parser = build_parser()

    if not args or args[0] in ("-h", "--help"):
        parser.print_help()
        return 0

    if args[0] == "--list":
        rest = args[1:]
        extra = [x for x in rest if x != "--json"]
        if extra:
            return _fail(f"--list 只接受 --json，多余参数：{' '.join(extra)}")
        try:
            data = load_manifest()
        except RuntimeError as exc:
            return _fail(str(exc))
        if "--json" in rest:
            try:
                sys.stdout.write(_manifest_text())
            except RuntimeError as exc:
                return _fail(str(exc))
        else:
            _print_human(data)
        return 0

    if args[0].startswith("-"):
        return _fail(f"未知选项 {args[0]}；顶层只支持 --list / --json / --help")

    command, child_args = args[0], args[1:]
    try:
        data = load_manifest()
    except RuntimeError as exc:
        return _fail(str(exc))

    rows = {r["command"]: r for r in data["commands"]}
    row = rows.get(command)
    if row is None:
        # v2.36.0：治理副本带 governance_ 前缀，新人常敲裸名。
        # 只在「唯一后缀匹配」时提示，避免给出第二份命令表或错误建议。
        candidates = [n for n in rows if n.endswith("_" + command)]
        hint = "；用 ledger --list 查看登记命令"
        if len(candidates) == 1:
            hint = f"；是否指 {candidates[0]!r}？（治理副本带 governance_ 前缀）"
        return _fail(f"未知命令 {command!r}{hint}")

    script = ROOT / row["script"]
    if not script.is_file():
        return _fail(f"清单登记脚本不存在：{row['script']}")

    try:
        child_args = absolutize_root(child_args)
    except ValueError as exc:
        return _fail(str(exc))

    interpreter, error = pick_interpreter(os.environ, sys.version_info, sys.executable,
                                          os.environ.get("PATH", ""))
    if error:
        return _fail(error)
    try:
        completed = subprocess.run([interpreter, str(script), *child_args], cwd=str(ROOT))
    except OSError as exc:
        return _fail(f"启动 {row['script']} 失败：{exc}")
    return completed.returncode


if __name__ == "__main__":
    sys.exit(main())
