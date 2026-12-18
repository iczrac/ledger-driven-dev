"""item 122 对 006d919 的窄范围复核：文档口径、registry 示例、skillrefs 收窄、PYTHON 的真实行为。"""
MODULE_ID = "adoption"
import json
import os
import re
import stat
import subprocess
import sys
import unittest
from pathlib import Path

import _downstream as dn
import _skillrefs
from _base import ROOT

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

FAKE_OLD = ("import runpy, sys\nsys.version_info = (3, 9, 6, 'final', 0)\n"
            "path = sys.argv[1]; sys.argv = [path, '--help']\nrunpy.run_path(path, run_name='__main__')\n")
PY = '"${PYTHON:-python3}"'


def _exe(path: Path, body: str = "#!/bin/sh\nexit 0\n", mode: int = 0o755) -> Path:
    path.write_text(body, encoding="utf-8")
    path.chmod(mode)
    return path


class PlanDocWordingTest(unittest.TestCase):  # 1
    def test_doc06_says_human_plan_is_absolute_and_only_json_is_relative(self):
        text = next((ROOT / "docs").glob("06-*.md")).read_text(encoding="utf-8")
        self.assertNotIn("仍是相对写法", text.replace("`plan --json` 为保持确定、不泄漏机器路径仍是相对写法", ""))
        self.assertIn("人读输出同样是绝对路径", text)
        self.assertIn("plan --json", text)


class RegistryExamplesTest(unittest.TestCase):  # 2
    def test_readme_carries_both_examples_and_skills_say_which_is_which(self):
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertEqual(len(re.findall(r"```json\n", readme)), 2)
        self.assertIn("在既有 module 下新增一个 cap", readme)
        self.assertIn("新增一个 module", readme)
        for skill in ("project-bootstrap", "ledger-decide"):
            t = (ROOT / "skills" / skill / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn("在既有 module 下新增一个 cap", t, skill)
            self.assertIn("新增一个 module", t, skill)
            self.assertEqual(len(re.findall(r"```json\n", t)), 2, skill)
            first = json.loads(t.split("```json\n")[1].split("```")[0])
            self.assertNotIn("caps", first, "示例一应是 cap，不是整个 module")


class SkillRefsNarrowedTest(unittest.TestCase):  # 3
    def test_registry_paths_are_exempt_but_other_commands_in_json_fences_are_checked(self):
        for tag in ("json", "JSON"):
            text = ('x\n```%s\n{"name": "a", "impl": ["notes/store.py"], "tests": ["tests/t.py"],'
                    ' "note": "跑 governance/verify_ledger.py", "extra": ["scripts/foo.sh"]}\n```\n' % tag)
            got = _skillrefs.referenced_commands(text)
            self.assertNotIn("notes/store.py", got, tag)
            self.assertIn("governance/verify_ledger.py", got, tag)
            self.assertIn("scripts/foo.sh", got, tag)

    def test_invalid_json_is_not_exempted(self):
        got = _skillrefs.referenced_commands('```json\n{"impl": ["notes/store.py",}\n```\n')
        self.assertIn("notes/store.py", got)


class PickInterpreterTest(unittest.TestCase):  # 4
    def setUp(self):
        import importlib
        self.cli = importlib.import_module("ledger_cli.cli")
        self.tmp = dn.tmpdir()

    def _fake(self, name: str, minor: int) -> Path:
        return _exe(self.tmp / name, f"#!/bin/sh\necho 'True' | sed 's/True/{'True' if minor >= 10 else 'False'}/'\n")

    def test_python_env_wins_even_when_current_is_new_enough(self):
        py = self._fake("mypy", 12)
        got, err = self.cli.pick_interpreter({"PYTHON": str(py)}, (3, 12), "/cur/python", "")
        self.assertEqual((got, err), (str(py), ""))

    def test_python_env_unusable_is_an_error_not_a_silent_fallback(self):
        got, err = self.cli.pick_interpreter({"PYTHON": "/no/such/python"}, (3, 12), "/cur/python", "")
        self.assertEqual(got, "")
        self.assertIn("PYTHON", err)

    def test_unset_uses_current_when_new_enough(self):
        self.assertEqual(self.cli.pick_interpreter({}, (3, 11), "/cur/python", ""), ("/cur/python", ""))

    def test_unset_and_old_prefers_3_13_to_3_10_then_higher_and_errors_when_none(self):
        d = self.tmp / "bin"
        d.mkdir()
        for v in (10, 14):
            _exe(d / f"python3.{v}", "#!/bin/sh\necho True\n")
        got, err = self.cli.pick_interpreter({}, (3, 9), "/cur/python", str(d))
        self.assertEqual((got, err), (str(d / "python3.10"), ""))  # 3.13–3.10 优先于 3.14
        got, err = self.cli.pick_interpreter({}, (3, 9), "/cur/python", str(self.tmp / "empty"))
        self.assertEqual(got, "")
        self.assertIn("3.10", err)

    def test_ledger_launcher_really_runs_the_python_env_interpreter(self):
        log = self.tmp / "log.txt"
        wrapper = _exe(self.tmp / "wrap.sh",
                       f'#!/bin/sh\necho "$@" >> {log}\nexec {sys.executable} "$@"\n')
        env = {**os.environ, "PYTHON": str(wrapper)}
        p = subprocess.run([sys.executable, str(ROOT / "ledger"), "intent_restate", "--help"],
                           capture_output=True, text=True, env=env)
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("intent_restate.py", log.read_text(encoding="utf-8"))

    def test_readme_states_the_real_python_env_behaviour(self):
        t = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertNotIn("入口脚本认", t)
        self.assertIn("Python 入口脚本只检查版本", t)


class PrintedCommandsUseDollarPythonTest(unittest.TestCase):  # 5
    def test_method_cmd_default_interpreter(self):
        from _cmdline import method_cmd
        self.assertTrue(method_cmd("ledger_finish.py", "--root", ".").startswith(PY + " "))

    def test_init_and_plan_output_never_print_a_bare_python3_command(self):
        root = dn.tmpdir() / "x"
        init = dn.init_project(root)
        plan = dn.run(dn.script("upgrade.py"), "--target", root, "plan")
        for name, out in (("init", init.stdout), ("plan", plan.stdout)):
            bad = [ln for ln in out.splitlines() if re.match(r"\s*python3\s+\S*(scripts|governance)/", ln)]
            self.assertEqual(bad, [], name)
            self.assertIn(PY + " ", out, name)

    def test_skill_bash_fences_have_no_line_starting_with_python3(self):
        bad = []
        for f in sorted((ROOT / "skills").glob("*/SKILL.md")):
            for block in re.findall(r"```(?:bash|sh)\n(.*?)```", f.read_text(encoding="utf-8"), re.S):
                bad += [f"{f.parent.name}: {ln}" for ln in block.splitlines() if re.match(r"\s*python3\s", ln)]
        self.assertEqual(bad, [])


class AllNewerInterpretersListedTest(unittest.TestCase):  # 6
    def test_message_lists_every_python3_x_ge_10_on_path_descending(self):
        d = dn.tmpdir() / "bin"
        d.mkdir()
        for v in (10, 14, 15):
            _exe(d / f"python3.{v}")
        _exe(d / "python3.9")
        _exe(d / "python3.13", mode=0o644)  # 不可执行：不列
        env = {**os.environ, "PATH": str(d)}
        for f in (ROOT / "scripts" / "ledger_decide.py", ROOT / "templates" / "verify_ledger.py"):
            p = subprocess.run([sys.executable, "-c", FAKE_OLD, str(f)], capture_output=True, text=True, env=env)
            self.assertEqual(p.returncode, 2, p.stderr)
            e = p.stderr
            self.assertLess(e.index("python3.15"), e.index("python3.14"))
            self.assertLess(e.index("python3.14"), e.index("python3.10"))
            self.assertNotIn("python3.9", e)
            self.assertNotIn("python3.13", e)

    def test_select_python_sh_knows_newer_than_3_13(self):
        t = (ROOT / "scripts" / "select_python.sh").read_text(encoding="utf-8")
        self.assertNotIn("python3.13 python3.12 python3.11 python3.10", t)
        self.assertRegex(t, r"for v in 13 12 11 10 14 15")


class NaReasonsAreAccurateTest(unittest.TestCase):  # 7
    def test_new_project_na_lines_do_not_blame_an_old_ledger(self):
        root = dn.planned_project()
        out = dn.gov_run(root, "verify_ledger.py", "--root", ".", "--strict").stdout
        self.assertNotIn("旧账本）", out)
        p = dn.gov_run(root, "verify_ledger.py", "--root", ".", "--json")
        text = (ROOT / "templates" / "verify_ledger.py").read_text(encoding="utf-8")
        self.assertNotIn("（旧账本）", text)
        self.assertIn("账本里还没有 agent_notes 区", text)
        self.assertEqual(p.returncode, 0, p.stderr)


if __name__ == "__main__":
    unittest.main()
