"""数据流行的契约测试（含负向探针）。

归属模块：tooling。

这一行要证明：数据流图是从图纸 depends 边算出来的，不是画师编排的。所以锁死：

1. 流入/流出就是 depends 的正反向，热点按被依赖度，阈值可复算；
2. 影响是反向传递闭包，不是一跳邻居；
3. 目标列在 goals.items 为空时如实说未登记，不拿依赖冒充目标；
4. 图不写盘、手改模型被自检抓住。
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

from blueprint.data_flow import (  # noqa: E402
    HEALTH_ORDER, SCHEMA, DataFlowError, build_data_flow, check_data_flow,
)
from blueprint.render_data_flow import render_data_flow  # noqa: E402

GRAPH = {
    "schema": "blueprint-graph/1", "root": ".",
    "nodes": [
        {"id": "system:root", "type": "system", "label": "系统", "path": None, "meta": {}},
        {"id": "module:core", "type": "module", "label": "core", "path": "core", "meta": {}},
        {"id": "component:core/a.py", "type": "component", "label": "a.py", "path": "core/a.py", "meta": {}},
        {"id": "component:core/b.py", "type": "component", "label": "b.py", "path": "core/b.py", "meta": {}},
        {"id": "component:core/c.py", "type": "component", "label": "c.py", "path": "core/c.py", "meta": {}},
        {"id": "component:core/d.py", "type": "component", "label": "d.py", "path": "core/d.py", "meta": {}},
        {"id": "capability:P.CAP.A.01", "type": "capability", "label": "能力甲", "path": None, "meta": {"code": "P.CAP.A.01"}},
    ],
    "edges": [
        {"from": "system:root", "to": "module:core", "kind": "contains"},
        {"from": "capability:P.CAP.A.01", "to": "component:core/a.py", "kind": "contains"},
        {"from": "component:core/b.py", "to": "component:core/a.py", "kind": "depends"},
        {"from": "component:core/c.py", "to": "component:core/b.py", "kind": "depends"},
        {"from": "component:core/d.py", "to": "component:core/c.py", "kind": "depends"},
    ],
}

REGISTRY = {
    "project": {"code": "P", "name": "示例"},
    "modules": [{"code": "CAP", "name": "能力模块", "caps": [
        {"name": "能力甲", "domain": "A", "impl": ["core/a.py"],
         "tests": [], "test_records": []},
    ]}],
}

LEDGER = {
    "goals": {"schema": "goals/1", "items": []},
    "capability_model": {
        "projects": [{"code": "P", "modules": [{
            "code": "P.CAP", "name": "能力模块",
            "caps": [{"code": "P.CAP.A.01", "name": "能力甲", "domain": "A",
                      "level": 3, "level_code": "L3"}],
        }]}],
        "next_queue": [],
    },
    "work_items": [],
}

EVIDENCE = {"capabilities": {
    "P.CAP.A.01": {"evidence": [{"path": "core/a.py", "sha256": "a" * 64,
                                 "kind": "impl", "state": "bound_match"}], "missing": []},
}, "sources": {"core/a.py": {"sha256": "a" * 64, "exists": True, "tracked": True}}}


def _build(**overrides) -> dict:
    args = {"graph": copy.deepcopy(GRAPH), "ledger": copy.deepcopy(LEDGER),
            "registry": copy.deepcopy(REGISTRY), "evidence": copy.deepcopy(EVIDENCE),
            "sources": {"graph.json": "d" * 64}}
    args.update(overrides)
    return build_data_flow(**args)


def _row(model: dict, path: str) -> dict:
    return next(r for r in model["rows"] if r["path"] == path)


class DataFlowModelTest(unittest.TestCase):
    def test_schema_and_shape(self):
        m = _build()
        self.assertEqual(m["schema"], SCHEMA)
        self.assertEqual(m["root"], ".")
        self.assertEqual(m["summary"]["depends_edges"], 3)
        self.assertEqual(m["summary"]["components"], 4)

    def test_in_out_are_reverse_of_depends(self):
        m = _build()
        # b→a, c→b, d→c，所以 a 被 b 依赖、b 被 c 依赖
        self.assertEqual([x["path"] for x in _row(m, "core/a.py")["in"]], ["core/b.py"])
        self.assertEqual([x["path"] for x in _row(m, "core/b.py")["out"]], ["core/a.py"])

    def test_impact_is_transitive_closure(self):
        """影响是一路传递，不是一跳邻居：a 波及 b/c/d 三个。"""
        m = _build()
        impact = _row(m, "core/a.py")["cells"]["impact"]
        self.assertEqual(impact["affected_components"], 3)
        self.assertEqual(impact["affected_module_paths"], ["core"])

    def test_sink_has_no_impact(self):
        m = _build()
        self.assertEqual(_row(m, "core/d.py")["cells"]["impact"]["affected_components"], 0)

    def test_hotspot_threshold_is_recomputable(self):
        """热点阈值写进模型，且警告档只在达到阈值时出现。"""
        m = _build()
        self.assertEqual(m["hot_degree"], 5)
        for row in m["rows"]:
            if row["health"] == "warning":
                self.assertGreaterEqual(row["cells"]["current"]["in_degree"],
                                        m["hot_degree"])

    def test_hotspot_sorted_first(self):
        """同档按被依赖度降序：最热的排最前。"""
        g = copy.deepcopy(GRAPH)
        # 给 a 增加 5 条入边（达到热点阈值）
        for i in range(5):
            g["nodes"].append({"id": f"component:core/x{i}.py", "type": "component",
                               "label": f"x{i}", "path": f"core/x{i}.py", "meta": {}})
            g["edges"].append({"from": f"component:core/x{i}.py",
                               "to": "component:core/a.py", "kind": "depends"})
        m = _build(graph=g)
        self.assertEqual(m["rows"][0]["path"], "core/a.py")
        self.assertEqual(m["rows"][0]["health"], "warning")

    def test_goal_column_honest_when_empty(self):
        """目标列在 goals.items 为空时说未登记，不拿依赖冒充。"""
        m = _build()
        self.assertFalse(m["goal_registered"])
        for row in m["rows"]:
            self.assertIn("目标未登记", row["cells"]["goal"]["note"])
            self.assertEqual(row["cells"]["goal"]["count"], 0)

    def test_goal_column_works_when_registered(self):
        ledger = copy.deepcopy(LEDGER)
        ledger["goals"]["items"] = [{
            "goal_id": "G-001", "description": "提升能力甲",
            "status": "active", "success_criteria": [
                {"id": "c1", "metric": "level_progress", "target": "P.CAP.A.01"}],
        }]
        m = _build(ledger=ledger)
        self.assertTrue(m["goal_registered"])
        self.assertEqual(_row(m, "core/a.py")["cells"]["goal"]["count"], 1)

    def test_evidence_states_come_from_ledger(self):
        m = _build()
        counts = _row(m, "core/a.py")["cells"]["current"]["evidence"]
        self.assertEqual(counts["bound_match"], 1)
        self.assertEqual(counts["missing"], 0)

    def test_attention_when_carrier_evidence_bad(self):
        ev = copy.deepcopy(EVIDENCE)
        ev["capabilities"]["P.CAP.A.01"]["evidence"][0]["state"] = "bound_mismatch"
        self.assertEqual(_row(_build(evidence=ev), "core/a.py")["health"], "attention")

    def test_plan_reads_queue_and_work(self):
        ledger = copy.deepcopy(LEDGER)
        ledger["capability_model"]["next_queue"] = [
            {"code": "P.CAP.A.01", "name": "能力甲", "action": "升 L4"}]
        ledger["work_items"] = [{"id": "W-1", "scope": "P.CAP.A.01",
                                 "status": "open", "severity": "high", "title": "补测试"}]
        plan = _row(_build(ledger=ledger), "core/a.py")["cells"]["plan"]
        self.assertEqual(plan["count"], 2)
        self.assertEqual(plan["work_items"][0]["id"], "W-1")

    def test_digest_stable_and_changes(self):
        self.assertEqual(_build()["digest"], _build()["digest"])
        ledger = copy.deepcopy(LEDGER)
        ledger["work_items"] = [{"id": "W-1", "scope": "P.CAP.A.01",
                                 "status": "open", "severity": "high", "title": "补测试"}]
        self.assertNotEqual(_build()["digest"], _build(ledger=ledger)["digest"])

    def test_model_passes_own_check(self):
        self.assertEqual(check_data_flow(_build()), [])


class DataFlowFalseGreenTest(unittest.TestCase):
    def test_bad_edge_endpoint_raises(self):
        g = copy.deepcopy(GRAPH)
        g["edges"].append({"from": "component:core/ghost.py",
                           "to": "component:core/a.py", "kind": "depends"})
        with self.assertRaises(DataFlowError) as ctx:
            _build(graph=g)
        self.assertTrue(any("端点不是组件" in p for p in ctx.exception.problems))

    def test_check_catches_tampered_hotspot(self):
        m = _build()
        g = copy.deepcopy(GRAPH)
        for i in range(5):
            g["nodes"].append({"id": f"component:core/x{i}.py", "type": "component",
                               "label": f"x{i}", "path": f"core/x{i}.py", "meta": {}})
            g["edges"].append({"from": f"component:core/x{i}.py",
                               "to": "component:core/a.py", "kind": "depends"})
        m = _build(graph=g)
        row = next(r for r in m["rows"] if r["path"] == "core/a.py")
        row["cells"]["current"]["in_degree"] = 1
        problems = check_data_flow(m)
        self.assertTrue(any("热点" in p or "摘要" in p for p in problems))

    def test_check_catches_tampered_digest(self):
        m = _build()
        m["rows"][0]["cells"]["current"]["in_degree"] = 999
        self.assertTrue(any("摘要" in p for p in check_data_flow(m)))

    def test_render_does_not_write_ledger(self):
        before = (REPO_ROOT / "governance" / "DECISION_LEDGER.json").read_bytes()
        render_data_flow(_build())
        after = (REPO_ROOT / "governance" / "DECISION_LEDGER.json").read_bytes()
        self.assertEqual(before, after)


class DataFlowRenderTest(unittest.TestCase):
    def setUp(self):
        self.model = _build()
        self.html = render_data_flow(self.model)

    def test_single_file_no_external_resource(self):
        self.assertNotIn("<script src=", self.html)
        self.assertNotIn("<link rel=\"stylesheet\"", self.html)
        self.assertNotIn("http://", self.html)
        self.assertNotIn("https://", self.html)

    def test_honest_boundary_declared(self):
        self.assertIn("源码级 import 依赖", self.html)
        self.assertIn("不是运行时的数据流", self.html)

    def test_goal_not_registered_shown(self):
        self.assertIn("目标未登记", self.html)

    def test_four_states_present(self):
        for title in ("现状 · 真实 depends 边", "影响 · 反向依赖闭包", "目标 / 规划"):
            self.assertIn(title, self.html)

    def test_focus_drill_present(self):
        self.assertIn("focusCard(", self.html)
        self.assertEqual(self.html.count('class="focus-doc hidden"'), len(self.model["rows"]))

    def test_empty_cards_hidden_by_default(self):
        """孤立组件默认收起，按钮可展开。"""
        g = copy.deepcopy(GRAPH)
        g["nodes"].append({"id": "component:core/lonely.py", "type": "component",
                           "label": "lonely", "path": "core/lonely.py", "meta": {}})
        html = render_data_flow(_build(graph=g))
        self.assertIn('class="hcard lv-empty hidden"', html)
        self.assertIn("显示无依赖组件", html)

    def test_footer_has_digest(self):
        self.assertIn("模型摘要（sha256）", self.html)
        self.assertIn(self.model["digest"], self.html)

    def test_no_absolute_path_leaked(self):
        self.assertNotIn(str(REPO_ROOT), self.html)

    def test_render_deterministic(self):
        self.assertEqual(render_data_flow(_build()), self.html)


class DataFlowCliTest(unittest.TestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-m", "blueprint.cli", *args],
                              cwd=str(REPO_ROOT), capture_output=True, text=True)

    def _fixtures(self, tmp: str) -> tuple[str, str, str, str]:
        p = Path(tmp)
        for name, obj in (("graph.json", GRAPH), ("ledger.json", LEDGER),
                          ("registry.json", REGISTRY), ("evidence.json", EVIDENCE)):
            (p / name).write_text(json.dumps(obj, ensure_ascii=False), encoding="utf-8")
        return (str(p / "graph.json"), str(p / "ledger.json"),
                str(p / "registry.json"), str(p / "evidence.json"))

    def test_registered_in_gated_commands(self):
        from blueprint.cli import GATED_COMMANDS
        self.assertIn("data-flow", GATED_COMMANDS)

    def test_cli_renders_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            g, l, r, e = self._fixtures(tmp)
            out = Path(tmp) / "out.html"
            proc = self._run("data-flow", "--graph", g, "--ledger", l,
                             "--registry", r, "--evidence", e, "--out", str(out))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("哪个组件改了波及最广", out.read_text(encoding="utf-8"))

    def test_cli_json_outputs_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            g, l, r, e = self._fixtures(tmp)
            proc = self._run("data-flow", "--graph", g, "--ledger", l,
                             "--registry", r, "--evidence", e, "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["schema"], SCHEMA)
            self.assertEqual(payload["summary"]["depends_edges"], 3)

    def test_cli_bad_edge_fails_without_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            g, l, r, e = self._fixtures(tmp)
            bad = json.loads(Path(g).read_text(encoding="utf-8"))
            bad["edges"].append({"from": "component:core/ghost.py",
                                 "to": "component:core/a.py", "kind": "depends"})
            Path(g).write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
            out = Path(tmp) / "out.html"
            proc = self._run("data-flow", "--graph", g, "--ledger", l,
                             "--registry", r, "--evidence", e, "--out", str(out))
            self.assertEqual(proc.returncode, 2)
            self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
