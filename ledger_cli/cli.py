"""统一 CLI 的第二层：只读清单驱动的薄分发器。

事实源边界
----------
唯一事实源是仓库根的 ``cli_manifest.json``，它由
``scripts/gen_cli_manifest.py`` 从 ``scripts/*.py`` + ``governance/*.py`` 的 AST 派生。
本模块只做三件事，绝不重写任何治理逻辑：

  1. ``ledger --list [--json]``：列出清单；``--json`` 原样输出清单文件字节；
  2. ``ledger <command> [args...]``：把参数原样交给清单登记的子脚本；
  3. 子进程的退出码原样返回，不重映射、不吞输出。

因此本包只允许标准库 + subprocess，不 import 任何领域模块
（verify_ledger / build_capability_model / ledger_io / doc_lifecycle 等）。
命令名、脚本路径、是否支持 --json、是否写盘全部来自清单，不在本文件再抄一份。
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_NAME = "cli_manifest.json"
SCHEMA = "cli-manifest/1"

# 仅用于 --help 文案；实际解析刻意手写，避免 argparse 吞掉子命令的 --json。
_HELP_EPILOG = (
    "子命令参数原样透传（含 --json）；只有 `ledger --list --json` 的 --json 属于本命令。"
)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(
        prog="ledger",
        description="ledger-driven-dev 统一 CLI：清单驱动，只分发不做判断",
        epilog=_HELP_EPILOG,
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
    rows = data["commands"]
    print(f"ledger：{len(rows)} 条登记命令（来源：cli_manifest.json）\n")
    width = max((len(r["command"]) for r in rows), default=8)
    for r in rows:
        marks = []
        marks.append("json" if r.get("supports_json") else "no-json")
        marks.append("writes" if r.get("writes") else "readonly")
        tag = "/".join(marks)
        print(f"  {r['command']:<{width}}  {r['source']:<10}  {tag:<14}  {r.get('summary', '')}")
    print("\n用法：ledger <command> [args...]；ledger <command> --help 看子命令用法。")


def _fail(message: str) -> int:
    print(f"ledger: {message}", file=sys.stderr)
    return 2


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
        hint = "；用 ledger --list 查看登记命令"
        return _fail(f"未知命令 {command!r}{hint}")

    script = ROOT / row["script"]
    if not script.is_file():
        return _fail(f"清单登记脚本不存在：{row['script']}")

    try:
        completed = subprocess.run([sys.executable, str(script), *child_args], cwd=str(ROOT))
    except OSError as exc:
        return _fail(f"启动 {row['script']} 失败：{exc}")
    return completed.returncode


if __name__ == "__main__":
    sys.exit(main())
