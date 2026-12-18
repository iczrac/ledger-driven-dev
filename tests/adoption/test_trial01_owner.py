"""item 122 owner 拍板的两个方向：B 只下发下游跑得起来的核心技能；A L5 要求独立运行证据。"""
MODULE_ID = "adoption"
import json
import re
import unittest

import _downstream as dn
from _base import ROOT
from _skillrefs import referenced_commands, resolves

BUNDLE = dn.script("asset_bundle.py")


def install_skills(root, *extra):
    return dn.run(BUNDLE, "install", "--target", root, "--apply", "--approved-by", "t",
                  "--json", *extra)


class DownstreamSkillsTest(unittest.TestCase):
    def test_every_installed_skill_command_resolves_in_a_fresh_downstream_project(self):  # B2
        root = dn.planned_project()
        p = install_skills(root)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        skills = sorted((root / ".workbuddy" / "skills").glob("*/SKILL.md"))
        self.assertTrue(skills, "核心技能不能为零")
        bad = {}
        for sk in skills:
            miss = [t for t in referenced_commands(sk.read_text(encoding="utf-8"))
                    if not resolves(root, t)]
            if miss:
                bad[sk.parent.name] = miss
        self.assertEqual(bad, {}, "下发的技能引用了下游项目里跑不起来的命令")

    def test_skill_scope_is_declared_and_only_downstream_ones_are_installable(self):  # B1
        import _skill_scope as sc
        scopes = {p.parent.name: sc.skill_scope(p.read_text(encoding="utf-8"))
                  for p in sorted((ROOT / "skills").glob("*/SKILL.md"))}
        self.assertTrue(all(v in ("downstream", "method-repo") for v in scopes.values()), scopes)
        bundle = json.loads(dn.run(BUNDLE, "manifest", "--json").stdout)
        shipped = {r["name"] for r in bundle["files"]}
        self.assertEqual(shipped, {n for n, v in scopes.items() if v == "downstream"})
        # 判准：声明为 downstream 的技能，命令在 init 出来的项目里必须全部解析得到
        root = dn.planned_project()
        for name in shipped:
            text = (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
            self.assertEqual([t for t in referenced_commands(text) if not resolves(root, t)], [],
                             name)
        # 判准反面：留在方法仓的技能，至少有一条命令在下游解析不到
        for name, scope in scopes.items():
            if scope == "method-repo":
                text = (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
                self.assertTrue([t for t in referenced_commands(text) if not resolves(root, t)],
                                f"{name} 的命令下游都跑得起来，应改为 downstream")


class RetiredSkillsTest(unittest.TestCase):
    def _old_install(self, root):
        legacy = root / ".workbuddy" / "skills" / "agent-gate"
        legacy.mkdir(parents=True)
        (legacy / "SKILL.md").write_bytes((ROOT / "skills" / "agent-gate" / "SKILL.md").read_bytes())
        return legacy / "SKILL.md"

    def test_install_lists_retired_skills_and_does_not_delete_silently(self):  # B3
        root = dn.planned_project()
        legacy = self._old_install(root)
        plan = json.loads(dn.run(BUNDLE, "install", "--target", root, "--json").stdout)
        names = [r["name"] for r in plan.get("retired", [])]
        self.assertIn("agent-gate", names)
        p = install_skills(root)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertTrue(legacy.is_file(), "不得静默删除")
        self.assertIn("agent-gate", p.stdout)

    def test_prune_retired_flag_removes_unmodified_and_keeps_modified(self):
        root = dn.planned_project()
        legacy = self._old_install(root)
        edited = root / ".workbuddy" / "skills" / "lifecycle"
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
                   "--approved-by", "t")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertEqual(levels(root)[CODE], 5)
        rec = json.loads((root / "governance/runtime" / f"{CODE}.json").read_text(encoding="utf-8"))
        run = rec["runs"][-1]
        for key in ("command", "started_at", "finished_at", "exit_code", "env", "source_digest",
                    "output_sha256", "recorded_by"):
            self.assertIn(key, run)
        code, fails, out = dn.verify(root)
        self.assertEqual((code, fails), (0, []), out)

    def test_changing_the_implementation_makes_the_evidence_stale(self):  # A2 同代
        root = gated_project_at_l4()
        dn.run(RUNTIME, "record", "--root", root, "--code", CODE, "--run", RUN_CMD,
               "--approved-by", "t")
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
                       "--approved-by", "t")
            self.assertEqual(p.returncode, 2, cmd + p.stdout + p.stderr)
            self.assertIn("测试运行", p.stdout + p.stderr)
        self.assertFalse((root / "governance/runtime" / f"{CODE}.json").exists())

    def test_failed_run_is_recorded_honestly_but_grants_nothing(self):
        root = gated_project_at_l4()
        p = dn.run(RUNTIME, "record", "--root", root, "--code", CODE, "--run",
                   "python3 -c 'raise SystemExit(3)'", "--approved-by", "t")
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
               "--approved-by", "t")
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
                "store", code.split(".")[2].lower()), "--approved-by", "t")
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
