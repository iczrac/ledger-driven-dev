"""反向回流摩擦回归：A1/A2 的「先失败后通过」保护。

每条用例对应 feedback/observations.jsonl 里一条真实观察：
- A1 source_digest 对 --source-dir 顺序敏感 → digest 必须顺序无关 + 重叠去重；
- A2 --dir 只接受单目录 / 空报告覆盖权威报告 → 多目录 + 空报告 fail-closed。

边界（架构裁决）：
- A3/B1/B3/B4/B5/B6/B7 属发版级（触碰 installable_digest / 19 步 / L5 锚点 /
  registry schema），本轮 triage 成产物并写进下一版处方，不就地真修，故不在此留红测。
- 本文件只钉「可就地修」的两条，避免未修项把全量测试拖红。

纪律：断言只针对工具函数本身（合成输入），不写真实账本、不依赖当前仓库红绿。
红→绿可重放：修复提交前本文件 5 条红；修复后全绿。
"""
from __future__ import annotations
MODULE_ID = "core"

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
import run_tests  # noqa: E402
import work_panel  # noqa: E402


class DigestOrderInvariantTest(unittest.TestCase):
    """A1：同一组目录换序、重叠，source_digest 必须不变。"""

    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.root = Path(self.td)
        (self.root / "src").mkdir()
        (self.root / "lib").mkdir()
        (self.root / "tests").mkdir()
        (self.root / "src" / "a.py").write_text("A=1\n")
        (self.root / "lib" / "b.py").write_text("B=2\n")
        (self.root / "tests" / "test_a.py").write_text("def test_a():\n    assert True\n")

    def _digest(self, dirs):
        old = Path.cwd()
        try:
            os.chdir(self.root)
            return run_tests.run(Path("tests"), "test_*.py", Path("."),
                                 source_dirs=dirs)["evidence_binding"]["source_digest"]
        finally:
            os.chdir(old)

    def test_order_independent(self):
        """红→绿：source_dirs 换序不得产生两个 digest（旧实现顺序敏感）。"""
        self.assertEqual(self._digest(["src", "lib"]), self._digest(["lib", "src"]))

    def test_overlap_dedup(self):
        """红→绿：重叠目录不得改变 digest。"""
        self.assertEqual(self._digest(["src", "lib"]), self._digest(["src", "lib", "src"]))

    def test_import_report_binding_order_independent(self):
        """红→绿：work_panel._binding_from_dirs 同样必须顺序无关。"""
        a = work_panel._binding_from_dirs(self.root, ["src", "lib"])["source_digest"]
        b = work_panel._binding_from_dirs(self.root, ["lib", "src"])["source_digest"]
        self.assertEqual(a, b)


class MultiDirAndEmptyReportTest(unittest.TestCase):
    """A2：--dir 支持逗号分隔多目录；空报告 fail-closed 不覆盖权威报告。"""

    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.root = Path(self.td)
        for d in ("tests", "tests2", "src"):
            (self.root / d).mkdir()
        (self.root / "tests" / "test_a.py").write_text(
            "import unittest\nclass A(unittest.TestCase):\n"
            "    def test_a(self):\n        self.assertTrue(True)\n")
        (self.root / "tests2" / "test_b.py").write_text(
            "import unittest\nclass B(unittest.TestCase):\n"
            "    def test_b(self):\n        self.assertTrue(True)\n")

    def test_parse_multi_dir(self):
        """红→绿：解析逗号分隔目录（旧实现没有此函数）。"""
        self.assertEqual(run_tests.parse_test_dirs("tests,tests2"),
                         [Path("tests"), Path("tests2")])

    def test_multi_dir_discovers_both(self):
        """红→绿：多目录扫描必须同时发现两个目录下的用例。"""
        old = Path.cwd()
        try:
            os.chdir(self.root)
            r = run_tests.run(run_tests.parse_test_dirs("tests,tests2"),
                              "test_*.py", Path("."))
        finally:
            os.chdir(old)
        files = {c["file"] for c in r["cases"]}
        self.assertTrue(any("test_a.py" in f for f in files))
        self.assertTrue(any("test_b.py" in f for f in files))

    def test_empty_report_does_not_overwrite(self):
        """红→绿：空目录扫描产出 0 用例且仍写盘覆盖 → 必须拒绝。"""
        old = Path.cwd()
        old_argv = sys.argv
        try:
            os.chdir(self.root)
            out = Path("report.json")
            out.write_text('{"sentinel": "authoritative"}')
            sys.argv = ["run_tests.py", "--dir", "src", "--out", "report.json",
                        "--label", "x"]
            code = run_tests.main()
        finally:
            os.chdir(old)
            sys.argv = old_argv
        self.assertNotEqual(code, 0, "空报告必须 fail-closed（非 0 退出）")
        self.assertEqual(json.loads((self.root / "report.json").read_text()).get("sentinel"),
                         "authoritative", "空报告不得覆盖权威报告")


if __name__ == "__main__":
    unittest.main()
