"""「模块图」样板行的契约测试（含负向探针）。

归属模块：tooling（辅助工具链）。随全量门禁的 stage_tests 一同运行。

这一行图纸要证明的事：同一个模块在**目标 / 现状 / 规划 / 影响**四列里落在
同一行，人能横向对读。所以本文件锁死三件事：

1. **版面只算一次**：四个状态格共用同一个行号（模型层断言）；
2. **四列各有真实数据**：目标列在 ``goals.items`` 为空时**如实说未登记**，
   绝不用规划或现状冒充目标；
3. **假绿会被抓住**：四份事实源互相矛盾时，渲染器必须**报错**而不是照画一张
   看着自洽的图。

负向探针是本项目反复踩过的坑所在：只测正常路径的测试等于没测。所以每条
「应该报错」的路径都配了一条「必须真的报错」的断言。
"""
from __future__ import annotations
MODULE_ID = "tooling"

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from blueprint.module_row import (  # noqa: E402
    SCHEMA,
    STATE_KEYS,
    ModuleRowError,
    build_module_row,
    check_module_row,
)
from blueprint.render_module_row import render_module_row  # noqa: E402

GRAPH = {
    "schema": "blueprint-graph/1",
    "root": ".",
    "nodes": [
        {"id": "system:root", "type": "system", "label": "系统", "path": None, "meta": {}},
        {"id": "module:core", "type": "module", "label": "core", "path": "core",
         "meta": {}},
        {"id": "module:core/sub", "type": "module", "label": "sub", "path": "core/sub",
         "meta": {}},
        {"id": "module:empty", "type": "module", "label": "empty", "path": "empty",
         "meta": {}},
        {"id": "component:core/a.py", "type": "component", "label": "a.py",
         "path": "core/a.py", "meta": {}},
        {"id": "component:core/sub/b.py", "type": "component", "label": "b.py",
         "path": "core/sub/b.py", "meta": {}},
        {"id": "capability:P.CAP.A.01", "type": "capability", "label": "能力甲",
         "path": None, "meta": {"code": "P.CAP.A.01"}},
        {"id": "capability:P.CAP.B.02", "type": "capability", "label": "能力乙",
         "path": None, "meta": {"code": "P.CAP.B.02"}},
    ],
    "edges": [
        {"from": "system:root", "to": "module:core", "kind": "contains"},
        {"from": "system:root", "to": "module:empty", "kind": "contains"},
        {"from": "module:core", "to": "module:core/sub", "kind": "contains"},
        {"from": "module:core", "to": "component:core/a.py", "kind": "contains"},
        {"from": "module:core/sub", "to": "component:core/sub/b.py", "kind": "contains"},
        {"from": "system:root", "to": "capability:P.CAP.A.01", "kind": "contains"},
        {"from": "system:root", "to": "capability:P.CAP.B.02", "kind": "contains"},
        {"from": "capability:P.CAP.A.01", "to": "component:core/a.py", "kind": "contains"},
        {"from": "capability:P.CAP.B.02", "to": "component:core/sub/b.py", "kind": "contains"},
        {"from": "component:core/sub/b.py", "to": "component:core/a.py", "kind": "depends"},
    ],
}

REGISTRY = {
    "project": {"code": "P", "name": "示例项目"},
    "modules": [
        {
            "code": "CAP",
            "name": "能力模块",
            "caps": [
                {
                    "name": "能力甲",
                    "domain": "A",
                    "impl": ["core/a.py"],
                    "tests": ["core/test_a.py"],
                    "test_records": ["docs/test_records/P.CAP.A.01_TEST_RECORD.md"],
                },
                {
                    "name": "能力乙",
                    "domain": "B",
                    "impl": ["core/sub/b.py"],
                    "tests": [],
                    "test_records": [],
                },
            ],
        },
    ],
}

LEDGER = {
    "capability_model": {
        "projects": [
            {
                "code": "P",
                "name": "示例项目",
                "modules": [
                    {
                        "code": "P.CAP",
                        "name": "能力模块",
                        "caps": [
                            {
                                "code": "P.CAP.A.01",
                                "name": "能力甲",
                                "domain": "CAP",
                                "level": 5,
                                "level_code": "L5",
                                "completion": 1.0,
                                "evidence_tier": "verified",
                                "binding_status": "bound",
                                "status": "operational",
                                "next_level": 5,
                                "next_action": "保持闭环",
                                "evidence": {
                                    "impl": ["core/a.py"],
                                    "unit_test": ["core/test_a.py"],
                                    "test_record": ["docs/test_records/P.CAP.A.01_TEST_RECORD.md"],
                                    "governance": [],
                                },
                            },
                            {
                                "code": "P.CAP.B.02",
                                "name": "能力乙",
                                "domain": "CAP",
                                "level": 0,
                                "level_code": "L0",
                                "completion": 0.0,
                                "evidence_tier": "declared",
                                "binding_status": "no_tests",
                                "status": "planned",
                                "next_level": 1,
                                "next_action": "先写契约",
                                "evidence": {"impl": [], "unit_test": [], "test_record": [],
                                             "governance": []},
                            },
                        ],
                    },
                ],
            },
        ],
        "next_queue": [
            {
                "code": "P.CAP.B.02",
                "name": "能力乙",
                "level": "L0",
                "target_level": "L1",
                "action": "先写契约",
                "missing_evidence": ["契约(L1)"],
                "rank": 1,
            },
        ],
    },
    "work_items": [
        {
            "id": "W-1",
            "kind": "issue",
            "scope": "P.CAP.B.02",
            "status": "open",
            "severity": "high",
            "title": "能力乙 绑定未达标",
            "detail": "无测试声明",
        },
    ],
    "goals": {"schema": "goals/1", "items": []},
}

EVIDENCE = {
    "schema": "evidence-ledger/1",
    "root": ".",
    "built_from": {"ledger": "l.json", "report": "r.json", "source_digest": "abc"},
    "sources": {
        "core/a.py": {"sha256": "a" * 64, "exists": True, "tracked": True,
                      "report_bound": True, "record_source_digest": None},
        "core/test_a.py": {"sha256": "b" * 64, "exists": True, "tracked": True,
                           "report_bound": True, "record_source_digest": None},
        "core/sub/b.py": {"sha256": None, "exists": True, "tracked": True,
                          "report_bound": False, "record_source_digest": None},
    },
    "capabilities": {
        "P.CAP.A.01": {
            "name": "能力甲",
            "level": 5,
            "tier": "verified",
            "evidence": [
                {"path": "core/a.py", "sha256": "a" * 64, "kind": "impl", "fresh": True,
                 "state": "bound_match"},
                {"path": "core/test_a.py", "sha256": "b" * 64, "kind": "unit_test",
                 "fresh": True, "state": "bound_match"},
            ],
            "evidence_fresh": True,
            "missing": [],
        },
        "P.CAP.B.02": {
            "name": "能力乙",
            "level": 0,
            "tier": "declared",
            "evidence": [
                {"path": "core/sub/b.py", "sha256": None, "kind": "impl", "fresh": True,
                 "state": "path_only"},
            ],
            "evidence_fresh": True,
            "missing": [],
        },
    },
    "summary": {"capabilities": 2, "sources": 3, "stale": 0, "missing": 0},
}


def _build(**overrides) -> dict:
    """用夹具装配一份模型；``overrides`` 可替换任一输入。"""
    args = {
        "graph": copy.deepcopy(GRAPH),
        "ledger": copy.deepcopy(LEDGER),
        "registry": copy.deepcopy(REGISTRY),
        "evidence": copy.deepcopy(EVIDENCE),
        "sources": {"governance/DECISION_LEDGER.json": "d" * 64},
    }
    args.update(overrides)
    return build_module_row(**args)


class ModuleRowModelTest(unittest.TestCase):
    """数据模型：四列的事实与自洽性。"""

    def test_schema_and_root(self):
        model = _build()
        self.assertEqual(model["schema"], SCHEMA)
        self.assertEqual(model["root"], ".")

    def test_four_states_in_fixed_order(self):
        """四列的顺序固定——顺序变了就等于换了图纸。"""
        self.assertEqual(list(_build()["states"]), list(STATE_KEYS))

    def test_module_tree_is_ordered_and_nested(self):
        """模块树按先序展平，子模块缩进一级。"""
        rows = _build()["rows"]
        paths = [r["path"] for r in rows]
        self.assertEqual(paths, ["core", "core/sub", "empty"])
        depths = {r["path"]: r["depth"] for r in rows}
        self.assertEqual(depths["core"], 0)
        self.assertEqual(depths["core/sub"], 1)

    def test_layout_row_is_shared_by_all_four_states(self):
        """**版面只算一次**：同一模块的四个状态格共用同一个行号。

        这是「能拿眼睛比」的地基——四列若各算各的行号，横着读就对不上。
        """
        model = _build()
        self.assertTrue(model["rows"])
        for row in model["rows"]:
            rows_used = {cell["row"] for cell in row["grid"].values()}
            self.assertEqual(len(rows_used), 1,
                             f"{row['id']} 的四个状态格没有共用行号：{row['grid']}")
            columns = sorted(cell["column"] for cell in row["grid"].values())
            self.assertEqual(columns, [2, 3, 4, 5])

    def test_row_numbers_are_unique_across_modules(self):
        """不同模块不能抢同一个行号。"""
        model = _build()
        seen: dict[int, str] = {}
        for row in model["rows"]:
            number = row["grid"]["goal"]["row"]
            self.assertNotIn(number, seen, f"行号 {number} 被 {seen.get(number)} 占用")
            seen[number] = row["id"]

    def test_current_column_has_real_evidence_states(self):
        """现状列的四态来自证据账本，不是自己编的。"""
        model = _build()
        core = next(r for r in model["rows"] if r["path"] == "core")
        counts = core["cells"]["current"]["states"]
        self.assertEqual(counts["bound_match"], 2)
        self.assertEqual(counts["path_only"], 0)
        cap = next(c for c in core["capabilities"] if c["code"] == "P.CAP.A.01")
        self.assertEqual(cap["evidence"]["counts"]["bound_match"], 2)

    def test_plan_column_reads_next_queue_and_work_items(self):
        """规划列读 next_queue 与 work_items 两个来源。"""
        model = _build()
        sub = next(r for r in model["rows"] if r["path"] == "core/sub")
        plan = sub["cells"]["plan"]
        self.assertEqual(plan["count"], 2)          # 1 条队列 + 1 个工作项
        self.assertEqual([q["code"] for q in plan["queue"]], ["P.CAP.B.02"])
        self.assertEqual([w["id"] for w in plan["work_items"]], ["W-1"])
        empty = next(r for r in model["rows"] if r["path"] == "empty")
        self.assertEqual(empty["cells"]["plan"]["count"], 0)

    def test_diff_marks_level_change_and_evidence_gap(self):
        """差异列：级别变化与证据态变化都能算出来。"""
        model = _build()
        diff = {d["module_id"]: d["entries"] for d in model["diff"]}
        entries = diff.get("module:core/sub", [])
        kinds = {e["kind"] for e in entries}
        self.assertIn("level", kinds)
        self.assertIn("evidence", kinds)
        level = next(e for e in entries if e["kind"] == "level")
        self.assertEqual(level["detail"], "现状 L0 → 规划 L1")

    def test_diff_marks_added_when_planned_but_unimplemented(self):
        """规划里有、但现状没有实现载体 → 差异列记「新增」。"""
        ledger = copy.deepcopy(LEDGER)
        ledger["capability_model"]["projects"][0]["modules"][0]["caps"][1]["evidence"] = {
            "impl": [], "unit_test": [], "test_record": [], "governance": [],
        }
        registry = copy.deepcopy(REGISTRY)
        registry["modules"][0]["caps"][1]["impl"] = []
        model = _build(ledger=ledger, registry=registry)
        entries = [e for d in model["diff"] for e in d["entries"]]
        added = [e for e in entries if e["kind"] == "added"]
        self.assertTrue(added)
        self.assertEqual(added[0]["code"], "P.CAP.B.02")

    def test_capability_without_impl_still_appears_in_diff(self):
        """**没实现载体的能力点不能从差异里消失**。

        它没有目录模块可归，若直接丢掉，规划队列里最该被看见的那一条就没了
        （本仓的 METHOD.GOV.DOCLIFE.17 就是这种情况）。
        """
        ledger = copy.deepcopy(LEDGER)
        ledger["capability_model"]["projects"][0]["modules"][0]["caps"][1]["evidence"] = {
            "impl": [], "unit_test": [], "test_record": [], "governance": [],
        }
        registry = copy.deepcopy(REGISTRY)
        registry["modules"][0]["caps"][1]["impl"] = []
        model = _build(ledger=ledger, registry=registry)
        self.assertIn("P.CAP.B.02", model["unmapped_capabilities"])
        codes = [e["code"] for d in model["diff"] for e in d["entries"]]
        self.assertIn("P.CAP.B.02", codes)

    def test_unassigned_row_is_labelled_not_hidden(self):
        """未归属的能力点单开一行并说清楚，不冒充某个目录模块。"""
        ledger = copy.deepcopy(LEDGER)
        ledger["capability_model"]["projects"][0]["modules"][0]["caps"][1]["evidence"] = {
            "impl": [], "unit_test": [], "test_record": [], "governance": [],
        }
        registry = copy.deepcopy(REGISTRY)
        registry["modules"][0]["caps"][1]["impl"] = []
        model = _build(ledger=ledger, registry=registry)
        row = next(r for r in model["rows"] if r["id"] == "module:(unassigned)")
        self.assertIn("未归属", row["label"])
        self.assertEqual(row["capability_codes"], ["P.CAP.B.02"])
        html = render_module_row(model)
        self.assertIn("尚未归属目录模块", html)

    def test_impact_column_is_reverse_depends(self):
        """影响列＝depends 反向邻接：谁依赖本模块。"""
        model = _build()
        core = next(r for r in model["rows"] if r["path"] == "core")
        impact = core["cells"]["impact"]
        self.assertGreaterEqual(impact["affected_component_count"], 1)

    def test_capability_carries_impl_tests_and_evidence_sources(self):
        """钻取所需的三样都在：impl / 单测测试记录 / 证据来源。"""
        model = _build()
        cap = next(c for r in model["rows"] for c in r["capabilities"]
                   if c["code"] == "P.CAP.A.01")
        self.assertEqual(cap["impl"], ["core/a.py"])
        self.assertEqual(cap["tests"], ["core/test_a.py"])
        self.assertTrue(cap["test_records"])
        paths = [i["path"] for i in cap["evidence"]["items"]]
        self.assertIn("core/a.py", paths)
        self.assertTrue(all(i["state"] in ("bound_match", "bound_mismatch", "path_only",
                                           "missing") for i in cap["evidence"]["items"]))

    def test_capability_has_chinese_label_and_code_subtitle(self):
        """中文主标签 + 能力码副标题，两样都在。"""
        model = _build()
        cap = next(c for r in model["rows"] for c in r["capabilities"])
        self.assertEqual(cap["name"], "能力甲")
        self.assertEqual(cap["code"], "P.CAP.A.01")

    def test_digest_is_stable_across_builds(self):
        """同输入必得同摘要。"""
        self.assertEqual(_build()["digest"], _build()["digest"])

    def test_digest_changes_when_facts_change(self):
        """事实变了摘要必须跟着变——否则摘要就骗人了。"""
        changed = copy.deepcopy(LEDGER)
        changed["capability_model"]["next_queue"][0]["target_level"] = "L9"
        self.assertNotEqual(_build()["digest"],
                            _build(ledger=changed)["digest"])

    def test_model_passes_its_own_check(self):
        self.assertEqual(check_module_row(_build()), [])


class ModuleRowGoalColumnTest(unittest.TestCase):
    """目标列：当前**没有真实数据**，必须诚实显示，不得编造。"""

    def test_goals_items_is_empty_in_fixture(self):
        """夹具如实反映仓库现状：账本 goals.items 是空数组。"""
        self.assertEqual(LEDGER["goals"]["items"], [])

    def test_goal_column_marks_not_registered(self):
        model = _build()
        self.assertFalse(model["summary"]["goal_registered"])
        for row in model["rows"]:
            self.assertFalse(row["cells"]["goal"]["available"])
            self.assertIn("目标未登记", row["cells"]["goal"]["note"])

    def test_goal_column_does_not_borrow_plan_or_current(self):
        """**不编数据**：目标列不得拿规划或现状的内容冒充目标。"""
        model = _build()
        for row in model["rows"]:
            goal = row["cells"]["goal"]
            self.assertEqual(goal["goal_ids"], [])
            self.assertEqual(goal["count"], 0)

    def test_goal_column_works_when_goals_are_registered(self):
        """目标登记后这一列真的会填——说明映射逻辑不是死的。"""
        ledger = copy.deepcopy(LEDGER)
        ledger["goals"]["items"] = [{
            "goal_id": "G-001",
            "description": "把能力甲升到 L6",
            "status": "active",
            "success_criteria": [{
                "id": "c1", "metric": "level_progress", "target": "P.CAP.A.01",
                "baseline": 5, "value": 6, "op": "gte",
            }],
        }]
        model = _build(ledger=ledger)
        self.assertTrue(model["summary"]["goal_registered"])
        core = next(r for r in model["rows"] if r["path"] == "core")
        self.assertEqual(core["cells"]["goal"]["count"], 1)
        self.assertEqual(core["cells"]["goal"]["goal_ids"], ["G-001"])


class ModuleRowEmptyModuleTest(unittest.TestCase):
    """空模块：目录存在但没有能力点／组件，页面不得崩、也不得装作有内容。"""

    def test_empty_module_renders(self):
        model = _build()
        empty = next(r for r in model["rows"] if r["path"] == "empty")
        self.assertEqual(empty["capability_codes"], [])
        self.assertEqual(empty["cells"]["current"]["count"], 0)
        self.assertEqual(empty["cells"]["plan"]["count"], 0)
        html = render_module_row(model)
        self.assertIn("empty", html)

    def test_empty_module_says_so(self):
        """空模块在页面上要说「未登记能力点」，不能留白让人以为漏了。"""
        html = render_module_row(_build())
        self.assertIn("本模块未登记能力点", html)

    def test_module_without_capability_still_has_four_states(self):
        """空模块照样有四列（格子在，只是内容为空）——版面不许因内容缺失而错位。"""
        model = _build()
        empty = next(r for r in model["rows"] if r["path"] == "empty")
        self.assertEqual(len(empty["grid"]), 4)


class ModuleRowFalseGreenTest(unittest.TestCase):
    """**假绿检测**：注入不一致数据，渲染器必须真的报错，而不是照画。"""

    def test_registry_cap_not_in_ledger_raises(self):
        """registry 多声明了一个账本没有的能力点 → 报错。"""
        registry = copy.deepcopy(REGISTRY)
        registry["modules"][0]["caps"].append({
            "name": "能力丙", "domain": "C", "impl": ["core/c.py"],
        })
        with self.assertRaises(ModuleRowError) as ctx:
            _build(registry=registry)
        self.assertTrue(any("P.CAP.C.03" in p for p in ctx.exception.problems))

    def test_ledger_cap_not_in_registry_raises(self):
        """账本多了一个能力点、registry 没声明 → 报错。"""
        ledger = copy.deepcopy(LEDGER)
        ledger["capability_model"]["projects"][0]["modules"][0]["caps"].append({
            "code": "P.CAP.Z.99", "name": "幽灵能力点", "domain": "CAP",
            "level": 1, "level_code": "L1", "evidence": {},
        })
        with self.assertRaises(ModuleRowError) as ctx:
            _build(ledger=ledger)
        self.assertTrue(any("P.CAP.Z.99" in p for p in ctx.exception.problems))

    def test_cap_missing_from_graph_raises(self):
        """能力点不在图纸里（图纸过期）→ 报错，并提示重跑 scan。"""
        graph = copy.deepcopy(GRAPH)
        graph["nodes"] = [n for n in graph["nodes"]
                          if n["id"] != "capability:P.CAP.B.02"]
        graph["edges"] = [e for e in graph["edges"]
                          if "P.CAP.B.02" not in (e["from"], e["to"])]
        with self.assertRaises(ModuleRowError) as ctx:
            _build(graph=graph)
        self.assertTrue(any("重跑" in p for p in ctx.exception.problems))

    def test_cap_missing_from_evidence_ledger_raises(self):
        """能力点没有证据账本记录 → 报错（否则现状列会少一块却不报警）。"""
        evidence = copy.deepcopy(EVIDENCE)
        del evidence["capabilities"]["P.CAP.B.02"]
        with self.assertRaises(ModuleRowError) as ctx:
            _build(evidence=evidence)
        self.assertTrue(any("P.CAP.B.02" in p for p in ctx.exception.problems))

    def test_evidence_cap_not_in_ledger_raises(self):
        """证据账本里有一个账本没有的能力点 → 报错。"""
        evidence = copy.deepcopy(EVIDENCE)
        evidence["capabilities"]["P.CAP.GHOST.09"] = {
            "name": "幽灵", "level": 1, "tier": "declared", "evidence": [],
            "evidence_fresh": True, "missing": [],
        }
        with self.assertRaises(ModuleRowError) as ctx:
            _build(evidence=evidence)
        self.assertTrue(any("P.CAP.GHOST.09" in p for p in ctx.exception.problems))

    def test_all_problems_reported_at_once(self):
        """矛盾一次报全——人不用来回试。"""
        registry = copy.deepcopy(REGISTRY)
        registry["modules"][0]["caps"].append({
            "name": "能力丙", "domain": "C", "impl": ["core/c.py"]})
        ledger = copy.deepcopy(LEDGER)
        ledger["capability_model"]["projects"][0]["modules"][0]["caps"].append({
            "code": "P.CAP.Z.99", "name": "幽灵", "domain": "CAP", "level": 1,
            "level_code": "L1", "evidence": {},
        })
        with self.assertRaises(ModuleRowError) as ctx:
            _build(registry=registry, ledger=ledger)
        self.assertGreaterEqual(len(ctx.exception.problems), 2)

    def test_check_detects_tampered_model(self):
        """模型被手改过 → 自检必须抓到（摘要对不上）。"""
        model = _build()
        model["rows"][0]["cells"]["current"]["count"] = 999
        problems = check_module_row(model)
        self.assertTrue(problems)
        self.assertTrue(any("摘要" in p for p in problems))

    def test_check_detects_broken_row_alignment(self):
        """四个状态格被改成不同行号 → 自检必须抓到（行对齐被破坏）。"""
        model = _build()
        model["rows"][0]["grid"]["current"]["row"] = 999
        problems = check_module_row(model)
        self.assertTrue(any("共用同一个行号" in p for p in problems))


class ModuleRowRenderTest(unittest.TestCase):
    """HTML 产出：单文件、零外链、三种模式可切、能读。"""

    def setUp(self):
        self.model = _build()
        self.html = render_module_row(self.model)

    def test_single_file_no_external_resource(self):
        """单文件、零外部依赖——离线可看。"""
        self.assertNotIn("<script src=", self.html)
        self.assertNotIn("<link rel=\"stylesheet\"", self.html)
        self.assertNotIn("http://", self.html)
        self.assertNotIn("https://", self.html)

    def test_three_compare_modes_present(self):
        """三种比对模式都可切。"""
        for mode in ("side", "overlay", "diff"):
            self.assertIn(f'data-mode="{mode}"', self.html)
        self.assertIn("setMode(", self.html)

    def test_modes_share_the_same_row_numbers(self):
        """切模式不重排：三种模式里的行号来自同一份行清单。"""
        numbers = set()
        for chunk in self.html.split('data-row="')[1:]:
            numbers.add(chunk.split('"')[0])
        side = [c.split('"')[0] for c in
                self.html.split('class="matrix sideonly"')[1]
                .split('class="matrix overlayonly"')[0].split('data-row="')[1:]]
        overlay = [c.split('"')[0] for c in
                   self.html.split('class="matrix overlayonly"')[1]
                   .split('class="matrix diffonly"')[0].split('data-row="')[1:]]
        diff = [c.split('"')[0] for c in
                self.html.split('class="matrix diffonly"')[1].split('data-row="')[1:]]
        self.assertEqual(side, overlay)
        self.assertEqual(side, diff)

    def test_chinese_primary_label_and_code_subtitle(self):
        """中文主标签 + 能力码副标题。"""
        self.assertIn("能力甲", self.html)
        self.assertIn("P.CAP.A.01", self.html)

    def test_module_path_shown(self):
        """模块树带路径与层级缩进。"""
        self.assertIn("core/sub", self.html)
        self.assertIn("padding-left:12px", self.html)

    def test_evidence_state_colors_are_fixed(self):
        """四态用固定配色（项目既有色板，不是随机色）。"""
        for hexv in ("#2e7d32", "#c62828", "#ef6c00", "#5c6b7a"):
            self.assertIn(hexv, self.html)

    def test_drill_down_shows_impl_and_evidence_source(self):
        """点能力点能看到 impl / 单测 / 测试记录 / 证据来源。"""
        self.assertIn("实现载体（impl）", self.html)
        self.assertIn("单测与测试记录", self.html)
        self.assertIn("证据来源与四态", self.html)
        self.assertIn("toggleCap(", self.html)

    def test_module_expand_toggle_present(self):
        """点模块可展开能力点清单。"""
        self.assertIn("toggleMod(", self.html)

    def test_footer_has_digest_and_sources(self):
        """页脚给可复算信息：输入文件 sha256 + 模型摘要。"""
        self.assertIn("模型摘要（sha256）", self.html)
        self.assertIn(self.model["digest"], self.html)
        self.assertIn("governance/DECISION_LEDGER.json", self.html)

    def test_no_absolute_path_leaked(self):
        """不泄露机器绝对路径。"""
        self.assertNotIn(str(REPO_ROOT), self.html)

    def test_goal_column_states_not_registered(self):
        """目标列如实说明未登记（页头说明一次，格子给短标记）。"""
        self.assertIn("目标未登记", self.html)

    def test_render_is_deterministic(self):
        """同输入必得同输出（逐字节）。"""
        self.assertEqual(render_module_row(_build()), self.html)


class ModuleRowCliTest(unittest.TestCase):
    """CLI 层：module-row 子命令（含确认门）。"""

    def _run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "blueprint.cli", *args],
            cwd=str(REPO_ROOT), capture_output=True, text=True)

    def _fixtures(self, tmp: str) -> tuple[str, str, str, str]:
        graph = Path(tmp) / "graph.json"
        ledger = Path(tmp) / "DECISION_LEDGER.json"
        registry = Path(tmp) / "registry.json"
        evidence = Path(tmp) / "EVIDENCE_LEDGER.json"
        graph.write_text(json.dumps(GRAPH, ensure_ascii=False), encoding="utf-8")
        ledger.write_text(json.dumps(LEDGER, ensure_ascii=False), encoding="utf-8")
        registry.write_text(json.dumps(REGISTRY, ensure_ascii=False), encoding="utf-8")
        evidence.write_text(json.dumps(EVIDENCE, ensure_ascii=False), encoding="utf-8")
        return (str(graph), str(ledger), str(registry), str(evidence))

    def test_module_row_is_registered_in_gated_commands(self):
        """module-row 也是出图命令 → 必须登记进确认门管辖名单。"""
        from blueprint.cli import GATED_COMMANDS
        self.assertIn("module-row", GATED_COMMANDS)

    def test_cli_renders_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            graph, ledger, registry, evidence = self._fixtures(tmp)
            out = Path(tmp) / "out.html"
            proc = self._run("module-row", "--graph", graph, "--ledger", ledger,
                             "--registry", registry, "--evidence", evidence,
                             "--out", str(out))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(out.is_file())
            self.assertIn("四状态对照", out.read_text(encoding="utf-8"))

    def test_cli_json_outputs_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            graph, ledger, registry, evidence = self._fixtures(tmp)
            proc = self._run("module-row", "--graph", graph, "--ledger", ledger,
                             "--registry", registry, "--evidence", evidence, "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["schema"], SCHEMA)
            self.assertIn("summary", payload)

    def test_cli_missing_file_exits_one(self):
        """缺文件 → 参数错误（退出 1），不是崩栈。"""
        proc = self._run("module-row", "--graph", "/tmp/definitely-not-here.json",
                         "--ledger", str(REPO_ROOT / "governance" / "DECISION_LEDGER.json"))
        self.assertEqual(proc.returncode, 1)
        self.assertIn("文件不存在", proc.stderr)

    def test_cli_inconsistent_data_fails_without_writing_file(self):
        """**假绿检测（CLI 层）**：数据不一致时退出 2，且**不得产出文件**。"""
        with tempfile.TemporaryDirectory() as tmp:
            graph, ledger, registry, evidence = self._fixtures(tmp)
            bad = json.loads(Path(registry).read_text(encoding="utf-8"))
            bad["modules"][0]["caps"].append({
                "name": "能力丙", "domain": "CAP", "impl": ["core/c.py"]})
            Path(registry).write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
            out = Path(tmp) / "out.html"
            proc = self._run("module-row", "--graph", graph, "--ledger", ledger,
                             "--registry", registry, "--evidence", evidence,
                             "--out", str(out))
            self.assertEqual(proc.returncode, 2)
            self.assertFalse(out.exists(), "数据不一致时仍产出了图纸")

    def test_cli_gate_blocks_when_not_confirmed(self):
        """确认门：人没点头不许出图，也不许产出文件。"""
        with tempfile.TemporaryDirectory() as tmp:
            graph, ledger, registry, evidence = self._fixtures(tmp)
            intent = Path(tmp) / "intent.json"
            intent.write_text(json.dumps({
                "schema": "intent-restate/0",
                "raw_intent": "画模块图",
                "restatement": "画模块图",
                "intents": ["code"],
                "capabilities": [],
                "write_scope": ["none"],
                "open_questions": [],
                "goal": {"description": "验证版面", "success_criteria": [
                    {"id": "c1", "metric": "invariant_all", "op": "eq", "target": True}]},
                "blueprints": [],
            }, ensure_ascii=False), encoding="utf-8")
            out = Path(tmp) / "out.html"
            proc = self._run("module-row", "--graph", graph, "--ledger", ledger,
                             "--registry", registry, "--evidence", evidence,
                             "--intent-file", str(intent), "--out", str(out))
            self.assertEqual(proc.returncode, 2)
            self.assertFalse(out.exists(), "确认门阻断后仍产出了图纸")


class ModuleRowHealthTest(unittest.TestCase):
    """聚焦钻取的健康度：**颜色必须由事实复算，不许人工编造**。"""

    def test_health_rule_version_in_model(self):
        from blueprint.module_row import HEALTH_RULE
        model = _build()
        self.assertEqual(model["health_rule"], HEALTH_RULE)
        self.assertEqual(model["health_rule"], "health-rule/1")
        for row in model["rows"]:
            self.assertEqual(row["health"]["rule"], HEALTH_RULE)

    def test_level_is_highest_severity_signal(self):
        """档位 = 最高严重度信号，不是写死的颜色。"""
        for row in _build()["rows"]:
            h = row["health"]
            sev = [s["severity"] for s in h["signals"]]
            if not row["capabilities"]:
                want = "empty"
            elif "critical" in sev:
                want = "critical"
            elif "warning" in sev:
                want = "warning"
            else:
                want = "ok"
            self.assertEqual(h["level"], want, row["label"])

    def test_health_colors_reuse_evidence_palette(self):
        """四档配色直接复用证据四态色板，不另发明一套。"""
        from blueprint.module_row import HEALTH_LEVELS, STATE_COLOR
        expect = {
            "critical": STATE_COLOR["bound_mismatch"],
            "warning": STATE_COLOR["path_only"],
            "ok": STATE_COLOR["bound_match"],
            "empty": STATE_COLOR["missing"],
        }
        for level, (fg, bg) in expect.items():
            self.assertEqual(HEALTH_LEVELS[level]["fg"], fg)
            self.assertEqual(HEALTH_LEVELS[level]["bg"], bg)

    def test_health_facts_match_cells(self):
        """健康度的每个数字都能在四列事实里找到出处。"""
        for row in _build()["rows"]:
            f = row["health"]["facts"]
            cur = row["cells"]["current"]
            self.assertEqual(f["capability_count"], cur["count"])
            self.assertEqual(f["evidence_counts"], cur["states"])
            self.assertEqual(f["evidence_total"], sum(cur["states"].values()))
            self.assertEqual(f["plan_count"], row["cells"]["plan"]["count"])
            self.assertEqual(f["impact_module_count"],
                             row["cells"]["impact"]["affected_module_count"])

    def test_empty_module_is_grey_not_green(self):
        """目录存在但没能力点 → 无登记（灰），不许冒充健康。"""
        row = next(r for r in _build()["rows"] if r["path"] == "empty")
        self.assertEqual(row["health"]["level"], "empty")
        self.assertEqual(row["health"]["level_label"], "无登记")
        self.assertIn("no_capability", [s["id"] for s in row["health"]["signals"]])

    def test_plan_pending_is_warning(self):
        """规划积压（队列 + 高优先工作项）→ 需关注。"""
        row = next(r for r in _build()["rows"] if r["path"] == "core/sub")
        self.assertEqual(row["health"]["level"], "warning")
        ids = [s["id"] for s in row["health"]["signals"]]
        self.assertIn("plan_pending", ids)
        self.assertIn("work_high", ids)

    def test_path_only_alone_does_not_decide_level(self):
        """**仅路径证据不决定档位**：否则所有有数据的模块会同色。"""
        ledger = copy.deepcopy(LEDGER)
        ledger["capability_model"]["next_queue"] = []
        ledger["work_items"] = []
        row = next(r for r in _build(ledger=ledger)["rows"] if r["path"] == "core/sub")
        self.assertEqual(row["health"]["level"], "ok")
        sig = {s["id"]: s for s in row["health"]["signals"]}
        self.assertIn("evidence_weak", sig)
        self.assertEqual(sig["evidence_weak"]["severity"], "info")

    def test_mismatch_turns_critical(self):
        """摘要不符是硬伤 → 立刻转红，且信号数字可回算。"""
        evidence = copy.deepcopy(EVIDENCE)
        evidence["capabilities"]["P.CAP.A.01"]["evidence"][0]["state"] = "bound_mismatch"
        row = next(r for r in _build(evidence=evidence)["rows"] if r["path"] == "core")
        self.assertEqual(row["health"]["level"], "critical")
        sig = {s["id"]: s for s in row["health"]["signals"]}
        self.assertEqual(sig["evidence_mismatch"]["fact"], 1)

    def test_missing_turns_critical(self):
        """声明载体缺失是硬伤 → 转红。"""
        evidence = copy.deepcopy(EVIDENCE)
        evidence["capabilities"]["P.CAP.A.01"]["missing"] = ["core/gone.py"]
        row = next(r for r in _build(evidence=evidence)["rows"] if r["path"] == "core")
        self.assertEqual(row["health"]["level"], "critical")
        sig = {s["id"]: s for s in row["health"]["signals"]}
        self.assertEqual(sig["evidence_missing"]["fact"], 1)

    def test_unassigned_module_is_critical(self):
        """有能力点却没归属目录 → 转红，双重硬伤都在信号里。"""
        ledger = copy.deepcopy(LEDGER)
        ledger["capability_model"]["projects"][0]["modules"][0]["caps"][1]["evidence"] = {
            "impl": [], "unit_test": [], "test_record": [], "governance": [],
        }
        registry = copy.deepcopy(REGISTRY)
        registry["modules"][0]["caps"][1]["impl"] = []
        evidence = copy.deepcopy(EVIDENCE)
        evidence["capabilities"]["P.CAP.B.02"]["evidence"] = []
        evidence["capabilities"]["P.CAP.B.02"]["missing"] = []
        row = next(r for r in _build(ledger=ledger, registry=registry,
                                     evidence=evidence)["rows"]
                   if r["id"] == "module:(unassigned)")
        self.assertEqual(row["health"]["level"], "critical")
        ids = [s["id"] for s in row["health"]["signals"]]
        self.assertIn("unmapped_capability", ids)
        self.assertIn("capability_without_evidence", ids)

    def test_check_catches_tampered_health(self):
        """手改档位（想给红色刷成绿色）→ 自检必须抓到。"""
        model = _build()
        self.assertEqual(model["rows"][0]["health"]["level"], "ok")
        model["rows"][0]["health"]["level"] = "critical"
        problems = check_module_row(model)
        self.assertTrue(any("健康度" in p for p in problems))

    def test_digest_changes_when_health_fact_changes(self):
        """健康度进了摘要：事实变了摘要必须跟着变。"""
        evidence = copy.deepcopy(EVIDENCE)
        evidence["capabilities"]["P.CAP.A.01"]["evidence"][0]["state"] = "bound_mismatch"
        self.assertNotEqual(_build()["digest"], _build(evidence=evidence)["digest"])

    def test_health_summary_counts_match_rows(self):
        model = _build()
        self.assertEqual(sum(model["health_summary"].values()), len(model["rows"]))
        for level, count in model["health_summary"].items():
            self.assertEqual(count, len([r for r in model["rows"]
                                         if r["health"]["level"] == level]))


class ModuleRowFocusTest(unittest.TestCase):
    """聚焦钻取视图：首屏健康总览 + 点击展开四状态，原对账表折叠保留。"""

    def setUp(self):
        self.model = _build()
        self.html = render_module_row(self.model)

    def test_overview_grid_present(self):
        self.assertIn('class="overview"', self.html)
        self.assertIn('class="hgrid"', self.html)
        self.assertIn('class="hcard ', self.html)
        self.assertIn("健康总览", self.html)

    def test_empty_cards_hidden_by_default(self):
        """19 张灰卡默认收起，不淹掉真正的问题。"""
        self.assertIn('class="hcard lv-empty hidden"', self.html)
        self.assertIn("toggleEmpty(", self.html)
        self.assertIn("显示无登记模块", self.html)

    def test_cards_sorted_by_health(self):
        import re
        levels = re.findall(r'data-level="([a-z]+)"', self.html)
        self.assertEqual(levels[0], "warning")     # core/sub 唯一需关注
        self.assertLess(levels.index("warning"), levels.index("ok"))
        self.assertLess(levels.index("ok"), levels.index("empty"))

    def test_one_focus_doc_per_module(self):
        import re
        ids = re.findall(r'class="focus-doc hidden" id="fd-(\d+)"', self.html)
        self.assertEqual(len(ids), len(self.model["rows"]))
        self.assertIn('id="focus-panel"', self.html)
        self.assertIn('id="focus-empty"', self.html)

    def test_focus_doc_has_four_state_columns(self):
        self.assertIn('class="focus-grid"', self.html)
        for title in ("目标", "现状", "规划", "影响"):
            self.assertIn(f'<div class="focus-head">{title}', self.html)

    def test_click_drill_handlers_present(self):
        self.assertIn("focusCard(", self.html)
        self.assertIn("closeFocus(", self.html)
        self.assertIn('onclick="focusCard(0)"', self.html)

    def test_rule_explained_on_page(self):
        """页面自己说清颜色怎么来的——不让人猜是不是编的。"""
        self.assertIn("颜色只按事实判定", self.html)
        self.assertIn("health-rule/1", self.html)
        self.assertIn("不决定颜色", self.html)

    def test_full_table_folded_but_present(self):
        self.assertIn('<details class="matrix-wrap">', self.html)
        self.assertIn("完整对账表", self.html)
        self.assertIn('class="matrix sideonly"', self.html)

    def test_focus_reuses_same_capability_facts(self):
        self.assertIn("能力甲", self.html)
        self.assertIn("P.CAP.A.01", self.html)
        self.assertIn("实现载体（impl）", self.html)


if __name__ == "__main__":
    unittest.main()
