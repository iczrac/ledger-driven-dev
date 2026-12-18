"""item 122 最后一批：标记范围收紧、plan 人读输出绝对路径，以及 trial-02 摩擦清单的修复。"""
MODULE_ID = "adoption"
import glob
import json
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import _downstream as dn
from _base import ROOT
from _cmdexamples import HISTORY_MARK, analyze, marker_on_its_own_line, printed_script_paths, scan_text

BUNDLE = dn.script("asset_bundle.py")
FINISH = dn.script("ledger_finish.py")
LESSON = dn.script("ledger_lesson.py")
CODE1 = "NOTES.CORE.STORE.01"


def doc_files() -> list[Path]:
    files = [ROOT / "README.md", ROOT / "CONTRIBUTING.md", ROOT / "RELEASE_CHECKLIST.md",
             ROOT / "docs" / "STANDARD.md", *sorted((ROOT / "docs").glob("0*.md")),
             *sorted((ROOT / "skills").glob("*/SKILL.md"))]
    return [f for f in files if f.is_file()]


class HistoryMarkerScopeTest(unittest.TestCase):
    def test_marker_is_honoured_only_in_release_checklist_and_only_on_its_own_line(self):
        text = f"前\n{HISTORY_MARK}\n后\n"
        self.assertEqual(scan_text(text, "RELEASE_CHECKLIST.md"), "前\n")
        self.assertEqual(scan_text(text, "docs/03-证据与可信.md"), text)
        inline = f"前 `{HISTORY_MARK}` 后\n还有一行\n"
        self.assertEqual(scan_text(inline, "RELEASE_CHECKLIST.md"), inline)

    def test_only_one_file_in_scope_has_the_marker_on_its_own_line(self):
        owners = [f.name for f in doc_files() if marker_on_its_own_line(f.read_text(encoding="utf-8"))]
        self.assertEqual(owners, ["RELEASE_CHECKLIST.md"])

    def test_convention_doc_is_scanned_to_the_last_line(self):
        f = ROOT / "docs" / "03-证据与可信.md"
        text = f.read_text(encoding="utf-8")
        self.assertNotIn(HISTORY_MARK, text)
        self.assertEqual(scan_text(text, f.name), text)
        calls, problems = analyze(text, f.name)
        self.assertEqual(problems, [])

    def test_a_violation_after_an_inline_marker_mention_is_still_caught(self):
        text = f"引用 `{HISTORY_MARK}` 之后\n\n运行 scripts/ledger_runtime.py status --bogus\n"
        _calls, problems = analyze(text, "docs/03-证据与可信.md")
        self.assertTrue(problems)


class PlanHumanOutputTest(unittest.TestCase):
    def test_plan_text_lists_absolute_commands_but_json_stays_relative(self):
        root = dn.tmpdir() / "with space" / "plan"
        dn.init_project(root)
        text = dn.run(dn.script("upgrade.py"), "--target", root, "plan").stdout
        self.assertIn("升级后必须依次执行", text)
        paths = printed_script_paths(text)
        self.assertTrue(paths, text[-400:])
        for word in paths:
            self.assertTrue(word.startswith("/") and Path(word).is_file(), word)
        raw = dn.run(dn.script("upgrade.py"), "--target", root, "plan", "--json").stdout
        self.assertNotIn(str(ROOT), raw, "机器可读 plan 不泄漏机器路径")
        self.assertIn("python3 scripts/", raw)


class AssetBundleHintRoundTripTest(unittest.TestCase):
    def test_verify_hint_with_a_spaced_target_round_trips(self):
        import shlex
        root = dn.tmpdir() / "with space" / "notes cli"
        dn.init_project(root)
        v = dn.run(BUNDLE, "verify", "--target", root, "--json")
        hint = json.loads(v.stdout)["hint"]
        toks = shlex.split(hint)
        self.assertEqual(toks[1], str(ROOT / "scripts" / "asset_bundle.py"))
        self.assertEqual(toks[toks.index("--target") + 1], str(root))


def guarded_entries() -> list[Path]:
    out = []
    for f in sorted((ROOT / "scripts").glob("*.py")):
        t = f.read_text(encoding="utf-8")
        if "argparse" in t and "__main__" in t and not f.name.startswith("_"):
            out.append(f)
    return out + [ROOT / "templates" / n for n in ("build_capability_model.py", "verify_ledger.py", "board_path.py")]


FAKE_OLD = ("import runpy, sys\nsys.version_info = (3, 9, 6, 'final', 0)\n"
            "path = sys.argv[1]; sys.argv = [path, '--help']\nrunpy.run_path(path, run_name='__main__')\n")


class PythonVersionGuardTest(unittest.TestCase):
    def test_every_entry_script_refuses_an_old_interpreter_with_exit_2(self):
        bad = []
        for f in guarded_entries():
            p = subprocess.run([sys.executable, "-c", FAKE_OLD, str(f)], capture_output=True, text=True)
            if not (p.returncode == 2 and "3.10" in p.stderr and "PYTHON" in p.stderr):
                bad.append(f"{f.name}: rc={p.returncode} {p.stderr[-120:]}")
        self.assertGreaterEqual(len(guarded_entries()), 40)
        self.assertEqual(bad, [])

    def test_governance_tool_copies_in_a_new_project_carry_the_guard(self):
        root = dn.tmpdir() / "guarded"
        dn.init_project(root)
        for name in ("build_capability_model.py", "verify_ledger.py", "run_tests.py", "board_path.py"):
            p = subprocess.run([sys.executable, "-c", FAKE_OLD, str(root / "governance" / name)],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 2, (name, p.stderr[-200:]))

    def test_message_lists_newer_interpreters_found_on_this_machine(self):
        found = [w for w in (shutil.which(f"python3.{m}") for m in (13, 12, 11, 10)) if w]
        if not found:
            self.skipTest("本机找不到 python3.10–3.13")
        f = ROOT / "scripts" / "ledger_decide.py"
        p = subprocess.run([sys.executable, "-c", FAKE_OLD, str(f)], capture_output=True, text=True)
        self.assertIn(found[0], p.stderr)

    @unittest.skipUnless(Path("/usr/bin/python3").exists(), "没有系统 python3")
    def test_a_real_old_system_python_gets_the_message_if_it_is_old(self):
        v = subprocess.run(["/usr/bin/python3", "-c", "import sys;print(sys.version_info[:2] < (3, 10))"],
                           capture_output=True, text=True).stdout.strip()
        if v != "True":
            self.skipTest("系统 python3 已经 ≥ 3.10")
        p = subprocess.run(["/usr/bin/python3", str(ROOT / "scripts" / "init_project.py"), "--help"],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 2)
        self.assertIn("PYTHON", p.stderr)


class ReadmeAndInitAgreeTest(unittest.TestCase):
    def test_readme_code_blocks_use_one_interpreter_spelling(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("export PYTHON=", text)
        calls, problems = analyze(text, "README.md")
        self.assertEqual(problems, [])
        self.assertGreaterEqual(len(calls), 5)
        fences = "\n".join(b.split("```", 1)[0] for b in text.split("```bash")[1:])
        code_lines = [ln for ln in fences.splitlines() if ln.strip() and not ln.lstrip().startswith("#")]
        self.assertFalse([ln for ln in code_lines if ln.lstrip().startswith("python")],
                         "README 代码块统一写 \"${PYTHON:-python3}\"")
        self.assertTrue([ln for ln in code_lines if ln.startswith('"${PYTHON:-python3}" ')])

    def test_init_prints_the_same_spelling_and_sets_the_interpreter_first(self):
        out = dn.init_project(dn.tmpdir() / "initout").stdout
        self.assertIn("export PYTHON=", out)
        self.assertLess(out.index("export PYTHON="), out.index('"${PYTHON:-python3}" '))
        import re
        self.assertFalse(re.findall(r"(?m)^\s*(?:\d\.\s+)?python3?[\d.]*\s", out), "init 印出的命令统一写 \"${PYTHON:-python3}\"")

    def test_readme_explains_install_step_approver_cwd_and_init_files(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("asset_bundle.py install --target /path/to/new --apply --approved-by", text)
        for needle in ("真人的名字或事先授权的代号", "唯一允许手改的输入文件", "重排", "test_records",
                       "当前目录是项目根目录", "__init__.py", "试用代填"):
            self.assertIn(needle, text, needle)


class RegistryRegistrationDocsTest(unittest.TestCase):
    def _examples(self, skill: str) -> list[dict]:
        text = (ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
        self.assertIn("唯一允许手改的输入", text)
        self.assertIn("test_records", text)
        blocks = [b.split("```", 1)[0] for b in text.split("```json\n")[1:]]
        self.assertEqual(len(blocks), 2, "应有两个示例：新增 cap、新增 module")
        return [json.loads(b) for b in blocks]

    def test_examples_in_both_skills_are_complete_and_the_generator_accepts_them(self):
        for skill in ("project-bootstrap", "ledger-decide"):
            cap, module = self._examples(skill)
            self.assertNotIn("caps", cap)  # 示例一是 cap，不是 module
            self.assertIn("caps", module)  # 示例二是 module
            root = dn.planned_project(sources=True)
            reg = json.loads((root / "governance" / "registry.json").read_text(encoding="utf-8"))
            reg["modules"] = [module]
            reg["modules"][0]["caps"].append(cap)  # 示例一：追加到既有 module 的 caps
            reg["project"]["unit_test_dir"] = "tests"
            (root / "governance" / "registry.json").write_text(
                json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            p = dn.generate(root)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            codes = [c["code"] for pr in dn.ledger(root)["capability_model"]["projects"]
                     for m in pr["modules"] for c in m["caps"]]
            self.assertEqual(len(codes), 2, codes)


class ApproverWordingTest(unittest.TestCase):
    def test_every_place_says_what_to_do_when_the_human_is_absent(self):
        for rel in ("README.md", "skills/ledger-decide/SKILL.md", "skills/ledger-finish/SKILL.md",
                    "skills/ledger-lesson/SKILL.md"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            for needle in ("停下来请人批准", "事先授权", "代填"):
                self.assertIn(needle, text, f"{rel}: {needle}")


class FinishCommitHintTest(unittest.TestCase):
    def test_finish_says_generated_changes_are_normal_and_prints_the_git_commands(self):
        root = dn.planned_project(sources=True)
        dn.git(root, "add", "-A")
        dn.git(root, "commit", "-qm", "impl")
        p = dn.run(FINISH, "--root", root, "--approved-by", "t")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        last = [ln for ln in p.stdout.splitlines() if ln.startswith("[下一步]")][-1]
        for needle in ("生成物", "属正常", "请提交", "git -C", "add -A", "commit -m"):
            self.assertIn(needle, last)


class LessonListTest(unittest.TestCase):
    def test_list_is_read_only_and_shows_candidates(self):
        root = dn.planned_project()
        dn.generate(root)
        path = root / "governance" / "DECISION_LEDGER.json"
        led = json.loads(path.read_text(encoding="utf-8"))
        led.setdefault("lessons", {}).setdefault("candidates", []).append(
            {"id": "LC-ABC123", "kind": "stagnation", "status": "open", "reason": "停滞：缺 L5",
             "source_events": [1], "next_action": "补证据"})
        path.write_text(json.dumps(led, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        before = path.read_bytes()
        p = dn.run(LESSON, "list", "--ledger", path)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("LC-ABC123", p.stdout)
        self.assertEqual(path.read_bytes(), before)
        j = json.loads(dn.run(LESSON, "list", "--ledger", path, "--json").stdout)
        self.assertEqual([r["id"] for r in j if r["id"] == "LC-ABC123"], ["LC-ABC123"])
        bad = dn.run(LESSON, "--ledger", path)
        self.assertNotEqual(bad.returncode, 0)
        self.assertNotIn("Traceback", bad.stdout + bad.stderr)


class VerifyExplainsNaTest(unittest.TestCase):
    def test_inactive_summary_names_each_item_with_a_reason(self):
        root = dn.planned_project()
        dn.generate(root)
        out = dn.gov_run(root, "verify_ledger.py", "--root", ".", "--strict").stdout
        line = [ln for ln in out.splitlines() if ln.startswith("未启用：")][0]
        self.assertIn("lesson_actionable（", line)
        self.assertIn("未提供候选", line)
        self.assertIn("na 的含意", out)


if __name__ == "__main__":
    unittest.main()
