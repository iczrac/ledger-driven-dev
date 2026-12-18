#!/usr/bin/env python3
"""主题文档里列举程序事实的段落：从代码与 JSON 契约渲染，禁止手写。

文档用 ``<!-- gen:名称 -->`` … ``<!-- /gen -->`` 圈出区块。无参数运行即重生
全部区块；``--check`` 只读比对，内容与生成结果不一致、区块缺失或名称未登记
即退出 1。分组之类代码里没有的编排写在本文件，并与代码清单双向对账，
漏项直接失败。

导入的常量（角色、迁移等）取自本脚本所在仓库；被解析的文件（文档、校验器、
看板模板、技能目录）取自 ``--target``。只用标准库。

用法
----
    python3 scripts/gen_doc_blocks.py [--target .] [--check]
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
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from doc_blocks_syntax import BLOCK  # noqa: E402,F401
from agent_gateway import GATES, ROLE_POLICIES  # noqa: E402
from board_contract import DATA_SEGMENTS, TEMPLATE_REL  # noqa: E402
from goal_ledger import SUPPORTED_METRICS  # noqa: E402
from upgrade import MIGRATIONS  # noqa: E402

VERIFIER_REL = "templates/verify_ledger.py"

INVARIANT_GROUPS = (
    ("编码与决策", "id 重复、编码格式与唯一性、决策引用与取代链、手动修改状态绕过结案审计",
     ("entry_ids_unique", "encoding_format", "encoding_unique", "decision_refs_valid",
      "supersede_chain_consistent")),
    ("完成度与分层", "手填完成度、无下一步、tier 非法或越级、verified 无依据",
     ("completion_matches_level", "next_action_present", "evidence_tier_valid",
      "verified_tier_traceable", "verified_tier_not_premature")),
    ("路径", "文档索引、组件树、registry 实现路径失效",
     ("doc_paths_exist", "component_paths_exist", "registry_impls_exist")),
    ("看板与历史", "EMBED 不同步、历史链断裂、事件指纹不符、当前状态与末事件不一致",
     ("board_embed_synced", "history_chain_consistent", "history_event_fingerprints",
      "history_state_encoding", "history_current_matches")),
    ("经验与笔记", "经验与候选结构、任务卡引用未确认经验",
     ("lessons_valid", "lesson_candidates_dedup", "lesson_actionable",
      "lesson_candidates_distinct", "queue_lessons_confirmed", "agent_notes_valid")),
    ("工作项与资产", "工作项字段与引用、关闭条件已满足仍打开、缺负责人、测试结果投影、已安装副本",
     ("work_items_valid", "work_item_refs_valid", "test_results_binding_valid",
      "work_items_owned", "installed_assets_binding", "binding_issues_derived")),
    ("分析与目标", "健康度与 D3 投影可由账本重算、目标方向锁与预算",
     ("analytics_maturity_valid", "analytics_d3_projection_valid",
      "analytics_test_results_detail_valid", "goal_loop_valid")),
    ("记录", "测试记录与当前报告对账", ("test_record_evidence_valid",)),
)

SKILL_GROUPS = (
    ("控制与意图", ("ledger-control", "intent-restate", "goal-orchestrate", "execution")),
    ("进场", ("project-discover", "project-bootstrap")),
    ("账本循环", ("ledger-scan", "ledger-verify", "ledger-decide", "ledger-finish",
              "ledger-lesson", "ledger-guard")),
    ("写入前与状态", ("scenario-guard", "lifecycle", "agent-gate")),
    ("文档与追溯", ("doc-rebuild", "doc-lifecycle", "graph-compare", "layout-inspect")),
    ("升级与规模", ("ledger-upgrade", "method-assets", "asset-install", "board-layout",
               "scale-budget")),
    ("工作台", ("work-panel", "test-map")),
)


# 区块 → 来源文件（可含 glob）：活文档门禁据此自动监看，不靠 owner 批准的 covers。
SOURCES = {
    "invariants": (VERIFIER_REL,),
    "skills": ("skills/*/SKILL.md",),
    "gateway-gates": ("scripts/agent_gateway.py",),
    "gateway-roles": ("scripts/agent_gateway.py",),
    "goal-metrics": ("scripts/goal_ledger.py",),
    "board-segments": ("scripts/board_contract.py", "templates/goal_window.py"),
    "board-views": (TEMPLATE_REL,),
    "migrations": ("scripts/upgrade.py",),
}


def table(head: tuple[str, ...], rows) -> str:
    lines = [head, ("---",) * len(head), *rows]
    return "".join("| " + " | ".join(r) + " |\n" for r in lines)


def codes(values) -> str:
    return "、".join(f"`{v}`" for v in values)


def covered_exactly(what: str, grouped: list[str], actual: set[str]) -> None:
    problems = sorted(actual ^ set(grouped)) + sorted({x for x in grouped if grouped.count(x) > 1})
    if problems:
        raise ValueError(f"{what}分组与实际清单不一致，请改 scripts/gen_doc_blocks.py：{problems}")


def invariant_ids(root: Path) -> list[str]:
    """verify() 里 add() 调用点的 id，按源码出现顺序。"""
    tree = ast.parse((root / VERIFIER_REL).read_text(encoding="utf-8"))
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "verify")
    calls = [c for c in ast.walk(fn)
             if isinstance(c, ast.Call) and getattr(c.func, "id", "") == "add" and c.args
             and isinstance(c.args[0], ast.Constant) and isinstance(c.args[0].value, str)]
    return list(dict.fromkeys(c.args[0].value
                              for c in sorted(calls, key=lambda c: (c.lineno, c.col_offset))))


def invariants(root: Path) -> str:
    ids = invariant_ids(root)
    covered_exactly("不变量", [i for _, _, group in INVARIANT_GROUPS for i in group], set(ids))
    rows = [(name, str(len(group)), codes(group), guards)
            for name, guards, group in INVARIANT_GROUPS]
    return (f"共 {len(ids)} 条，分 {len(INVARIANT_GROUPS)} 组（条数与 id 来自代码；"
            "分组与「防什么（人写）」列是人写的，由本脚本与实际清单双向对账）：\n\n"
            + table(("组", "条数", "不变量 id", "防什么（人写）"), rows))


def skills(root: Path) -> str:
    names = {p.parent.name for p in (root / "skills").glob("*/SKILL.md")}
    covered_exactly("技能", [s for _, group in SKILL_GROUPS for s in group], names)
    from _skill_scope import DOWNSTREAM, skill_scope
    scope = {p.parent.name: skill_scope(p.read_text(encoding="utf-8"))
             for p in (root / "skills").glob("*/SKILL.md")}
    shipped = sorted(n for n, v in scope.items() if v == DOWNSTREAM)
    return (f"共 {len(names)} 个技能（技能名来自目录；「场景分组（人写）」由本脚本与目录双向对账）。"
            f"其中 {len(shipped)} 个核心技能（{codes(shipped)}）声明 `scope: downstream`，"
            f"会装进下游项目；其余 {len(names) - len(shipped)} 个依赖方法仓脚本，留在方法仓、不进可安装清单：\n\n"
            + table(("分组（人写）", "技能"), [(n, codes(g)) for n, g in SKILL_GROUPS]))


def gateway_roles(_root: Path) -> str:
    return table(("角色", "可做"), [(f"`{r}`", codes(a)) for r, a in ROLE_POLICIES.items()])


def executed_order(root: Path) -> list[str]:
    """evaluate() 里 add() 检查 id 按源码（即执行）先后的首次出现顺序。"""
    tree = ast.parse((root / "scripts/agent_gateway.py").read_text(encoding="utf-8"))
    fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "evaluate")
    calls = sorted((c for c in ast.walk(fn)
                    if isinstance(c, ast.Call) and getattr(c.func, "id", "") == "add"
                    and c.args and isinstance(c.args[0], ast.Constant)),
                   key=lambda c: (c.lineno, c.col_offset))
    return list(dict.fromkeys(c.args[0].value for c in calls))


def gateway_gates(root: Path) -> str:
    listed = [cid for ids, _ in GATES for cid in ids]
    actual = executed_order(root)
    if listed != actual:
        raise ValueError(f"GATES 的顺序与 evaluate() 的执行顺序不同：{listed} ≠ {actual}")
    return (f"共 {len(GATES)} 道门，顺序与 `evaluate()` 的执行顺序一致"
            "（检查 id 与顺序来自代码，括号前的说明文字是人写的）：\n\n") + "".join(
        f"{i}. {text}（{codes(ids)}）\n" for i, (ids, text) in enumerate(GATES, 1))


def goal_metrics(_root: Path) -> str:
    return f"- 判据 `metric`：{codes(SUPPORTED_METRICS)}；未知值判 false。\n"


def board_segments(_root: Path) -> str:
    listed = "、".join(f"`{name}`（{what}）" for name, _, _, what in DATA_SEGMENTS)
    return f"- 数据段有 {len(DATA_SEGMENTS)} 个：{listed}；其余 CSS/DOM/JS 是固定骨架。\n"


def board_views(root: Path) -> str:
    html = (root / TEMPLATE_REL).read_text(encoding="utf-8")
    start, more = html.index('id="nav"'), html.index('id="navmore"')
    end = html.index("</nav>", more)
    tab = re.compile(r'<button class="tab[^"]*"[^>]*data-v="(\w+)"[^>]*>([^<]+)</button>')
    primary, rest = tab.findall(html[start:more]), tab.findall(html[more:end])
    rows = [(where, str(len(found)), "、".join(f"{label}（`{key}`）" for key, label in found))
            for where, found in (("常用", primary), ("更多视图", rest))]
    return (f"共 {len(primary) + len(rest)} 个视图，默认落在第一个：\n\n"
            + table(("位置", "数量", "视图"), rows))


def migrations(_root: Path) -> str:
    rows = [(m["id"], m["name"], "是" if m["approval"] else "否") for m in MIGRATIONS]
    return f"共 {len(MIGRATIONS)} 条迁移：\n\n" + table(("迁移", "动作", "迁移级批准标记"), rows)


RENDERERS = {
    "invariants": invariants,
    "skills": skills,
    "gateway-gates": gateway_gates,
    "gateway-roles": gateway_roles,
    "goal-metrics": goal_metrics,
    "board-segments": board_segments,
    "board-views": board_views,
    "migrations": migrations,
}


def render(root: Path) -> tuple[dict[Path, str], list[str]]:
    """返回 (每篇文档应有的全文, 问题清单)。"""
    wanted: dict[Path, str] = {}
    seen: list[str] = []
    problems: list[str] = []
    for path in sorted((root / "docs").glob("[0-9][0-9]-*.md")):
        text = path.read_text(encoding="utf-8")
        rel = path.relative_to(root).as_posix()

        def fill(match: re.Match, rel: str = rel) -> str:
            name = match.group(2)
            if name not in RENDERERS:
                problems.append(f"{rel}：未登记的区块 {name}")
                return match.group(0)
            seen.append(name)
            body = RENDERERS[name](root)
            if body != match.group(3):
                problems.append(f"{rel}：区块 {name} 与代码不一致")
            return match.group(1) + body + match.group(4)

        wanted[path] = BLOCK.sub(fill, text)
    for name in RENDERERS:
        if seen.count(name) != 1:
            problems.append(f"区块 {name} 应恰好出现一次，实际 {seen.count(name)} 次")
    return wanted, problems


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="主题文档生成区块")
    ap.add_argument("--target", default=".", help="含 docs/ 的仓库根")
    ap.add_argument("--check", action="store_true", help="只读比对，不一致退出 1")
    args = ap.parse_args(argv)
    root = Path(args.target).resolve()
    try:
        wanted, problems = render(root)
    except ValueError as exc:
        print(f"[doc-blocks] FAIL: {exc}")
        return 1
    if not args.check:
        for path, text in wanted.items():
            if text != path.read_text(encoding="utf-8"):
                path.write_text(text, encoding="utf-8")
                print(f"[doc-blocks] 已重生 {path.relative_to(root).as_posix()}")
        problems = [p for p in problems if not p.endswith("与代码不一致")]
    for problem in problems:
        print(f"[doc-blocks] FAIL: {problem}")
    if not problems:
        print(f"[doc-blocks] {len(RENDERERS)} 个区块与代码一致")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
