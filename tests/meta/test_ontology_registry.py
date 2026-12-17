"""ONTOLOGY.json 是唯一的型別登記；system model 只引用它、只做來源核實。"""
from __future__ import annotations
MODULE_ID = "meta"

import json
import unittest

from _base import ROOT

import ontology
import system_model as M

ADDED = ("Event", "StateMachine", "Rule", "Contract")


class SingleTypeRegistryTest(unittest.TestCase):

    def setUp(self):
        self.onto = ontology.build(ROOT)
        self.types = {t["id"]: t for t in self.onto["entity_types"]}

    def test_types_in_use_are_registered_and_unused_ones_removed(self):
        self.assertEqual(len(self.types), 19)
        self.assertFalse({"Claim", "Outcome", "Pattern"} & set(self.types))
        for name in ADDED:
            path, _, field = self.types[name]["source_ref"].partition("#")
            self.assertTrue((ROOT / path).is_file(), name)
            self.assertTrue(field, name)

    def test_every_relation_end_is_a_registered_type(self):
        for rel in self.onto["relations"]:
            self.assertIn(rel["domain"], self.types, rel["id"])
            self.assertIn(rel["range"], self.types, rel["id"])
        ranges = {r["id"]: r["range"] for r in self.onto["relations"]}
        self.assertEqual(ranges["generalizesFrom"], "Event")

    def test_projection_keeps_no_type_list_of_its_own(self):
        proj = M.build_ontology_projection("sha256:x")
        self.assertNotIn("defined", proj)
        self.assertNotIn("sourced_types", proj)
        self.assertEqual([c["id"] for c in proj["source_checks"]], list(ADDED))
        for row in proj["source_checks"]:
            self.assertEqual(row["source_ref"], self.types[row["id"]]["source_ref"])
        total = len(self.onto["entity_types"]) + len(self.onto["relations"])
        self.assertEqual(proj["coverage"]["defined_types"], total)

    def test_unregistered_type_or_mismatched_source_is_not_verified(self):
        original = M.load
        for mutate, expected in (
                (lambda t: t.update(id="Gone"), "未登記"),
                (lambda t: t.update(source_ref="x.json#y"), "不符")):
            def load(rel, mutate=mutate):
                data = original(rel)
                if rel == M.ONTOLOGY:
                    mutate(next(t for t in data["entity_types"] if t["id"] == "Event"))
                return data
            M.load = load
            try:
                proj = M.build_ontology_projection("sha256:x")
            finally:
                M.load = original
            self.assertEqual([c["id"] for c in proj["missing_types"]], ["Event"])
            self.assertIn(expected, proj["missing_types"][0]["verify_error"])


if __name__ == "__main__":
    unittest.main()
