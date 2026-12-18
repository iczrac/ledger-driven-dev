"""item 122 owner 拍板的两个方向：B 只下发下游跑得起来的核心技能；A L5 要求独立运行证据。"""
MODULE_ID = "adoption"
import json
import re
import unittest
from pathlib import Path

import _downstream as dn
from _base import ROOT
from _skillrefs import referenced_commands, resolves

BUNDLE = dn.script("asset_bundle.py")


def install_skills(root, *extra):
    return dn.run(BUNDLE, "install", "--target", root, "--apply", "--approved-by", "t",
                  "--json", *extra)


class DownstreamSkillsTest(unittest.TestCase):
    def _installed(self):
        root = dn.planned_project()
        p = install_skills(root)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        manifest = json.loads((root / "governance" / "ASSET_MANIFEST.json").read_text("utf-8"))
        return root, manifest

    def test_install_records_the_method_repo_path_outside_tracked_files(self):
        root, _manifest = self._installed()
        self.assertEqual((root / ".ledger-method-repo").read_text(encoding="utf-8").strip(), str(ROOT))

    def test_every_installed_skill_command_resolves_in_a_fresh_downstream_project(self):  # B2
        root, manifest = self._installed()
        method_repo = Path((root / ".ledger-method-repo").read_text(encoding="utf-8").strip())
        skills = sorted((root / ".workbuddy" / "skills").glob("*/SKILL.md"))
        self.assertTrue(skills, "核心技能不能为零")
        bad = {}
        for sk in skills:
            miss = [t for t in referenced_commands(sk.read_text(encoding="utf-8"))
                    if not resolves(root, t, method_repo)]
            if miss:
                bad[sk.parent.name] = miss
        self.assertEqual(bad, {}, "下发的技能引用了下游项目里解析不到的命令")

    def test_every_step_of_the_downstream_loop_is_covered_by_a_shipped_skill(self):
        from _skill_scope import LOOP_STEPS
        root, _ = self._installed()
        texts = {sk.parent.name: sk.read_text(encoding="utf-8")
                 for sk in (root / ".workbuddy" / "skills").glob("*/SKILL.md")}
        for step, needle in LOOP_STEPS:
            hit = [n for n, t in texts.items()
                   if (n == needle if "." not in needle else needle in t)]
            self.assertTrue(hit, f"下游循环的「{step}」没有任何已下发技能覆盖（找 {needle}）")

    def test_skill_scope_is_declared_and_only_downstream_ones_are_installable(self):  # B1
        import _skill_scope as sc
        scopes = {p.parent.name: sc.skill_scope(p.read_text(encoding="utf-8"))
                  for p in sorted((ROOT / "skills").glob("*/SKILL.md"))}
        self.assertTrue(all(v in ("downstream", "method-repo") for v in scopes.values()), scopes)
        bundle = json.loads(dn.run(BUNDLE, "manifest", "--json").stdout)
        shipped = {r["name"] for r in bundle["files"]}
        self.assertEqual(shipped, {n for n, v in scopes.items() if v == "downstream"})
        root = dn.planned_project()
        for name, scope in scopes.items():
            text = (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
            unresolved = [t for t in referenced_commands(text) if not resolves(root, t, ROOT)]
            if scope == "downstream":
                self.assertEqual(unresolved, [], name)
            else:  # 只服务方法仓自己：至少有一条命令对下游没有意义
                self.assertTrue(unresolved, f"{name} 的命令下游都能跑，应改为 downstream")


class RetiredSkillsTest(unittest.TestCase):
    def _old_install(self, root):
        legacy = root / ".workbuddy" / "skills" / "doc-lifecycle"
        legacy.mkdir(parents=True)
        (legacy / "SKILL.md").write_bytes((ROOT / "skills" / "doc-lifecycle" / "SKILL.md").read_bytes())
        return legacy / "SKILL.md"

    def test_install_lists_retired_skills_and_does_not_delete_silently(self):  # B3
        root = dn.planned_project()
        legacy = self._old_install(root)
        plan = json.loads(dn.run(BUNDLE, "install", "--target", root, "--json").stdout)
        names = [r["name"] for r in plan.get("retired", [])]
        self.assertIn("doc-lifecycle", names)
        p = install_skills(root)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(legacy.is_file(), "不得静默删除")
        self.assertIn("doc-lifecycle", p.stdout)

    def test_prune_retired_flag_removes_unmodified_and_keeps_modified(self):
        root = dn.planned_project()
        legacy = self._old_install(root)
        edited = root / ".workbuddy" / "skills" / "board-layout"
        edited.mkdir(parents=True)
        (edited / "SKILL.md").write_text("我自己改过的", encoding="utf-8")
        p = install_skills(root, "--prune-retired")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertFalse(legacy.is_file())
        self.assertTrue((edited / "SKILL.md").is_file(), "被人改过的绝不删")


RUNTIME = dn.script("ledger_runtime.py")
FINISH = dn.script("ledger_finish.py")
CODE = "NOTES.CORE.STORE.01"
RUN_CMD = "python3 -c 'import notes.store'"


def set_gate(root, on):
    p = root / "governance" / "registry.json"
    reg = json.loads(p.read_text(encoding="utf-8"))
    reg["project"]["governance_gate"] = on
    p.write_text(json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def levels(root):
    led = dn.ledger(root)
    return {c["code"]: c["level"] for p in led["capability_model"]["projects"]
            for m in p["modules"] for c in m["caps"]}


def gated_project_at_l4():
    root = dn.planned_project(sources=True)
    set_gate(root, True)
    dn.git(root, "add", "-A")
    dn.git(root, "commit", "-qm", "impl")
    p = dn.run(FINISH, "--root", root, "--approved-by", "t")
    assert p.returncode == 0, p.stdout + p.stderr
    return root


class L5RuntimeEvidenceTest(unittest.TestCase):
    def test_gate_defaults_to_off_for_new_projects(self):  # A3
        root = dn.planned_project(sources=True)
        reg = json.loads((root / "governance" / "registry.json").read_text(encoding="utf-8"))
        self.assertIs(reg["project"]["governance_gate"], False)
        dn.git(root, "add", "-A")
        dn.git(root, "commit", "-qm", "impl")
        p = dn.run(FINISH, "--root", root, "--approved-by", "t")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(set(levels(root).values()), {4})

    def test_gate_on_without_runtime_evidence_stops_at_l4(self):  # A2
        root = gated_project_at_l4()
        self.assertEqual(set(levels(root).values()), {4}, "有测试与测试记录、开关也开，仍不是 L5")
        cap = next(c for p in dn.ledger(root)["capability_model"]["projects"]
                   for m in p["modules"] for c in m["caps"] if c["code"] == CODE)
        self.assertIn("运行证据", cap["next_action"])

    def test_recorded_runtime_evidence_grants_l5_and_verify_is_green(self):  # A2
        root = gated_project_at_l4()
        p = dn.run(RUNTIME, "record", "--root", root, "--code", CODE, "--run", RUN_CMD,
                   "--approved-by", "t", "--reason", "ok")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(levels(root)[CODE], 5)
        rec = json.loads((root / "governance/runtime" / f"{CODE}.json").read_text(encoding="utf-8"))
        run = rec["runs"][-1]
        for key in ("command", "started_at", "finished_at", "exit_code", "env", "source_digest",
                    "approved_by", "reason"):
            self.assertIn(key, run)
        code, fails, out = dn.verify(root)
        self.assertEqual((code, fails), (0, []), out)

    def test_changing_the_implementation_makes_the_evidence_stale(self):  # A2 同代
        root = gated_project_at_l4()
        dn.run(RUNTIME, "record", "--root", root, "--code", CODE, "--run", RUN_CMD,
               "--approved-by", "t", "--reason", "ok")
        (root / "notes/store.py").write_text(
            "def add(items, text):\n    return items + [text, text]\n", encoding="utf-8")
        dn.git(root, "add", "-A")
        p = dn.gov_run(root, "build_capability_model.py", "--root", ".", "--allow-regress")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(levels(root)[CODE], 4, "实现变了，旧运行证据不再同代")

    def test_a_test_run_is_rejected_as_runtime_evidence(self):  # A2 独立性
        root = gated_project_at_l4()
        for cmd in ("python3 -m unittest discover -s tests -t .",
                    "python3 governance/run_tests.py --dir tests --out /tmp/x.json",
                    "python3 tests/unit/test_store.py"):
            p = dn.run(RUNTIME, "record", "--root", root, "--code", CODE, "--run", cmd,
                       "--approved-by", "t", "--reason", "ok")
            self.assertEqual(p.returncode, 2, cmd + p.stdout + p.stderr)
            self.assertIn("测试运行", p.stdout + p.stderr)
        self.assertFalse((root / "governance/runtime" / f"{CODE}.json").exists())

    def test_failed_run_is_recorded_honestly_but_grants_nothing(self):
        root = gated_project_at_l4()
        p = dn.run(RUNTIME, "record", "--root", root, "--code", CODE, "--run",
                   "python3 -c 'raise SystemExit(3)'", "--approved-by", "t", "--reason", "ok")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual(levels(root)[CODE], 4)

    def test_record_requires_approver(self):
        root = gated_project_at_l4()
        p = dn.run(RUNTIME, "record", "--root", root, "--code", CODE, "--run", RUN_CMD)
        self.assertEqual(p.returncode, 2)
        self.assertNotIn("Traceback", p.stdout + p.stderr)

    def test_verify_catches_a_broken_runtime_record(self):  # A2 verify 结构检查
        root = gated_project_at_l4()
        dn.run(RUNTIME, "record", "--root", root, "--code", CODE, "--run", RUN_CMD,
               "--approved-by", "t", "--reason", "ok")
        path = root / "governance/runtime" / f"{CODE}.json"
        rec = json.loads(path.read_text(encoding="utf-8"))
        del rec["runs"][-1]["env"]
        path.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        code, fails, out = dn.verify(root)
        self.assertNotEqual(code, 0, out)
        self.assertIn("verified_tier_traceable", fails, out)

    def test_mass_downgrade_keeps_lesson_candidates_distinct(self):  # A4 降级路径
        """gate 开着的项目实现一变，多个能力同事件降级：候选各自成立，verify 不该判重复。"""
        root = dn.planned_project(sources=True)
        set_gate(root, True)
        dn.git(root, "add", "-A")
        dn.git(root, "commit", "-qm", "impl")
        dn.run(FINISH, "--root", root, "--approved-by", "t")
        for code in ("NOTES.CORE.STORE.01", "NOTES.CORE.SEARCH.02"):
            dn.run(RUNTIME, "record", "--root", root, "--code", code, "--run", RUN_CMD.replace(
                "store", code.split(".")[2].lower()), "--approved-by", "t", "--reason", "ok")
        self.assertEqual(set(levels(root).values()), {5})
        for rel in ("notes/store.py", "notes/search.py"):
            (root / rel).write_text("X = 1\n", encoding="utf-8")
        dn.git(root, "add", "-A")
        p = dn.gov_run(root, "build_capability_model.py", "--root", ".", "--allow-regress")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(set(levels(root).values()), {4})
        code, fails, out = dn.verify(root)
        self.assertNotIn("lesson_candidates_distinct", fails, out)

    def test_judge_level_never_grants_l5_without_runtime_record(self):
        import importlib.util
        import tempfile
        from pathlib import Path
        spec = importlib.util.spec_from_file_location(
            "bcm_owner", ROOT / "templates" / "build_capability_model.py")
        mod = importlib.util.module_from_spec(spec)
        import sys
        sys.modules["bcm_owner"] = mod
        spec.loader.exec_module(mod)
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "governance").mkdir()
            level, ev = mod.judge_level(root, root, ".", {"governance_gate": True}, [], [],
                                        declared_tests=["t.py"], declared_records=["r.md"],
                                        code="A.B.C.01")
        self.assertEqual(level, 4)
        self.assertIn("运行证据", ev["runtime_gap"])


if __name__ == "__main__":
    unittest.main()
