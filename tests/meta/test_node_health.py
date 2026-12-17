"""执行覆盖层的 health 由证据派生，不手填。

公式只用注入输入验证：测试读现行 test_report 的结论会让一次红报告永远红下去。
"""
from __future__ import annotations
MODULE_ID = "meta"

import json
import unittest

from _base import ROOT

import system_model as M


def health(lifecycle="unknown", refs=(), overall="pass", stale=(), tier=None):
    return M.node_health(lifecycle, list(refs), overall, set(stale), tier)


class NodeHealthFormulaTest(unittest.TestCase):

    def test_accepted_current_evidence_and_passing_report_is_ok(self):
        self.assertEqual(health("accepted", ["E"]), ("ok", "project-report"))

    def test_failing_or_missing_report_and_stale_evidence_fail(self):
        for overall in ("fail", None):
            self.assertEqual(health("accepted", ["E"], overall), ("fail", "project-report"))
        self.assertEqual(health("accepted", ["E"], stale=["E"]), ("fail", "stale-evidence"))

    def test_declared_or_unaccepted_evidence_is_warn(self):
        self.assertEqual(health(tier="declared"), ("warn", "declared-only"))
        self.assertEqual(health("executed", ["E"]), ("warn", "unaccepted-evidence"))

    def test_no_evidence_is_unknown_even_when_report_fails(self):
        self.assertEqual(health(overall="fail"), ("unknown", "no-evidence"))


class OverlayDerivationTest(unittest.TestCase):

    def test_committed_overlay_carries_derived_health_and_basis(self):
        disk = json.loads((ROOT / M.EXECUTION_OVERLAYS).read_text(encoding="utf-8"))
        self.assertIn("整份", disk["health_note"])
        want = {i["node_id"]: (i["health"], i["health_basis"])
                for i in M.build_execution_overlays(disk["model_digest"])["items"]}
        got = {i["node_id"]: (i["health"], i["health_basis"]) for i in disk["items"]}
        self.assertEqual(got, want)

    def test_report_verdict_drives_health_and_execution_digest(self):
        original = M.report_overall
        seen = {}
        try:
            for verdict in ("pass", "fail"):
                M.report_overall = lambda verdict=verdict: verdict
                seen[verdict] = M.build_execution_overlays("sha256:x")
        finally:
            M.report_overall = original
        with_evidence = [i for i in seen["fail"]["items"] if i["evidence_refs"]]
        self.assertTrue(with_evidence)
        self.assertEqual({i["health"] for i in with_evidence}, {"fail"})
        self.assertNotEqual(seen["pass"]["execution_digest"], seen["fail"]["execution_digest"])


if __name__ == "__main__":
    unittest.main()
