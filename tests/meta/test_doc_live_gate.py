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
        self.write("scripts/mentioned.py", "M = 1\n")
        self.write("scripts/bare.sh", "echo 1\n")
        self.write("tests/t_anchor.py", "pass\n")
        self.write("docs/plans/P_PLAN.md", "# 计划\n")
        self.write("governance/registry.json", json.dumps({"modules": [
            {"code": "T.CORE", "caps": [{"code": CODE, "impl": ["src/*.py"]}]}]}))
        self.git_ready = False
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
        code, _ = self.run_cmd("ack", "--doc", DOC, "--reason", "只改了 a.py 里的常量值，行为不变", "--agent", "bot")
        self.assertEqual(code, 0)
        self.assertEqual(self.run_cmd("live")[0], 0)
        ledger = self.ledger()
        self.assertEqual(ledger["docs"]["registry"][DOC], self.meta)
        event = ledger["history"]["events"][-1]
        self.assertEqual(event["type"], "doc_impact_ack")
        self.assertEqual(event["changes"]["reason"], "只改了 a.py 里的常量值，行为不变")
        self.assertEqual(event["changes"]["acked_by"], "bot")
        self.assertNotIn("approved_by", event["changes"])
        self.assertNotEqual(event["ts"], ledger["last_updated"], "时间要用当下，不是账本日期")
        self.assertEqual(list(event["changes"]["files"]), ["src/a.py"])
        self.write("src/a.py", "A = 3\n")
        self.assertEqual(self.statuses(), ["code_changed"], "ack 只对当时的内容有效")

    def test_ack_requires_reason_agent_and_a_pending_change(self):
        self.run_cmd("sync")
        self.assertEqual(self.run_cmd("ack", "--doc", DOC, "--reason", "只改了 a.py 里的常量值", "--agent", "bot")[0], 2)
        self.write("src/a.py", "A = 2\n")
        self.assertEqual(self.run_cmd("ack", "--doc", DOC, "--agent", "bot")[0], 2)
        self.assertEqual(self.run_cmd("ack", "--doc", DOC, "--reason", "只改了 a.py 里的常量值")[0], 2)

    def test_expired_review_blocks_live_doc_only(self):
        self.run_cmd("sync")
        ledger = self.ledger()
        ledger["docs"]["registry"][DOC]["stale_after"] = "2026-01-01"
        self.write("governance/DECISION_LEDGER.json", json.dumps(ledger))
        self.assertEqual(self.statuses(), ["stale"])
        ledger["docs"]["registry"][DOC]["stale_after"] = "2030-01-01"
        self.write("governance/DECISION_LEDGER.json", json.dumps(ledger))
        self.assertEqual(self.run_cmd("live")[0], 0, "未登记的计划文档仍是 shadow，不进本门禁")

    # ---- 复核 item 121：绕过、盲区、ack 约束 ----
    def git(self, *args: str) -> None:
        subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t", "-c", "user.email=t@t",
                        *args], check=True, capture_output=True)

    def commit_baseline(self) -> None:
        self.git("init", "-q")
        self.run_cmd("sync")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")

    def events(self, kind: str) -> list[dict]:
        return [e for e in self.ledger()["history"]["events"] if e["type"] == kind]

    def test_space_edit_then_restore_cannot_launder_a_code_change(self):
        self.commit_baseline()
        doc = self.root / DOC
        original = doc.read_text(encoding="utf-8")
        self.write("src/a.py", "A = 2\n")
        self.write(DOC, original.replace("说明。", "说明。 "))
        self.assertEqual(self.run_cmd("sync")[0], 1, "只差空白不算更新")
        self.write(DOC, original)
        self.assertEqual(self.run_cmd("sync")[0], 1)
        code, data = self.run_cmd("live")
        self.assertEqual((code, [i["status"] for i in data["issues"]]), (1, ["code_changed"]))

    def test_real_edit_then_revert_cannot_launder_a_code_change(self):
        self.commit_baseline()
        doc = self.root / DOC
        original = doc.read_text(encoding="utf-8")
        self.write("src/a.py", "A = 2\n")
        self.write(DOC, original.replace("说明。", "说明改了。"))
        self.assertEqual(self.run_cmd("sync")[0], 0)
        self.write(DOC, original)
        self.assertEqual(self.run_cmd("sync")[0], 1, "文件回到已提交基线不算更新")
        self.assertEqual(self.statuses(), ["code_changed"])

    def test_every_baseline_move_writes_history(self):
        self.run_cmd("sync")
        self.assertEqual(len(self.events("doc_sync_init")), 1)
        self.write(DOC, "# 主题\n\n说明改了。\n\n<!-- gen:x -->\n1\n<!-- /gen -->\n")
        self.run_cmd("sync")
        moves = self.events("doc_baseline_move")
        self.assertEqual(len(moves), 1)
        self.assertEqual(moves[0]["changes"]["doc"], DOC)
        before = len(self.ledger()["history"]["events"])
        self.run_cmd("sync")
        self.assertEqual(len(self.ledger()["history"]["events"]), before, "没动就不写")

    def test_hand_edited_baseline_is_detected(self):
        self.run_cmd("sync")
        ledger = self.ledger()
        ledger["docs"]["sync"][DOC]["files"]["src/a.py"] = "f" * 16
        self.write("governance/DECISION_LEDGER.json", json.dumps(ledger))
        self.assertIn("baseline_tampered", self.statuses())

    def test_whitespace_only_doc_edit_is_not_an_update(self):
        self.run_cmd("sync")
        self.write("src/a.py", "A = 2\n")
        self.write(DOC, "# 主题\n\n说明。  \n\n\n<!-- gen:x -->\n1\n<!-- /gen -->\n")
        self.assertEqual(self.run_cmd("sync")[0], 1)

    def test_watch_list_is_covers_plus_body_mentions_plus_sources(self):
        self.run_cmd("sync")
        self.write(DOC, "# 主题\n\n说明。见 `scripts/mentioned.py`，也用 bare.sh。\n"
                        "<!-- claim: tests/t_anchor.py::C.test_x -->\n\n"
                        "<!-- gen:x -->\n1\n<!-- /gen -->\n")
        self.run_cmd("sync")
        for rel in ("scripts/mentioned.py", "scripts/bare.sh", "tests/t_anchor.py"):
            with self.subTest(rel=rel):
                self.write(rel, "changed\n")
                code, data = self.run_cmd("live")
                self.assertEqual(code, 1)
                self.assertEqual(data["issues"][0]["files"], [rel])
                self.run_cmd("ack", "--doc", DOC, "--agent", "bot",
                             "--reason", f"{Path(rel).name} 只是注释调整，不影响本文")
                self.assertEqual(self.run_cmd("live")[0], 0)

    def test_doc_without_covers_is_still_watched_by_its_mentions(self):
        ledger = self.ledger()
        ledger["docs"]["registry"][DOC]["covers"] = {"codes": [], "decisions": ["D-001"]}
        self.write("governance/DECISION_LEDGER.json", json.dumps(ledger))
        self.write(DOC, "# 主题\n\n见 scripts/mentioned.py。\n")
        self.run_cmd("sync")
        self.write("scripts/mentioned.py", "M = 2\n")
        self.assertEqual(self.statuses(), ["code_changed"])

    def test_real_repo_docs_mention_only_watched_paths(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import re
        import doc_lifecycle
        path_re = re.compile(r"(?<![\w./-])((?:scripts|templates)/[\w./-]*\w)")
        bare_re = re.compile(r"(?<![\w./-])([A-Za-z][\w-]*\.(?:py|sh))\b")
        for doc in sorted((ROOT / "docs").glob("[0-9][0-9]-*.md")):
            text = doc.read_text(encoding="utf-8")
            wanted = {m for m in path_re.findall(text) if (ROOT / m).is_file()}
            for name in bare_re.findall(text):
                wanted |= {f"{d}/{name}" for d in ("scripts", "templates")
                           if (ROOT / d / name).is_file()}
            watched = set(doc_lifecycle.watched_files(
                ROOT, text, (json.loads((ROOT / "governance/DECISION_LEDGER.json").read_text(
                    "utf-8"))["docs"]["registry"][doc.relative_to(ROOT).as_posix()]["covers"]
                    ["codes"])))
            with self.subTest(doc=doc.name):
                self.assertEqual(sorted(wanted - watched), [])

    def test_ack_needs_substantive_reason_naming_the_file(self):
        self.run_cmd("sync")
        self.write("src/a.py", "A = 2\n")
        for reason in ("ok", "不影响文档这一点是确定的", "x" * 5):
            with self.subTest(reason=reason):
                self.assertEqual(self.run_cmd("ack", "--doc", DOC, "--agent", "bot",
                                              "--reason", reason)[0], 2)

    def test_ack_takes_the_write_lock_and_checks_fingerprint(self):
        self.run_cmd("sync")
        self.write("src/a.py", "A = 2\n")
        code, data = self.run_cmd("ack", "--doc", DOC, "--agent", "bot",
                                  "--reason", "a.py 只改常量，不影响本文",
                                  "--expect-sha", "0" * 16)
        self.assertEqual(code, 2, data)
        self.assertEqual(self.run_cmd("live")[0], 1)
        self.assertTrue((self.root / ".ledger-write.lock").exists())

    def test_check_sh_and_finalize_wire_the_gate(self):
        check = (ROOT / "scripts/check.sh").read_text(encoding="utf-8")
        self.assertIn("doc_lifecycle.py live --target .", check)
        finalize = (ROOT / "scripts/finalize.sh").read_text(encoding="utf-8")
        self.assertIn("doc_lifecycle.py sync --target .", finalize)


if __name__ == "__main__":
    unittest.main()
