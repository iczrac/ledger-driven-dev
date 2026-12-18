"""trial-01 P2：写入后自动重算、init 开箱即用、registry 模板、status、rebuild_all、用例数交叉校验。

对应摩擦点 #2 #3 #4 #8 #9 #10 #11 #13 #15 #16，全部在临时下游项目里端到端跑。
"""
MODULE_ID = "adoption"
import json
import subprocess
import unittest

import _downstream as dn

DECIDE = dn.script("ledger_decide.py")
CONTROL = dn.script("ledger_control.py")
PANEL = dn.script("work_panel.py")
REBUILD = dn.script("rebuild_all.py")
TITLE = "NOTES · 能力建设 · 实现存储"


def decide(root, *extra, title=TITLE, who=True):
    args = ["--ledger", root / "governance" / "DECISION_LEDGER.json",
            "--code", "NOTES.CORE.STORE.01", "--title", title, "--rationale", "规划"]
    if who:
        args += ["--approved-by", "tester", "--reason", "测试"]
    return dn.run(DECIDE, *args, *extra)


class AutoRecomputeTest(unittest.TestCase):
    def test_decide_then_verify_needs_no_manual_regenerate(self):  # #4
        root = dn.planned_project()
        dn.generate(root)
        self.assertEqual(decide(root).returncode, 0)
        code, fails, out = dn.verify(root)
        self.assertEqual((code, fails), (0, []), out)

    def test_sync_tests_then_verify_needs_no_manual_regenerate(self):  # #8
        root = dn.planned_project(sources=True)
        dn.git(root, "add", "-A")
        dn.git(root, "commit", "-qm", "impl")
        dn.generate(root)
        p = dn.gov_run(root, "run_tests.py", "--dir", "tests", "--source-dir",
                       "notes,tests", "--out", "governance/test_report.json")
        self.assertEqual(p.returncode, 0, p.stdout)
        dn.generate(root)
        dn.run(dn.script("gen_test_records.py"), "--root", root)
        dn.run(dn.script("gen_test_records.py"), "--root", root, "--update-registry")
        dn.git(root, "add", "-A")
        dn.git(root, "commit", "-qm", "records")
        p = dn.run(PANEL, "--target", root, "sync-tests", "--apply",
                   "--approved-by", "tester")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        code, fails, out = dn.verify(root)
        self.assertEqual((code, fails), (0, []), out)


class DecideMessagesTest(unittest.TestCase):
    def test_help_documents_title_format(self):  # #2
        p = dn.run(DECIDE, "--help")
        self.assertIn("项目短名 · 类型 · 简述", p.stdout)

    def test_refusal_is_not_preceded_by_shadow_notice(self):  # #3
        root = dn.planned_project()
        dn.generate(root)
        p = decide(root, title="实现 NOTES.CORE.STORE.01", who=False)
        self.assertNotEqual(p.returncode, 0)
        out = p.stdout + p.stderr
        self.assertIn("拒絕寫入", out)
        self.assertNotIn("本次仍寫入", out)
        self.assertNotIn("[GATE][SHADOW]", out)
        self.assertIn("NOTES · ", out, "拒绝信息应带可照抄的标题示例")

    def test_shadow_notice_matches_actual_write(self):  # #3
        root = dn.planned_project()
        dn.generate(root)
        p = decide(root, who=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("[GATE][SHADOW]", p.stderr)
        self.assertIn("已寫入", p.stderr)


class InitProjectTest(unittest.TestCase):
    def test_init_creates_dir_git_gitignore_and_lists_next_steps(self):  # #11 #16
        root = dn.tmpdir() / "brand" / "new-proj"
        p = dn.init_project(root, mkdir=False)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue((root / ".git").exists())
        ignore = (root / ".gitignore").read_text(encoding="utf-8")
        self.assertIn(".ledger-write.lock", ignore)
        for needle in ("asset_bundle.py", "ledger_finish.py", "ledger_decide.py"):
            self.assertIn(needle, p.stdout)
        # 首次生成不再报读不到 git index
        g = dn.generate(root)
        self.assertNotIn("读不到 git index", g.stdout + g.stderr)

    def test_init_keeps_existing_gitignore_and_repo(self):
        root = dn.tmpdir() / "p"
        root.mkdir()
        dn.git(root, "init", "-q")
        (root / ".gitignore").write_text("node_modules/\n", encoding="utf-8")
        p = dn.init_project(root, mkdir=False)
        self.assertEqual(p.returncode, 0, p.stderr)
        text = (root / ".gitignore").read_text(encoding="utf-8")
        self.assertIn("node_modules/", text)
        self.assertEqual(text.count(".ledger-write.lock"), 1)
        p = dn.init_project(root, mkdir=False)  # 再跑不重复追加
        self.assertEqual((root / ".gitignore").read_text(encoding="utf-8")
                         .count(".ledger-write.lock"), 1)

    def test_registry_template_is_empty_with_commented_example(self):  # #10
        root = dn.tmpdir() / "q"
        dn.init_project(root, code="QQ", name="q")
        reg = json.loads((root / "governance" / "registry.json").read_text("utf-8"))
        self.assertEqual(reg["modules"], [])
        blob = json.dumps(reg, ensure_ascii=False)
        for fake in ("order_api", "data_ready", "订单"):
            self.assertNotIn(fake, blob)
        self.assertIn("_example", blob)
        g = dn.generate(root)
        self.assertEqual(g.returncode, 0, g.stdout + g.stderr)

    def test_plan_works_on_missing_target_hint(self):  # #16
        p = dn.run(CONTROL, "plan", "--target", dn.tmpdir() / "nope", "--intent", "新建项目")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("init_project", p.stdout + p.stderr)


class StatusTest(unittest.TestCase):
    def test_status_reports_levels_verified_and_health(self):  # #13
        root = dn.planned_project(sources=True)
        dn.git(root, "add", "-A")
        dn.git(root, "commit", "-qm", "impl")
        dn.generate(root)
        p = dn.run(CONTROL, "status", "--target", root, "--json")
        data = json.loads(p.stdout)
        caps = data["capabilities"]
        self.assertEqual(caps["count"], 2)
        self.assertEqual(sum(caps["level_distribution"].values()), 2)
        self.assertIn("verified", caps)
        self.assertIn("health", caps)
        human = dn.run(CONTROL, "status", "--target", root).stdout
        self.assertIn("能力", human)


class RebuildAllDownstreamTest(unittest.TestCase):
    def test_rebuild_all_on_downstream_says_method_repo_only(self):  # #9
        root = dn.planned_project()
        dn.generate(root)
        p = dn.run(REBUILD, "--target", root, "--check")
        out = p.stdout + p.stderr
        self.assertNotEqual(p.returncode, 0)
        self.assertNotIn("Traceback", out)
        self.assertIn("只适用方法仓", out)
        self.assertIn("ledger_finish.py", out)
        self.assertNotIn("S4", out, "不应再逐阶段刷一堆 N/A")


class DiscoverCountTest(unittest.TestCase):
    def test_run_tests_warns_when_unittest_discover_disagrees(self):  # #15
        root = dn.planned_project(sources=True)
        (root / "tests" / "__init__.py").unlink()
        p = dn.gov_run(root, "run_tests.py", "--dir", "tests", "--source-dir",
                       "notes,tests", "--out", "governance/test_report.json")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        out = p.stdout + p.stderr
        self.assertIn("unittest discover", out)
        self.assertIn("__init__.py", out)

    def test_run_tests_silent_when_counts_agree(self):
        root = dn.planned_project(sources=True)
        p = dn.gov_run(root, "run_tests.py", "--dir", "tests", "--source-dir",
                       "notes,tests", "--out", "governance/test_report.json")
        self.assertNotIn("unittest discover", p.stdout + p.stderr)


if __name__ == "__main__":
    unittest.main()
