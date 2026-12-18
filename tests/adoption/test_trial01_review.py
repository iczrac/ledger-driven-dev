"""item 122 复核（黄灯）补丁：结案可被绕过的口子、规划阶段 na 的边界、文档路径、旧决策提示、S3 可诊断。"""
MODULE_ID = "adoption"
import json
import re
import unittest
from pathlib import Path

import _downstream as dn
from _base import ROOT

DECIDE = dn.script("ledger_decide.py")
FINISH = dn.script("ledger_finish.py")
TITLE = "NOTES · 能力建设 · 实现存储"
CODE = "NOTES.CORE.STORE.01"


def ledger_path(root):
    return root / "governance" / "DECISION_LEDGER.json"


def decide(root, level="L3", code=CODE):
    return dn.run(DECIDE, "--ledger", ledger_path(root), "--code", code, "--title", TITLE,
                  "--rationale", "r", "--approved-by", "t", "--reason", "r",
                  "--target-level", level)


def done(root, *extra, did="D-002"):
    return dn.run(DECIDE, "done", "--ledger", ledger_path(root), "--id", did,
                  "--approved-by", "t", "--reason", "r", *extra)


def edit(root, fn):
    p = ledger_path(root)
    led = json.loads(p.read_text(encoding="utf-8"))
    fn(led)
    p.write_text(json.dumps(led, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def planned_with_decision():
    root = dn.planned_project()
    dn.generate(root)
    assert decide(root).returncode == 0
    return root


def entry(led, did="D-002"):
    return next(e for e in led["entries"] if e["id"] == did)


def write_event(led, did="D-002"):
    return next(ev for ev in led["history"]["events"]
                if ev.get("type") == "decision_write"
                and did in (ev.get("changes") or {}).get("decisions", []))


class CloseBypassTest(unittest.TestCase):
    def test_done_cannot_lower_the_recorded_target_level(self):  # 阻断 1
        root = planned_with_decision()
        p = done(root, "--target-level", "L0")
        self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(entry(dn.ledger(root))["status"], "proposed")

    def test_done_target_level_still_accepted_for_legacy_entry_without_goal(self):
        root = planned_with_decision()
        edit(root, lambda led: entry(led).pop("target_level"))
        # 条目没有目标等级时（旧决策）才接受显式给出；L3 达不到仍拒绝
        p = done(root, "--target-level", "L3")
        self.assertNotEqual(p.returncode, 0)
        self.assertIn("L3", p.stdout + p.stderr)

    def test_decide_rejects_goal_not_above_current_level(self):  # 阻断 2
        root = dn.planned_project()
        dn.generate(root)
        before = ledger_path(root).read_bytes()
        p = decide(root, level="L0")
        self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("高于", p.stdout + p.stderr)
        self.assertEqual(ledger_path(root).read_bytes(), before)

    def test_done_refuses_when_entry_goal_disagrees_with_the_write_event(self):  # 阻断 3b
        root = planned_with_decision()
        edit(root, lambda led: entry(led).update(target_level="L0"))
        p = done(root)
        self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(entry(dn.ledger(root))["status"], "proposed")


class VerifyTamperTest(unittest.TestCase):
    def _expect_red(self, root):
        dn.generate(root)  # 重算投影后，手改仍要被抓
        code, fails, out = dn.verify(root)
        self.assertNotEqual(code, 0, out)
        self.assertIn("decision_refs_valid", fails, out)

    def test_dropping_closure_flag_from_write_event_is_caught(self):  # 3a
        root = planned_with_decision()

        def mutate(led):
            entry(led)["status"] = "done"
            write_event(led)["changes"].pop("closure")
        edit(root, mutate)
        self._expect_red(root)

    def test_editing_entry_goal_to_l0_is_caught_even_before_closing(self):  # 3b
        root = planned_with_decision()
        edit(root, lambda led: entry(led).update(target_level="L0"))
        self._expect_red(root)

    def test_editing_write_event_goal_is_caught(self):
        root = planned_with_decision()

        def mutate(led):
            entry(led)["target_level"] = "L0"
            write_event(led)["changes"]["target_level"] = "L0"
            entry(led)["status"] = "done"
        edit(root, mutate)
        self._expect_red(root)

    def test_undefined_status_is_caught(self):  # 3c
        root = planned_with_decision()
        edit(root, lambda led: entry(led).update(status="cancelled"))
        self._expect_red(root)

    def test_untouched_flow_stays_green(self):
        root = planned_with_decision()
        code, fails, out = dn.verify(root)
        self.assertEqual((code, fails), (0, []), out)


class PlannedPhaseBoundaryTest(unittest.TestCase):
    def test_registry_cap_missing_from_model_is_fail_not_planned(self):  # 4
        root = dn.planned_project()
        dn.generate(root)
        dn.write_registry(root, dn.CAPS + [{"name": "新", "domain": "NEW",
                                            "impl": ["notes/new.py"]}])
        code, fails, out = dn.verify(root)  # 没重跑生成器：模型里没有这个能力
        self.assertIn("registry_impls_exist", fails, out)

    def test_cap_that_was_above_l0_before_regression_is_not_planned(self):  # 4
        root = dn.planned_project(sources=True)
        dn.git(root, "add", "-A")
        dn.git(root, "commit", "-qm", "impl")
        self.assertEqual(dn.generate(root).returncode, 0)
        for rel in ("notes/store.py", "notes/search.py", "tests/unit/test_store.py",
                    "tests/unit/test_search.py"):
            (root / rel).unlink()
        dn.git(root, "add", "-A")
        p = dn.gov_run(root, "build_capability_model.py", "--root", ".", "--allow-regress")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        code, fails, out = dn.verify(root)
        self.assertIn("registry_impls_exist", fails, out)


class DocsPathTest(unittest.TestCase):
    def test_downstream_blocks_do_not_use_relative_scripts_paths(self):  # 5
        offenders = []
        files = [ROOT / "README.md", *sorted((ROOT / "docs").glob("0*.md"))]
        for path in files:
            fenced, downstream = False, False
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if line.lstrip().startswith("```"):
                    fenced = not fenced
                    continue
                if not fenced:
                    continue
                # cd 进下游项目后，同一篇文档里往后的命令都在下游（跨代码块、跨小节），
                # 直到 cd 回方法仓；下游没有 scripts/，要写方法仓的绝对路径。
                m = re.match(r"\s*cd\s+(\S+)", line)
                if m:
                    downstream = "ledger-driven-dev" not in m.group(1) and m.group(1) not in (".", "..")
                    continue
                if downstream and re.search(r"python3?\s+scripts/", line):
                    offenders.append(f"{path.name}:{n}: {line.strip()}")
        self.assertEqual(offenders, [])


class FinishLegacyDecisionTest(unittest.TestCase):
    def test_close_decisions_lists_legacy_decisions_without_goal(self):  # 6
        root = dn.tmpdir() / "legacy-notes"
        self.assertEqual(dn.init_project(root).returncode, 0)
        dn.write_registry(root, dn.CAPS)
        dn.generate(root)
        # 旧版本写入的决策：没有 target_level，也没有立项事件；按冻结名单登记（首次提交前）
        edit(root, lambda led: led["entries"].append({
            "id": "D-002", "date": "2026-12-01", "title": TITLE, "category": "能力建设",
            "scope": "NOTES", "status": "proposed", "supersedes": None, "decision": TITLE,
            "rationale": "旧", "evidence": [CODE], "confidence": "medium"}))
        freeze = root / "governance" / "LEGACY_DECISIONS.json"
        data = json.loads(freeze.read_text(encoding="utf-8"))
        data["ids"].append("D-002")
        freeze.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        dn.write_sources(root)
        dn.git(root, "init", "-q")
        dn.git(root, "add", "-A")
        dn.git(root, "commit", "-qm", "x")
        p = dn.run(FINISH, "--root", root, "--approved-by", "t", "--close-decisions")
        out = p.stdout + p.stderr
        self.assertIn("D-002", out)
        self.assertIn("--target-level", out)
        self.assertIn("没有目标等级", out)


class S3DiagnosabilityTest(unittest.TestCase):
    def test_run_tests_records_failure_message(self):  # 7
        root = dn.planned_project(sources=True)
        (root / "tests/unit/test_store.py").write_text(
            "import unittest\n\n\nclass T(unittest.TestCase):\n"
            "    def test_bad(self):\n        self.assertEqual(1, 2, 'boom-marker')\n")
        dn.gov_run(root, "run_tests.py", "--dir", "tests", "--out", "governance/test_report.json")
        rep = json.loads((root / "governance/test_report.json").read_text(encoding="utf-8"))
        bad = [c for c in rep["cases"] if c["status"] == "fail"]
        self.assertEqual(len(bad), 1)
        self.assertIn("boom-marker", bad[0].get("message", ""))

    def test_rebuild_all_names_red_cases(self):
        import importlib.util
        import sys
        spec = importlib.util.spec_from_file_location("rebuild_all_review",
                                                      ROOT / "scripts" / "rebuild_all.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["rebuild_all_review"] = mod
        spec.loader.exec_module(mod)
        report = {"cases": [
            {"id": "a.B.test_ok", "status": "pass"},
            {"id": "pkg.mod.C.test_red", "status": "fail", "file": "tests/x.py",
             "message": "AssertionError: 1 != 2"}]}
        lines = mod.describe_red_cases(report)
        text = "\n".join(lines)
        self.assertIn("pkg.mod.C.test_red", text)
        self.assertIn("AssertionError: 1 != 2", text)
        self.assertNotIn("test_ok", text)


if __name__ == "__main__":
    unittest.main()
