"""item 142：账本只追加检查的两个洞——项目在仓库子目录、删掉账本再加回。"""
MODULE_ID = "adoption"
import json
import unittest

import _downstream as dn

LEDGER = "governance/DECISION_LEDGER.json"
FREEZE = "governance/LEGACY_DECISIONS.json"


def ledger(*notes) -> str:
    events = [{"id": f"E{i}", "seq": i, "type": "note", "summary": n} for i, n in enumerate(notes, 1)]
    return json.dumps({"entries": [], "history": {"events": events}})


def freeze(note="") -> str:
    return json.dumps({"schema": "legacy-decisions/1", "ids": [], "note": note})


class Repo(unittest.TestCase):
    SUB = ""

    def setUp(self):
        self.top = dn.tmpdir("ldd-ao-")
        self.root = self.top / self.SUB
        (self.root / "governance").mkdir(parents=True)
        dn.git(self.top, "init", "-q", "-b", "main")

    def commit(self, **files):
        """ledger=/freeze= 给文本就写入，给 None 就删除；然后提交。"""
        for key, text in files.items():
            path = self.root / {"ledger": LEDGER, "freeze": FREEZE}[key]
            if text is None:
                path.unlink()
            else:
                path.parent.mkdir(exist_ok=True)
                path.write_text(text, encoding="utf-8")
        dn.git(self.top, "add", "-A")
        res = dn.git(self.top, "commit", "-qm", "c", "--allow-empty")
        self.assertEqual(res.returncode, 0, res.stderr)

    def check(self, expect):
        res = dn.run(dn.script("ledger_append_only.py"), "--root", self.root)
        self.assertEqual(res.returncode, expect, res.stdout + res.stderr)
        return res.stdout


class SubdirectoryProjectTest(Repo):
    SUB = "pkg/app"

    def test_committed_rewrite_is_red(self):
        self.commit(ledger=ledger("a"))
        self.commit(ledger=ledger("changed"))
        self.assertIn("被改写", self.check(1))

    def test_uncommitted_rewrite_is_red(self):
        self.commit(ledger=ledger("a"))
        (self.root / LEDGER).write_text(ledger("changed"), encoding="utf-8")
        self.assertIn("被改写", self.check(1))

    def test_freeze_change_is_red(self):
        self.commit(ledger=ledger("a"), freeze=freeze())
        self.commit(freeze=freeze("changed"))
        self.assertIn("冻结名单一经提交", self.check(1))

    def test_appending_is_green_and_every_version_is_counted(self):
        self.commit(ledger=ledger("a"), freeze=freeze())
        self.commit(ledger=ledger("a", "b"))
        self.assertIn("git 历史 2 个版本", self.check(0))


class DeleteThenRestoreTest(Repo):
    def test_rewritten_restore_is_red(self):
        self.commit(ledger=ledger("a"))
        self.commit(ledger=None)
        self.commit(ledger=ledger("changed"))
        self.assertIn("被改写", self.check(1))

    def test_uncommitted_restore_is_red(self):
        self.commit(ledger=ledger("a"))
        self.commit(ledger=None)
        (self.root / LEDGER).write_text(ledger("changed"), encoding="utf-8")
        self.assertIn("被改写", self.check(1))

    def test_restore_with_a_new_freeze_list_is_red(self):  # 加回的提交同时是名单锚点
        self.commit(ledger=ledger("a"))
        self.commit(ledger=None)
        self.commit(ledger=ledger("changed"), freeze=freeze())
        self.assertIn("被改写", self.check(1))

    def test_restore_after_the_freeze_anchor_is_red(self):  # 删账本之后才首次提交名单
        self.commit(ledger=ledger("a"))
        self.commit(ledger=None)
        self.commit(freeze=freeze())
        self.commit(ledger=ledger("changed"))
        self.assertIn("被改写", self.check(1))

    def test_uncommitted_restore_with_uncommitted_freeze_is_red(self):
        self.commit(ledger=ledger("a"))
        self.commit(ledger=None)
        (self.root / LEDGER).write_text(ledger("changed"), encoding="utf-8")
        (self.root / FREEZE).write_text(freeze(), encoding="utf-8")
        self.assertIn("被改写", self.check(1))

    def test_freeze_list_swapped_while_both_were_gone_is_red(self):
        self.commit(ledger=ledger("a"), freeze=freeze())
        self.commit(ledger=None, freeze=None)
        self.commit(ledger=ledger("a"), freeze=freeze("changed"))
        self.assertIn("冻结名单一经提交", self.check(1))

    def test_deleted_on_a_branch_and_restored_after_merge_is_red(self):
        self.commit(ledger=ledger("a"))
        dn.git(self.top, "checkout", "-qb", "side")
        self.commit(ledger=None)
        dn.git(self.top, "checkout", "-q", "main")
        self.commit()
        dn.git(self.top, "merge", "-q", "--no-ff", "side", "-m", "m")
        self.assertFalse((self.root / LEDGER).exists())
        self.commit(ledger=ledger("changed"))
        self.assertIn("被改写", self.check(1))

    def test_identical_or_appended_restore_stays_green(self):
        for restored in (ledger("a"), ledger("a", "b")):
            with self.subTest(restored=restored):
                self.setUp()
                self.commit(ledger=ledger("a"), freeze=freeze())
                self.commit(ledger=None, freeze=None)
                self.commit(ledger=restored, freeze=freeze())
                self.check(0)

    def test_ledger_that_first_appears_late_stays_green(self):
        self.commit()
        self.commit(ledger=ledger("a"), freeze=freeze())
        self.commit(ledger=ledger("a", "b"))
        self.check(0)


if __name__ == "__main__":
    unittest.main()
