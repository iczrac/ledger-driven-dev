"""测试入口自密封回归：同一仓库连跑两次，结果不得因 pycache 产生差异。

背景（v2.30.0）：干净 clone 首次跑 run_tests.py 会在两次文件系统快照之间
生成 __pycache__/*.pyc，令 12 个「零写入」用例误红；且报告不带环境指纹，
同一份报告无法判断来自哪台机器/哪个提交。本文件把两件事都锁住。
"""
from __future__ import annotations
MODULE_ID = "meta"

import json
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from _base import ROOT, private_repo

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests" / "tools"))
import find_repo_writers  # noqa: E402
from run_tests import _method_version  # noqa: E402

RUNNER = ROOT / "scripts" / "run_tests.py"


class RepoWriterDetectorTest(unittest.TestCase):
    """写真仓偵測器：建了又刪也要抓到；真倉對賬用例不得在倉根留檔。"""

    def test_create_then_delete_is_detected(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "sub").mkdir()
            for rel in (".tmp_probe", "sub/.tmp_probe"):
                before = find_repo_writers.snapshot(root)
                time.sleep(0.05)
                (root / rel).write_text("x", encoding="utf-8")
                (root / rel).unlink()
                self.assertTrue(find_repo_writers.changed(
                    before, find_repo_writers.snapshot(root)), rel)

    def test_ontology_probe_smoke_does_not_write_the_repo(self):
        repo = private_repo()
        res = subprocess.run(
            [sys.executable, str(repo / "tests" / "tools" / "find_repo_writers.py"),
             str(repo), "--only", ".RealRepoSmokeTest."],
            capture_output=True, text=True, timeout=300)
        self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self.assertIn("ran=1 writers=0", res.stdout)


class TestHermeticTest(unittest.TestCase):

    def _run(self, fixture: Path, out: Path, env: dict) -> dict:
        cp = subprocess.run(
            [sys.executable, str(RUNNER), "--dir", str(fixture), "--top", str(ROOT),
             "--out", str(out), "--label", "hermetic-fixture"],
            capture_output=True, text=True, cwd=ROOT, env=env,
        )
        self.assertEqual(cp.returncode, 0, cp.stdout + cp.stderr)
        return json.loads(out.read_text(encoding="utf-8"))

    def test_two_runs_have_identical_results_and_no_pycache(self):
        with tempfile.TemporaryDirectory() as td:
            fixture = Path(td) / "tests"
            fixture.mkdir()
            (fixture / "test_sample.py").write_text(
                "import unittest\n"
                "class S(unittest.TestCase):\n"
                "    def test_ok(self): self.assertEqual(1, 1)\n",
                encoding="utf-8")
            # 显式剥离宿主的 PYTHONDONTWRITEBYTECODE，验证是入口自己 sealed，
            # 不是依赖外层环境变量替它兜底。
            env = dict(os.environ)
            env.pop("PYTHONDONTWRITEBYTECODE", None)
            first = self._run(fixture, Path(td) / "r1.json", env)
            second = self._run(fixture, Path(td) / "r2.json", env)

            for key in ("summary", "overall", "evidence_binding", "method_version"):
                self.assertEqual(first[key], second[key], key)
            # run_tests 的合成模块名带 pid/hash，跨进程天然不同；密封性判的是
            # 状态与文件集合，不是合成 id 的字面值。
            shape = lambda r: [(c["status"], Path(c["file"]).name) for c in r["cases"]]
            self.assertEqual(shape(first), shape(second))
            self.assertEqual(first["env"]["python"], second["env"]["python"])
            self.assertEqual(first["env"]["os"], second["env"]["os"])
            self.assertEqual(first["summary"]["passed"], 1)
            self.assertEqual(first["summary"]["total"], 1)
            self.assertEqual(first["env"]["bytecode_writes_disabled"], True)
            self.assertFalse(list(fixture.rglob("*.pyc")), "入口写盘了 pycache")
            self.assertFalse(list(fixture.rglob("__pycache__")), "入口写盘了 pycache 目录")

    def test_report_carries_environment_fingerprint(self):
        with tempfile.TemporaryDirectory() as td:
            fixture = Path(td) / "tests"
            fixture.mkdir()
            (fixture / "test_sample.py").write_text(
                "import unittest\n"
                "class S(unittest.TestCase):\n"
                "    def test_ok(self): pass\n", encoding="utf-8")
            r = self._run(fixture, Path(td) / "r.json", dict(os.environ))
            env = r["env"]
            for key in ("python", "os", "git_sha", "dependencies",
                        "bytecode_writes_disabled"):
                self.assertIn(key, env)
            self.assertEqual(len(env["git_sha"]), 40)
            self.assertRegex(env["git_sha"], r"^[0-9a-f]{40}$")
            self.assertEqual(r["method_version"], _method_version(ROOT))


if __name__ == "__main__":
    unittest.main()
