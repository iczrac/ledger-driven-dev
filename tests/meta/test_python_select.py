"""入口脚本的直译器前置：版本不够必须在第一步就报错，不能跑到一半才坏。

系统 python3 是 3.9 时，finalize 曾多次跑到中段才因 ``newline`` 参数、PEP 604
注解失败。这里用「假直译器」复演：PATH 上只有一个自称 3.9 的 python3，它把每次
被调用的参数记下来；入口脚本必须非 0 退出，且**一个步骤脚本都没有执行过**。

脚本一律复制到临时目录再跑——旧版 finalize 会一路跑到 ``git add -A``，
不能拿真实仓当靶子。
"""
from __future__ import annotations
MODULE_ID = "meta"

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT

ENTRIES = ("scripts/finalize.sh", "scripts/check.sh",
           "examples/golden-walkthrough/run.sh")

FAKE_39 = """#!/bin/sh
case "$*" in
  *version_info*) exit 1 ;;
  -V|--version) echo "Python 3.9.6"; exit 0 ;;
esac
echo "$*" >> "{log}"
exit 0
"""


class PythonSelectTest(unittest.TestCase):

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.tmp = Path(td.name)
        self.bin = self.tmp / "bin"
        self.bin.mkdir()
        self.log = self.tmp / "calls.log"
        for tool in ("bash", "sh", "dirname", "mktemp", "rm", "chmod", "cat", "git"):
            (self.bin / tool).symlink_to(shutil.which(tool))
        self.repo = self.tmp / "repo"
        for rel in (*ENTRIES, "scripts/select_python.sh"):
            if (ROOT / rel).is_file():
                (self.repo / rel).parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(ROOT / rel, self.repo / rel)

    def _fake(self, name: str) -> Path:
        path = self.bin / name
        path.write_text(FAKE_39.format(log=self.log), encoding="utf-8")
        path.chmod(0o755)
        return path

    def _run(self, rel: str, **extra) -> subprocess.CompletedProcess:
        env = {k: v for k, v in os.environ.items() if k != "PYTHON"}
        env.update(PATH=str(self.bin), GIT_CEILING_DIRECTORIES=str(self.tmp), **extra)
        return subprocess.run([str(self.bin / "bash"), str(self.repo / rel)], env=env,
                              capture_output=True, text=True, timeout=120)

    def _assert_refused(self, res: subprocess.CompletedProcess):
        self.assertNotEqual(res.returncode, 0, res.stdout + res.stderr)
        calls = self.log.read_text(encoding="utf-8") if self.log.exists() else ""
        self.assertEqual(calls, "", "版本不够仍然执行了步骤")
        self.assertIn("3.10", res.stderr)

    def test_only_system_python39_is_refused_immediately(self):
        self._fake("python3")
        for rel in ENTRIES:
            with self.subTest(entry=rel):
                self._assert_refused(self._run(rel))

    def test_versioned_name_that_is_too_old_is_refused(self):
        self._fake("python3.11")
        for rel in ENTRIES:
            with self.subTest(entry=rel):
                self._assert_refused(self._run(rel))

    def test_python_env_that_is_too_old_is_refused_without_fallback(self):
        old = self._fake("oldpython")
        (self.bin / "python3.11").symlink_to(sys.executable)
        for rel in ENTRIES:
            with self.subTest(entry=rel):
                self._assert_refused(self._run(rel, PYTHON=str(old)))

    def test_selected_interpreter_answers_to_python3(self):
        """选中之后，脚本里的 ``python3``（含子 shell）都必须是它。"""
        self._fake("python3")
        probe = self.repo / "scripts" / "probe.sh"
        probe.write_text(
            'set -eu\n. "$(dirname "$0")/select_python.sh"\n'
            "bash -c 'python3 -c \"import sys; print(sys.version_info >= (3, 10))\"'\n",
            encoding="utf-8")
        for name, extra in (("env", {"PYTHON": sys.executable}), ("search", {})):
            if name == "search":
                (self.bin / "python3.11").symlink_to(sys.executable)
            with self.subTest(source=name):
                res = self._run("scripts/probe.sh", **extra)
                self.assertEqual(res.stdout.strip(), "True", res.stderr)

    def test_rebuild_all_refuses_old_interpreter_at_start(self):
        """CI 与人都会直接调 rebuild_all.py，同一条版本线要在它开头拦住。"""
        code = ("import runpy, sys; sys.version_info = (3, 9, 6, 'final', 0); "
                "sys.argv = ['rebuild_all.py', '--help']; "
                f"runpy.run_path({str(ROOT / 'scripts' / 'rebuild_all.py')!r}, run_name='__main__')")
        res = subprocess.run([sys.executable, "-B", "-c", code],
                             capture_output=True, text=True, timeout=120)
        self.assertNotEqual(res.returncode, 0, res.stdout)
        self.assertIn("3.10", res.stderr)


if __name__ == "__main__":
    unittest.main()
