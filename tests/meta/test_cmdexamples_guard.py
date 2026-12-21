"""文件範例框架預設拒絕寫入：解析攔不到的腳本也寫不出任何東西，而且要判紅。

假腳本一律放暫存目錄。R2 工作單 3 的事故：腳本改用 parse_intermixed_args，攔截失效，
文件裡的範例指令真的在倉根目錄執行。
"""
from __future__ import annotations
MODULE_ID = "meta"

import tempfile
import unittest
from pathlib import Path

import _cmdexamples as cx

WRITE = "from pathlib import Path\nPath('made.txt').write_text('x')\n"
INTERMIXED = ("import argparse\nap = argparse.ArgumentParser()\nap.add_argument('--x')\n"
              "ap.parse_intermixed_args()\n" + WRITE)


class RunnerRefusesWritesTest(unittest.TestCase):

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.root = Path(td.name)
        (self.root / "scripts").mkdir()
        (self.root / "keep.txt").write_text("keep", encoding="utf-8")

    def fake(self, body: str) -> None:
        (self.root / "scripts" / "fake.py").write_text(body, encoding="utf-8")

    def tree(self) -> list[str]:
        return sorted(p.relative_to(self.root).as_posix() for p in self.root.rglob("*"))

    def assert_red_and_untouched(self, body: str) -> None:
        self.fake(body)
        before = self.tree()
        problem = cx.parse_problem("fake", [], root=self.root)
        self.assertEqual(self.tree(), before, problem)
        self.assertIn("拒绝", problem)
        with self.assertRaises(AssertionError):
            cx._load_subs("fake", root=self.root)
        self.assertEqual(self.tree(), before)

    def test_parse_intermixed_args_then_write_is_red_and_writes_nothing(self):
        self.assert_red_and_untouched(INTERMIXED)

    def test_write_without_argparse_is_red_and_writes_nothing(self):
        self.assert_red_and_untouched(WRITE)

    def test_every_kind_of_side_effect_is_refused(self):
        for name, body in {
            "os.open": "import os\nos.open('made.txt', os.O_CREAT | os.O_WRONLY)\n",
            "mkdir": "import os\nos.mkdir('made')\n",
            "remove": "import os\nos.remove('keep.txt')\n",
            "rename": "import os\nos.replace('keep.txt', 'made.txt')\n",
            "rmtree": "import shutil\nshutil.rmtree('scripts')\n",
            "subprocess": "import subprocess, sys\n"
                          "subprocess.run([sys.executable, '-c', \"open('made.txt','w')\"])\n",
            "system": "import os\nos.system('echo x > made.txt')\n",
            "swallowed": "try:\n    open('made.txt', 'w')\nexcept Exception:\n    pass\n",
        }.items():
            with self.subTest(name):
                self.assert_red_and_untouched(body)

    def test_not_reaching_the_parser_is_red_for_subcommand_discovery(self):
        self.fake("print('nothing to parse')\n")
        with self.assertRaises(AssertionError):
            cx._load_subs("fake", root=self.root)


if __name__ == "__main__":
    unittest.main()
