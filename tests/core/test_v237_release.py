"""v2.37.0 发版处方的机械回归：B5 / B7 / B1 / B2 / A3 / B3 / B6。"""
from __future__ import annotations

MODULE_ID = "core"

import copy
import importlib.util
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT, sample_copy

GOV = ROOT / "governance"
TPL = ROOT / "templates"
SCRIPTS = ROOT / "scripts"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


class TestReportResolutionTest(unittest.TestCase):
    """B5：测试报告路径单一解析，--check 与 build 共用同一口径。"""

    def _module(self):
        return _load("v237_build_capability_model", GOV / "build_capability_model.py")

    def test_default_report_is_resolved_without_flag(self):
        m = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            report = root / "governance" / "test_report.json"
            report.parent.mkdir()
            report.write_text("{}", encoding="utf-8")
            self.assertEqual(m.resolve_test_report(None, root), report.resolve())

    def test_missing_default_is_none_for_legacy_projects(self):
        m = self._module()
        with tempfile.TemporaryDirectory() as td:
            self.assertIsNone(m.resolve_test_report(None, Path(td)))

    def test_explicit_missing_report_fails_closed(self):
        m = self._module()
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(SystemExit) as ctx:
                m.resolve_test_report("governance/nope.json", Path(td))
            self.assertNotEqual(ctx.exception.code, 0)

    def test_authority_copies_are_byte_identical(self):
        for rel in ("build_capability_model.py", "verify_ledger.py"):
            self.assertEqual((GOV / rel).read_bytes(), (TPL / rel).read_bytes(), rel)


class EvidenceSourceDirsTest(unittest.TestCase):
    """B7：registry 显式声明 > 命令行覆盖 > 自动探测兜底。"""

    def _module(self):
        return _load("v237_work_panel", SCRIPTS / "work_panel.py")

    def _root(self, td: Path) -> Path:
        (td / "governance").mkdir(exist_ok=True)
        (td / "src").mkdir(exist_ok=True)
        (td / "tests").mkdir(exist_ok=True)
        return td

    def _write_registry(self, root: Path, payload: dict) -> None:
        (root / "governance" / "registry.json").write_text(
            json.dumps(payload, ensure_ascii=False), encoding="utf-8")

    def test_registry_declaration_wins_over_cli(self):
        m = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = self._root(Path(td))
            self._write_registry(root, {"evidence_source_dirs": ["src"]})
            self.assertEqual(m.resolve_source_dirs(root, ["tests"]), ["src"])

    def test_cli_overrides_autodetect_when_no_declaration(self):
        m = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = self._root(Path(td))
            self._write_registry(root, {"project": {"code": "APP"}})
            self.assertEqual(m.resolve_source_dirs(root, ["tests"]), ["tests"])
            self.assertEqual(m.resolve_source_dirs(root, []), ["src", "tests"])

    def test_missing_declared_dir_fails_closed(self):
        m = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = self._root(Path(td))
            self._write_registry(root, {"evidence_source_dirs": ["src", "gone"]})
            with self.assertRaises(ValueError) as ctx:
                m.resolve_source_dirs(root, ["tests"])
            self.assertIn("禁止静默回退", str(ctx.exception))

    def test_absolute_declared_path_is_rejected(self):
        m = self._module()
        with tempfile.TemporaryDirectory() as td:
            root = self._root(Path(td))
            self._write_registry(root, {"evidence_source_dirs": ["/tmp"]})
            with self.assertRaises(ValueError):
                m.resolve_source_dirs(root, [])


class InvariantSemanticsTest(unittest.TestCase):
    """A3 / B3 / B6 / B1：同源签名、NA 分流、未入库提示、0 用例门禁。"""

    def _verify(self):
        return _load("v237_verify_ledger", TPL / "verify_ledger.py")

    def _rows(self, ctx, mutate=None):
        root, ledger, reg, board = ctx
        d = json.loads(ledger.read_text())
        seq = d["history"]["events"][0]["seq"]
        for c in d["lessons"]["candidates"]:
            if not c.get("source_events"):
                c["source_events"] = [seq]
        if mutate:
            mutate(d)
        ledger.write_text(json.dumps(d, ensure_ascii=False))
        out = subprocess.run(
            [sys.executable, str(GOV / "verify_ledger.py"), "--root", str(root),
             "--registry", str(reg), "--ledger", str(ledger),
             "--board", str(board), "--json"],
            capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        return {c["id"]: c for c in json.loads(out.stdout)["checks"]}

    def test_a3_same_source_different_signature_is_not_duplicate(self):
        def mutate(d):
            cands = d["lessons"]["candidates"]
            cands[0]["root_cause"] = {"signature": "stagnation:doc:L4"}
            twin = copy.deepcopy(cands[0])
            twin["id"] = "LC-SIG-TWIN"
            twin["root_cause"] = {"signature": "stagnation:test:L5"}
            cands.append(twin)

        with sample_copy() as ctx:
            rows = self._rows(ctx, mutate)
        self.assertEqual(rows["lesson_candidates_distinct"]["status"], "pass")

    def test_b3_declared_but_report_missing_has_closure_hint(self):
        m = self._verify()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            gov = root / "governance"
            gov.mkdir()
            caps = [{"code": "APP.CORE.X.01",
                     "doc_index": {"test_records": [
                         {"path": "docs/test_records/APP.CORE.X.01_TEST_RECORD.md"}]}}]
            (root / "docs" / "test_records").mkdir(parents=True)
            (root / "docs" / "test_records" / "APP.CORE.X.01_TEST_RECORD.md").write_text(
                "- generated_at: 2026-12-08 09:00 HKT\n"
                "- cases: [\"x\"]\n"
                "- source_digest: abc123\n", encoding="utf-8")
            status, detail = m.check_test_record_evidence(root, {}, caps, gov)
            self.assertEqual(status, "na", detail)
            self.assertIn("声明了测试但报告未覆盖", detail)
            self.assertIn("triage_hint", detail)

    def test_b1_zero_case_report_fails(self):
        m = self._verify()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            gov = root / "governance"
            gov.mkdir()
            (gov / "test_report.json").write_text(json.dumps({
                "schema": "ledger-test-report/1", "overall": "pass",
                "generated_at": "2026-12-08 09:00 HKT",
                "summary": {"total": 0}, "cases": [],
            }), encoding="utf-8")
            caps = [{"code": "APP.CORE.X.01",
                     "doc_index": {"test_records": [
                         {"path": "docs/test_records/APP.CORE.X.01_TEST_RECORD.md"}]}}]
            status, detail = m.check_test_record_evidence(root, {}, caps, gov)
            self.assertEqual(status, "fail", detail)
            self.assertIn("0 用例", detail)

    def test_b6_untracked_record_explicitly_says_git_add(self):
        m = self._verify()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            gov = root / "governance"
            gov.mkdir()
            (gov / "test_report.json").write_text(json.dumps({
                "generated_at": "2026-12-08 09:00 HKT",
                "evidence_binding": {"source_digest": "abc123"},
            }), encoding="utf-8")
            record = root / "docs" / "test_records" / "APP.CORE.X.01_TEST_RECORD.md"
            record.parent.mkdir(parents=True)
            record.write_text(
                "generated_at: 2026-12-08 09:00 HKT\ncases: x\nsource_digest: abc123\n",
                encoding="utf-8")
            subprocess.run(["git", "init", "-q"], cwd=root, check=True)
            (root / ".gitkeep").write_text("", encoding="utf-8")
            subprocess.run(["git", "add", ".gitkeep"], cwd=root, check=True)
            caps = [{"code": "APP.CORE.X.01",
                     "doc_index": {"test_records": [
                         {"path": "docs/test_records/APP.CORE.X.01_TEST_RECORD.md"}]}}]
            status, detail = m.check_test_record_evidence(root, {}, caps, gov)
            self.assertEqual(status, "fail", detail)
            self.assertIn("git add", detail)


class UpgradeStepOneTest(unittest.TestCase):
    """B1：POST_UPGRADE 第 1 步覆盖 monorepo 多目录，步数为 17（专家路由两步已随专家组剔除）。"""

    def _upgrade(self):
        return _load("v237_upgrade", SCRIPTS / "upgrade.py")

    def test_step_one_uses_multi_dir_and_keeps_nineteen_steps(self):
        m = self._upgrade()
        self.assertEqual(len(m.POST_UPGRADE), 17)
        step = m.POST_UPGRADE[0]
        self.assertIn("governance/run_tests.py", step)
        self.assertIn('Path("projects").glob("*/tests")', step)
        self.assertIn('--dir "$DIRS"', step)
        self.assertNotIn("--dir tests", step)

    def test_step_one_discovers_two_monorepo_test_dirs(self):
        m = self._upgrade()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            gov = root / "governance"
            gov.mkdir()
            (gov / "run_tests.py").write_bytes((SCRIPTS / "run_tests.py").read_bytes())
            for name in ("alpha", "beta"):
                d = root / "projects" / name / "tests"
                d.mkdir(parents=True)
                (d / f"test_{name}.py").write_text(
                    "import unittest\n"
                    f"class T{name.title()}(unittest.TestCase):\n"
                    "    def test_ok(self): pass\n", encoding="utf-8")
            cmd = re.sub(r"(?<![\w])P(?![\w])", str(root), m.POST_UPGRADE[0])
            out = subprocess.run(cmd, shell=True, cwd=root,
                                 capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            report = json.loads((gov / "test_report.json").read_text())
            self.assertIn("projects/alpha/tests", report["test_dir"])
            self.assertIn("projects/beta/tests", report["test_dir"])
            self.assertEqual(report["summary"]["total"], 2)


class TestRecordPathMigrationTest(unittest.TestCase):
    """B2：旧手写声明是生成器路径的别名，可识别、可迁移、需人批准。"""

    def _gen(self):
        return _load("v237_gen_test_records", SCRIPTS / "gen_test_records.py")

    def _upgrade(self):
        return _load("v237_upgrade_b2", SCRIPTS / "upgrade.py")

    def test_alias_is_canonicalized_when_generated_record_exists(self):
        g = self._gen()
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            canonical = "docs/test_records/APP.CORE.ITEM.01_TEST_RECORD.md"
            (root / canonical).parent.mkdir(parents=True)
            (root / canonical).write_text("x", encoding="utf-8")
            (root / "docs" / "test_records" / "OLD.md").write_text("x", encoding="utf-8")
            registry = {
                "schema": "registry/2",
                "projects": [{"code": "APP", "root": ".", "test_record_dir": "docs/test_records",
                              "modules": [{"code": "CORE", "caps": [
                                  {"domain": "ITEM", "test_records": ["docs/test_records/OLD.md"]}]}]}],
            }
            out, changes = g.canonicalize_registry_records(root, registry)
            self.assertTrue(changes[0]["changed"])
            self.assertEqual(out["projects"][0]["modules"][0]["caps"][0]["test_records"],
                             [canonical])

    def test_plan_detects_and_apply_migrates_with_approval(self):
        u = self._upgrade()
        g = self._gen()
        with sample_copy() as (tmp, ledger, reg, board):
            root = tmp / "projects" / "sample-project"
            raw = json.loads(reg.read_text(encoding="utf-8"))
            # demo registry 的 root 是相对 CapabilityForge 仓的路径；这里把
            # 临时副本当独立项目根，归一成 "." 才能测单项目升级口径。
            if "project" in raw:
                raw["project"]["root"] = "."
            else:
                raw["projects"][0]["root"] = "."
            modules = raw["modules"] if "modules" in raw else raw["projects"][0]["modules"]
            caps = modules[0]["caps"]
            old = "docs/test_records/LEGACY_MANUAL.md"
            caps[0]["test_records"] = [old]
            _, probe = g.canonicalize_registry_records(root, raw)
            code = probe[0]["cap_code"]
            canonical = g.canonical_test_record_path("docs/test_records", code)
            reg.write_text(json.dumps(raw, ensure_ascii=False, indent=2), encoding="utf-8")
            for rel in (old, canonical):
                p = root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("placeholder", encoding="utf-8")
            plan = u.plan(root)
            self.assertIn("M10-test-records-path",
                          [m["id"] for m in plan["migrations"]])
            u._migrate_registry_test_records(root, "iczrac")
            after = json.loads(reg.read_text(encoding="utf-8"))
            after_modules = (after["modules"] if "modules" in after
                             else after["projects"][0]["modules"])
            self.assertEqual(after_modules[0]["caps"][0]["test_records"], [canonical])


if __name__ == "__main__":
    unittest.main()
