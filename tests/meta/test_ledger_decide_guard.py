"""ledger_decide 最小 guard：批准、審計事件、鎖與回滾的契約測試。"""
MODULE_ID = "meta"

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT

SCRIPT = ROOT / "scripts" / "ledger_decide.py"


def _fixture(root: Path) -> Path:
    gov = root / "governance"
    gov.mkdir(parents=True, exist_ok=True)
    ledger = {
        "schema": "decision-ledger/1",
        "entries": [],
        "history": {"events": []},
        "capability_model": {"next_queue": [
            {"code": "METHOD.GOV.X.99", "action": "補一條決策", "project": "LEDGER",
             "docs": {"plans": [], "impl": [], "unit_tests": []}}]},
    }
    path = gov / "DECISION_LEDGER.json"
    path.write_text(json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


def _run(path: Path, *extra: str):
    return subprocess.run([sys.executable, str(SCRIPT), "--ledger", str(path),
                           "--code", "METHOD.GOV.X.99",
                           "--title", "LEDGER · 測試 · 最小 guard",
                           "--rationale", "契約測試", *extra],
                          capture_output=True, text=True)


class LedgerDecideGuardTest(unittest.TestCase):
    def test_enforce_rejects_missing_approval_without_writing(self):
        with tempfile.TemporaryDirectory() as td:
            path = _fixture(Path(td))
            before = path.read_bytes()
            r = _run(path, "--enforce")
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("缺欄位", r.stdout + r.stderr)
            self.assertEqual(path.read_bytes(), before)

    def test_shadow_warns_but_writes(self):
        with tempfile.TemporaryDirectory() as td:
            path = _fixture(Path(td))
            r = _run(path)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            self.assertIn("[GATE][SHADOW]", r.stderr)

    def test_approved_write_appends_audit_event(self):
        with tempfile.TemporaryDirectory() as td:
            path = _fixture(Path(td))
            r = _run(path, "--approved-by", "owner", "--reason", "item:42#test",
                     "--approval-ref", "item:42#e1", "--enforce", "--json")
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
            data = json.loads(r.stdout)
            self.assertEqual(data["mode"], "enforce")
            ledger = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(len(ledger["entries"]), 1)
            events = ledger["history"]["events"]
            self.assertEqual(len(events), 1)
            ev = events[0]
            self.assertEqual(ev["id"], "EV-DEC-001")
            self.assertEqual(ev["seq"], 1)
            self.assertTrue(ev["fingerprint_before"])
            self.assertTrue(ev["fingerprint_after"])
            self.assertEqual((ev["changes"] or {})["approved_by"], "owner")
            self.assertEqual((ev["changes"] or {})["approval_ref"], "item:42#e1")


if __name__ == "__main__":
    unittest.main()
