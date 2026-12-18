#!/usr/bin/env python3
"""人点头留痕：把批准人 / 时间 / 两段摘要写进 intent.json。

为什么需要这一层
----------------
intent_restate.py 的 verdict=allow 是机器判的，不是人点的头。用户确立的
工作流要求「画图前先确认清晰要画什么」——人点头必须落在 intent.json 的
confirmation 字段里，且能被复算：复述或目标一旦被改动，原确认立即失效。

用法
----
    python3 scripts/intent_confirm.py --target <path> --intent-file <path> \
        --approved-by <人> [--check]

    --check   只读写校验：未确认 / 失锁退出 2，相符退出 0
    缺 --approved-by（且非 --check）退出 1

外科式改写纪律
--------------
只用文本插入或精确字段替换，绝不 json.dumps 重排整个文件——重排会产生
上百行无关 diff，把「谁批准了什么」淹没在噪音里。除 confirmation 字段外
的每个字节都保持不变。批准人是人的输入，工具只记录，不代批。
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
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from blueprint.render_intent import (  # noqa: E402
    CONFIRMATION_SCHEMA, confirmation_summary, goal_sha256, restatement_sha256,
)


class _Parser(argparse.ArgumentParser):
    """参数错误按项目惯例退出 1（argparse 默认是 2）。"""

    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: 参数错误：{message}\n")


def _depth_at(text: str, pos: int) -> int:
    """pos 处的 JSON 嵌套深度（忽略字符串里的括号）。"""
    depth = 0
    in_string = False
    escaped = False
    for ch in text[:pos]:
        if in_string:
            if escaped:
                escaped = False
            elif ch == "\\":
                escaped = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch in "{[":
            depth += 1
        elif ch in "}]":
            depth -= 1
    return depth


def _indent_of_key(text: str, pos: int) -> str:
    line_start = text.rfind("\n", 0, pos) + 1
    indent = text[line_start:pos]
    return indent if indent.strip() == "" else "  "


def _find_top_level_value(text: str, key: str) -> tuple[int, int, int] | None:
    """返回 (键起始, 值起始, 值结束)；只认根对象下的键。"""
    decoder = json.JSONDecoder()
    for match in re.finditer(r'"' + re.escape(key) + r'"\s*:\s*', text):
        if _depth_at(text, match.start()) != 1:
            continue
        try:
            _, end = decoder.raw_decode(text, match.end())
        except ValueError as exc:
            raise ValueError(f"{key} 的值不是合法 JSON：{exc}") from exc
        return match.start(), match.end(), end
    return None


def _find_root_end(text: str) -> int:
    stripped = text.lstrip()
    offset = len(text) - len(stripped)
    _, end = json.JSONDecoder().raw_decode(stripped)
    return offset + end


def _indent_for_new_key(text: str) -> str:
    match = re.search(r'\n([ \t]+)"', text)
    return match.group(1) if match else "  "


def _block(value: dict, indent: str, key: str | None = None) -> str:
    rendered = json.dumps(value, ensure_ascii=False, indent=2)
    lines = rendered.splitlines()
    if key:
        lines[0] = json.dumps(key, ensure_ascii=False) + ": " + lines[0]
    return "\n".join(indent + line for line in lines)


def splice_confirmation(text: str, value: dict) -> str:
    """只插入 / 替换 confirmation 字段，其他字节原样保留。"""
    location = _find_top_level_value(text, "confirmation")
    if location:
        key_start, value_start, value_end = location
        indent = _indent_of_key(text, key_start)
        return text[:value_start] + _block(value, indent) + text[value_end:]

    root_end = _find_root_end(text)
    close = text.rfind("}", 0, root_end)
    if close < 0:
        raise ValueError("intent 文件根对象缺少结束括号")
    indent = _indent_for_new_key(text)
    head = text[:close]
    whitespace = head[len(head.rstrip()):]   # 根对象结束括号前的原有空白，逐字保留
    before = head.rstrip()
    # 根对象无字段时 before 以 { 结尾，不需要逗号。
    separator = "" if before.endswith("{") else ","
    return (before + separator + "\n" + _block(value, indent, "confirmation")
            + (whitespace or "\n") + text[close:])


def _sign(intent: dict, approved_by: str) -> dict:
    now = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")
    return {
        "approved_by": approved_by,
        "at": now,
        "restatement_sha256": restatement_sha256(intent),
        "goal_sha256": goal_sha256(intent),
    }


def _report(summary: dict, intent_path: Path) -> None:
    print(f"intent: {intent_path}")
    if summary["stale"]:
        print(f"失锁：原确认已失效（{'、'.join(summary['stale_reasons'])}）")
        print(f"  点头时复述摘要 {summary['confirmed_restatement_sha256']}")
        print(f"  当前复述摘要   {summary['restatement_sha256']}")
        print(f"  点头时目标摘要 {summary['confirmed_goal_sha256']}")
        print(f"  当前目标摘要   {summary['goal_sha256']}")
    elif summary["confirmed"]:
        print(f"已确认：{summary['approved_by']} · {summary['approved_at']}")
        print(f"  复述摘要 {summary['restatement_sha256']}")
        print(f"  目标摘要 {summary['goal_sha256']}")
    else:
        print("未确认：尚无有效的 confirmation（人尚未点头）")
        print(f"  当前复述摘要 {summary['restatement_sha256']}")
        print(f"  当前目标摘要 {summary['goal_sha256']}")


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(description="人点头留痕（外科式写 intent.json 的 confirmation 字段）")
    parser.add_argument("--target", required=True, help="项目根路径（供编排层统一调用）")
    parser.add_argument("--intent-file", required=True, help="intent.json 路径")
    parser.add_argument("--approved-by", help="批准人（人的输入；工具只记录，不代批）")
    parser.add_argument("--check", action="store_true", help="只读写校验；失锁 / 未确认退出 2")
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))

    path = Path(args.intent_file)
    if not args.check and not args.approved_by:
        print("参数错误：写入 confirmation 必须提供 --approved-by（工具不代批）",
              file=sys.stderr)
        return 1
    if not path.is_file():
        print(f"参数错误：intent 文件不存在：{path}", file=sys.stderr)
        return 1

    try:
        text = path.read_text(encoding="utf-8")
        intent = json.loads(text)
    except (OSError, ValueError) as exc:
        print(f"参数错误：读取 intent 失败：{exc}", file=sys.stderr)
        return 1
    if not isinstance(intent, dict):
        print("参数错误：intent 根必须是 JSON 对象", file=sys.stderr)
        return 1

    if args.check:
        summary = confirmation_summary(intent)
        _report(summary, path)
        return 0 if summary["confirmed"] else 2

    if confirmation_summary(intent)["stale"]:
        print("提示：原确认已失锁，本次为重新确认（覆盖旧 confirmation）", file=sys.stderr)
    new_text = splice_confirmation(text, _sign(intent, args.approved_by))
    # 原子替换，避免中途失败留下半个 JSON。
    tmp = path.with_name(path.name + ".tmp")
    try:
        tmp.write_text(new_text, encoding="utf-8")
        tmp.replace(path)
    except OSError as exc:
        try:
            tmp.unlink(missing_ok=True)
        except OSError:
            pass
        print(f"写入失败：{exc}", file=sys.stderr)
        return 1

    summary = confirmation_summary(json.loads(new_text))
    if not summary["confirmed"]:
        print("写入后自校验失败：确认状态不为已确认", file=sys.stderr)
        return 1
    print(f"已记录确认（schema {CONFIRMATION_SCHEMA}）")
    _report(summary, path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
