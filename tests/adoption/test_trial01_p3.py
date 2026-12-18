"""trial-01 P3（item 121 遗留）：派生物不依赖本机 .workbuddy 安装副本，干净 clone 能重算。

COVERAGE_MAP.json、S8 goal-snapshot、rebuild_all S2 原先把本机才有的（被 gitignore 的）
安装副本算进提交的产物，干净 clone 重算必然不同。这里证明：本机有没有安装副本，
产物与判定都一样。
"""
MODULE_ID = "adoption"
import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path

import _downstream as dn
from _base import ROOT

for extra in (ROOT / "blueprint", ROOT):
    if str(extra) not in sys.path:
        sys.path.insert(0, str(extra))


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


class CoverageMapCleanCloneTest(unittest.TestCase):
    def test_gitignored_local_files_do_not_enter_the_map(self):
        cov = _load("coverage_map_p3", ROOT / "scripts" / "coverage_map.py")
        root = dn.tmpdir() / "repo"
        root.mkdir()
        dn.git(root, "init", "-q")
        for rel in ("scripts/a.py", "docs/a.md", ".workbuddy/skills/x/SKILL.md",
                    "governance/ASSET_MANIFEST.json", "new_untracked.md"):
            p = root / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("x\n", encoding="utf-8")
        (root / ".gitignore").write_text(".workbuddy/\ngovernance/ASSET_MANIFEST.json\n",
                                         encoding="utf-8")
        dn.git(root, "add", "scripts/a.py", "docs/a.md", ".gitignore")
        paths = {f["path"] for f in cov.scan(root)["files"]}
        self.assertNotIn(".workbuddy/skills/x/SKILL.md", paths)
        self.assertNotIn("governance/ASSET_MANIFEST.json", paths)
        self.assertIn("scripts/a.py", paths)
        self.assertIn("new_untracked.md", paths, "新文件（未入库也未忽略）仍要被看见")

    def test_output_is_identical_with_and_without_local_install(self):
        cov = _load("coverage_map_p3b", ROOT / "scripts" / "coverage_map.py")
        root = dn.tmpdir() / "repo2"
        root.mkdir()
        dn.git(root, "init", "-q")
        (root / ".gitignore").write_text(".workbuddy/\n", encoding="utf-8")
        (root / "scripts").mkdir()
        (root / "scripts/a.py").write_text("x\n", encoding="utf-8")
        dn.git(root, "add", "-A")
        before = json.dumps(cov.scan(root), sort_keys=True)
        (root / ".workbuddy/skills/s").mkdir(parents=True)
        (root / ".workbuddy/skills/s/SKILL.md").write_text("y\n", encoding="utf-8")
        self.assertEqual(json.dumps(cov.scan(root), sort_keys=True), before)


class GoalSnapshotCleanCloneTest(unittest.TestCase):
    def test_install_binding_check_does_not_change_the_snapshot_facts(self):
        gs = _load("goal_snapshot_p3", ROOT / "blueprint" / "goal_snapshot.py")
        base = [{"id": "a", "status": "pass"}, {"id": "b", "status": "na"}]
        local = base + [{"id": "installed_assets_binding", "status": "pass"}]
        clean = base + [{"id": "installed_assets_binding", "status": "na"}]
        self.assertEqual(gs._verify_facts(local), gs._verify_facts(clean))

    def test_other_checks_still_count(self):
        gs = _load("goal_snapshot_p3b", ROOT / "blueprint" / "goal_snapshot.py")
        facts = gs._verify_facts([{"id": "a", "status": "fail"},
                                  {"id": "installed_assets_binding", "status": "fail"}])
        self.assertEqual(facts["fail"], 2, "本机安装副本真的坏了，仍要如实判红")


class UpgradeStageCleanCloneTest(unittest.TestCase):
    def _plan(self, **inst):
        installed = {"noop": False, "drifted": [], "file_count": 3,
                     "missing": ["a", "b", "c"], **inst}
        return {"noop": False, "risk": "medium", "blocks": [],
                "migrations": [{"id": "M7-asset-install"}], "installed": installed}

    def test_missing_local_install_is_not_committed_state(self):
        ra = _load("rebuild_all_p3", ROOT / "scripts" / "rebuild_all.py")
        noop, risk_none = ra.effective_plan_state(self._plan())
        self.assertTrue(noop)
        self.assertTrue(risk_none)

    def test_drifted_or_partial_install_is_still_a_real_finding(self):
        ra = _load("rebuild_all_p3b", ROOT / "scripts" / "rebuild_all.py")
        self.assertEqual(ra.effective_plan_state(self._plan(drifted=["a"])), (False, False))
        self.assertEqual(ra.effective_plan_state(self._plan(missing=["a"])), (False, False))
        other = self._plan()
        other["migrations"].append({"id": "M3-tools"})
        self.assertEqual(ra.effective_plan_state(other), (False, False))

    def test_real_noop_stays_noop(self):
        ra = _load("rebuild_all_p3c", ROOT / "scripts" / "rebuild_all.py")
        plan = {"noop": True, "risk": "none", "blocks": [], "migrations": [],
                "installed": {"noop": True}}
        self.assertEqual(ra.effective_plan_state(plan), (True, True))


class CiChecksTheseTest(unittest.TestCase):
    def _precheck(self) -> str:
        text = (ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        start = text.index("已提交的派生物同代")
        return text[start:text.index("CI 环境重算权威报告")]

    def test_ci_precheck_covers_s2_s8_and_coverage_map(self):
        block = self._precheck()
        self.assertRegex(block, r"--stages S1,S2,S4,S5,S6,S8")
        self.assertIn("coverage_map.py --check", block)


if __name__ == "__main__":
    unittest.main()
