"""规则只剩 id＋标题＋checked_by 索引；机械规则集只有账本不变量与既有检查。"""
from __future__ import annotations
MODULE_ID = "meta"

import json
import unittest

from _base import ROOT

import ontology
import system_model as M

R_IDS = [f"R{i}" for i in range(1, 14)]
RUL_IDS = ["RUL-SOURCED", "RUL-DIGEST", "RUL-HUMAN-REVIEW", "RUL-NO-PRESSURE"]


def design_rules() -> list[dict]:
    return json.loads((ROOT / M.DESIGN).read_text(encoding="utf-8"))["rules"]


class RuleIndexTest(unittest.TestCase):

    def test_rules_carry_only_an_index_of_checks(self):
        rules = design_rules()
        self.assertEqual([r["id"] for r in rules], RUL_IDS)
        for r in rules:
            self.assertTrue(r["title"] and r["checked_by"], r["id"])
            self.assertFalse({"text", "mechanical"} & set(r), r["id"])
        self.assertEqual(sorted(M.RULE_INDEX), sorted(R_IDS))

    def test_every_landing_exists_and_says_whether_it_blocks(self):
        refs = [ref for _, checked_by in M.RULE_INDEX.values() for ref in checked_by]
        refs += [ref for r in design_rules() for ref in r["checked_by"]]
        for ref in refs:
            row = M.resolve_check(ref)
            self.assertTrue(row["present"], ref)
        self.assertFalse(M.resolve_check("stage:stage_system_model")["blocking"])
        self.assertTrue(M.resolve_check("stage:stage_ontology")["blocking"])
        self.assertTrue(M.resolve_check("invariant:agent_notes_valid")["blocking"])
        for bad in ("invariant:nope", "stage:stage_nope", "test:tests/nope.py", "x:y"):
            self.assertFalse(M.resolve_check(bad)["present"], bad)
        for rid, (_, checked_by) in M.RULE_INDEX.items():
            self.assertTrue(any(M.resolve_check(r)["blocking"] for r in checked_by), rid)
        for r in design_rules():
            self.assertTrue(any(M.resolve_check(x)["blocking"] for x in r["checked_by"]),
                            r["id"])
        self.assertEqual(len(ontology.invariant_ids(ROOT)), 35)

    def test_landings_enforce_the_behaviour_and_not_only_the_shape(self):
        # 只查引用形状的不变量挡不住「经验没人消费」与「人批准门被拆掉」。
        self.assertIn("test:tests/core/test_lesson_handoff.py", M.RULE_INDEX["R8"][1])
        self.assertIn("test:tests/meta/test_agent_gateway.py", M.RULE_INDEX["R10"][1])

    def test_diagnose_reports_unmapped_rules_only(self):
        gaps = M.diagnose()["gaps"]
        self.assertEqual(gaps["unmapped_rules"], [])
        for old in ("unbound_rules", "ontology_external_rules", "unbound_governance_rules"):
            self.assertNotIn(old, gaps)

    def test_missing_landing_is_reported(self):
        original = M.RULE_INDEX["R4"]
        M.RULE_INDEX["R4"] = (original[0], ["stage:stage_gone"])
        try:
            self.assertEqual(M.unmapped_rules(), ["R4"])
            self.assertTrue(any("R4" in e for e in M.check()["errors"]))
        finally:
            M.RULE_INDEX["R4"] = original


if __name__ == "__main__":
    unittest.main()
