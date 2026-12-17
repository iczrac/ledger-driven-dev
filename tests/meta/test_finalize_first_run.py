"""finalize 第一次就要绿：S3 开跑那一刻，系统模型必须已经同代。

病根：``DIAG_SNAPSHOT.json`` 的哈希是施工链证据 TI-EV-04，覆盖层的 health 依赖
证据是否过期，而诊断快照又记录过「覆盖层是否同代」——自指。快照内容一变，
3n 就把过渡态的 ``ok:false`` 绑成证据，3p 重写快照后证据立刻失配，S3 里的
test_system_model 判红；再跑一次 finalize 才收敛。

这里在仓库副本上改权威源，只跑 finalize.sh 自己的 S3 前置步骤（从脚本原文抽取，
不另抄一份步骤表），然后要求 ``system_model.py check`` 全绿。
"""
from __future__ import annotations
MODULE_ID = "meta"

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT

CHARTER = "governance/system-model/goal_charter.json"


def pre_evidence_steps() -> str:
    """finalize.sh 中 3c2 起、4/14 产证之前的全部步骤。"""
    text = (ROOT / "scripts" / "finalize.sh").read_text(encoding="utf-8")
    body = text[text.index("step '3c2/14"):text.index("step '4/14")]
    return ('set -euo pipefail\nAPPROVED_BY=test\n'
            'python3() { "$PY" "$@"; }\nstep() { shift; "$@" >/dev/null; }\n' + body)


class FinalizeFirstRunTest(unittest.TestCase):

    def setUp(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        self.repo = Path(td.name) / "repo"
        shutil.copytree(ROOT, self.repo, ignore=shutil.ignore_patterns(
            ".git", ".ledger-upgrade", "__pycache__"))
        self.env = dict(os.environ, PY=sys.executable, PYTHONDONTWRITEBYTECODE="1")

    def _run(self, *cmd: str) -> subprocess.CompletedProcess:
        return subprocess.run(cmd, cwd=self.repo, env=self.env,
                              capture_output=True, text=True, timeout=600)

    def test_model_is_same_generation_when_evidence_stage_starts(self):
        path = self.repo / CHARTER
        charter = json.loads(path.read_text(encoding="utf-8"))
        charter["title"] = str(charter.get("title", "")) + "（探针）"
        path.write_text(json.dumps(charter, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
        res = self._run("bash", "-c", pre_evidence_steps())
        self.assertEqual(res.returncode, 0, res.stdout[-800:] + res.stderr[-800:])
        res = self._run(sys.executable, "scripts/system_model.py", "--json", "check")
        self.assertEqual(json.loads(res.stdout)["errors"], [], "第一次产证必红")

    def test_rerun_keeps_who_accepted_and_when(self):
        """finalize 每次都重 bind 施工链；已验收任务的批准人与日期是历史，不得改盖。"""
        path = self.repo / "governance/system-model/build_loop.json"
        loop = json.loads(path.read_text(encoding="utf-8"))
        for row in loop["items"] + loop["test_intents"]:
            row.update(accepted_by="原批准人", accepted_at="2000-01-01")
        loop.update(accepted_by="原批准人", accepted_at="2000-01-01")
        fresh = loop["test_intents"][0]          # 从未验收过的一条，应当照常盖章
        del fresh["accepted_by"], fresh["accepted_at"]
        path.write_text(json.dumps(loop, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
        res = self._run("bash", "-c", pre_evidence_steps())
        self.assertEqual(res.returncode, 0, res.stdout[-800:] + res.stderr[-800:])
        after = json.loads(path.read_text(encoding="utf-8"))
        rows = {r["id"]: (r.get("accepted_by"), r.get("accepted_at"))
                for r in after["items"] + after["test_intents"]}
        new_by, new_at = rows.pop(fresh["id"])
        self.assertEqual(new_by, "test")
        self.assertNotEqual(new_at, "2000-01-01")
        self.assertEqual(set(rows.values()), {("原批准人", "2000-01-01")})
        self.assertEqual((after["accepted_by"], after["accepted_at"]),
                         ("原批准人", "2000-01-01"))


class UntrackedTestFileTest(unittest.TestCase):
    """新增测试文件也要一次绿：产证拒收 index 外的测试文件，而暂存原本在最后一步。"""

    def test_new_files_are_visible_to_git_index_before_any_step(self):
        text = (ROOT / "scripts" / "finalize.sh").read_text(encoding="utf-8")
        self.assertIn("\nregister_untracked\n", text, "新增测试文件第一次必红")
        self.assertLess(text.index("\nregister_untracked\n"), text.index("step '1/14"))
        start = text.index("register_untracked() {")
        func = text[start:text.index("\n}\n", start) + 3]
        with tempfile.TemporaryDirectory() as td:
            def git(*args: str) -> str:
                return subprocess.run(["git", "-C", td, *args], check=True,
                                      capture_output=True, text=True).stdout
            git("init", "-q")
            script = "set -euo pipefail\n" + func + "register_untracked\n"
            run = lambda: subprocess.run(["bash", "-c", script], cwd=td, check=True)
            run()  # 没有新文件时不得报错
            (Path(td) / "test_new.py").write_text("x = 1\n", encoding="utf-8")
            run()
            self.assertEqual(git("ls-files", "--others", "--exclude-standard"), "")
            # 只登记路径，不暂存内容——失败时仍是「未暂存」。
            self.assertIn(" A test_new.py", git("status", "--porcelain"))


if __name__ == "__main__":
    unittest.main()
