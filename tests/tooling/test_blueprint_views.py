"""领域模型切入图纸：领域节点、realizes 边、C4 视图手改即漂移。"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

MODULE_ID = "tooling"

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests"))
from _base import sample_project  # noqa: E402
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from blueprint.graph import build_from_source  # noqa: E402
from blueprint.views import check_views, write_views  # noqa: E402

REGISTRY = sample_project() / "governance" / "registry.json"


class DomainBlueprintTest(unittest.TestCase):
    def test_demo_graph_has_domain_nodes_and_realizes(self) -> None:
        graph = build_from_source(sample_project(), REGISTRY)
        ids = {n["id"] for n in graph["nodes"] if n["type"] == "domain"}
        self.assertEqual(ids, {"domain:Order", "domain:PriceQuote"})
        realizes = {(e["from"], e["to"]) for e in graph["edges"] if e["kind"] == "realizes"}
        self.assertIn(("capability:DEMO.CORE.ORDER.01", "domain:Order"), realizes)
        self.assertIn(("capability:DEMO.CORE.PRICE.02", "domain:PriceQuote"), realizes)

    def test_context_view_is_the_domain_slice(self) -> None:
        from blueprint.views import slice_views
        graph = build_from_source(sample_project(), REGISTRY)
        context = slice_views(graph)["context"]
        labels = {n["id"] for n in context["nodes"]}
        self.assertEqual(labels, {"system:root", "domain:Order", "domain:PriceQuote"})

    def test_hand_edit_is_drift(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            write_views(sample_project(), REGISTRY, out)
            self.assertEqual(check_views(sample_project(), REGISTRY, out), [])
            path = out / "context.json"
            doc = json.loads(path.read_text(encoding="utf-8"))
            doc["nodes"][0]["label"] = "手改"
            path.write_text(json.dumps(doc), encoding="utf-8")
            errors = check_views(sample_project(), REGISTRY, out)
            self.assertTrue(any("context.json" in err for err in errors))

    def test_repo_without_domain_model_is_unchanged(self) -> None:
        graph = build_from_source(ROOT, ROOT / "governance" / "registry.json")
        self.assertFalse(any(n["type"] == "domain" for n in graph["nodes"]))
        self.assertFalse(any(e["kind"] == "realizes" for e in graph["edges"]))


if __name__ == "__main__":
    unittest.main()
