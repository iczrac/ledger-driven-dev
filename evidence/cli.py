"""证据账本命令行入口。

    python3 -m evidence.cli build --ledger ... --report ... --out ...
    python3 -m evidence.cli diff --before <a> --after <b> [--out <diff>]
    python3 -m evidence.cli check --graph <evidence.json>
    python3 -m evidence.cli explain --graph <evidence.json> --cap <CODE>

退出码：0 成功 / 1 参数错 / 2 校验失败。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .ledger import (KIND_LABEL, SCHEMA, STATE_BOUND_MATCH, STATE_BOUND_MISMATCH,
                     STATE_LABEL, STATE_MISSING, STATE_PATH_ONLY, STATE_TAG,
                     build, check, diff, resolve_state)

EXIT_OK = 0
EXIT_USAGE = 1
EXIT_CHECK = 2


class _Parser(argparse.ArgumentParser):
    """把 argparse 默认的退出码 2 改成 1，留给「校验失败」专用。"""

    def error(self, message: str) -> None:
        self.print_usage(sys.stderr)
        print(f"参数错误：{message}", file=sys.stderr)
        raise SystemExit(EXIT_USAGE)


def _dump(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=2) + "\n"


def explain_graph(graph: dict, cap_code: str) -> str:
    """把某能力的证据链讲给不懂技术的人听。

    主标签是人类可读的名称，不拿能力码当主标签；每条证据标四态之一：
    「有摘要且匹配 / 摘要不符（过期）/ 仅路径无摘要 / 缺失」。

    四态的**判定来源**是账本里冻结的 ``state`` 字段（``evidence.ledger`` 是
    唯一定义处）；措辞与标签也统一取自 ``evidence.ledger``，本函数不再自己判。
    """
    capabilities = graph.get("capabilities") or {}
    cap = capabilities.get(cap_code)
    if not isinstance(cap, dict):
        return ""

    name = cap.get("name") or "未命名能力"
    level = cap.get("level")
    tier = cap.get("tier") or "未标注"
    tier_cn = {"verified": "已验证", "declared": "已声明"}.get(tier, tier)

    sources = graph.get("sources") or {}
    evidence = cap.get("evidence") or []
    counts = {state: 0 for state in (STATE_BOUND_MATCH, STATE_BOUND_MISMATCH,
                                     STATE_PATH_ONLY, STATE_MISSING)}
    lines: list[str] = []
    for item in evidence:
        path = item.get("path", "")
        source = sources.get(path) if isinstance(sources, dict) else None
        state = resolve_state(item, sources)
        status = STATE_TAG[state]
        counts[state] += 1
        label = KIND_LABEL.get(item.get("kind"), str(item.get("kind", "其他证据")))
        detail = ""
        if state == STATE_PATH_ONLY:
            anchor = source.get("record_source_digest") if isinstance(source, dict) else None
            if anchor:
                detail = f"（记录锚定报告摘要 {anchor}，本文件无独立摘要绑定）"
        lines.append(f"  [{status}] {label}：{path}{detail}")

    reasons: list[str] = []
    if counts[STATE_BOUND_MISMATCH]:
        reasons.append("有证据的内容摘要和记录时不一样，需要重新取证。")
    if counts[STATE_PATH_ONLY]:
        reasons.append(
            f"{counts[STATE_PATH_ONLY]} 条证据只有路径、没有内容摘要绑定，无法独立核对；"
            "这些判定依赖报告整体绑定。"
        )
    if counts[STATE_MISSING]:
        reasons.append("有证据文件找不到，判定无法完整复算。")
    if not reasons:
        reasons.append("证据齐全、摘要一致，这次判定可以随时复算。")

    head = [
        str(name),
        f"成熟度：第 {level} 级 · {tier_cn}",
        f"证据链：共 {len(evidence)} 条"
        f"（{STATE_LABEL[STATE_BOUND_MATCH]} {counts[STATE_BOUND_MATCH]} / "
        f"{STATE_LABEL[STATE_BOUND_MISMATCH]} {counts[STATE_BOUND_MISMATCH]} / "
        f"{STATE_LABEL[STATE_PATH_ONLY]} {counts[STATE_PATH_ONLY]} / "
        f"{STATE_LABEL[STATE_MISSING]} {counts[STATE_MISSING]}）",
        "",
    ]
    return "\n".join(head + lines + [""] + reasons) + "\n"


def _cmd_build(args: argparse.Namespace) -> int:
    graph = build(Path(args.ledger), Path(args.report), Path(args.root))
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(_dump(graph), encoding="utf-8")
    summary = graph["summary"]
    print(
        f"已生成 {out} · 能力 {summary['capabilities']} · 来源 {summary['sources']} · "
        f"过期能力 {summary['stale']} · 缺失来源 {summary['missing']}"
    )
    return EXIT_OK


def _cmd_diff(args: argparse.Namespace) -> int:
    before = json.loads(Path(args.before).read_text(encoding="utf-8"))
    after = json.loads(Path(args.after).read_text(encoding="utf-8"))
    result = diff(before, after)
    text = _dump(result)
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(text, encoding="utf-8")
        print(f"差异已写入 {out} · 共 {result['summary']['total_changes']} 处变化")
    else:
        sys.stdout.write(text)
    return EXIT_OK


def _cmd_check(args: argparse.Namespace) -> int:
    graph = json.loads(Path(args.graph).read_text(encoding="utf-8"))
    result = check(graph)
    if result["ok"]:
        print(f"校验通过 · schema {SCHEMA} · {graph['summary']['capabilities']} 个能力")
        return EXIT_OK
    for error in result["errors"]:
        print(f"[FAIL] {error}", file=sys.stderr)
    return EXIT_CHECK


def _cmd_explain(args: argparse.Namespace) -> int:
    graph = json.loads(Path(args.graph).read_text(encoding="utf-8"))
    text = explain_graph(graph, args.cap)
    if not text:
        print(f"参数错误：账本里没有能力 {args.cap}", file=sys.stderr)
        return EXIT_USAGE
    sys.stdout.write(text)
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(prog="python3 -m evidence.cli", description="证据账本：build / diff / check / explain")
    sub = parser.add_subparsers(dest="command", required=True)

    p_build = sub.add_parser("build", help="从主账本与测试报告构造证据账本")
    p_build.add_argument("--ledger", required=True, help="主账本路径")
    p_build.add_argument("--report", required=True, help="测试报告路径")
    p_build.add_argument("--root", default=".", help="相对路径解析根目录（默认当前目录）")
    p_build.add_argument("--out", required=True, help="输出证据账本路径")
    p_build.set_defaults(func=_cmd_build)

    p_diff = sub.add_parser("diff", help="对比两份证据账本")
    p_diff.add_argument("--before", required=True, help="先前账本")
    p_diff.add_argument("--after", required=True, help="后来账本")
    p_diff.add_argument("--out", help="差异输出路径；不写则打印到标准输出")
    p_diff.set_defaults(func=_cmd_diff)

    p_check = sub.add_parser("check", help="校验证据账本合法性")
    p_check.add_argument("--graph", required=True, help="待校验证据账本")
    p_check.set_defaults(func=_cmd_check)

    p_explain = sub.add_parser("explain", help="用人话讲解某能力的证据链")
    p_explain.add_argument("--graph", required=True, help="证据账本")
    p_explain.add_argument("--cap", required=True, help="能力码")
    p_explain.set_defaults(func=_cmd_explain)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
