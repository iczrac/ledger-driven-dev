"""R2 工作單 3（E11）：被拒絕的結案不得寫任何東西；通過的結案照舊重算後寫入。"""
MODULE_ID = "adoption"
import hashlib
import json
import sys
import unittest

import _downstream as dn

DECIDE = dn.script("ledger_decide.py")
CODE = "NOTES.CORE.STORE.01"


def _sha(root):
    """governance/ 下全部檔案（含帳本、看板）的摘要。"""
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted((root / "governance").rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


class _Decided(unittest.TestCase):

    def setUp(self):
        self.root = dn.planned_project()
        self.assertEqual(dn.generate(self.root).returncode, 0)
        self.ledger = self.root / "governance" / "DECISION_LEDGER.json"
        res = dn.run(DECIDE, "--ledger", self.ledger, "--code", CODE,
                     "--title", "NOTES · 能力建设 · 实现存储", "--rationale", "r",
                     "--approved-by", "t", "--reason", "r", "--target-level", "L3")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

    def done(self, *args):
        return dn.run(DECIDE, "done", "--root", self.root, "--id", "D-002",
                      "--approved-by", "t", "--reason", "r", *args)


class DoneRefusalTest(_Decided):

    def test_refused_close_leaves_every_byte_even_when_evidence_changed(self):
        # 實作檔出現但沒有測試：重算會產生新事件，但結案仍不夠格
        impl = self.root / "notes" / "store.py"
        impl.parent.mkdir(parents=True, exist_ok=True)
        impl.write_text("def add(i, t):\n    return i + [t]\n", encoding="utf-8")
        dn.git(self.root, "add", "-A")
        before = _sha(self.root)
        res = self.done()
        self.assertEqual(res.returncode, 5, res.stdout + res.stderr)
        self.assertIn("不能结案", res.stderr)
        self.assertEqual(_sha(self.root), before)

    def test_accepted_close_still_recomputes_then_closes(self):
        dn.write_sources(self.root)
        dn.git(self.root, "add", "-A")
        res = dn.run(dn.script("ledger_finish.py"), "--root", self.root, "--approved-by", "t")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        res = self.done()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        events = json.loads(self.ledger.read_text(encoding="utf-8"))["history"]["events"]
        self.assertEqual(events[-1]["type"], "decision_close")


class DoneFailureRollsBackTest(_Decided):
    """可以結案但看板壞了：帳本、看板整批回到原位元組，rc 2。"""

    def setUp(self):
        super().setUp()
        dn.write_sources(self.root)
        dn.git(self.root, "add", "-A")
        res = dn.run(dn.script("ledger_finish.py"), "--root", self.root, "--approved-by", "t")
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        sys.path.insert(0, str(dn.ROOT / "scripts"))
        import board_path
        self.board = board_path.resolve(self.root / "governance")
        self.assertTrue(self.board.is_file())

    def assert_rolled_back(self, *args):
        before = _sha(self.root)
        res = self.done(*args)
        out = res.stdout + res.stderr
        self.assertEqual(res.returncode, 2, out)
        self.assertIn("没有写入任何东西", out)
        self.assertNotIn("Traceback", out)
        self.assertEqual(_sha(self.root), before, out)

    def test_broken_board(self):
        for name, content in (("no marker", b"<html></html>\n"), ("not utf-8", b"\xff\xfe")):
            for args in (("--no-regen",), ()):
                with self.subTest(board=name, args=args):
                    self.board.write_bytes(content)
                    self.assert_rolled_back(*args)

    def test_read_only_board(self):
        self.board.chmod(0o444)
        self.addCleanup(self.board.chmod, 0o644)
        for args in (("--no-regen",), ()):
            with self.subTest(args=args):
                self.assert_rolled_back(*args)


class DecideFailureRollsBackTest(unittest.TestCase):

    def test_a_broken_board_leaves_no_proposed_decision(self):
        root = dn.planned_project()
        self.assertEqual(dn.generate(root).returncode, 0)
        sys.path.insert(0, str(dn.ROOT / "scripts"))
        import board_path
        board_path.resolve(root / "governance").write_bytes(b"<html></html>\n")
        before = _sha(root)
        res = dn.run(DECIDE, "--ledger", root / "governance" / "DECISION_LEDGER.json",
                     "--code", CODE, "--title", "NOTES · 能力建设 · 实现存储", "--rationale", "r",
                     "--approved-by", "t", "--reason", "r", "--target-level", "L3")
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
        self.assertEqual(_sha(root), before)


if __name__ == "__main__":
    unittest.main()
