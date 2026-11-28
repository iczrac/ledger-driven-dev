"""规划清单（planner）的单元测试。

跑法（随全量门禁 stage_tests 一同运行，也可定向）::

    python3 -m unittest discover -s tests/tooling -v

覆盖：
* 匹配：命中中文名 / 命中路径 / 命中模块名，各断言 reasons；
* 诚实性负向：模糊意图不得给出高置信度命中，但必须给沾边候选；
* 证据四态：有摘要且匹配 / 摘要不符 / 仅路径 / 缺失，各生成对应待办；
* **四态只有一处**：planner 不再自己判——不定义自己的状态常量、不读 sha256/fresh、
  直接读账本冻结的 ``state``；旧账本缺 ``state`` 时退回同一套判定并如实报 ``derived``；
* 零成本入口：``--intent-file`` 读 intent.json → 过复述门 → 才出清单；
  复述门不 allow 时明确报结论并停止（reject=2 / need_clarification=1）；全程只读；
* 建议顺序：没被依赖的排前面；
* 人话输出：关键短语齐全；未命中时明说「这是新功能」；
* 空图 / 空证据不崩。
"""
from __future__ import annotations
MODULE_ID = "tooling"

import ast
import contextlib
import io
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from blueprint.graph import build_from_source                      # noqa: E402
from evidence.cli import explain_graph                            # noqa: E402
from planner.cli import main as planner_cli_main                   # noqa: E402
from planner.match import HIT_THRESHOLD, match_capabilities        # noqa: E402
from planner.plan import build_plan, render_explain, short_name    # noqa: E402


# --------------------------------------------------------------------------- #
# 固定装置
# --------------------------------------------------------------------------- #
def fixture_graph() -> dict:
    """一个两能力的小图纸：看板体验（被依赖方是邮件通知）。"""
    return {
        "schema": "blueprint-graph/1",
        "root": ".",
        "nodes": [
            {"id": "system:root", "type": "system", "label": "测试系统",
             "path": None, "meta": {}},
            {"id": "module:src", "type": "module", "label": "src",
             "path": "src", "meta": {"dir": "src"}},
            {"id": "module:tools", "type": "module", "label": "tools",
             "path": "tools", "meta": {"dir": "tools"}},
            {"id": "component:src/board.py", "type": "component", "label": "board.py",
             "path": "src/board.py", "meta": {}},
            {"id": "component:src/notify.py", "type": "component", "label": "notify.py",
             "path": "src/notify.py", "meta": {}},
            {"id": "capability:DEMO.UI.BOARD.01", "type": "capability", "label": "看板体验",
             "path": None, "meta": {"code": "DEMO.UI.BOARD.01", "domain": "BOARD",
                                    "module": "界面模块"}},
            {"id": "capability:DEMO.UI.MAIL.02", "type": "capability", "label": "邮件通知",
             "path": None, "meta": {"code": "DEMO.UI.MAIL.02", "domain": "MAIL",
                                    "module": "界面模块"}},
            {"id": "capability:DEMO.UI.GHOST.03", "type": "capability", "label": "幽灵能力",
             "path": None, "meta": {"code": "DEMO.UI.GHOST.03", "domain": "GHOST",
                                    "module": "界面模块"}},
        ],
        "edges": [
            {"from": "system:root", "to": "module:src", "kind": "contains"},
            {"from": "system:root", "to": "module:tools", "kind": "contains"},
            {"from": "module:src", "to": "component:src/board.py", "kind": "contains"},
            {"from": "module:src", "to": "component:src/notify.py", "kind": "contains"},
            {"from": "capability:DEMO.UI.BOARD.01", "to": "component:src/board.py",
             "kind": "contains"},
            {"from": "capability:DEMO.UI.MAIL.02", "to": "component:src/notify.py",
             "kind": "contains"},
            # 看板依赖邮件通知 → 邮件通知「被依赖」，排序时排后面
            {"from": "component:src/board.py", "to": "component:src/notify.py",
             "kind": "depends"},
        ],
    }


def fixture_evidence() -> dict:
    """证据账本固定装置：把四种证据状态各造一条。

    每条证据都带账本冻结的 ``state``（四态）——planner 现在直接读它。
    """
    sources = {
        "src/board.py": {"sha256": "a" * 64, "exists": True, "tracked": True,
                         "report_bound": True, "record_source_digest": None},
        "src/notify.py": {"sha256": "b" * 64, "exists": True, "tracked": True,
                          "report_bound": False, "record_source_digest": None},
        "src/stale.py": {"sha256": "c" * 64, "exists": True, "tracked": True,
                         "report_bound": False, "record_source_digest": None},
        "src/only_path.py": {"sha256": "d" * 64, "exists": True, "tracked": True,
                             "report_bound": False, "record_source_digest": None},
        "src/gone.py": {"sha256": None, "exists": False, "tracked": False,
                        "report_bound": False, "record_source_digest": None},
    }
    return {
        "schema": "evidence-ledger/1",
        "root": ".",
        "built_from": {"ledger": "governance/DECISION_LEDGER.json",
                       "report": "governance/test_report.json"},
        "sources": sources,
        "capabilities": {
            "DEMO.UI.BOARD.01": {
                "name": "看板体验", "level": 5, "tier": "verified",
                "evidence": [
                    {"path": "src/board.py", "sha256": "a" * 64, "kind": "impl",
                     "fresh": True, "state": "bound_match"},
                    {"path": "src/stale.py", "sha256": "c" * 64, "kind": "unit_test",
                     "fresh": False, "state": "bound_mismatch"},
                    {"path": "src/only_path.py", "sha256": None, "kind": "test_record",
                     "fresh": True, "state": "path_only"},
                    {"path": "src/gone.py", "sha256": None, "kind": "doc",
                     "fresh": True, "state": "missing"},
                ],
                "evidence_fresh": False, "missing": [],
            },
            "DEMO.UI.MAIL.02": {
                "name": "邮件通知", "level": 4, "tier": "verified",
                "evidence": [
                    {"path": "src/notify.py", "sha256": "b" * 64, "kind": "impl",
                     "fresh": True, "state": "bound_match"},
                ],
                "evidence_fresh": True, "missing": [],
            },
            "DEMO.UI.GHOST.03": {
                "name": "幽灵能力", "level": 0, "tier": "declared",
                "evidence": [], "evidence_fresh": True, "missing": [],
            },
        },
        "summary": {"capabilities": 3, "sources": 5, "stale": 1, "missing": 1},
    }


def real_graph() -> dict:
    """用真实仓库源码推导出来的图纸（端到端用）。"""
    return build_from_source(ROOT, ROOT / "governance" / "registry.json")


def real_evidence() -> dict:
    return json.loads((ROOT / "evidence" / "EVIDENCE_LEDGER.json").read_text(encoding="utf-8"))


def reasons_of(match: dict, code: str) -> list[dict]:
    for candidate in match["candidates"]:
        if candidate["code"] == code:
            return candidate["reasons"]
    return []


# --------------------------------------------------------------------------- #
# 匹配
# --------------------------------------------------------------------------- #
class MatchTest(unittest.TestCase):
    def test_hit_capability_chinese_name(self):
        """命中能力中文名：reasons 要说清命中了哪个词、命中在哪。"""
        match = match_capabilities("看板体验改进", fixture_graph(), fixture_evidence())
        self.assertTrue(match["hit"])
        reasons = reasons_of(match, "DEMO.UI.BOARD.01")
        self.assertTrue(reasons)
        self.assertTrue(any(r["field"] == "name" for r in reasons))
        self.assertTrue(any(r["term"] in ("看板", "体验") for r in reasons))
        self.assertIn("能力中文名", match["candidates"][0]["why"])

    def test_hit_capability_chinese_name_exact(self):
        """整段中文名原样命中：命中词就是能力名本身。"""
        match = match_capabilities("看板体验", fixture_graph(), fixture_evidence())
        reasons = reasons_of(match, "DEMO.UI.BOARD.01")
        self.assertTrue(any(r["term"] == "看板体验" and r["field"] == "name"
                            for r in reasons))
        self.assertTrue(match["hit"])

    def test_hit_component_path(self):
        """命中实现路径：整条路径原样命中时，理由要落在 path 字段上。"""
        match = match_capabilities("src/notify.py", fixture_graph(), fixture_evidence())
        reasons = reasons_of(match, "DEMO.UI.MAIL.02")
        self.assertTrue(any(r["field"] == "path" and r["term"] == "src/notify.py"
                            for r in reasons))
        self.assertTrue(match["hit"])

    def test_hit_component_directory(self):
        """命中目录名：目录命中要落在 module_dir 字段上。"""
        match = match_capabilities("src", fixture_graph(), fixture_evidence())
        reasons = reasons_of(match, "DEMO.UI.MAIL.02")
        self.assertTrue(any(r["field"] == "module_dir" for r in reasons))
        self.assertFalse(any(r["field"] == "path" for r in reasons),
                         "目录已记过时，路径不重复记一条")

    def test_cross_word_fragment_is_not_a_reason(self):
        """跨词碎片（「板体」）不算独立理由——它没带来新信息。"""
        match = match_capabilities("看板体验改进", fixture_graph(), fixture_evidence())
        reasons = reasons_of(match, "DEMO.UI.BOARD.01")
        terms = {r["term"] for r in reasons}
        self.assertNotIn("板体", terms)
        self.assertTrue({"看板", "体验"} <= terms)

    def test_hit_component_file_name(self):
        """命中实现文件名。"""
        match = match_capabilities("notify.py", fixture_graph(), fixture_evidence())
        reasons = reasons_of(match, "DEMO.UI.MAIL.02")
        self.assertTrue(any(r["field"] == "file" and r["term"] == "notify.py"
                            for r in reasons))
        self.assertTrue(match["hit"])

    def test_hit_module_name(self):
        """命中模块名：reasons 里要有 module 字段。"""
        match = match_capabilities("界面模块重构", fixture_graph(), fixture_evidence())
        reasons = reasons_of(match, "DEMO.UI.BOARD.01")
        self.assertTrue(any(r["field"] == "module" for r in reasons))

    def test_hit_capability_code(self):
        """命中能力域名（能力码第三段）。"""
        match = match_capabilities("BOARD 能力", fixture_graph(), fixture_evidence())
        reasons = reasons_of(match, "DEMO.UI.BOARD.01")
        self.assertTrue(any(r["field"] == "domain" for r in reasons))
        self.assertTrue(match["hit"])

    def test_single_generic_word_is_not_a_hit(self):
        """只有一个泛词命中 → 不算命中（宁可说不确定，也不要误导）。"""
        match = match_capabilities("体验", fixture_graph(), fixture_evidence())
        self.assertFalse(match["hit"])
        self.assertNotEqual(match["confidence"], "high")

    def test_vague_intent_keeps_candidates_but_no_hit(self):
        """诚实性负向：模糊意图必须有沾边候选，但 hit=False、不得高置信度。"""
        match = match_capabilities("email 通知", real_graph(), real_evidence())
        self.assertFalse(match["hit"], "模糊意图不得判命中")
        self.assertNotEqual(match["confidence"], "high")
        self.assertTrue(match["candidates"], "模糊意图也要给沾边候选，供人判断")
        for candidate in match["candidates"]:
            self.assertFalse(candidate["hit"])
            self.assertLess(candidate["score"], HIT_THRESHOLD)

    def test_empty_intent_gives_no_hit(self):
        match = match_capabilities("", fixture_graph(), fixture_evidence())
        self.assertFalse(match["hit"])
        self.assertEqual(match["confidence"], "none")

    def test_empty_graph_does_not_crash(self):
        match = match_capabilities("随便什么", {}, {})
        self.assertFalse(match["hit"])
        self.assertEqual(match["candidates"], [])


# --------------------------------------------------------------------------- #
# 证据四态与待办
# --------------------------------------------------------------------------- #
class EvidenceTodoTest(unittest.TestCase):
    def test_four_states_counted(self):
        plan = build_plan("看板体验改进", fixture_graph(), fixture_evidence())
        target = plan["targets"][0]
        self.assertEqual(target["evidence"],
                         {"ok": 1, "stale": 1, "path_only": 1, "missing": 1})

    def test_todo_kind_per_state(self):
        """四种状态各生成对应待办。"""
        plan = build_plan("看板体验改进", fixture_graph(), fixture_evidence())
        todos = plan["targets"][0]["todos"]
        kinds = {todo["kind"]: todo for todo in todos}
        self.assertIn("重跑取证", kinds)
        self.assertIn("补摘要绑定", kinds)
        self.assertIn("补证据文件", kinds)
        self.assertEqual(kinds["重跑取证"]["target"], "src/stale.py")
        self.assertEqual(kinds["补摘要绑定"]["target"], "src/only_path.py")
        self.assertEqual(kinds["补证据文件"]["target"], "src/gone.py")
        for todo in todos:
            self.assertTrue(todo["detail"], "每条待办都要说清缺什么、为什么需要")

    def test_confirm_ownership_when_no_component(self):
        """图纸里没有实现组件 → 生成「确认归属」待办。"""
        plan = build_plan("幽灵能力修复", fixture_graph(), fixture_evidence())
        target = plan["targets"][0]
        kinds = {todo["kind"] for todo in target["todos"]}
        self.assertIn("确认归属", kinds)

    def test_evidence_state_matches_evidence_cli(self):
        """planner 的四态与 evidence.cli 逐条一致——因为两边读的是同一份账本事实。"""
        evidence = real_evidence()
        from planner.plan import check_evidence
        for code, cap in evidence["capabilities"].items():
            counts, _ = check_evidence(cap, evidence.get("sources") or {})
            text = explain_graph(evidence, code)
            found = re.search(
                r"有摘要且匹配 (\d+) / 摘要不符 (\d+) / 仅路径 (\d+) / 缺失 (\d+)",
                text)
            self.assertIsNotNone(found, f"{code} 的 explain 输出格式变了")
            self.assertEqual(
                [counts["ok"], counts["stale"], counts["path_only"], counts["missing"]],
                [int(x) for x in found.groups()],
                f"{code} 的四态计数与 evidence.cli 不一致")


# --------------------------------------------------------------------------- #
# 四态只有一处：planner 不再自己判
# --------------------------------------------------------------------------- #
class SingleSourceOfTruthTest(unittest.TestCase):
    """「消除重复」的回归护栏：判定只在 evidence.ledger 一处，planner 只读。"""

    def test_planner_defines_no_state_constants(self):
        """planner 不得自己定义四态常量（常量只在 evidence.ledger）。"""
        source = (ROOT / "planner" / "plan.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        assigned = {
            target.id
            for node in ast.walk(tree) if isinstance(node, ast.Assign)
            for target in node.targets if isinstance(target, ast.Name)
        }
        self.assertEqual(
            [name for name in assigned if name.startswith("STATE_")], [],
            "planner 不得自己定义四态常量——语义只保留一处")

    def test_planner_has_no_own_state_judgment(self):
        """planner 不得再有自己判四态的函数，也不得再读 sha256/fresh 字段。"""
        source = (ROOT / "planner" / "plan.py").read_text(encoding="utf-8")
        tree = ast.parse(source)
        functions = {node.name for node in ast.walk(tree)
                     if isinstance(node, ast.FunctionDef)}
        self.assertNotIn("evidence_state", functions,
                         "planner 不得保留自己的四态判定函数")
        self.assertNotIn('get("sha256")', source,
                         "planner 不该再读 sha256——不读就不可能自己判")
        self.assertNotIn('get("fresh")', source,
                         "planner 不该再读 fresh——不读就不可能自己判")

    def test_planner_reads_state_from_evidence_ledger(self):
        """planner 的判定来源明确指向 evidence.ledger（唯一实现处）。"""
        source = (ROOT / "planner" / "plan.py").read_text(encoding="utf-8")
        self.assertIn("from evidence.ledger import", source)
        self.assertIn("resolve_state", source)

    def test_planner_follows_ledger_state_instead_of_rejudging(self):
        """账本冻结的结论就是结论：planner 读 state，不按 sources 重判。

        这条把冻结值故意改成与 sources 矛盾——若 planner 仍自己判，
        结论会是 missing；读账本则必须是 bound_match。
        """
        from planner.plan import check_evidence
        evidence = json.loads(json.dumps(real_evidence()))
        code = "METHOD.GOV.BOARD.11"
        cap = evidence["capabilities"][code]
        before, _ = check_evidence(cap, evidence["sources"])
        item = cap["evidence"][0]
        item["state"] = "bound_match"
        evidence["sources"][item["path"]] = {
            **evidence["sources"][item["path"]], "exists": False}
        counts, _ = check_evidence(cap, evidence["sources"])
        self.assertEqual(counts["ok"], before["ok"] + 1,
                         "planner 必须读账本冻结的 state")
        self.assertEqual(counts["missing"], before["missing"],
                         "planner 不得按 sources 自行重判")

    def test_legacy_ledger_without_state_falls_back_to_one_judgment(self):
        """旧账本没有 state 字段 → 退回同一套判定（集中在 evidence.ledger），并如实报缺。"""
        from planner.plan import check_evidence, evidence_state_source
        evidence = json.loads(json.dumps(real_evidence()))
        code = "METHOD.GOV.BOARD.11"
        cap = evidence["capabilities"][code]
        for item in cap["evidence"]:
            item.pop("state", None)
        self.assertEqual(evidence_state_source(cap), "derived")
        counts, _ = check_evidence(cap, evidence["sources"])
        # 与带 state 时同一套判定算出的结果一致。
        # 注意：这里不写死 path_only 的数字——BOARD.11 的 impl 后来新增了
        # templates/index.html.template（真实实现载体），path_only 从 4 变 5
        # 是事实变化，不是回归。断言改成「与带 state 时的判定逐项相等」，
        # 才是在验「旧账本回退到同一套判定」这件事本身。
        with_state = json.loads(json.dumps(real_evidence()))
        with_counts, _ = check_evidence(with_state["capabilities"][code],
                                        with_state["sources"])
        self.assertEqual(counts, with_counts,
                         "旧账本无 state 时的判定必须与带 state 时逐项相等")
        self.assertEqual(sum(counts.values()), len(cap["evidence"]),
                         "四态计数之和必须等于证据条目数（不漏不重）")
        self.assertEqual(counts["missing"], 0)

    def test_state_source_is_ledger_when_state_present(self):
        """账本带 state 时如实说「取自账本」。"""
        from planner.plan import evidence_state_source
        cap = fixture_evidence()["capabilities"]["DEMO.UI.BOARD.01"]
        self.assertEqual(evidence_state_source(cap), "ledger")


# --------------------------------------------------------------------------- #
# 顺序
# --------------------------------------------------------------------------- #
class OrderTest(unittest.TestCase):
    def test_undepended_capability_comes_first(self):
        """没被依赖的排前面；被依赖的排后面。"""
        plan = build_plan("看板体验 邮件通知", fixture_graph(), fixture_evidence())
        codes = [target["code"] for target in plan["targets"]]
        self.assertIn("DEMO.UI.BOARD.01", codes)
        self.assertIn("DEMO.UI.MAIL.02", codes)
        order = [step["code"] for step in plan["order"]]
        self.assertLess(order.index("DEMO.UI.BOARD.01"), order.index("DEMO.UI.MAIL.02"),
                        "没人依赖的能力必须排前面")
        self.assertEqual([step["step"] for step in plan["order"]],
                         list(range(1, len(plan["order"]) + 1)))

    def test_order_because_is_human_readable(self):
        plan = build_plan("看板体验 邮件通知", fixture_graph(), fixture_evidence())
        for step in plan["order"]:
            self.assertTrue(step["because"].strip(), "每一步都要说清为什么")


# --------------------------------------------------------------------------- #
# 人话输出
# --------------------------------------------------------------------------- #
class ExplainTest(unittest.TestCase):
    def test_explain_contains_key_phrases(self):
        plan = build_plan("看板体验改进", fixture_graph(), fixture_evidence())
        text = render_explain(plan)
        for phrase in ("我理解你要做的是：", "要动的地方", "为什么：", "还缺什么：",
                       "改这里会波及：", "建议顺序：", "最坏后果", "术语解释"):
            self.assertIn(phrase, text, f"人话输出缺少「{phrase}」")

    def test_explain_lists_todos_and_impact(self):
        plan = build_plan("看板体验改进", fixture_graph(), fixture_evidence())
        text = render_explain(plan)
        self.assertIn("补摘要绑定", text)
        self.assertIn("src/only_path.py", text)
        self.assertIn("src/board.py", text)

    def test_explain_when_no_match_says_it_is_new_feature(self):
        plan = build_plan("email 通知", real_graph(), real_evidence())
        text = render_explain(plan)
        self.assertIn("我理解你要做的是：email 通知", text)
        self.assertIn("没找到直接相关的现有能力", text)
        self.assertIn("新功能", text)
        self.assertIn("相邻建议", text)

    def test_short_name_strips_version_tail(self):
        self.assertEqual(short_name("看板体验契约（v2.8.0）：语义结构 + 响应式"), "看板体验契约")
        self.assertEqual(short_name("反向回流观察通道"), "反向回流观察通道")


# --------------------------------------------------------------------------- #
# 端到端（真实仓库）
# --------------------------------------------------------------------------- #
class RealRepoTest(unittest.TestCase):
    def test_board_intent_hits_with_high_confidence(self):
        plan = build_plan("改进看板的搜索体验", real_graph(), real_evidence())
        self.assertTrue(plan["matched"])
        self.assertEqual(plan["confidence"], "high")
        self.assertEqual(plan["targets"][0]["code"], "METHOD.GOV.BOARD.11")
        self.assertIn("看板", plan["targets"][0]["why"])
        self.assertTrue(plan["targets"][0]["todos"], "证据缺口要变成待办")

    def test_email_intent_does_not_hit(self):
        plan = build_plan("email 通知", real_graph(), real_evidence())
        self.assertFalse(plan["matched"])
        self.assertNotEqual(plan["confidence"], "high")
        self.assertTrue(plan["suggestions"], "未命中要给相邻建议")
        self.assertEqual(plan["targets"], [])

    def test_plan_schema(self):
        plan = build_plan("改进看板的搜索体验", real_graph(), real_evidence())
        self.assertEqual(plan["schema"], "planner-plan/1")
        for key in ("intent", "matched", "confidence", "targets", "suggestions",
                    "impact", "order"):
            self.assertIn(key, plan)
        for key in ("components", "modules", "capabilities"):
            self.assertIn(key, plan["impact"])


class EmptyInputTest(unittest.TestCase):
    def test_empty_graph_and_evidence(self):
        plan = build_plan("随便改点什么", {}, {})
        self.assertFalse(plan["matched"])
        self.assertEqual(plan["targets"], [])
        self.assertEqual(plan["impact"]["components"], [])
        self.assertEqual(plan["order"], [])
        text = render_explain(plan)
        self.assertIn("没找到直接相关的现有能力", text)

    def test_graph_without_edges(self):
        graph = {"schema": "blueprint-graph/1", "root": ".", "nodes": [], "edges": []}
        plan = build_plan("看板", graph, fixture_evidence())
        self.assertFalse(plan["matched"])


class PlannerIntentFileEntryTest(unittest.TestCase):
    """planner 的零成本入口：``--intent-file`` 先过复述门再出清单（全程只读）。

    为什么要有这个入口：planner 之前只能吃一句人话，人得自己敲。
    改成「读一份 intent.json → 过复述门 → 出清单」后，它能被叫到，
    而且**不必新建 scripts/*.py**（新建会改 method_assets 的 scripts 组摘要
    → 触发账本重算 + 看板同步）；扩 planner/ 不触发资产组 → 零治理链条。

    复述门的判定规则只在 ``scripts/intent_restate.py`` 一处，本入口只调用。
    """

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dir = Path(self.tmp.name)
        self.graph_path = self.dir / "graph.json"
        self.graph_path.write_text(json.dumps(real_graph(), ensure_ascii=False),
                                   encoding="utf-8")
        self.evidence_path = ROOT / "evidence" / "EVIDENCE_LEDGER.json"

    def _intent(self, **fields) -> Path:
        data = {
            "schema": "intent-restate/0",
            "raw_intent": "改进看板的搜索体验",
            "restatement": "改进看板体验契约里的搜索与跳转可达性",
            "intents": ["code"],
            "capabilities": ["METHOD.GOV.BOARD.11"],
            "write_scope": ["src/**"],
            "open_questions": [],
        }
        data.update(fields)
        path = self.dir / "intent.json"
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def _run(self, intent_path: Path) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = planner_cli_main([
                "plan", "--intent-file", str(intent_path),
                "--graph", str(self.graph_path),
                "--evidence", str(self.evidence_path),
                "--explain",
            ])
        return code, out.getvalue(), err.getvalue()

    def test_missing_intent_file_is_a_clear_usage_error(self):
        """意圖文件不存在 → 明確報錯（退出碼 1），不是崩。"""
        code, _out, err = self._run(self.dir / "nope.json")
        self.assertEqual(code, 1)
        self.assertIn("意图文件不存在", err)

    def test_gate_reject_stops_and_reports_the_conclusion(self):
        """幻觉能力码 → 复述门 reject → 明确报出结论并停止，不出清单。"""
        path = self._intent(capabilities=["METHOD.GOV.NOT.EXIST.99"])
        code, out, err = self._run(path)
        self.assertEqual(code, 2)
        self.assertIn("复述门：reject", err)
        self.assertIn("cap_anchored", err)
        self.assertNotIn("要动的地方", out, "没过门不得出清单")

    def test_gate_need_clarification_stops_with_exit_1(self):
        """复述与原话逐字相同 → need_clarification → 报出结论并停止（退出码 1）。"""
        path = self._intent(restatement="改进看板的搜索体验")
        code, out, err = self._run(path)
        self.assertEqual(code, 1)
        self.assertIn("复述门：need_clarification", err)
        self.assertIn("restate_nonempty", err)
        self.assertNotIn("要动的地方", out)

    def test_gate_allow_produces_the_plan(self):
        """allow → 正常出清单，并带上复述门的结论。"""
        path = self._intent()
        code, out, err = self._run(path)
        self.assertEqual(code, 0)
        self.assertIn("复述门：allow", err)
        self.assertIn("要动的地方", out)

    def test_entry_writes_nothing(self):
        """全程只读：账本、registry、意圖文件的内容一个字都不许变。"""
        watched = [
            ROOT / "governance" / "DECISION_LEDGER.json",
            ROOT / "governance" / "registry.json",
            ROOT / "evidence" / "EVIDENCE_LEDGER.json",
        ]
        path = self._intent()
        watched.append(path)
        before = {p: p.read_bytes() for p in watched}
        code, _out, _err = self._run(path)
        self.assertEqual(code, 0)
        for p in watched:
            self.assertEqual(p.read_bytes(), before[p],
                             f"{p.name} 被改了——本入口必须只读")

    def test_declared_and_matched_capabilities_disagreement_is_reported(self):
        """声明的能力与清单命中的不一致时必须说出来（不悄悄挑一个信）。"""
        path = self._intent(capabilities=["METHOD.GOV.VISUAL.12"],
                             restatement="把看板的搜索与跳转可达性再打磨一遍")
        code, out, err = self._run(path)
        self.assertEqual(code, 0)
        self.assertIn("不一致", err)

    def test_plain_intent_path_output_is_unchanged(self):
        """原有 --intent 路径的输出**一字不变**（本轮只做接入，不改既有语义）。"""
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = planner_cli_main([
                "plan", "--intent", "改进看板的搜索体验",
                "--graph", str(self.graph_path),
                "--evidence", str(self.evidence_path),
                "--explain",
            ])
        self.assertEqual(code, 0)
        text = out.getvalue()
        self.assertIn("我理解你要做的是：改进看板的搜索体验", text)
        self.assertNotIn("复述门", text, "普通路径不该出现复述门的字样")
        self.assertNotIn("复述门", err.getvalue())


if __name__ == "__main__":
    unittest.main()
