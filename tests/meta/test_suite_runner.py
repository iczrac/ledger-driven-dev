"""平行测试执行器：以模块为单位开子行程，结果必须和依序跑一样可信。

夹具是临时目录里的虚构测试模块；不跑本仓的完整套件。
"""
MODULE_ID = "meta"

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
import run_tests_parallel as runner  # noqa: E402

SCRIPT = ROOT / "scripts" / "run_tests_parallel.py"
PASS = "import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        pass\n"
MIXED = """import unittest
class T(unittest.TestCase):
    def test_ok(self):
        pass
    @unittest.skip("x")
    def test_skip(self):
        pass
    def test_fail(self):
        self.fail("故意")
    def test_error(self):
        raise KeyError("故意")
"""
STAMP = """import json, os, sys, time, unittest
from pathlib import Path
class T(unittest.TestCase):
    def test_a(self):
        start = time.monotonic()
        time.sleep(0.3)
        out = Path(__file__).resolve().parents[1] / (Path(__file__).stem + ".stamp")
        out.write_text(json.dumps([start, time.monotonic(), sys.executable]))
"""


class Fixture(unittest.TestCase):

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name).resolve()
        self.tests = self.root / "tests"
        self.tests.mkdir()

    def add(self, rel: str, body: str) -> None:
        path = self.tests / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
        parent = path.parent
        while parent != self.tests:
            (parent / "__init__.py").touch()
            parent = parent.parent

    def cli(self, *args, env=None):
        return subprocess.run([sys.executable, str(SCRIPT), "--dir", "tests", *args],
                              cwd=self.root, capture_output=True, text=True,
                              env={**os.environ, **(env or {})})


class AggregationTest(Fixture):

    def test_all_green_counts_and_exit_zero(self):
        self.add("a/test_one.py", PASS)
        self.add("test_two.py", PASS)
        res = self.cli()
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("Ran 2 tests", res.stdout)
        self.assertIn("OK", res.stdout)
        self.assertIn("最慢", res.stdout)
        self.assertIn("a.test_one", res.stdout)

    def test_any_failure_or_error_is_red_and_counted(self):
        self.add("test_ok.py", PASS)
        self.add("test_mixed.py", MIXED)
        res = self.cli()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("Ran 5 tests", res.stdout)
        self.assertIn("FAILED (failures=1, errors=1, skipped=1)", res.stdout)
        self.assertIn("故意", res.stdout)

    def test_import_error_and_crashed_child_are_red(self):
        self.add("test_ok.py", PASS)
        self.add("test_broken.py", "import no_such_module_zz\n")
        self.add("test_crash.py", "import os\nos._exit(3)\n")
        res = self.cli()
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assertIn("errors=2", res.stdout)
        self.assertIn("test_crash", res.stdout)

    def test_no_tests_is_not_green(self):
        self.assertEqual(self.cli().returncode, 1)

    def test_discovery_matches_unittest_discover(self):
        self.add("a/test_one.py", PASS)
        self.add("testtwo.py", PASS)
        self.add("helper.py", PASS)
        (self.tests / "nopkg").mkdir()
        (self.tests / "nopkg" / "test_hidden.py").write_text(PASS, encoding="utf-8")
        self.assertEqual(sorted(runner.discover_modules(self.tests)), ["a.test_one", "testtwo"])
        ref = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"],
                             cwd=self.root, capture_output=True, text=True)
        self.assertIn("Ran 2 tests", ref.stderr)


class ChildTest(Fixture):

    def test_children_use_the_callers_interpreter(self):
        """PATH 上的 python／python3 换成必坏的假货，子行程仍要能跑。"""
        self.add("test_stamp.py", STAMP)
        fake = self.root / "bin"
        fake.mkdir()
        for name in ("python", "python3"):
            script = fake / name
            script.write_text("#!/bin/sh\nexit 99\n", encoding="utf-8")
            script.chmod(0o755)
        res = self.cli(env={"PATH": f"{fake}{os.pathsep}{os.environ['PATH']}"})
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        used = json.loads((self.root / "test_stamp.stamp").read_text())[2]
        self.assertEqual(Path(used), Path(sys.executable))

    def test_serial_modules_run_alone_after_the_parallel_ones(self):
        for name in ("test_p1", "test_p2", "test_s1", "test_s2"):
            self.add(f"{name}.py", STAMP)
        serial = {"test_s1": "夹具", "test_s2": "夹具"}
        report = runner.run(self.tests, jobs=4, serial=serial, cwd=self.root)
        self.assertTrue(report["ok"], report)
        spans = {n: json.loads((self.root / f"{n}.stamp").read_text())[:2]
                 for n in ("test_p1", "test_p2", "test_s1", "test_s2")}
        parallel_end = max(spans["test_p1"][1], spans["test_p2"][1])
        first, second = sorted([spans["test_s1"], spans["test_s2"]])
        self.assertGreaterEqual(first[0], parallel_end, "依序清单要排在平行的之后")
        self.assertGreaterEqual(second[0], first[1], "依序清单彼此不得重叠")

    def test_serial_list_names_real_modules_with_reasons(self):
        modules = set(runner.discover_modules(ROOT / "tests"))
        for name, reason in runner.SERIAL.items():
            self.assertIn(name, modules)
            self.assertTrue(reason.strip())


if __name__ == "__main__":
    unittest.main()
