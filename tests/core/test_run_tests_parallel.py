"""``run_tests.py --jobs``：并行只能换速度，不能少跑、不能把红跑成绿。"""
from __future__ import annotations
MODULE_ID = "core"

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT

PASSING = """import unittest

class Plain(unittest.TestCase):
    def test_a(self):
        pass
    def test_b(self):
        pass

class Shared(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.seen = []
    def test_1(self):
        self.seen.append(1)
    def test_2(self):
        self.assertEqual(self.seen, [1])
"""
FAILING = """import unittest

class Bad(unittest.TestCase):
    def test_fail(self):
        self.fail("boom")
    def test_subtest(self):
        with self.subTest("x"):
            self.fail("boom")
"""
CRASHING = """import os
import unittest

class Crash(unittest.TestCase):
    def test_dies(self):
        os._exit(1)
"""


class ParallelRunTest(unittest.TestCase):
    def _report(self, files: dict, *extra: str, env: dict | None = None) -> dict:
        with tempfile.TemporaryDirectory() as td:
            tests = Path(td) / "tests"
            tests.mkdir()
            for name, text in files.items():
                (tests / name).write_text(text, encoding="utf-8")
            res = subprocess.run(
                [sys.executable, str(ROOT / "scripts" / "run_tests.py"),
                 "--dir", "tests", "--out", "report.json", *extra],
                cwd=td, env=dict(os.environ, **(env or {})),
                capture_output=True, text=True, timeout=300)
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            return json.loads((Path(td) / "report.json").read_text(encoding="utf-8"))

    @staticmethod
    def _verdicts(report: dict) -> list:
        return [(c["id"], c["status"]) for c in report["cases"]]

    def test_same_cases_and_verdicts_as_serial(self):
        files = {"test_ok.py": PASSING, "test_bad.py": FAILING}
        serial = self._report(files, "--jobs", "1")
        parallel = self._report(files, "--jobs", "3")
        self.assertEqual(self._verdicts(parallel), self._verdicts(serial))
        self.assertEqual(parallel["summary"], serial["summary"])
        self.assertEqual((parallel["summary"]["passed"], parallel["summary"]["failed"]), (4, 2))
        self.assertEqual(parallel["overall"], "fail")

    def test_env_switch_and_green(self):
        report = self._report({"test_ok.py": PASSING}, env={"LEDGER_TEST_JOBS": "2"})
        self.assertEqual((report["overall"], report["summary"]["total"]), ("pass", 4))

    def test_dead_worker_is_red(self):
        report = self._report({"test_ok.py": PASSING, "test_zz.py": CRASHING}, "--jobs", "2")
        self.assertEqual(report["overall"], "fail")
        self.assertTrue(report["load_errors"])


if __name__ == "__main__":
    unittest.main()
