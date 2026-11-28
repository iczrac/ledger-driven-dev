"""规划清单命令行入口。

    python3 -m planner.cli plan --intent "一句人话" --graph <blueprint.json> \\
                                --evidence <evidence.json> [--out <plan.json>] [--explain]
    python3 -m planner.cli plan --intent-file <intent.json> --graph <blueprint.json> \\
                                --evidence <evidence.json> [--out <plan.json>] [--explain]

``--explain`` 输出面向不懂技术的人：中文、每条建议带「为什么」和「最坏后果」、术语当场解释。
不给 ``--out`` 也不给 ``--explain`` 时，把规划清单 JSON 打到标准输出。

``--intent-file``（零成本入口）
----------------------------
读一份 ``intent-restate/0`` 结构的声明（``intent.json``），**先过复述门**
（``scripts/intent_restate.py``）再出规划清单：

    声明 → 复述门校验（能力码能否锚定到真实条目 / 写入范围是否合法）
         → allow 才继续 → 用这句话出清单

复述门结论不是 ``allow`` 时**明确报出并停止**，不绕过。全程只读：不碰账本、
不碰 work_items、不写任何文件。

退出码：0 成功 / 1 参数错（缺参数、文件不存在、JSON 解析失败）或复述门
``need_clarification`` / 2 校验失败（图纸或账本格式不对、图纸本身不合法）
或复述门 ``reject``。
"""
from __future__ import annotations

import argparse
import json
import subprocess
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

# 复述门：判定规则只在 scripts/intent_restate.py 一处，这里只调用、不复刻。
RESTATE_GATE_REL = "scripts/intent_restate.py"
RESTATE_SCHEMA = "intent-restate/0"
# 复述门结论 → 本工具的退出码（与复述门自身语义一致：澄清=1，拒绝=2）。
GATE_EXIT = {"allow": EXIT_OK, "need_clarification": EXIT_USAGE,
             "reject": EXIT_CHECK}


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


def _load_intent(path: Path) -> dict:
    """读 intent.json；缺文件 / 非法 JSON / 顶层不是对象 → 参数错。"""
    if not path.is_file():
        raise FileNotFoundError(f"意图文件不存在：{path}")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ValueError(f"意图文件顶层必须是对象：{path}")
    return data


def _run_restate_gate(target: Path, intent_file: Path) -> tuple[str, dict]:
    """跑复述门，返回 (verdict, 结论)。

    调用它的**文档化 CLI**（``--json``），不复刻它的判定规则——判定只有一处。
    复述门本身是纯只读脚本，这里也不写任何东西。

    任何异常情形（脚本缺失 / 输出不是 JSON / 进程报错）一律按 ``reject`` 收口：
    fail-closed，宁可停下也不让没过门的意图继续往下走。
    """
    script = target / RESTATE_GATE_REL
    if not script.is_file():
        return "reject", {
            "verdict": "reject",
            "checks": [{"id": "restate_gate_available", "status": "reject",
                        "reason": f"复述门不存在：{script}",
                        "fix": "在方法论仓内运行，或改用 --intent 直接给一句人话"}],
            "evidence": {},
        }
    proc = subprocess.run(
        [sys.executable, str(script), "--target", str(target),
         "--intent-file", str(intent_file), "--json"],
        capture_output=True, text=True)
    try:
        payload = json.loads(proc.stdout)
    except (json.JSONDecodeError, TypeError):
        return "reject", {
            "verdict": "reject",
            "checks": [{"id": "restate_gate_output", "status": "reject",
                        "reason": "复述门没有产出可解析的 JSON（工具报错）",
                        "fix": f"先单独跑一次 {RESTATE_GATE_REL} 看报错"}],
            "evidence": {"rc": proc.returncode,
                         "stderr": (proc.stderr or "")[-400:]},
        }
    if not isinstance(payload, dict):
        return "reject", {
            "verdict": "reject",
            "checks": [{"id": "restate_gate_output", "status": "reject",
                        "reason": "复述门输出的顶层不是对象", "fix": ""}],
            "evidence": {},
        }
    verdict = str(payload.get("verdict") or "reject")
    if verdict not in GATE_EXIT:
        verdict = "reject"
    return verdict, payload


def _print_gate_verdict(verdict: str, payload: dict) -> None:
    """把复述门的结论如实说出来——包括它没通过的具体原因与修法。"""
    print(f"复述门：{verdict} · 不继续出规划清单", file=sys.stderr)
    for check in payload.get("checks") or []:
        if check.get("status") == "pass":
            continue
        mark = {"need_clarification": "ASK", "reject": "REJ"}.get(
            str(check.get("status")), str(check.get("status")))
        print(f"  [{mark}] {check.get('id')}：{check.get('reason')}", file=sys.stderr)
        if check.get("fix"):
            print(f"         怎么改：{check['fix']}", file=sys.stderr)


def _intent_text(intent: dict) -> str:
    """给规划清单的一句话。

    优先用**复述**（复述门已校验过的那份理解）：它用领域词汇说话，
    文本匹配才准得起来；原话（``raw_intent``）只在没有复述时兜底。
    两句都保留：原话给人看，复述给机器匹配。
    """
    restate = str(intent.get("restatement") or "").strip()
    raw = str(intent.get("raw_intent") or "").strip()
    return restate or raw


def _cmd_plan(args: argparse.Namespace) -> int:
    if args.intent and args.intent_file:
        print("参数错误：--intent 与 --intent-file 只能给一个", file=sys.stderr)
        return EXIT_USAGE

    intent = (args.intent or "").strip()
    gate_payload: dict | None = None
    declared: dict = {}

    # ---- 零成本入口：声明 → 复述门 → 才出清单 ----
    if args.intent_file:
        intent_file = Path(args.intent_file)
        try:
            declared = _load_intent(intent_file)
        except (OSError, ValueError) as exc:
            print(f"参数错误：{exc}", file=sys.stderr)
            return EXIT_USAGE
        verdict, gate_payload = _run_restate_gate(Path(args.target), intent_file)
        if verdict != "allow":
            _print_gate_verdict(verdict, gate_payload)
            return GATE_EXIT[verdict]
        intent = _intent_text(declared)
        if not intent:
            print("参数错误：意图文件里既没有 raw_intent 也没有 restatement",
                  file=sys.stderr)
            return EXIT_USAGE

    if not intent:
        print("参数错误：--intent 与 --intent-file 至少给一个（且内容不能为空）",
              file=sys.stderr)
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
    if gate_payload is not None:
        # 只在走了复述门的路径上加这个键：原有 --intent 路径的输出**一字不变**。
        declared_codes = [str(c) for c in (declared.get("capabilities") or [])]
        matched_codes = [str(t.get("code")) for t in plan.get("targets") or []]
        # 声明（复述门已锚定到真实条目）与清单（文本匹配命中）不一致时必须说清楚：
        # 两者的依据不同，悄悄挑一个信就是撒谎。
        consistent = bool(declared_codes) and declared_codes == matched_codes
        plan["restate_gate"] = {
            "verdict": gate_payload.get("verdict"),
            "schema": gate_payload.get("schema"),
            "checks": gate_payload.get("checks") or [],
            "evidence": gate_payload.get("evidence") or {},
            "declared_capabilities": declared_codes,
            "matched_capabilities": matched_codes,
            "declared_matches_plan": consistent,
        }

    if args.out:
        out = Path(args.out)
        if out.parent and str(out.parent) not in ("", "."):
            out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(_dump(plan), encoding="utf-8")
        print(f"已写入 {out} · {plan['schema']} · "
              f"命中 {len(plan['targets'])} 个能力 · 置信度 {plan['confidence']}",
              file=sys.stderr)

    if args.explain:
        if gate_payload is not None:
            raw = str(declared.get("raw_intent") or "").strip()
            claimed = ", ".join(str(c) for c in (declared.get("capabilities") or [])) \
                or "（未声明）"
            scope = ", ".join(str(s) for s in (declared.get("write_scope") or [])) \
                or "（未声明）"
            matched = ", ".join(str(c) for c in plan["restate_gate"]["matched_capabilities"]) \
                or "（未命中）"
            print(f"复述门：allow · 声明能力 {claimed} · 声明写入范围 {scope} · "
                  f"只读出清单，不写任何文件", file=sys.stderr)
            if raw:
                print(f"你的原话：{raw}", file=sys.stderr)
            if not plan["restate_gate"]["declared_matches_plan"]:
                print(f"注意：声明的能力与清单命中的能力不一致"
                      f"（声明 {claimed} / 命中 {matched}）——"
                      f"声明已过复述门（能力码锚定到真实条目），清单是按文本匹配的；"
                      f"不一致时请人确认到底要改哪个。", file=sys.stderr)
        sys.stdout.write(render_explain(plan))
    elif not args.out:
        sys.stdout.write(_dump(plan))
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    parser = _Parser(prog="python3 -m planner.cli",
                     description="规划清单：一句人话 → 要改哪些、缺什么、按什么顺序")
    sub = parser.add_subparsers(dest="command", required=True)

    p_plan = sub.add_parser("plan", help="按意图生成规划清单")
    p_plan.add_argument("--intent", help="一句人话，说清你想做什么（与 --intent-file 二选一）")
    p_plan.add_argument("--intent-file",
                        help=f"意图声明 JSON（{RESTATE_SCHEMA}）：先过复述门再出清单；"
                             "与 --intent 二选一")
    p_plan.add_argument("--target", default=str(_ROOT),
                        help="项目根（含 governance/），复述门校验用；默认本包所在仓")
    p_plan.add_argument("--graph", required=True, help="图纸 JSON（blueprint-graph/1）")
    p_plan.add_argument("--evidence", required=True, help="证据账本 JSON（evidence-ledger/1）")
    p_plan.add_argument("--out", help="把规划清单写到该路径；省略则打到标准输出")
    p_plan.add_argument("--explain", action="store_true", help="输出人话版说明")
    p_plan.set_defaults(func=_cmd_plan)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
