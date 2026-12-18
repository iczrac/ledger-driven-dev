"""CI 要验的是实际提交的状态：重产证之前，先唯读核对已提交的投影同代。"""
MODULE_ID = "meta"
import json
import re
import subprocess
import sys
import unittest

from _base import ROOT, private_repo

CI = ROOT / ".github" / "workflows" / "ci.yml"


def projections(root):
    return subprocess.run([sys.executable, str(root / "scripts/system_model.py"), "--json",
                           "projections"], cwd=root, capture_output=True, text=True)


class CommittedProjectionsTest(unittest.TestCase):
    def test_committed_projections_are_same_generation(self):
        proc = projections(ROOT)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertEqual(json.loads(proc.stdout)["drifted"], [])

    def test_drift_after_a_report_change_is_red_and_named(self):
        root = private_repo()
        report = root / "governance/test_report.json"
        original = report.read_text(encoding="utf-8")
        self.addCleanup(report.write_text, original, encoding="utf-8")
        data = json.loads(original)
        data["summary"]["total"] = int(data["summary"]["total"]) + 1
        report.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        proc = projections(root)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("product_views", json.loads(proc.stdout)["drifted"])

    def test_ci_checks_before_it_regenerates_the_report(self):
        text = CI.read_text(encoding="utf-8")
        evidence = text[text.index("  evidence:"):text.index("  matrix:")]
        check = evidence.index("system_model.py --json projections")
        rebuild = evidence.index("rebuild_all.py --target . --approved-by ci --force")
        self.assertLess(check, rebuild, "要先核对已提交状态，再换报告")

    def test_ci_passes_the_push_base_to_the_doc_gate(self):
        text = CI.read_text(encoding="utf-8")
        self.assertRegex(text, r'github\.event\.before')
        self.assertRegex(text, r"LDD_DOC_BASE_SOURCE")
        self.assertRegex(text, r"merge-base .*github\.base_ref|github\.base_ref.*merge-base")
        for job in ("evidence", "matrix"):
            block = text[text.index(f"  {job}:"):]
            self.assertIn("LDD_DOC_BASE", block.split("\n  matrix:")[0] if job == "evidence" else block)


if __name__ == "__main__":
    unittest.main()
