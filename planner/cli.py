"""规划清单命令行入口。

    python3 -m planner.cli plan --intent "一句人话" --graph <blueprint.json> \\
                                --evidence <evidence.json> [--out <plan.json>] [--explain]

``--explain`` 输出面向不懂技术的人：中文、每条建议带「为什么」和「最坏后果」、术语当场解释。
不给 ``--out`` 也不给 ``--explain`` 时，把规划清单 JSON 打到标准输出。

退出码：0 成功 / 1 参数错（缺参数、文件不存在、JSON 解析失败）/ 2 校验失败
（图纸或账本格式不对、图纸本身不合法）。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:          # 允许从任意工作目录运行本模块
    sys.path.insert(0, str(_ROOT))

from blueprint.graph import check_graph   # noqa: E402  （只 import，不改 blueprint/）

from .plan import SCHEMA, build_plan, render_explain   # noqa: E402

EXIT_OK = 0
EXIT_USAGE = 1
EXIT_CHECK = 2

GRAPH_SCHEMA = "blueprint-graph/1"
EVIDENCE_SCHEMA = "evidence-ledger/1"


class _Parser(argparse.ArgumentParser):
    """把 argparse 默认的退出码 2 改成 1，留给「校验失败」专用。"""

    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        print(f"参数错误：{message}", file=sys.stderr)
        raise SystemExit(EXIT_USAGE)


def _load(path: str, label: str) -> dict:
    """读 JSON 文件；文件不存在或不是合法 JSON → 参数错误。"""
    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"{label}不存在：{p}")
    data = json.loads(p.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"{label}顶层必须是对象：{p}")
    return data


def _dump(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def _cmd_plan(args: argparse.Namespace) -> int:
    intent = (args.intent or "").strip()
    if not intent:
        print("参数错误：--intent 不能为空", file=sys.stderr)
        return EXIT_USAGE

    try:
        graph = _load(args.graph, "图纸")
        evidence = _load(args.evidence, "证据账本")
    except (OSError, ValueError) as exc:
        print(f"参数错误：{exc}", file=sys.stderr)
        return EXIT_USAGE

    # 校验：格式不对 → 校验失败（退出码 2）
    if graph.get("schema") != GRAPH_SCHEMA:
        print(f"校验失败：图纸 schema 应为 {GRAPH_SCHEMA}，实际 {graph.get('schema')!r}",
              file=sys.stderr)
        return EXIT_CHECK
    if evidence.get("schema") != EVIDENCE_SCHEMA:
        print(f"校验失败：证据账本 schema 应为 {EVIDENCE_SCHEMA}，实际 {evidence.get('schema')!r}",
              file=sys.stderr)
        return EXIT_CHECK
    errors = check_graph(graph)
    if errors:
        for error in errors:
            print(f"[FAIL] {error}", file=sys.stderr)
        return EXIT_CHECK

    plan = build_plan(intent, graph, evidence)

    if args.out:
        out = Path(args.out)
        if out.parent and str(out.parent) not in ("", "."):
            out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(_dump(plan), encoding="utf-8")
        print(f"已写入 {out} · {plan['schema']} · "
              f"命中 {len(plan['targets'])} 个能力 · 置信度 {plan['confidence']}",
              file=sys.stderr)

    if args.explain:
        sys.stdout.write(render_explain(plan))
    elif not args.out:
        sys.stdout.write(_dump(plan))
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(prog="python3 -m planner.cli",
                     description="规划清单：一句人话 → 要改哪些、缺什么、按什么顺序")
    sub = parser.add_subparsers(dest="command", required=True)

    p_plan = sub.add_parser("plan", help="按意图生成规划清单")
    p_plan.add_argument("--intent", required=True, help="一句人话，说清你想做什么")
    p_plan.add_argument("--graph", required=True, help="图纸 JSON（blueprint-graph/1）")
    p_plan.add_argument("--evidence", required=True, help="证据账本 JSON（evidence-ledger/1）")
    p_plan.add_argument("--out", help="把规划清单写到该路径；省略则打到标准输出")
    p_plan.add_argument("--explain", action="store_true", help="输出人话版说明")
    p_plan.set_defaults(func=_cmd_plan)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
