"""行为主张绑测试：文档里的 claim 锚点必须解析到真实测试方法。"""
MODULE_ID = "meta"
import ast
import json
import re
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT

ANCHOR = re.compile(r"<!--\s*claim:\s*(.*?)\s*-->")
TARGET = re.compile(r"^(tests/[\w./-]+\.py)::(\w+)\.(test_\w+)$")


def anchors() -> list[tuple[str, str]]:
    # 行内代码里的锚点是写法示例，不算主张。
    return [(path.name, target)
            for path in sorted((ROOT / "docs").glob("0*.md"))
            for target in ANCHOR.findall(
                re.sub(r"`[^`\n]*`", "", path.read_text(encoding="utf-8")))]


def resolves(target: str) -> bool:
    match = TARGET.match(target)
    if not match or not (ROOT / match.group(1)).is_file():
        return False
    tree = ast.parse((ROOT / match.group(1)).read_text(encoding="utf-8"))
    return any(isinstance(node, ast.ClassDef) and node.name == match.group(2)
               and any(isinstance(fn, ast.FunctionDef) and fn.name == match.group(3)
                       for fn in node.body)
               for node in tree.body)


class DocClaimAnchorTest(unittest.TestCase):
    def test_every_anchor_resolves_to_a_test_method(self):
        for doc, target in anchors():
            with self.subTest(doc=doc, anchor=target):
                self.assertTrue(resolves(target))

    def test_known_fact_errors_are_anchored(self):
        """item 118 抓到的五处事实错误，正确描述旁都要有锚点。"""
        by_doc = {doc[:2] for doc, _ in anchors()}
        self.assertTrue({"03", "04", "05", "06"} <= by_doc, by_doc)
        self.assertGreaterEqual(len(anchors()), 5)

    def test_missing_method_does_not_resolve(self):
        self.assertFalse(resolves("tests/meta/test_doc_claims.py::DocClaimAnchorTest.test_nope"))


class DocumentedBehaviorTest(unittest.TestCase):
    """既有用例没有直接断言的文档主张。"""

    def test_level_is_highest_evidence_not_a_ladder(self):
        from build_capability_model import judge_level
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "test_x.py").write_text("pass\n", encoding="utf-8")
            level, ev = judge_level(root, root, ".", {}, [], [],
                                    declared_tests=["test_x.py"], declared_records=[])
        self.assertEqual(ev["impl"], [])
        self.assertEqual(level, 3)

    def test_denied_apply_leaves_no_audit(self):
        from test_agent_gateway import base_req, governed_copy, ns, tree_hash
        from agent_gateway import request
        with governed_copy() as (_tmp, target):
            before = tree_hash(target)
            res = request(target, ns(**{**base_req(target), "apply": True}))
            self.assertEqual(res["decision"], "deny", res)
            self.assertEqual(tree_hash(target), before)

    def test_restate_gate_does_not_read_registry_codes(self):
        from intent_restate import validate
        code = "DEMO.API.QUERY.01"
        registry = {"modules": [{"code": "API", "caps": [{"code": code}]}]}
        ledger = {"capability_model": {"projects": [], "next_queue": []}, "work_items": []}
        intent = {"schema": "intent-restate/0", "raw_intent": f"帮我补 {code}",
                  "restatement": f"对 {code} 补测试记录。", "intents": ["code"],
                  "capabilities": [code], "write_scope": ["docs/test_records/**"],
                  "open_questions": []}
        self.assertEqual(validate(intent, registry, ledger)["verdict"], "reject")

    def test_skeleton_digest_ignores_exactly_the_data_segments(self):
        from board_contract import skeleton_digest
        html = (ROOT / "templates/index.html.template").read_text(encoding="utf-8")
        baseline = skeleton_digest(html)
        for old, new in (("const EMBED = {", 'const EMBED = {"x":1,'),
                         ("const ONTO_TERMS = [", "const ONTO_TERMS = [1,")):
            with self.subTest(segment=old):
                self.assertIn(old, html)
                self.assertEqual(skeleton_digest(html.replace(old, new, 1)), baseline)
        from goal_window import GOAL_WINDOW_RE, inject
        self.assertRegex(html, GOAL_WINDOW_RE)
        self.assertEqual(skeleton_digest(inject(html, {"x": 1})), baseline)
        self.assertNotEqual(skeleton_digest(html.replace("<style>", "<style>a{}", 1)), baseline)

    def test_upgrade_complete_allows_not_applicable(self):
        from test_upgrade import project_copy
        from upgrade import apply, verify
        with project_copy() as (_tmp, target):
            apply(target, "张三")
            (target / "governance" / "test_report.json").unlink(missing_ok=True)
            result = verify(target)
        states = {c["id"]: c["status"] for c in result["checks"]}
        self.assertEqual(states["evidence_rebaseline"], "na", states)
        self.assertTrue(result["upgrade_complete"], states)


if __name__ == "__main__":
    unittest.main()
