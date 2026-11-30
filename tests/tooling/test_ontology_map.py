"""本体行的契约测试（含负向探针）。

归属模块：tooling。

锁死：判定复用 ontology_probe（不重造）、黑户词 fail-closed、覆盖数自洽、
缺口附本体原始定义、图不写盘。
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
sys.path.insert(0, str(REPO_ROOT / "scripts"))

from blueprint.ontology_map import (  # noqa: E402
    SCHEMA, OntologyMapError, build_ontology_map, check_ontology_map,
)
from blueprint.render_ontology_map import render_ontology_map  # noqa: E402
from ontology_probe import probe_ontology  # noqa: E402

GRAPH = {
    "schema": "blueprint-graph/1", "root": ".",
    "nodes": [
        {"id": "system:root", "type": "system", "label": "系统", "path": None, "meta": {}},
        {"id": "module:core", "type": "module", "label": "core", "path": "core", "meta": {}},
        {"id": "component:core/a.py", "type": "component", "label": "a.py", "path": "core/a.py", "meta": {}},
        {"id": "capability:P.CAP.A.01", "type": "capability", "label": "能力甲", "path": None, "meta": {}},
    ],
    "edges": [
        {"from": "system:root", "to": "module:core", "kind": "contains"},
        {"from": "module:core", "to": "component:core/a.py", "kind": "contains"},
        {"from": "component:core/a.py", "to": "component:core/a.py", "kind": "depends"},
    ],
}

ONTO = {
    "schema": "ledger-ontology/1",
    "entity_types": [
        {"id": "System", "bc": "BC-DOMAIN", "source": "system root"},
        {"id": "Module", "bc": "BC-DOMAIN", "source": "modules[]"},
        {"id": "Component", "bc": "BC-DOMAIN", "source": "components[]"},
        {"id": "Capability", "bc": "BC-DOMAIN", "source": "capabilities[]"},
        {"id": "Decision", "bc": "BC-FACT", "source": "entries[]"},
        {"id": "Evidence", "bc": "BC-VERIFY", "source": "test_results"},
    ],
    "relations": [
        {"id": "contains", "domain": "System", "range": "Module", "cardinality": "1..N",
         "derivation": "contains edges"},
        {"id": "depends", "domain": "Component", "range": "Component", "cardinality": "0..N",
         "derivation": "depends edges"},
        {"id": "decides", "domain": "Decision", "range": "Capability", "cardinality": "0..N",
         "derivation": "decision refs"},
    ],
}


def _build(**overrides) -> dict:
    args = {"graph": copy.deepcopy(GRAPH), "onto": copy.deepcopy(ONTO),
            "sources": {"graph.json": "d" * 64}}
    args.update(overrides)
    return build_ontology_map(**args)


class OntologyMapModelTest(unittest.TestCase):
    def test_schema_and_shape(self):
        m = _build()
        self.assertEqual(m["schema"], SCHEMA)
        self.assertEqual(m["root"], ".")

    def test_verdict_reuses_probe_not_reimplemented(self):
        """画得出/画不出来自 ontology_probe，不在图上另判。"""
        raw = probe_ontology(GRAPH, ONTO)
        m = _build()
        self.assertEqual(m["probe"]["undeclared_node_types"],
                         raw["undeclared_node_types"])
        self.assertEqual([e["id"] for e in m["drawn_entities"]],
                         sorted(raw["bound_node_types"].values()))
        self.assertEqual([e["id"] for e in m["undrawn_entities"]],
                         raw["undrawable_entities"])
        self.assertEqual([e["id"] for e in m["drawn_relations"]],
                         sorted(raw["bound_relations"]))
        self.assertEqual([e["id"] for e in m["undrawn_relations"]],
                         raw["undrawable_relations"])

    def test_real_repo_coverage(self):
        """真实仓事实：18 实体画得出 4，8 关系画得出 2。"""
        graph_path = Path("/tmp/graph_latest.json")
        if not graph_path.exists():
            self.skipTest("真实仓 graph 扫描产物不在（/tmp/graph_latest.json）")
        onto = json.loads((REPO_ROOT / "docs" / "generated" / "ONTOLOGY.json").read_text(
            encoding="utf-8"))
        graph = json.loads(graph_path.read_text(encoding="utf-8"))
        probe = probe_ontology(graph, onto)
        self.assertEqual(probe["counts"]["ontology_entity_types"], 18)
        self.assertEqual(probe["counts"]["ontology_relations"], 8)
        self.assertEqual(probe["summary"]["drawable_entities"], 4)
        self.assertEqual(probe["summary"]["drawable_relations"], 2)

    def test_coverage_counts_are_consistent(self):
        m = _build()
        cur = m["cells"]["current"]
        self.assertEqual(cur["entities_drawn"] + cur["entities_undrawn"],
                         cur["entities_total"])
        self.assertEqual(len(m["drawn_entities"]), cur["entities_drawn"])
        self.assertEqual(len(m["undrawn_entities"]), cur["entities_undrawn"])

    def test_gaps_carry_ontology_source(self):
        """缺口附本体原始定义与来源，不是裸 id。"""
        m = _build()
        dec = next(e for e in m["undrawn_entities"] if e["id"] == "Decision")
        self.assertEqual(dec["bc"], "BC-FACT")
        self.assertEqual(dec["source"], "entries[]")
        rel = next(e for e in m["undrawn_relations"] if e["id"] == "decides")
        self.assertIn("Decision", rel["detail"])

    def test_blind_spots_grouped_by_bc(self):
        m = _build()
        groups = {g["bc"]: g["entities"] for g in m["blind_spots_by_bc"]}
        self.assertIn("Decision", groups["BC-FACT"])
        self.assertIn("Evidence", groups["BC-VERIFY"])

    def test_goal_and_plan_honest(self):
        m = _build()
        self.assertFalse(m["cells"]["goal"]["available"])
        self.assertFalse(m["cells"]["plan"]["available"])
        self.assertIn("未登记", m["cells"]["goal"]["note"])
        self.assertIn("不编造", m["cells"]["plan"]["note"])

    def test_digest_stable_and_changes(self):
        self.assertEqual(_build()["digest"], _build()["digest"])
        onto = copy.deepcopy(ONTO)
        onto["entity_types"].append({"id": "Risk", "bc": "BC-FEEDBACK", "source": "r"})
        self.assertNotEqual(_build()["digest"], _build(onto=onto)["digest"])

    def test_model_passes_own_check(self):
        self.assertEqual(check_ontology_map(_build()), [])


class OntologyMapFalseGreenTest(unittest.TestCase):
    def test_blacklisted_node_type_raises(self):
        """图上用了本体没定义的节点类型 → fail-closed。"""
        g = copy.deepcopy(GRAPH)
        g["nodes"].append({"id": "ghost:1", "type": "ghost", "label": "黑户",
                           "path": None, "meta": {}})
        with self.assertRaises(OntologyMapError) as ctx:
            _build(graph=g)
        self.assertTrue(any("黑户词" in p for p in ctx.exception.problems))

    def test_blacklisted_relation_raises(self):
        g = copy.deepcopy(GRAPH)
        g["edges"].append({"from": "system:root", "to": "module:core", "kind": "ghost_rel"})
        with self.assertRaises(OntologyMapError):
            _build(graph=g)

    def test_bad_schema_raises(self):
        onto = copy.deepcopy(ONTO)
        onto["schema"] = "wrong"
        with self.assertRaises(OntologyMapError):
            _build(onto=onto)

    def test_check_catches_tampered_counts(self):
        m = _build()
        m["cells"]["current"]["entities_drawn"] = 999
        problems = check_ontology_map(m)
        self.assertTrue(any("对不上" in p or "摘要" in p for p in problems))

    def test_render_does_not_write_ledger(self):
        before = (REPO_ROOT / "governance" / "DECISION_LEDGER.json").read_bytes()
        render_ontology_map(_build())
        after = (REPO_ROOT / "governance" / "DECISION_LEDGER.json").read_bytes()
        self.assertEqual(before, after)


class OntologyMapRenderTest(unittest.TestCase):
    def setUp(self):
        self.model = _build()
        self.html = render_ontology_map(self.model)

    def test_single_file_no_external(self):
        self.assertNotIn("<script src=", self.html)
        self.assertNotIn("<link rel=\"stylesheet\"", self.html)
        self.assertNotIn("http://", self.html)
        self.assertNotIn("https://", self.html)

    def test_coverage_shown(self):
        self.assertIn("实体类型覆盖", self.html)
        self.assertIn("关系类型覆盖", self.html)
        self.assertIn("失明点", self.html)
        self.assertIn("4<small> / 6", self.html)  # 4/6 drawn in fixture

    def test_gap_table_has_source(self):
        self.assertIn("画不出的语义", self.html)
        self.assertIn("entries[]", self.html)
        self.assertIn("BC-VERIFY", self.html)

    def test_blackword_definition_shown(self):
        self.assertIn("黑户词", self.html)

    def test_goal_plan_honest_shown(self):
        self.assertIn("不编造", self.html)

    def test_footer_has_digest(self):
        self.assertIn("模型摘要", self.html)
        self.assertIn(self.model["digest"], self.html)

    def test_render_deterministic(self):
        self.assertEqual(render_ontology_map(_build()), self.html)


class OntologyMapCliTest(unittest.TestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-m", "blueprint.cli", *args],
                              cwd=str(REPO_ROOT), capture_output=True, text=True)

    def _fixtures(self, tmp: str) -> tuple[str, str]:
        p = Path(tmp)
        (p / "graph.json").write_text(json.dumps(GRAPH, ensure_ascii=False), encoding="utf-8")
        (p / "onto.json").write_text(json.dumps(ONTO, ensure_ascii=False), encoding="utf-8")
        return str(p / "graph.json"), str(p / "onto.json")

    def test_registered_in_gated_commands(self):
        from blueprint.cli import GATED_COMMANDS
        self.assertIn("ontology-map", GATED_COMMANDS)

    def test_cli_renders_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            g, o = self._fixtures(tmp)
            out = Path(tmp) / "out.html"
            proc = self._run("ontology-map", "--graph", g, "--onto", o, "--out", str(out))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("本体行", out.read_text(encoding="utf-8"))

    def test_cli_json_outputs_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            g, o = self._fixtures(tmp)
            proc = self._run("ontology-map", "--graph", g, "--onto", o, "--json")
            self.assertEqual(proc.returncode, 0, proc.stderr)
            payload = json.loads(proc.stdout)
            self.assertEqual(payload["schema"], SCHEMA)
            self.assertEqual(payload["cells"]["current"]["entities_total"], 6)

    def test_cli_blackword_fails_without_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            g, o = self._fixtures(tmp)
            bad = json.loads(Path(g).read_text(encoding="utf-8"))
            bad["nodes"].append({"id": "ghost:1", "type": "ghost", "label": "黑户",
                                 "path": None, "meta": {}})
            Path(g).write_text(json.dumps(bad, ensure_ascii=False), encoding="utf-8")
            out = Path(tmp) / "out.html"
            proc = self._run("ontology-map", "--graph", g, "--onto", o, "--out", str(out))
            self.assertEqual(proc.returncode, 2)
            self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
