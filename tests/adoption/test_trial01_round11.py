"""item 122 对 10ad435 复核的两个回归：解释器选择顺序（报告版本不被新版本悄悄换掉）与印出命令的 PYTHON 回落。"""
MODULE_ID = "adoption"
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

import _downstream as dn
from _base import ROOT
from _cmdexamples import analyze, parse_problem

sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

PY = '"${PYTHON:-python3}"'
FAKE_OLD = ("import runpy, sys\nsys.version_info = (3, 9, 6, 'final', 0)\n"
            "path = sys.argv[1]; sys.argv = [path, '--help']\nrunpy.run_path(path, run_name='__main__')\n")


def _fake_python(path: Path) -> Path:
    path.write_text(f'#!/bin/sh\nexec "{sys.executable}" "$@"\n', encoding="utf-8")
    path.chmod(0o755)
    return path


def _tools_dir(base: Path) -> Path:
    """select_python.sh 需要的外部指令，用 symlink 放进测试自建的目录；绝不放任何 python*。"""
    import shutil
    d = base / "tools"
    d.mkdir(exist_ok=True)
    for name in ("sh", "bash", "mktemp", "sed", "chmod", "rm", "printf", "basename", "dirname", "cat"):
        real = shutil.which(name)
        if real and not (d / name).exists():
            (d / name).symlink_to(real)
    return d


def _selected(bin_dir: Path, python: str = "") -> str:
    """PATH 只含 shim 目录 + 自建 tools 目录（不含 /usr/bin、/bin），source select_python.sh 后看选中了谁。"""
    tools = _tools_dir(bin_dir.parent)
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHON", "PATH")}
    env["PATH"] = f"{bin_dir}:{tools}"
    if python:
        env["PYTHON"] = python
    p = subprocess.run([str(tools / "bash"), "-c", f'source "{ROOT}/scripts/select_python.sh"; basename "$PYTHON"'],
                       capture_output=True, text=True, env=env)
    return p.stdout.strip() if p.returncode == 0 else f"rc={p.returncode} {p.stderr}"


class SelectionOrderTest(unittest.TestCase):  # 回归 1
    def _bin(self, *minors: int) -> Path:
        d = dn.tmpdir() / "bin"
        d.mkdir()
        for m in minors:
            _fake_python(d / f"python3.{m}")
        return d

    def test_select_python_prefers_3_13_to_3_10_over_newer_ones(self):
        self.assertEqual(_selected(self._bin(10, 12, 14, 15)), "python3.12")
        self.assertEqual(_selected(self._bin(15, 11)), "python3.11")

    def test_select_python_only_goes_higher_when_nothing_in_3_10_to_3_13(self):
        self.assertEqual(_selected(self._bin(14, 15)), "python3.14")

    def test_ledger_launcher_uses_the_same_order(self):
        import importlib
        cli = importlib.import_module("ledger_cli.cli")
        d = self._bin(10, 14, 15)
        self.assertEqual(Path(cli.preferred_pythons(str(d))[0]).name, "python3.10")
        d2 = dn.tmpdir() / "bin2"
        d2.mkdir()
        for m in (15, 14):
            _fake_python(d2 / f"python3.{m}")
        self.assertEqual([Path(p).name for p in cli.preferred_pythons(str(d2))], ["python3.14", "python3.15"])

    def test_selection_order_matrix_is_machine_independent(self):
        # 只看假 PATH 目录里的 shim：与本机装了什么、CI runner 是 3.13 还是别的都无关
        cases = [((13,), 13), ((13, 11), 13), ((15, 13, 11, 10, 9), 13), ((15, 11, 10, 9), 11),
                 ((15, 10, 9), 10), ((15, 14), 14), ((9,), None)]
        for minors, want in cases:
            d = dn.tmpdir() / f"m{'_'.join(map(str, minors))}"
            d.mkdir()
            for m in minors:
                _fake_python(d / f"python3.{m}")
            got = _selected(d)
            if want is None:
                self.assertTrue(got.startswith("rc="), (minors, got))
            else:
                self.assertEqual(got, f"python3.{want}", minors)

    def test_tools_dir_has_no_python_and_system_dirs_are_not_on_path(self):
        d = dn.tmpdir() / "iso" / "bin"
        d.mkdir(parents=True)
        _fake_python(d / "python3.9")
        _selected(d)
        tools = d.parent / "tools"
        self.assertTrue((tools / "bash").exists())
        self.assertEqual([p.name for p in tools.iterdir() if p.name.lower().startswith("python")], [])
        # 只有 3.9 时必须拒绝：即使本机或 runner 的 /usr/bin 里有 3.14 也不能被看到
        self.assertTrue(_selected(d).startswith("rc="))

    def test_python_env_is_respected_over_the_default_order(self):
        d = dn.tmpdir() / "envbin"
        d.mkdir()
        for m in (13, 11):
            _fake_python(d / f"python3.{m}")
        self.assertEqual(_selected(d, python=str(d / "python3.11")), "python3.11")
        self.assertEqual(_selected(d), "python3.13")

    def test_docs_state_the_report_interpreter_rule_and_the_exact_command(self):
        text = (ROOT / "README.md").read_text(encoding="utf-8") + (ROOT / "docs" / "03-证据与可信.md").read_text(encoding="utf-8")
        self.assertIn("bash scripts/finalize.sh", text)
        self.assertIn("产出", text)
        for f in (ROOT / "README.md", next((ROOT / "docs").glob("01-*.md"))):
            self.assertNotIn("最高的 python3.X", f.read_text(encoding="utf-8"), f.name)


class PrintedCommandsFallbackTest(unittest.TestCase):  # 回归 2
    def test_method_cmd_absolutize_and_init_use_the_quoted_fallback_spelling(self):
        from _cmdline import absolutize, method_cmd
        self.assertTrue(method_cmd("ledger_finish.py").startswith(PY + " "))
        self.assertTrue(absolutize("python3 scripts/upgrade.py plan").startswith(PY + " "))
        out = dn.init_project(dn.tmpdir() / "x").stdout
        cmds = [ln.strip() for ln in out.splitlines() if "scripts/" in ln or "governance/" in ln]
        cmds = [c for c in cmds if re.match(r"(\"|\$|python)", c)]
        self.assertTrue(cmds)
        self.assertEqual([c for c in cmds if not c.startswith(PY + " ")], [])

    def test_skill_fences_and_readme_never_use_a_bare_dollar_python(self):
        bad = []
        for f in [ROOT / "README.md", *sorted((ROOT / "skills").glob("*/SKILL.md"))]:
            for block in re.findall(r"```(?:bash|sh)\n(.*?)```", f.read_text(encoding="utf-8"), re.S):
                bad += [f"{f.name}: {ln}" for ln in block.splitlines()
                        if re.search(r"(?<![\w\"{])\$PYTHON\s", ln)]
        self.assertEqual(bad, [])

    def test_extractor_and_argparse_check_understand_the_new_spelling(self):
        good = f"```bash\n{PY} scripts/ledger_finish.py --root . --approved-by x --close-decisions\n```\n"
        calls, problems = analyze(good, "x.md")
        self.assertEqual(problems, [])
        self.assertEqual([c.script for c in calls], ["ledger_finish"])
        bad = f"```bash\n{PY} scripts/ledger_finish.py --no-such-flag\n```\n"
        calls, problems = analyze(bad, "x.md")
        self.assertEqual(len(calls), 1)
        self.assertNotEqual(parse_problem(calls[0].script, calls[0].args), "", "参数对不上必须判红")

    def _run(self, cmd: str, cwd: Path, env_extra: dict):
        d = dn.tmpdir() / "oldbin"
        d.mkdir()
        shim = d / "python3"
        (d / "fake_old.py").write_text(FAKE_OLD, encoding="utf-8")
        shim.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{d}/fake_old.py" "$@"\n', encoding="utf-8")
        shim.chmod(0o755)
        env = {k: v for k, v in os.environ.items() if k != "PYTHON"}
        env["PATH"] = f"{d}:{env['PATH']}"
        env.update(env_extra)
        return subprocess.run(["sh", "-c", cmd], capture_output=True, text=True, cwd=cwd, env=env)

    def test_unset_python_gives_the_friendly_exit_2_not_126_for_init_and_skill_commands(self):
        root = dn.planned_project()
        out = dn.init_project(dn.tmpdir() / "y").stdout
        init_cmd = next(ln.strip() for ln in out.splitlines() if ln.strip().startswith(PY) and "governance/verify_ledger.py" in ln)
        skill = (ROOT / "skills" / "ledger-scan" / "SKILL.md").read_text(encoding="utf-8")
        skill_cmd = next(ln for ln in skill.splitlines() if ln.startswith(PY + " governance/verify_ledger.py"))
        for name, cmd in (("init", init_cmd), ("skill", skill_cmd)):
            p = self._run(cmd, root, {})
            self.assertEqual(p.returncode, 2, (name, p.returncode, p.stderr[-200:]))
            self.assertIn("3.10", p.stderr, name)

    def test_with_python_set_the_same_commands_run(self):
        root = dn.planned_project()
        dn.generate(root)
        skill = (ROOT / "skills" / "ledger-scan" / "SKILL.md").read_text(encoding="utf-8")
        skill_cmd = next(ln for ln in skill.splitlines() if ln.startswith(PY + " governance/verify_ledger.py"))
        p = self._run(skill_cmd, root, {"PYTHON": sys.executable})
        self.assertEqual(p.returncode, 0, p.stdout[-300:] + p.stderr[-300:])

    def test_round5_style_relative_path_checks_are_effective(self):
        # 旧断言 assertNotIn("python3 scripts/", …) 在新写法下永远不触发；这里的断言对相对路径真的会红
        rel = re.compile(r"(?<![\w/.\-])scripts/\w+\.py")
        self.assertTrue(rel.search(f"{PY} scripts/upgrade.py plan"))
        self.assertFalse(rel.search(f"{PY} /opt/ldd/scripts/upgrade.py plan"))


if __name__ == "__main__":
    unittest.main()
