"""run_tests.py：模块／类级夹具出错时要记成错误，不能自己崩溃（下游项目踩过）。"""
MODULE_ID = "core"

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT

SCRIPT = ROOT / "scripts" / "run_tests.py"
OK = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n"
BAD_CLASS = """import unittest
class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raise RuntimeError("夹具坏了")
    def test_a(self):
        pass
"""
BAD_MODULE = OK + "\ndef setUpModule():\n    raise RuntimeError('模块夹具坏了')\n"
SKIP_CLASS = """import unittest
class T(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        raise unittest.SkipTest("没有环境")
    def test_a(self):
        pass
"""


class FixtureErrorTest(unittest.TestCase):

    def report(self, body: str, jobs: str) -> tuple[dict, str]:
        with tempfile.TemporaryDirectory() as td:
            tests = Path(td) / "tests"
            tests.mkdir()
            (tests / "test_ok.py").write_text(OK, encoding="utf-8")
            (tests / "test_bad.py").write_text(body, encoding="utf-8")
            res = subprocess.run(
                [sys.executable, str(SCRIPT), "--dir", "tests", "--out", "r.json",
                 "--jobs", jobs, "--no-discover-check"],
                cwd=td, capture_output=True, text=True)
            self.assertNotIn("Traceback (most recent call last):\n  File \"" + str(SCRIPT),
                             res.stderr, res.stderr)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            return json.loads((Path(td) / "r.json").read_text(encoding="utf-8")), res.stderr

    def test_setup_errors_are_recorded(self):
        for body, hook in ((BAD_CLASS, "setUpClass"), (BAD_MODULE, "setUpModule")):
            for jobs in ("1", "2"):
                with self.subTest(hook=hook, jobs=jobs):
                    report, err = self.report(body, jobs)
                    self.assertNotIn("_testMethodName", err)
                    self.assertEqual(report["overall"], "fail")
                    self.assertEqual(report["summary"]["errors"], 1)
                    bad = next(c for c in report["cases"] if c["status"] == "error")
                    self.assertIn(hook, bad["id"])
                    self.assertTrue(bad["file"].endswith("test_bad.py"), bad)
                    self.assertIn("夹具坏了", bad["message"])

    def test_class_level_skip_is_recorded(self):
        report, _err = self.report(SKIP_CLASS, "1")
        self.assertEqual(report["overall"], "pass")
        self.assertEqual(report["summary"]["skipped"], 1)


if __name__ == "__main__":
    unittest.main()
