"""L-2 契约面机械判准：唯一宣告点、glob 展开求交、无字串前缀假阳性、复述门接入。"""
MODULE_ID = "routing"
import json
import tempfile
import unittest
from pathlib import Path

from _base import ROOT
from contract_files import (CONTRACT_GLOBS, contract_paths, contract_surface,
                            expand_scopes, touches_contract)
from intent_restate import SCHEMA, attach_contract_surface


class ContractFilesTest(unittest.TestCase):
    def test_contract_set_has_single_declaration_point(self):
        required = {
            "governance/registry.json", "governance/DECISION_LEDGER.json",
            "governance/ASSET_MANIFEST.json", "intent.json",
            "src/contracts/*", "templates/*",
            "experts/*/EXPERT.md", "skills/*/SKILL.md",
        }
        self.assertEqual(set(CONTRACT_GLOBS), required)
        paths = contract_paths(ROOT)
        self.assertIn("governance/DECISION_LEDGER.json", paths)
        self.assertIn("governance/registry.json", paths)
        self.assertTrue(any(p.startswith("templates/") for p in paths))
        self.assertTrue(any(p.startswith("skills/") and p.endswith("SKILL.md") for p in paths))
        self.assertEqual(paths, sorted(set(paths)))

    def test_semantic_tokens_map_to_actual_write_target(self):
        for token in ("entries", "lessons.items", "governance_meta", "lifecycle",
                      "docs.registry", "docs.obligations"):
            with self.subTest(token=token):
                self.assertEqual(expand_scopes(ROOT, [token]),
                                 ["governance/DECISION_LEDGER.json"])

    def test_src_glob_does_not_false_positive(self):
        """反例固化：字串前缀比对会把 src/** 算作触及 src/contracts/*。"""
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "src").mkdir()
            (root / "src" / "other.py").write_text("x")
            self.assertEqual(expand_scopes(root, ["src/**"]), ["src/other.py"])
            self.assertEqual(touches_contract(root, ["src/**"]), [])
            self.assertFalse(contract_surface(root, ["src/**"])["touches"])

    def test_rename_task_hits_via_semantic_tokens_not_src_glob(self):
        scopes = ["src/**", "governance_meta", "lifecycle"]
        surface = contract_surface(ROOT, scopes)
        self.assertTrue(surface["touches"])
        self.assertEqual(surface["contract_hits"], ["governance/DECISION_LEDGER.json"])
        self.assertNotIn("src/contracts", " ".join(surface["contract_hits"]))

    def test_literal_scope_survives_missing_file(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            expanded = expand_scopes(root, ["governance/registry.json"])
            self.assertIn("governance/registry.json", expanded)
            self.assertEqual(touches_contract(root, ["governance/registry.json"]),
                             ["governance/registry.json"])

    def test_none_and_unknown_are_not_contract_hits(self):
        self.assertEqual(expand_scopes(ROOT, ["none"]), [])
        self.assertEqual(touches_contract(ROOT, ["none"]), [])

    def test_deterministic_and_read_only(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "governance").mkdir()
            (root / "governance" / "registry.json").write_text("{}")
            (root / "templates").mkdir()
            (root / "templates" / "x.py").write_text("x")
            scopes = ["governance_meta", "templates/*"]
            snapshot = lambda: {p.relative_to(root).as_posix(): p.read_bytes()
                                for p in root.rglob("*") if p.is_file()}
            before = snapshot()
            a = contract_surface(root, scopes)
            b = contract_surface(root, scopes)
            self.assertEqual(json.dumps(a, sort_keys=True), json.dumps(b, sort_keys=True))
            self.assertEqual(before, snapshot())


class RestateIntegrationTest(unittest.TestCase):
    def _result(self, verdict="allow"):
        return {"schema": SCHEMA, "verdict": verdict, "checks": [],
                "evidence": {}, "recomputed": True}

    def test_legacy_intent_verdict_unchanged(self):
        intent = {"write_scope": ["governance_meta"]}
        out = attach_contract_surface(self._result(), ROOT, intent)
        self.assertEqual(out["verdict"], "allow")
        self.assertEqual(out["checks"], [])
        self.assertTrue(out["contract_surface"]["touches"])

    def test_forged_declaration_is_need_clarification(self):
        intent = {"write_scope": ["governance_meta"], "requires_architecture": False}
        out = attach_contract_surface(self._result(), ROOT, intent)
        self.assertEqual(out["verdict"], "need_clarification")
        bad = next(c for c in out["checks"] if c["id"] == "architecture_recomputed")
        self.assertEqual(bad["status"], "need_clarification")
        self.assertTrue(out["contract_surface"]["touches"])

    def test_matching_declaration_stays_allow(self):
        intent = {"write_scope": ["governance_meta"], "requires_architecture": True}
        out = attach_contract_surface(self._result(), ROOT, intent)
        self.assertEqual(out["verdict"], "allow")
        self.assertEqual(out["checks"], [])


if __name__ == "__main__":
    unittest.main()
