"""活文档门禁：covers 的代码变了，同一提交要改文档正文或记 ack，否则阻断。"""
MODULE_ID = "meta"
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT

SCRIPT = ROOT / "scripts" / "doc_lifecycle.py"
DOC = "docs/01-topic.md"
CODE = "T.CORE.X.01"


class LiveDocGateTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.write("src/a.py", "A = 1\n")
        self.write(DOC, "# 主题\n\n说明。\n\n<!-- gen:x -->\n1\n<!-- /gen -->\n")
        self.write("docs/plans/P_PLAN.md", "# 计划\n")
        self.write("governance/registry.json", json.dumps({"modules": [
            {"code": "T.CORE", "caps": [{"code": CODE, "impl": ["src/*.py"]}]}]}))
        self.meta = {"kind": "rationale", "status": "current", "owner": "h", "role": "writer",
                     "stale_after": "2030-01-01", "source_hash": "0" * 16,
                     "verified": {"signed_by": "h"}, "generated_from": "x",
                     "covers": {"codes": [CODE], "decisions": []}}
        self.write("governance/DECISION_LEDGER.json", json.dumps({
            "ledger_version": "1", "last_updated": "2026-12-01 00:00 HKT", "entries": [],
            "capability_model": {"projects": [], "next_queue": []},
            "history": {"events": []}, "docs": {"registry": {DOC: self.meta}}}))

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def run_cmd(self, *args: str):
        proc = subprocess.run([sys.executable, str(SCRIPT), *args, "--target", str(self.root),
                               "--json"], capture_output=True, text=True)
        return proc.returncode, json.loads(proc.stdout or "{}")

    def ledger(self) -> dict:
        return json.loads((self.root / "governance/DECISION_LEDGER.json").read_text("utf-8"))

    def statuses(self) -> list[str]:
        return [i["status"] for i in self.run_cmd("live")[1]["issues"]]

    def test_missing_baseline_blocks_until_sync(self):
        self.assertEqual(self.run_cmd("live")[0], 1)
        self.assertEqual(self.run_cmd("sync")[0], 0)
        self.assertEqual(self.run_cmd("live")[0], 0)

    def test_code_change_makes_covering_doc_suspect(self):
        self.run_cmd("sync")
        self.write("src/a.py", "A = 2\n")
        code, data = self.run_cmd("live")
        self.assertEqual(code, 1)
        self.assertEqual(data["issues"][0]["path"], DOC)
        self.assertEqual(data["issues"][0]["status"], "code_changed")
        self.assertEqual(data["issues"][0]["files"], ["src/a.py"])
        self.assertEqual(self.run_cmd("sync")[0], 1, "文档没改也没 ack，sync 不得洗白")
        self.assertEqual(self.run_cmd("live")[0], 1)

    def test_added_and_deleted_files_count_as_change(self):
        self.run_cmd("sync")
        self.write("src/b.py", "B = 1\n")
        self.assertEqual(self.statuses(), ["code_changed"])
        (self.root / "src/b.py").unlink()
        (self.root / "src/a.py").unlink()
        self.assertEqual(self.statuses(), ["code_changed"])

    def test_editing_the_doc_body_satisfies(self):
        self.run_cmd("sync")
        self.write("src/a.py", "A = 2\n")
        self.write(DOC, "# 主题\n\n说明改了。\n\n<!-- gen:x -->\n1\n<!-- /gen -->\n")
        self.assertEqual(self.statuses(), ["unsynced"], "提交前仍须 sync 落基线")
        self.assertEqual(self.run_cmd("sync")[0], 0)
        self.assertEqual(self.run_cmd("live")[0], 0)

    def test_regenerated_block_alone_does_not_satisfy(self):
        self.run_cmd("sync")
        self.write("src/a.py", "A = 2\n")
        self.write(DOC, "# 主题\n\n说明。\n\n<!-- gen:x -->\n2\n<!-- /gen -->\n")
        self.assertEqual(self.statuses(), ["code_changed"])
        self.assertEqual(self.run_cmd("sync")[0], 1)

    def test_ack_records_reason_without_touching_signed_fields(self):
        self.run_cmd("sync")
        self.write("src/a.py", "A = 2\n")
        code, _ = self.run_cmd("ack", "--doc", DOC, "--reason", "只改常量值", "--agent", "bot")
        self.assertEqual(code, 0)
        self.assertEqual(self.run_cmd("live")[0], 0)
        ledger = self.ledger()
        self.assertEqual(ledger["docs"]["registry"][DOC], self.meta)
        event = ledger["history"]["events"][-1]
        self.assertEqual(event["type"], "doc_impact_ack")
        self.assertEqual(event["changes"]["reason"], "只改常量值")
        self.assertEqual(event["changes"]["agent"], "bot")
        self.assertEqual(list(event["changes"]["files"]), ["src/a.py"])
        self.write("src/a.py", "A = 3\n")
        self.assertEqual(self.statuses(), ["code_changed"], "ack 只对当时的内容有效")

    def test_ack_requires_reason_agent_and_a_pending_change(self):
        self.run_cmd("sync")
        self.assertEqual(self.run_cmd("ack", "--doc", DOC, "--reason", "r", "--agent", "bot")[0], 2)
        self.write("src/a.py", "A = 2\n")
        self.assertEqual(self.run_cmd("ack", "--doc", DOC, "--agent", "bot")[0], 2)
        self.assertEqual(self.run_cmd("ack", "--doc", DOC, "--reason", "r")[0], 2)

    def test_expired_review_blocks_live_doc_only(self):
        self.run_cmd("sync")
        ledger = self.ledger()
        ledger["docs"]["registry"][DOC]["stale_after"] = "2026-01-01"
        self.write("governance/DECISION_LEDGER.json", json.dumps(ledger))
        self.assertEqual(self.statuses(), ["stale"])
        ledger["docs"]["registry"][DOC]["stale_after"] = "2030-01-01"
        self.write("governance/DECISION_LEDGER.json", json.dumps(ledger))
        self.assertEqual(self.run_cmd("live")[0], 0, "未登记的计划文档仍是 shadow，不进本门禁")

    def test_check_sh_and_finalize_wire_the_gate(self):
        check = (ROOT / "scripts/check.sh").read_text(encoding="utf-8")
        self.assertIn("doc_lifecycle.py live --target .", check)
        finalize = (ROOT / "scripts/finalize.sh").read_text(encoding="utf-8")
        self.assertIn("doc_lifecycle.py sync --target .", finalize)


if __name__ == "__main__":
    unittest.main()
