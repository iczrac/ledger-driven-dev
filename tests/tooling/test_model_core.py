"""圖紙檢查核心（下游可用）的契約測試：`model_core.py check --root <專案>`。

每個用例都用自己的暫存專案，不讀也不改 ledger 的模型檔。
"""
MODULE_ID = "tooling"

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT
from system_model import digest

SCRIPT = ROOT / "scripts" / "model_core.py"
CHARTER = "governance/system-model/goal_charter.json"
DESIGN = "governance/system-model/blueprint_design.json"
LANDING = "tests/test_order.py"
SOURCE = f"{CHARTER}#success_criteria.C1"
# ledger 自己的產物、模型檔與規則代號：下游的輸出裡一個都不許出現。
LEDGER_ONLY = re.compile(
    r"RUL-SOURCED|RUL-DIGEST|RUL-HUMAN-REVIEW|RUL-NO-PRESSURE|\bR(?:[1-9]|1[0-3])\b|"
    r"registry|build_loop|scene|ontology|governance_edges|execution|capacity|"
    r"product|projection|verification/|\.html|視圖|容量|本體|投影", re.I)


def _charter() -> dict:
    return {
        "schema": "goal-charter/1", "id": "GOAL-DEMO", "title": "示範",
        "state": "signed", "problem": "要一個能下單的小工具",
        "scope": {"in": ["下單"], "out": ["退款"]},
        "assumptions": ["單人使用"],
        "success_criteria": [{"id": "C1", "metric": "order.ok", "target": "能下單",
                              "how_to_measure": "跑測試"}],
        "abandon_condition": "沒人用就停",
        "approval": {"approved_by": "owner", "at": "2026-12-21"},
    }


def _node(**extra) -> dict:
    return {"state": "designed", "metric": "unknown", "source_ref": SOURCE, **extra}


def _design() -> dict:
    """最小圖紙：2 個能力、1 個模組、1 條規則、1 個存在的測試落點。"""
    return {
        "schema": "blueprint-design/1", "id": "BP-DEMO", "state": "draft",
        "provenance": "ai-inferred", "goal_ref": {"id": "GOAL-DEMO"},
        "capabilities": [_node(id="CAP-ORDER", name="下單"),
                         _node(id="CAP-PRICE", name="算價")],
        "module_groups": [_node(id="MOD-ORDER", name="訂單",
                                realizes=["CAP-ORDER", "CAP-PRICE"], ports=[])],
        "rules": [_node(id="RUL-PRICE", title="價格不得為負",
                        checked_by=[f"test:{LANDING}"])],
        "test_intents": [],
    }


class ModelCoreTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="ldd-core-")
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        self.write(LANDING, "def test_price():\n    assert True\n")

    def write(self, rel: str, text: str) -> None:
        path = self.project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def check(self, design: dict | None = None) -> tuple[int, dict, str]:
        charter, design = _charter(), design or _design()
        design["goal_ref"]["digest"] = digest(charter)
        self.write(CHARTER, json.dumps(charter, ensure_ascii=False))
        self.write(DESIGN, json.dumps(design, ensure_ascii=False))
        return self.run_core()

    def run_core(self, *args: str) -> tuple[int, dict, str]:
        res = subprocess.run(
            [sys.executable, str(SCRIPT), "check", "--root", str(self.project), "--json",
             *args], capture_output=True, text=True, cwd=self.project)
        try:
            report = json.loads(res.stdout)
        except json.JSONDecodeError:
            report = {}
        return res.returncode, report, res.stdout + res.stderr

    def assert_no_ledger_noise(self, out: str) -> None:
        self.assertEqual(LEDGER_ONLY.findall(out.replace(str(self.project), "")), [], out)

    def test_minimal_blueprint_passes_without_ledger_noise(self):
        rc, report, out = self.check()
        self.assertEqual(rc, 0, out)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["warnings"], [])
        self.assertEqual(report["counts"]["capabilities"], 2)
        self.assertEqual(report["counts"]["module_groups"], 1)
        self.assertEqual(report["counts"]["rules"], 1)
        self.assert_no_ledger_noise(out)
        text = subprocess.run([sys.executable, str(SCRIPT), "check", "--root",
                               str(self.project)], capture_output=True, text=True)
        self.assertEqual(text.returncode, 0, text.stdout + text.stderr)
        self.assert_no_ledger_noise(text.stdout + text.stderr)
        self.assertFalse((self.project / "verification").exists(), "只讀檢查不得寫檔")

    def test_one_module_is_not_an_error(self):
        design = _design()
        design["capabilities"] = design["capabilities"][:1]
        design["module_groups"][0]["realizes"] = ["CAP-ORDER"]
        rc, report, out = self.check(design)
        self.assertEqual(rc, 0, out)
        self.assertEqual(report["counts"]["module_groups"], 1)

    def test_missing_landing_fails_and_names_it(self):
        design = _design()
        design["rules"][0]["checked_by"] = [f"test:{LANDING}", "test:tests/test_nope.py",
                                            "script:scripts/nope.sh"]
        rc, report, out = self.check(design)
        self.assertEqual(rc, 1, out)
        self.assertEqual(len(report["errors"]), 2, out)
        for ref in ("test:tests/test_nope.py", "script:scripts/nope.sh"):
            self.assertTrue(any("RUL-PRICE" in e and ref in e for e in report["errors"]), out)
        self.assert_no_ledger_noise(out)

    def test_landing_resolves_against_the_project_not_the_ledger(self):
        ref = "test:tests/tooling/test_model_core.py"
        design = _design()
        design["rules"][0]["checked_by"] = [ref]
        rc, report, out = self.check(design)
        self.assertEqual(rc, 1, out)
        self.assertTrue(any(ref in e for e in report["errors"]), out)

    def test_landing_outside_the_project_or_of_unknown_kind_fails(self):
        bad = [f"test:{SCRIPT}", f"test:../{self.project.name}-x/t.py",
               "invariant:history_chain_consistent", "tests/test_order.py"]
        outside = self.project.parent / f"{self.project.name}-x"
        outside.mkdir()
        self.addCleanup(outside.rmdir)
        (outside / "t.py").write_text("", encoding="utf-8")
        self.addCleanup((outside / "t.py").unlink)
        for ref in bad:
            with self.subTest(ref=ref):
                design = _design()
                design["rules"][0]["checked_by"] = [ref]
                rc, report, out = self.check(design)
                self.assertEqual(rc, 1, out)
                self.assertTrue(any(ref in e for e in report["errors"]), out)

    def test_rule_without_landing_fails_even_when_ids_repeat(self):
        design = _design()
        design["rules"].insert(0, _node(id="RUL-PRICE", title="同號規則", checked_by=[]))
        rc, report, out = self.check(design)
        self.assertEqual(rc, 1, out)
        self.assertTrue(any("RUL-PRICE" in e and "checked_by" in e
                            for e in report["errors"]), out)

    def test_structural_errors_are_reported_without_rule_codes(self):
        design = _design()
        design["state"] = "approved"
        design["module_groups"][0]["realizes"].append("CAP-GONE")
        design["module_groups"][0]["ports"] = [_node(direction="out", type="x/1")]
        rc, report, out = self.check(design)
        self.assertEqual(rc, 1, out)
        joined = "\n".join(report["errors"])
        for part in ("CAP-GONE", "ai-inferred", "port 缺 id"):
            self.assertIn(part, joined)
        self.assert_no_ledger_noise(out)

    def test_charter_edit_breaks_the_binding(self):
        self.assertEqual(self.check()[0], 0)
        charter = _charter()
        charter["title"] = "改過"
        self.write(CHARTER, json.dumps(charter, ensure_ascii=False))
        rc, report, out = self.run_core()
        self.assertEqual(rc, 1, out)
        self.assertTrue(any("goal_ref.digest" in e for e in report["errors"]), out)

    def test_missing_or_broken_model_file_is_said_plainly(self):
        rc, _, out = self.run_core()
        self.assertEqual(rc, 1, out)
        self.assertIn(CHARTER, out)
        self.write(CHARTER, "{")
        rc, _, out = self.run_core()
        self.assertEqual(rc, 1, out)
        self.assertIn(CHARTER, out)
        self.assertNotIn("Traceback", out)


if __name__ == "__main__":
    unittest.main()
