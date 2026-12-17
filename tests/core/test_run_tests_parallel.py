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
ONLY_IN_PARENT = """import multiprocessing
import unittest

if multiprocessing.parent_process() is not None:
    raise RuntimeError("worker 里导入失败")

class OnlyInParent(unittest.TestCase):
    def test_x(self):
        pass
"""
EXPECTED = """import unittest

class Known(unittest.TestCase):
    def test_ok(self):
        pass
    @unittest.expectedFailure
    def test_known_bug(self):
        self.fail("known")
"""
UNEXPECTED = """import unittest

class Surprise(unittest.TestCase):
    @unittest.expectedFailure
    def test_surprise(self):
        pass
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

    def test_module_that_fails_only_in_workers_is_named(self):
        report = self._report({"test_aa.py": ONLY_IN_PARENT, "test_ok.py": PASSING},
                              "--jobs", "2")
        self.assertEqual(report["overall"], "fail")
        errors = "\n".join(report["load_errors"])
        self.assertIn("缺少", errors)
        self.assertIn("多出", errors)
        self.assertIn("OnlyInParent.test_x", errors)

    def test_expected_failure_and_unexpected_success_are_recorded(self):
        for jobs in ("1", "2"):
            with self.subTest(jobs=jobs):
                green = self._report({"test_known.py": EXPECTED}, "--jobs", jobs)
                rows = {c["id"].rsplit(".", 1)[-1]: c for c in green["cases"]}
                self.assertEqual(sorted(rows), ["test_known_bug", "test_ok"])
                # 已知失败不算通过证据，也不判红。
                self.assertEqual(rows["test_known_bug"]["status"], "skip")
                self.assertTrue(rows["test_known_bug"]["expected_failure"])
                self.assertEqual(green["overall"], "pass")
                red = self._report({"test_known.py": EXPECTED, "test_zz.py": UNEXPECTED},
                                   "--jobs", jobs)
                rows = {c["id"].rsplit(".", 1)[-1]: c for c in red["cases"]}
                self.assertEqual(rows["test_surprise"]["status"], "fail")
                self.assertTrue(rows["test_surprise"]["unexpected_success"])
                self.assertEqual((red["summary"]["total"], red["summary"]["failed"],
                                  red["overall"]), (3, 1, "fail"))


if __name__ == "__main__":
    unittest.main()
