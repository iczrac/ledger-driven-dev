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

    LOOP = "governance/system-model/build_loop.json"

    def _finalize_pre(self) -> dict:
        res = self._run("bash", "-c", pre_evidence_steps())
        self.assertEqual(res.returncode, 0, res.stdout[-800:] + res.stderr[-800:])
        return json.loads((self.repo / self.LOOP).read_text(encoding="utf-8"))

    def _write_loop(self, loop: dict):
        (self.repo / self.LOOP).write_text(
            json.dumps(loop, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def _stamped_by_owner(self) -> dict:
        """先盖出带摘要的章，再把批准人与日期换成「原批准人」。"""
        loop = self._finalize_pre()
        for row in [loop, *loop["items"], *loop["test_intents"]]:
            row.update(accepted_by="原批准人", accepted_at="2000-01-01")
        self._write_loop(loop)
        return loop

    @staticmethod
    def _rows(loop: dict) -> dict:
        return {r["id"]: r for r in loop["items"] + loop["test_intents"]}

    def _assert_restamped(self, row: dict):
        self.assertEqual(row["accepted_by"], "test", row.get("id"))
        self.assertNotEqual(row["accepted_at"], "2000-01-01", row.get("id"))
        old = row["previous_acceptances"][-1]
        self.assertEqual((old["accepted_by"], old["accepted_at"]),
                         ("原批准人", "2000-01-01"), row.get("id"))
        self.assertTrue(old["accepted_model_digest"])
        self.assertTrue(old["accepted_evidence_digest"])

    def _assert_kept(self, row: dict):
        self.assertEqual((row["accepted_by"], row["accepted_at"]),
                         ("原批准人", "2000-01-01"), row.get("id"))

    def test_rerun_keeps_who_accepted_and_when(self):
        """模型与证据都没变：原章原样保留，只给从未验收过的任务盖章。"""
        loop = self._stamped_by_owner()
        fresh = loop["test_intents"][0]
        for key in ("accepted_by", "accepted_at", "accepted_model_digest",
                    "accepted_evidence_digest"):
            fresh.pop(key, None)
        self._write_loop(loop)
        after = self._finalize_pre()
        rows = self._rows(after)
        self.assertEqual(rows.pop(fresh["id"])["accepted_by"], "test")
        for row in [after, *rows.values()]:
            self._assert_kept(row)

    def test_model_change_restamps_and_keeps_old_stamp_in_history(self):
        self._stamped_by_owner()
        path = self.repo / CHARTER
        charter = json.loads(path.read_text(encoding="utf-8"))
        charter["title"] = str(charter.get("title", "")) + "（改）"
        path.write_text(json.dumps(charter, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
        after = self._finalize_pre()
        for row in [after, *self._rows(after).values()]:
            self._assert_restamped(row)

    def test_evidence_change_restamps_only_the_tasks_it_supports(self):
        self._stamped_by_owner()
        with (self.repo / "tests/tooling/test_system_model.py").open("a", encoding="utf-8") as fh:
            fh.write("\n# 证据变动探针\n")
        after = self._finalize_pre()
        for row in self._rows(after).values():
            if row["evidence"] in ("EV-TEST", "TI-EV-03"):
                self._assert_restamped(row)
            else:
                self._assert_kept(row)
        self._assert_restamped(after)

    def test_stamp_without_digests_is_restamped_with_original_wording_kept(self):
        """旧章没记摘要，证明不了「证据没变」：重盖，原章逐字进历史。"""
        loop = json.loads((self.repo / self.LOOP).read_text(encoding="utf-8"))
        original = {"accepted_by": "repo owner via chat request 2026-12-17",
                    "accepted_at": "2026-12-17"}
        for row in [loop, *loop["items"], *loop["test_intents"]]:
            for key in [k for k in row if k.startswith("accepted_") or k == "previous_acceptances"]:
                del row[key]
            row.update(original)
        self._write_loop(loop)
        after = self._finalize_pre()
        for row in [after, *self._rows(after).values()]:
            self.assertEqual(row["accepted_by"], "test", row.get("id"))
            self.assertTrue(row["accepted_evidence_digest"])
            self.assertEqual(row["previous_acceptances"], [original], row.get("id"))

    def test_saturation_stays_in_simulation_but_not_in_evidence_snapshot(self):
        """下游从 CAPACITY_SIMULATION 读 first_to_saturate；作为证据的快照不收它。"""
        self._finalize_pre()
        generated = self.repo / "verification" / "generated"
        sim = json.loads((generated / "CAPACITY_SIMULATION.json").read_text(encoding="utf-8"))
        self.assertTrue(str(sim.get("first_to_saturate", "")).startswith("MOD-"), sim)
        snap = json.loads((generated / "DIAG_SNAPSHOT.json").read_text(encoding="utf-8"))
        self.assertNotIn("first_to_saturate", snap["unknowns"])

    def test_all_executed_chain_is_same_generation_on_first_run(self):
        """从尚未验收的施工链起跑：容量与产品要按回填后的链重算。"""
        loop = json.loads((self.repo / self.LOOP).read_text(encoding="utf-8"))
        for row in [loop, *loop["items"], *loop["test_intents"]]:
            for key in [k for k in row if k.startswith("accepted_") or k == "previous_acceptances"]:
                del row[key]
        for row in loop["items"] + loop["test_intents"]:
            row["state"] = "executed"
        self._write_loop(loop)
        # 起点本身要同代：按「未验收」的链先把各投影算好。
        for cmd in ("capacity", "products", "edges", "execution"):
            res = self._run(sys.executable, "scripts/system_model.py", cmd,
                            "--apply", "--approved-by", "test")
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
        self._finalize_pre()
        res = self._run(sys.executable, "scripts/system_model.py", "--json", "check")
        self.assertEqual(json.loads(res.stdout)["errors"], [], "第一次产证必红")


class UntrackedTestFileTest(unittest.TestCase):
    """新增测试文件也要一次绿：产证拒收 index 外的测试文件，而暂存原本在最后一步。

    真跑 finalize.sh：桩仓里第一步记下当时的 index 状态后故意失败。
    """

    def test_registers_gate_paths_only_and_undoes_on_failure(self):
        with tempfile.TemporaryDirectory() as td:
            repo, seen = Path(td) / "repo", Path(td) / "seen"
            (repo / "scripts").mkdir(parents=True)
            for name in ("finalize.sh", "select_python.sh"):
                shutil.copy2(ROOT / "scripts" / name, repo / "scripts" / name)
            (repo / "scripts" / "acceptance.py").write_text(
                "def constants():\n    return {'version': '0'}\n", encoding="utf-8")
            # 产证前的文档步骤在桩仓里放行，让流程走到 rebuild_all。
            for name in ("gen_doc_blocks.py", "doc_lifecycle.py"):
                (repo / "scripts" / name).write_text("", encoding="utf-8")
            (repo / "scripts" / "rebuild_all.py").write_text(
                "import subprocess, sys\n"
                f"open({str(seen)!r}, 'w').write(subprocess.run(['git', 'status', '--porcelain', "
                "'-uall'], capture_output=True, text=True).stdout)\nsys.exit(1)\n",
                encoding="utf-8")
            (repo / ".gitignore").write_text("__pycache__/\n", encoding="utf-8")

            def git(*args: str) -> str:
                return subprocess.run(
                    ["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@t", *args],
                    check=True, capture_output=True, text=True).stdout

            git("init", "-q")
            git("add", "-A")
            git("commit", "-qm", "base")
            new = ["tests/test_new [1].py", "scripts/new.py", "stray.txt"]
            for rel in new:
                (repo / rel).parent.mkdir(parents=True, exist_ok=True)
                (repo / rel).write_text("x = 1\n", encoding="utf-8")
            before = git("status", "--porcelain", "-uall")
            res = subprocess.run(["bash", str(repo / "scripts" / "finalize.sh"), "t"],
                                 env=dict(os.environ, PYTHON=sys.executable),
                                 capture_output=True, text=True, timeout=120)
            self.assertNotEqual(res.returncode, 0, res.stdout)
            during = seen.read_text(encoding="utf-8")
            self.assertIn(' A "tests/test_new [1].py"', during)
            self.assertIn(" A scripts/new.py", during)
            self.assertIn("?? stray.txt", during, "门禁不需要的文件不该进 index")
            self.assertEqual(git("status", "--porcelain", "-uall"), before,
                             "失败后登记没有撤销")
        text = (ROOT / "scripts" / "finalize.sh").read_text(encoding="utf-8")
        start = text.index("register_untracked() {")
        self.assertNotIn("/dev/null", text[start:text.index("\n}\n", start)])


if __name__ == "__main__":
    unittest.main()
