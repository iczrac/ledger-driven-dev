"""圖紙檢查核心（下游可用）的契約測試：`model_core.py check --root <專案>`。

每個用例都用自己的暫存專案，不讀也不改 ledger 的模型檔。
"""
MODULE_ID = "tooling"

import contextlib
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT
from system_model import digest

SCRIPT = ROOT / "scripts" / "model_core.py"
ENTRY = ROOT / "ledger"
CHARTER = "governance/system-model/goal_charter.json"
DESIGN = "governance/system-model/blueprint_design.json"
LANDING = "tests/test_order.py"
SOURCE = f"{CHARTER}#success_criteria.C1"
# ledger 自己的產物、模型檔與規則代號：下游的輸出裡一個都不許出現。
LEDGER_ONLY = re.compile(
    r"RUL-SOURCED|RUL-DIGEST|RUL-HUMAN-REVIEW|RUL-NO-PRESSURE|\bR(?:[1-9]|1[0-3])\b|"
    r"registry|build_loop|scene|ontology|governance_edges|execution|capacity|"
    r"product|projection|verification/|\.html|視圖|容量|本體|投影", re.I)


def _charter() -> dict:
    return {
        "schema": "goal-charter/1", "id": "GOAL-DEMO", "title": "示範",
        "state": "signed", "problem": "要一個能下單的小工具",
        "scope": {"in": ["下單"], "out": ["退款"]},
        "assumptions": ["單人使用"],
        "success_criteria": [{"id": "C1", "metric": "order.ok", "target": "能下單",
                              "how_to_measure": "跑測試"}],
        "abandon_condition": "沒人用就停",
        "approval": {"approved_by": "owner", "at": "2026-12-21"},
    }


def _node(**extra) -> dict:
    return {"state": "designed", "metric": "unknown", "source_ref": SOURCE, **extra}


def _design() -> dict:
    """最小圖紙：2 個能力、1 個模組、1 條規則、1 個存在的測試落點。"""
    return {
        "schema": "blueprint-design/1", "id": "BP-DEMO", "state": "draft",
        "provenance": "ai-inferred", "goal_ref": {"id": "GOAL-DEMO"},
        "capabilities": [_node(id="CAP-ORDER", name="下單"),
                         _node(id="CAP-PRICE", name="算價")],
        "module_groups": [_node(id="MOD-ORDER", name="訂單",
                                realizes=["CAP-ORDER", "CAP-PRICE"], ports=[])],
        "rules": [_node(id="RUL-PRICE", title="價格不得為負",
                        checked_by=[f"test:{LANDING}"])],
        "test_intents": [],
    }


class ModelCoreTest(unittest.TestCase):

    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="ldd-core-")
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name)
        subprocess.run(["git", "init", "-q", str(self.project)], check=True)
        self.write(LANDING, "def test_price():\n    assert True\n")

    def write(self, rel: str, text: str) -> None:
        path = self.project / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def check(self, design: dict | None = None) -> tuple[int, dict, str]:
        charter, design = _charter(), design or _design()
        design["goal_ref"]["digest"] = digest(charter)
        self.write(CHARTER, json.dumps(charter, ensure_ascii=False))
        self.write(DESIGN, json.dumps(design, ensure_ascii=False))
        return self.run_core()

    def run_core(self, *args: str) -> tuple[int, dict, str]:
        res = subprocess.run(
            [sys.executable, str(SCRIPT), "check", "--root", str(self.project), "--json",
             *args], capture_output=True, text=True, cwd=self.project)
        try:
            report = json.loads(res.stdout)
        except json.JSONDecodeError:
            report = {}
        return res.returncode, report, res.stdout + res.stderr

    def assert_no_ledger_noise(self, out: str) -> None:
        self.assertEqual(LEDGER_ONLY.findall(out.replace(str(self.project), "")), [], out)

    def test_minimal_blueprint_passes_without_ledger_noise(self):
        rc, report, out = self.check()
        self.assertEqual(rc, 0, out)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["warnings"], [])
        self.assertEqual(report["counts"]["capabilities"], 2)
        self.assertEqual(report["counts"]["module_groups"], 1)
        self.assertEqual(report["counts"]["rules"], 1)
        self.assert_no_ledger_noise(out)
        text = subprocess.run([sys.executable, str(SCRIPT), "check", "--root",
                               str(self.project)], capture_output=True, text=True)
        self.assertEqual(text.returncode, 0, text.stdout + text.stderr)
        self.assert_no_ledger_noise(text.stdout + text.stderr)
        self.assertFalse((self.project / "verification").exists(), "只讀檢查不得寫檔")

    def test_one_module_is_not_an_error(self):
        design = _design()
        design["capabilities"] = design["capabilities"][:1]
        design["module_groups"][0]["realizes"] = ["CAP-ORDER"]
        rc, report, out = self.check(design)
        self.assertEqual(rc, 0, out)
        self.assertEqual(report["counts"]["module_groups"], 1)

    def test_missing_landing_fails_and_names_it(self):
        design = _design()
        design["rules"][0]["checked_by"] = [f"test:{LANDING}", "test:tests/test_nope.py",
                                            "script:scripts/nope.sh"]
        rc, report, out = self.check(design)
        self.assertEqual(rc, 1, out)
        self.assertEqual(len(report["errors"]), 2, out)
        for ref in ("test:tests/test_nope.py", "script:scripts/nope.sh"):
            self.assertTrue(any("RUL-PRICE" in e and ref in e for e in report["errors"]), out)
        self.assert_no_ledger_noise(out)

    def test_landing_resolves_against_the_project_not_the_ledger(self):
        ref = "test:tests/tooling/test_model_core.py"
        design = _design()
        design["rules"][0]["checked_by"] = [ref]
        rc, report, out = self.check(design)
        self.assertEqual(rc, 1, out)
        self.assertTrue(any(ref in e for e in report["errors"]), out)

    def test_landing_outside_the_project_or_of_unknown_kind_fails(self):
        bad = [f"test:{SCRIPT}", f"test:../{self.project.name}-x/t.py",
               "invariant:history_chain_consistent", "tests/test_order.py"]
        outside = self.project.parent / f"{self.project.name}-x"
        outside.mkdir()
        self.addCleanup(outside.rmdir)
        (outside / "t.py").write_text("", encoding="utf-8")
        self.addCleanup((outside / "t.py").unlink)
        for ref in bad:
            with self.subTest(ref=ref):
                design = _design()
                design["rules"][0]["checked_by"] = [ref]
                rc, report, out = self.check(design)
                self.assertEqual(rc, 1, out)
                self.assertTrue(any(ref in e for e in report["errors"]), out)

    def test_rule_without_landing_fails_even_when_ids_repeat(self):
        design = _design()
        design["rules"].insert(0, _node(id="RUL-PRICE", title="同號規則", checked_by=[]))
        rc, report, out = self.check(design)
        self.assertEqual(rc, 1, out)
        self.assertTrue(any("RUL-PRICE" in e and "checked_by" in e
                            for e in report["errors"]), out)

    def test_structural_errors_are_reported_without_rule_codes(self):
        design = _design()
        design["state"] = "approved"
        design["module_groups"][0]["realizes"].append("CAP-GONE")
        design["module_groups"][0]["ports"] = [_node(direction="out", type="x/1")]
        rc, report, out = self.check(design)
        self.assertEqual(rc, 1, out)
        joined = "\n".join(report["errors"])
        for part in ("CAP-GONE", "ai-inferred", "port 缺 id"):
            self.assertIn(part, joined)
        self.assert_no_ledger_noise(out)

    def test_charter_edit_breaks_the_binding(self):
        self.assertEqual(self.check()[0], 0)
        charter = _charter()
        charter["title"] = "改過"
        self.write(CHARTER, json.dumps(charter, ensure_ascii=False))
        rc, report, out = self.run_core()
        self.assertEqual(rc, 1, out)
        self.assertTrue(any("goal_ref.digest" in e for e in report["errors"]), out)

    def test_missing_or_broken_model_file_is_said_plainly(self):
        rc, _, out = self.run_core()
        self.assertEqual(rc, 1, out)
        self.assertIn(CHARTER, out)
        self.write(CHARTER, "{")
        rc, _, out = self.run_core()
        self.assertEqual(rc, 1, out)
        self.assertIn(CHARTER, out)
        self.assertNotIn("Traceback", out)

    def run_entry(self, cwd: Path, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(ENTRY), *args], cwd=cwd,
                              capture_output=True, text=True,
                              env={**os.environ, "PYTHON": sys.executable})

    def test_entry_resolves_relative_root_against_the_caller(self):
        self.assertEqual(self.check()[0], 0)
        for cwd, args in ((self.project, ("--root", ".")),
                          (self.project.parent, (f"--root={self.project.name}",))):
            with self.subTest(args=args):
                res = self.run_entry(cwd, "model_core", "check", *args, "--json")
                self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
                self.assertEqual(json.loads(res.stdout)["counts"]["capabilities"], 2)
                self.assert_no_ledger_noise(res.stdout + res.stderr)

    def test_entry_resolves_relative_root_for_existing_commands_too(self):
        # 專案帳本裡放一條本倉沒有的已結案決策：讀到它才會說「已經是 done」。
        self.write("governance/DECISION_LEDGER.json", json.dumps(
            {"entries": [{"id": "D-901", "status": "done", "title": "示範"}]}))
        res = self.run_entry(self.project, "ledger_decide", "done", "--root", ".",
                             "--id", "D-901", "--approved-by", "t", "--reason", "t",
                             "--no-regen")
        out = res.stdout + res.stderr
        self.assertNotEqual(res.returncode, 0, out)
        self.assertIn("D-901", out)
        self.assertIn("done", out)
        self.assertNotIn("不存在", out)

    def test_entry_only_rewrites_the_root_option(self):
        from ledger_cli.cli import absolutize_root
        here = str(Path.cwd())
        self.assertEqual(
            absolutize_root(["--root", "a", "--root=b/c", "--system-root", "d",
                             "--root-x=e", "--root", "/abs", "--", "--root", "", "--root="]),
            ["--root", f"{here}/a", f"--root={here}/b/c", "--system-root", "d",
             "--root-x=e", "--root", "/abs", "--", "--root", "", "--root="])

    def test_empty_root_is_rejected_everywhere(self):
        runs = [self.run_entry(self.project, command, *args)
                for command in ("model_core", "ledger_append_only")
                for args in (("--root", ""), ("--root=",))]
        runs += [subprocess.run([sys.executable, str(SCRIPT), *args], cwd=self.project,
                                capture_output=True, text=True)
                 for args in (("--root", ""), ("--root=",))]
        for res in runs:
            with self.subTest(args=res.args[1:]):
                self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
                self.assertEqual(res.stdout, "")
                self.assertEqual(len(res.stderr.strip().splitlines()), 1, res.stderr)
                self.assertIn("--root 不能是空字串", res.stderr)

    def test_source_ref_must_resolve_in_the_charter(self):
        design = _design()
        design["capabilities"][0]["source_ref"] = f"{CHARTER}#nope"
        self.assert_one_error(design, "capability CAP-ORDER", "source_ref", f"{CHARTER}#nope")

    def run_raw(self, charter=None, design=None) -> tuple[int, str]:
        """把其中一份模型檔換成原文後跑核心；不經 --json 解析。"""
        self.assertEqual(self.check()[0], 0)
        for rel, text in ((CHARTER, charter), (DESIGN, design)):
            if text is not None:
                self.write(rel, text)
        rc, _, out = self.run_core()
        return rc, out

    def test_wrong_types_are_check_errors_that_name_the_field(self):
        def put(path):
            def apply(doc, value):
                for key in path[:-1]:
                    doc = doc[key]
                doc[path[-1]] = value
            return apply

        rows = [
            ("design", ("capabilities",), ["CAP"], "capabilities[0]"),
            ("design", ("rules",), ["r"], "rules[0]"),
            ("design", ("goal_ref",), "G", "goal_ref"),
            ("charter", ("scope",), "all", "scope"),
            ("charter", ("success_criteria",), 5, "success_criteria"),
            ("design", ("module_groups", 0, "realizes"), 5, "module_groups[0].realizes"),
            ("design", ("module_groups", 0, "realizes"), [{}], "module_groups[0].realizes[0]"),
            ("design", ("capabilities", 0, "id"), ["a"], "capabilities[0].id"),
        ]
        for which, path, value, field in rows:
            with self.subTest(field=field, value=value):
                charter, design = _charter(), _design()
                put(path)({"charter": charter, "design": design}[which], value)
                design_digest = digest(charter)
                if isinstance(design["goal_ref"], dict):
                    design["goal_ref"]["digest"] = design_digest
                self.write(CHARTER, json.dumps(charter, ensure_ascii=False))
                self.write(DESIGN, json.dumps(design, ensure_ascii=False))
                rc, report, out = self.run_core()
                self.assertEqual(rc, 1, out)
                self.assertNotIn("Traceback", out)
                rel = CHARTER if which == "charter" else DESIGN
                self.assertTrue(any(rel in e and f"欄位 {field} " in e and "期望" in e
                                    and "實際是" in e for e in report["errors"]), out)

    def test_unusable_landing_paths_are_landing_errors(self):
        for ref in ("test:a\u0000", "test:" + "x" * 300):
            with self.subTest(ref=ref[:20]):
                design = _design()
                design["rules"][0]["checked_by"] = [ref]
                rc, report, out = self.check(design)
                self.assertEqual(rc, 1, out)
                self.assertNotIn("Traceback", out)
                self.assertTrue(any("RUL-PRICE" in e and "落點" in e
                                    for e in report["errors"]), out)

    def test_unparseably_deep_json_names_the_file(self):
        rc, out = self.run_raw(design="[" * 100000)
        self.assertEqual(rc, 1, out)
        self.assertNotIn("Traceback", out)
        self.assertIn(DESIGN, out)

    def test_unexpected_exception_is_exit_2_in_one_line(self):
        import model_core
        original = model_core.check_project
        self.addCleanup(setattr, model_core, "check_project", original)

        def boom(root):
            raise RuntimeError("壞\n掉了")

        model_core.check_project = boom
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            rc = model_core.main(["check", "--root", str(self.project)])
        self.assertEqual(rc, 2)
        self.assertEqual(len(err.getvalue().strip().splitlines()), 1, err.getvalue())
        self.assertIn("RuntimeError", err.getvalue())

    def test_exit_codes_are_documented_and_usage_errors_are_2(self):
        res = subprocess.run([sys.executable, str(SCRIPT), "--help"],
                             capture_output=True, text=True)
        for part in ("0 通過", "1 未通過", "2 "):
            self.assertIn(part, res.stdout)
        res = subprocess.run([sys.executable, str(SCRIPT), "--root",
                              str(self.project / "nope")], capture_output=True, text=True)
        self.assertEqual(res.returncode, 2, res.stdout + res.stderr)

    def assert_one_error(self, design: dict, *parts: str) -> None:
        rc, report, out = self.check(design)
        self.assertEqual(rc, 1, out)
        self.assertEqual(len(report["errors"]), 1, out)
        for part in parts:
            self.assertIn(part, report["errors"][0])

    def test_existing_file_of_a_disallowed_kind_fails(self):
        design = _design()
        design["rules"][0]["checked_by"] = [f"invariant:{LANDING}"]
        self.assert_one_error(design, "不支援", LANDING)

    def test_directory_is_not_a_landing(self):
        design = _design()
        design["rules"][0]["checked_by"] = ["test:tests"]
        self.assert_one_error(design, "落點不存在", "test:tests")

    def test_source_ref_is_required(self):
        design = _design()
        del design["capabilities"][0]["source_ref"]
        self.assert_one_error(design, "CAP-ORDER", "source_ref")

    def test_dangling_test_intent_fails(self):
        design = _design()
        design["test_intents"] = [_node(id="TI-X", **{"for": "CAP-GONE"})]
        self.assert_one_error(design, "TI-X", "CAP-GONE")

    def test_orphan_ports_fail(self):
        for direction, key, word in (("out", "provides", "out 無 in"),
                                     ("in", "requires", "in 無 out")):
            with self.subTest(direction=direction):
                design = _design()
                design["module_groups"][0]["ports"] = [
                    _node(id="P-1", direction=direction, type="x/1", **{key: "CAP-ORDER"})]
                self.assert_one_error(design, "孤端口", word, "P-1")

    def check_charter(self, charter: object) -> tuple[int, str]:
        design = _design()
        if isinstance(charter, dict):
            design["goal_ref"]["digest"] = digest(charter)
        self.write(CHARTER, json.dumps(charter, ensure_ascii=False))
        self.write(DESIGN, json.dumps(design, ensure_ascii=False))
        rc, report, out = self.run_core()
        return rc, "\n".join(report.get("errors", [])) or out

    def test_charter_field_is_required(self):
        charter = _charter()
        del charter["problem"]
        self.assertEqual(self.check_charter(charter), (1, "charter 缺 problem"))

    def test_charter_must_be_signed(self):
        charter = _charter()
        charter["state"] = "draft"
        rc, errors = self.check_charter(charter)
        self.assertEqual(rc, 1)
        self.assertEqual(errors, "charter.state 非 signed/approved：draft")

    def test_top_level_must_be_an_object(self):
        rc, out = self.check_charter([])
        self.assertEqual(rc, 1, out)
        self.assertIn("最外層必須是物件", out)

    def test_landing_spelling_must_match_exactly(self):
        rows = (("test:TESTS/TEST_ORDER.PY", "tests"),
                ("test:tests/Test_Order.py", "test_order.py"),
                (f"test:{LANDING}/", "寫法"),
                (f"test:{LANDING}/.", "寫法"),
                ("test:tests//test_order.py", "寫法"))
        for ref, hint in rows:
            with self.subTest(ref=ref):
                design = _design()
                design["rules"][0]["checked_by"] = [ref]
                self.assert_one_error(design, ref, hint)


if __name__ == "__main__":
    unittest.main()
