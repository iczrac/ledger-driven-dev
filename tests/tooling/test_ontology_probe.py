"""tests/tooling/test_ontology_probe.py — 本体对账探针的对账纪律。

覆盖四层：
1. 判红机制：图上出现、本体没定义的节点类型 / 关系 → 逐一点名；
2. 判绿条件：图上每个词汇本体都有定义 → ok=true；
3. 缺口清单方向：本体声明了、图上画不出来 → 信息项，不算红；
4. CLI 纪律：诊断版不拦（退出 0）、--strict 才拦（退出 2）、坏结构 fail-closed。

MODULE_ID = "tooling"
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.ontology_probe import (     # noqa: E402
    GRAPH_SCHEMA,
    ONTO_SCHEMA,
    SCHEMA,
    probe_ontology,
)

MODULE_ID = "tooling"

PROBE = [_ROOT / "scripts" / "ontology_probe.py"]


def _onto() -> dict:
    """与真实本体同形的迷你本体：3 实体 / 2 关系。"""
    return {
        "schema": ONTO_SCHEMA,
        "entity_types": [{"id": "Project"}, {"id": "Module"}, {"id": "Capability"}],
        "relations": [{"id": "contains"}, {"id": "verifiedBy"}],
    }


def _graph(node_types: list[str], edge_kinds: list[str]) -> dict:
    nodes = [{"id": f"n{i}", "type": t, "label": t}
             for i, t in enumerate(node_types)]
    edges = [{"from": "n0", "to": "n1", "kind": k} for k in edge_kinds]
    return {"schema": GRAPH_SCHEMA, "nodes": nodes, "edges": edges}


class ProbeMechanismTest(unittest.TestCase):
    """判红机制：图上出现、本体没定义 → 名字逐一点名。"""

    def test_undeclared_node_type_is_named(self):
        # 真实仓现状的缩影：module 在本体里，system 不在
        report = probe_ontology(_graph(["module", "system"], []), _onto())
        self.assertEqual(report["undeclared_node_types"], ["system"])
        self.assertFalse(report["ok"])

    def test_undeclared_relation_is_named(self):
        report = probe_ontology(_graph(["module"], ["contains", "depends"]), _onto())
        self.assertEqual(report["undeclared_relations"], ["depends"])
        self.assertFalse(report["ok"])

    def test_case_insensitive_entity_match(self):
        # module ↔ Module：大小写不敏感的精确名匹配，没有别的变换
        report = probe_ontology(_graph(["module", "capability"], []), _onto())
        self.assertEqual(report["undeclared_node_types"], [])
        self.assertEqual(report["bound_node_types"],
                         {"capability": "Capability", "module": "Module"})

    def test_exact_relation_match_no_fuzzy(self):
        # contains ↔ contains 精确命中；dependsOn 也不行（没有模糊匹配）
        report = probe_ontology(_graph(["module"], ["contains"]), _onto())
        self.assertEqual(report["undeclared_relations"], [])
        report = probe_ontology(_graph(["module"], ["dependson"]), _onto())
        self.assertEqual(report["undeclared_relations"], ["dependson"])

    def test_ok_when_all_vocabulary_declared(self):
        report = probe_ontology(_graph(["module", "capability"], ["contains", "verifiedBy"]),
                       _onto())
        self.assertTrue(report["ok"])
        self.assertEqual(report["summary"]["undeclared"], 0)


class CoverageGapTest(unittest.TestCase):
    """缺口清单：本体声明了、图上画不出来 → 信息项，不算红。"""

    def test_undrawable_entities_listed_not_red(self):
        # 本体有 Project，图上没画 → 出现在缺口清单，ok 不因此变假
        report = probe_ontology(_graph(["module"], []), _onto())
        self.assertIn("Project", report["undrawable_entities"])
        self.assertIn("Capability", report["undrawable_entities"])
        self.assertEqual(report["summary"]["undrawable_entities"], 2)

    def test_undrawable_relations_listed_not_red(self):
        report = probe_ontology(_graph(["module"], ["contains"]), _onto())
        self.assertIn("verifiedBy", report["undrawable_relations"])
        self.assertEqual(report["summary"]["undrawable_relations"], 1)

    def test_counts_reflect_graph(self):
        report = probe_ontology(_graph(["module", "module", "system"],
                       ["contains", "contains", "depends"]), _onto())
        self.assertEqual(report["counts"]["nodes_by_type"]["module"], 2)
        self.assertEqual(report["counts"]["nodes_by_type"]["system"], 1)
        self.assertEqual(report["counts"]["edges_by_kind"]["depends"], 1)


class FailClosedTest(unittest.TestCase):
    """结构不对 → 抛 ValueError，绝不输出「没对上账也报绿」的报告。"""

    def test_bad_graph_schema_raises(self):
        with self.assertRaises(ValueError):
            probe_ontology({"schema": "blueprint-graph/9", "nodes": [], "edges": []},
                           _onto())

    def test_bad_onto_schema_raises(self):
        with self.assertRaises(ValueError):
            probe_ontology(_graph(["module"], []), {"schema": "ledger-ontology/9"})

    def test_missing_nodes_raises(self):
        with self.assertRaises(ValueError):
            probe_ontology({"schema": GRAPH_SCHEMA}, _onto())

    def test_empty_entity_types_raises(self):
        onto = _onto()
        onto["entity_types"] = []
        with self.assertRaises(ValueError):
            probe_ontology(_graph(["module"], []), onto)


class CliTest(unittest.TestCase):
    """CLI 纪律：诊断版不拦、--strict 才拦、文件缺失是参数错。"""

    def _write(self, d: Path, name: str, data: dict) -> str:
        p = d / name
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return str(p)

    def _run(self, *cli_args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, *PROBE, *cli_args],
                              capture_output=True, text=True, cwd=str(_ROOT))

    def test_diagnostic_mode_exits_zero_even_when_red(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            g = self._write(d, "g.json", _graph(["module", "system"], ["depends"]))
            o = self._write(d, "o.json", _onto())
            r = self._run("--graph", g, "--onto", o)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("system", r.stdout)
            self.assertIn("depends", r.stdout)

    def test_strict_exits_two_when_undeclared(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            g = self._write(d, "g.json", _graph(["module", "system"], []))
            o = self._write(d, "o.json", _onto())
            r = self._run("--graph", g, "--onto", o, "--strict")
            self.assertEqual(r.returncode, 2)

    def test_strict_exits_zero_when_clean(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            g = self._write(d, "g.json", _graph(["module"], ["contains"]))
            o = self._write(d, "o.json", _onto())
            r = self._run("--graph", g, "--onto", o, "--strict")
            self.assertEqual(r.returncode, 0)

    def test_json_output_shape(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            g = self._write(d, "g.json", _graph(["module"], ["contains"]))
            o = self._write(d, "o.json", _onto())
            r = self._run("--graph", g, "--onto", o, "--json")
            self.assertEqual(r.returncode, 0)
            data = json.loads(r.stdout)
            self.assertEqual(data["schema"], SCHEMA)
            self.assertIn("undeclared_node_types", data)
            self.assertIn("undrawable_entities", data)

    def test_missing_file_is_usage_error(self):
        r = self._run("--graph", "/no/such/graph.json")
        self.assertEqual(r.returncode, 1)

    def test_bad_schema_is_usage_error_not_crash(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            g = self._write(d, "g.json", {"schema": "nope"})
            r = self._run("--graph", str(g))
            self.assertEqual(r.returncode, 1)


class RealRepoSmokeTest(unittest.TestCase):
    """真实仓对账：探针必须如实暴露已知缺口（system / component / depends）。"""

    def test_real_repo_gap_is_reported(self):
        g = _ROOT / "docs" / "generated" / "ONTOLOGY.json"
        if not g.is_file():          # 派生文件不在就跳过（CI 环境兜底）
            self.skipTest("docs/generated/ONTOLOGY.json 不存在")
        graph_p = _ROOT / ".tmp_probe_graph.json"
        graph_p.write_text(json.dumps(
            _graph(["system", "module", "capability", "component"],
                   ["contains", "depends"]), ensure_ascii=False), encoding="utf-8")
        try:
            r = subprocess.run(
                [sys.executable, *PROBE, "--graph", str(graph_p),
                 "--onto", str(g), "--json"],
                capture_output=True, text=True, cwd=str(_ROOT))
            self.assertEqual(r.returncode, 0, r.stderr)
            data = json.loads(r.stdout)
            self.assertFalse(data["ok"])   # 现状就是红：图纸词汇本体没全定义
            self.assertEqual(set(data["undeclared_node_types"]),
                             {"system", "component"})
            self.assertEqual(data["undeclared_relations"], ["depends"])
            # 16 个实体里只有 3 个画得出来——用户的原始发现必须被数字证实
            self.assertEqual(data["counts"]["ontology_entity_types"], 16)
            self.assertEqual(data["summary"]["drawable_entities"], 2)
        finally:
            graph_p.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
