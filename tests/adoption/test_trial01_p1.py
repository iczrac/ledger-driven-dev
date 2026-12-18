"""trial-01 P1：决策结案、registry 声明同步、一键收口、规划阶段 verify。

全部在临时下游项目里端到端跑（init → 规划 → 实现 → 验证 → 收口），
对应 /ledger-trials/trial-01 摩擦点 #1 #5 #6 #7。
"""
MODULE_ID = "adoption"
import json
import unittest

import _downstream as dn

DECIDE = dn.script("ledger_decide.py")
FINISH = dn.script("ledger_finish.py")
GEN_RECORDS = dn.script("gen_test_records.py")
TITLE = "NOTES · 能力建设 · 实现存储"


def decide(root, code="NOTES.CORE.STORE.01", *extra):
    return dn.run(DECIDE, "--ledger", root / "governance" / "DECISION_LEDGER.json",
                  "--code", code, "--title", TITLE, "--rationale", "规划",
                  "--approved-by", "tester", "--reason", "测试", "--target-level", "L3",
                  *extra)


def done(root, did="D-002", *extra):
    return dn.run(DECIDE, "done", "--ledger",
                  root / "governance" / "DECISION_LEDGER.json", "--id", did,
                  "--approved-by", "tester", "--reason", "证据达标", *extra)


def run_tests_and_generate(root):
    p = dn.gov_run(root, "run_tests.py", "--dir", "tests", "--source-dir",
                   "notes,tests", "--out", "governance/test_report.json")
    assert p.returncode == 0, p.stdout + p.stderr
    p = dn.generate(root)
    assert p.returncode == 0, p.stdout + p.stderr


class DecisionCloseTest(unittest.TestCase):
    """#1：决策结案要经证据检查；手改状态要被 verify 抓到。"""

    def test_done_refused_when_capability_below_target(self):
        root = dn.planned_project()
        self.assertEqual(dn.generate(root).returncode, 0)
        self.assertEqual(decide(root).returncode, 0)
        before = (root / "governance" / "DECISION_LEDGER.json").read_bytes()
        p = done(root)
        out = p.stdout + p.stderr
        self.assertNotEqual(p.returncode, 0, out)
        self.assertNotIn("Traceback", out)
        self.assertIn("NOTES.CORE.STORE.01", out)
        self.assertIn("L3", out)
        self.assertIn("缺", out)
        self.assertIn("ledger_finish.py", out, "下一步要指向真实存在的收口命令")
        self.assertNotIn("ledger_control.py finish", out)
        self.assertEqual((root / "governance" / "DECISION_LEDGER.json").read_bytes(),
                         before, "拒绝结案时账本不得改动")

    def test_done_accepted_once_evidence_reaches_target(self):
        root = dn.planned_project()  # 先立项（此时能力还是 L0），再写实现
        self.assertEqual(dn.generate(root).returncode, 0)
        self.assertEqual(decide(root).returncode, 0)
        dn.write_sources(root)
        dn.git(root, "add", "-A")
        dn.git(root, "commit", "-qm", "impl")
        run_tests_and_generate(root)
        p = done(root)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        led = dn.ledger(root)
        entry = next(e for e in led["entries"] if e["id"] == "D-002")
        self.assertEqual(entry["status"], "done")
        closes = [e for e in led["history"]["events"] if e.get("type") == "decision_close"]
        self.assertEqual(len(closes), 1)
        self.assertEqual(closes[0]["changes"]["approved_by"], "tester")
        code, fails, out = dn.verify(root)
        self.assertEqual((code, fails), (0, []), out)

    def test_done_requires_approval(self):
        root = dn.planned_project()
        dn.generate(root)
        decide(root)
        before = (root / "governance" / "DECISION_LEDGER.json").read_bytes()
        p = dn.run(DECIDE, "done", "--ledger",
                   root / "governance" / "DECISION_LEDGER.json", "--id", "D-002")
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 2, out)  # 缺批准是用法错误（2），不是证据不足（5）
        self.assertIn("批准人", out)
        self.assertNotIn("Traceback", out)
        self.assertEqual((root / "governance" / "DECISION_LEDGER.json").read_bytes(), before)

    def test_hand_edited_done_is_caught_by_verify(self):
        root = dn.planned_project()
        dn.generate(root)
        decide(root)
        path = root / "governance" / "DECISION_LEDGER.json"
        led = json.loads(path.read_text(encoding="utf-8"))
        for e in led["entries"]:
            if e["id"] == "D-002":
                e["status"] = "done"
        path.write_text(json.dumps(led, ensure_ascii=False, indent=2) + "\n",
                        encoding="utf-8")
        dn.generate(root)  # 重算投影后，手改仍应被抓
        code, fails, out = dn.verify(root)
        self.assertNotEqual(code, 0, out)
        self.assertTrue(any("decision" in f for f in fails), out)


class UpdateRegistryTest(unittest.TestCase):
    """#6：--update-registry 按 JSON 解析；错误给可读信息。"""

    def _prepare(self, compact):
        root = dn.planned_project(compact=compact, sources=True)
        dn.git(root, "add", "-A")
        dn.git(root, "commit", "-qm", "impl")
        dn.generate(root)
        run_tests_and_generate(root)
        return root

    def test_compact_one_line_registry_works(self):
        root = self._prepare(compact=True)
        p = dn.run(GEN_RECORDS, "--root", root)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        p = dn.run(GEN_RECORDS, "--root", root, "--update-registry")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertNotIn("Traceback", p.stdout + p.stderr)
        reg = json.loads((root / "governance" / "registry.json").read_text())
        recs = [c.get("test_records") for m in reg["modules"] for c in m["caps"]]
        self.assertTrue(all(recs), recs)
        p = dn.run(GEN_RECORDS, "--root", root, "--check")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_pretty_registry_still_works(self):
        root = self._prepare(compact=False)
        dn.run(GEN_RECORDS, "--root", root)
        p = dn.run(GEN_RECORDS, "--root", root, "--update-registry")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_user_errors_are_readable_not_tracebacks(self):
        root = dn.planned_project()
        # 没有测试报告
        p = dn.run(GEN_RECORDS, "--root", root, "--update-registry")
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Traceback", p.stdout + p.stderr)
        self.assertIn("run_tests", p.stdout + p.stderr)
        # registry 不是合法 JSON
        root2 = self._prepare(compact=False)
        (root2 / "governance" / "registry.json").write_text("{ not json",
                                                           encoding="utf-8")
        p = dn.run(GEN_RECORDS, "--root", root2, "--update-registry")
        self.assertNotEqual(p.returncode, 0)
        out = p.stdout + p.stderr
        self.assertNotIn("Traceback", out)
        self.assertIn("registry", out)
        # 报告损坏
        root3 = self._prepare(compact=False)
        (root3 / "governance" / "test_report.json").write_text("oops",
                                                              encoding="utf-8")
        p = dn.run(GEN_RECORDS, "--root", root3)
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Traceback", p.stdout + p.stderr)


class FinishTest(unittest.TestCase):
    """#7：下游一键收口；任何一步失败就停下并说下一步。"""

    def _finish(self, root, *extra):
        return dn.run(FINISH, "--root", root, "--approved-by", "tester", *extra)

    def test_finish_runs_whole_chain_green(self):
        root = dn.planned_project()
        dn.generate(root)
        decide(root)
        dn.write_sources(root)
        dn.git(root, "add", "-A")
        dn.git(root, "commit", "-qm", "impl")
        p = self._finish(root, "--close-decisions")
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 0, out)
        self.assertNotIn("Traceback", out)
        for step in ("run_tests", "build", "test-records", "sync-tests", "verify"):
            self.assertIn(step, out)
        code, fails, vout = dn.verify(root)
        self.assertEqual((code, fails), (0, []), vout)
        led = dn.ledger(root)
        self.assertEqual(next(e["status"] for e in led["entries"]
                              if e["id"] == "D-002"), "done")
        levels = {c["code"]: c["level"]
                  for p_ in led["capability_model"]["projects"]
                  for m in p_["modules"] for c in m["caps"]}
        self.assertTrue(all(v >= 4 for v in levels.values()), levels)

    def test_finish_stops_at_failing_tests_and_says_next_step(self):
        root = dn.planned_project(sources=True)
        (root / "tests/unit/test_store.py").write_text(
            "import unittest\n\n\nclass T(unittest.TestCase):\n"
            "    def test_bad(self):\n        self.assertTrue(False)\n")
        dn.generate(root)
        dn.git(root, "add", "-A")
        dn.git(root, "commit", "-qm", "bad")
        p = self._finish(root)
        out = p.stdout + p.stderr
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Traceback", out)
        self.assertIn("下一步", out)
        self.assertNotIn("sync-tests", out.split("下一步")[0].split("[OK]")[-1]
                         if "[OK]" in out else "")

    def test_finish_needs_approver(self):
        root = dn.planned_project(sources=True)
        p = dn.run(FINISH, "--root", root)
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Traceback", p.stdout + p.stderr)


class PlanningPhaseVerifyTest(unittest.TestCase):
    """#5：尚无任何证据的 L0 能力点，规划阶段 verify 不判 fail。"""

    def test_planning_phase_verify_has_no_fail(self):
        root = dn.planned_project()
        self.assertEqual(dn.generate(root).returncode, 0)
        code, fails, out = dn.verify(root)
        self.assertEqual(fails, [], out)
        self.assertEqual(code, 0, out)

    def test_missing_impl_still_fails_once_cap_has_other_evidence(self):
        """有测试证据却缺实现 = 真问题，不能被「规划中」放过。"""
        root = dn.planned_project()
        (root / "tests/unit").mkdir(parents=True, exist_ok=True)
        (root / "tests/unit/test_store.py").write_text(
            "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_x(self):\n"
            "        pass\n")
        dn.git(root, "add", "-A")
        dn.generate(root)
        code, fails, out = dn.verify(root)
        self.assertIn("registry_impls_exist", fails, out)


if __name__ == "__main__":
    unittest.main()
