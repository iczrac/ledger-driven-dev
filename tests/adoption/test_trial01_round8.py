"""item 122 第八轮：子命令在围栏外的写法、更多直译器与前缀、rebuild_all 单独拷出、历史记录不扫描、回归防护补回。"""
MODULE_ID = "adoption"
import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import _downstream as dn
from _base import ROOT
from _cmdexamples import (HISTORY_MARK, SCRIPTS, analyze, analyze_output, check_calls, command_assemblers,
                          json_strings, printed_script_paths, subcommands, verdict)

RT = "scripts/ledger_runtime.py"
GOOD = f"python3 {RT} status --root ."
BUNDLE = dn.script("asset_bundle.py")
PY = '"${PYTHON:-python3}"'


def fence(*lines: str, lang: str = "bash") -> str:
    return f"```{lang}\n" + "\n".join(lines) + "\n```"


class SubcommandsOutsideTheFenceTest(unittest.TestCase):
    def assertRed(self, text):
        self.assertTrue(verdict(text), f"没被抓到：{text}")

    def test_prose_with_a_subcommand_and_arguments(self):
        self.assertRed("运行 scripts/ledger_runtime.py status --bogus")

    def test_script_name_in_backticks_then_subcommand(self):
        self.assertRed("`scripts/ledger_runtime.py` status --bogus")

    def test_dot_slash_path(self):
        self.assertRed("./scripts/ledger_runtime.py status --root .")

    def test_other_subcommand_first_scripts(self):
        for text in ("先 `asset_bundle.py` verify --target P", "用 scripts/agent_gateway.py request --agent a",
                     "`ledger_decide.py` done --id D-1", "scripts/upgrade.py plan 一下"):
            self.assertRed(text)

    def test_subcommand_names_come_from_the_scripts_own_parser(self):
        self.assertEqual(subcommands("ledger_runtime"), {"record", "status"})
        self.assertTrue({"request", "status", "register", "check"} <= subcommands("agent_gateway"))
        self.assertIn("done", subcommands("ledger_decide"))
        self.assertTrue({"plan", "apply", "verify"} <= subcommands("upgrade"))
        src = (ROOT / "tests" / "_cmdexamples.py").read_text(encoding="utf-8")
        self.assertNotIn('"record", "status"', src, "子命令不能手写清单")

    def test_plain_mentions_stay_green(self):
        self.assertEqual(verdict("见 `scripts/ledger_runtime.py` 的 `status` 子命令。"), [])
        self.assertEqual(verdict("`scripts/ledger_runtime.py` 与 `agent_gateway.py` 各司其职"), [])


class MoreInterpretersAndPromptsTest(unittest.TestCase):
    def _forms(self, bogus: bool):
        tail = " --bogus" if bogus else ""
        return [f"py -3 {RT} status --root .{tail}", f"uv run {RT} status --root .{tail}",
                f"uv run python {RT} status --root .{tail}", f"pypy3 {RT} status --root .{tail}",
                f"$ python3 {RT} status --root .{tail}", f"$ py -3 {RT} status --root .{tail}"]

    def test_each_is_recognised_and_checked(self):
        for line in self._forms(bogus=True):
            self.assertTrue(verdict(fence(line)), line)
            self.assertTrue(verdict(f"先跑 {line} 再说"), line)

    def test_valid_forms_are_green(self):
        for line in self._forms(bogus=False):
            self.assertEqual(verdict(fence(line)), [], line)


class LegitimatePrefixesTest(unittest.TestCase):
    PREFIXED = [f"time {GOOD}", f"env -u X {GOOD}", f"env FOO=1 -u X {GOOD}", f"nohup {GOOD} &",
                f"if {GOOD}; then echo ok; fi", f"for i in 1 2; do {GOOD}; done",
                f"if ! {GOOD}; then exit 1; fi"]

    def test_valid_prefixed_commands_are_green(self):
        for line in self.PREFIXED:
            self.assertEqual(verdict(fence(line)), [], line)

    def test_prefixed_commands_are_still_checked(self):
        for line in self.PREFIXED:
            self.assertTrue(verdict(fence(line.replace("--root .", "--root . --bogus"))), line)


class RebuildAllStandaloneTest(unittest.TestCase):
    def _project(self):
        root = dn.planned_project()
        dn.generate(root)
        return root

    def _run(self, script: Path, root: Path, *flags, env=None):
        e = dict(os.environ)
        e.update(env or {})
        return subprocess.run([sys.executable, *flags, str(script), "--target", str(root), "--check"],
                              capture_output=True, text=True, env=e, cwd=str(root))

    def test_copied_alone_with_isolated_mode_prints_fail_not_a_traceback(self):
        root = self._project()
        solo = dn.tmpdir() / "solo"
        solo.mkdir()
        shutil.copy(ROOT / "scripts" / "rebuild_all.py", solo / "rebuild_all.py")
        for flags, env in (((), None), (("-I",), None), ((), {"PYTHONSAFEPATH": "1"})):
            p = self._run(solo / "rebuild_all.py", root, *flags, env=env)
            out = p.stdout + p.stderr
            self.assertNotEqual(p.returncode, 0, out)
            self.assertNotIn("Traceback", out, (flags, env, out))
            self.assertIn("[FAIL]", out)
            self.assertIn("ledger_finish", out)

    def test_in_place_with_isolated_mode_still_prints_the_full_path(self):
        root = self._project()
        for flags, env in (("-I",), None), ((), {"PYTHONSAFEPATH": "1"}):
            p = self._run(ROOT / "scripts" / "rebuild_all.py", root, *([flags] if isinstance(flags, str) else flags), env=env)
            out = p.stdout + p.stderr
            self.assertNotIn("Traceback", out)
            self.assertIn(str(ROOT / "scripts" / "ledger_finish.py"), out)


class HistoryIsNotRewrittenTest(unittest.TestCase):
    def test_marker_text_is_excluded_but_text_before_it_is_still_checked(self):
        bad = "说明：`upgrade.py apply --approved-by iczrac`"
        self.assertEqual(verdict(f"# 通用\n\n{HISTORY_MARK}\n\n{bad}\n", "RELEASE_CHECKLIST.md"), [])
        self.assertTrue(verdict(f"{bad}\n\n{HISTORY_MARK}\n", "RELEASE_CHECKLIST.md"))

    def test_release_checklist_keeps_its_released_entries_verbatim(self):
        text = (ROOT / "RELEASE_CHECKLIST.md").read_text(encoding="utf-8")
        self.assertIn(HISTORY_MARK, text)
        history = text.split(HISTORY_MARK, 1)[1]
        self.assertIn("## 多专家接入（0.6.0）", history)
        self.assertIn("`upgrade.py apply --approved-by iczrac`", history, "已发版本的条目要还原成原文")
        template = text.split(HISTORY_MARK, 1)[0]
        self.assertIn("## 功能完整性", template, "给未来发版用的清单仍在扫描范围内")
        calls, problems = analyze(text, "RELEASE_CHECKLIST.md")
        self.assertEqual(problems, [])

    def test_convention_doc_mentions_history_marker(self):
        text = (ROOT / "docs" / "03-证据与可信.md").read_text(encoding="utf-8")
        self.assertNotIn(HISTORY_MARK, text, "约定文档不再出现标记原文")
        self.assertIn("历史标记", text)
        self.assertIn("子命令", text)


class PrintedCommandsAreAbsoluteTest(unittest.TestCase):
    def test_upgrade_work_panel_fix_uses_method_cmd(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import upgrade
        root = dn.tmpdir() / "with space" / "wp"
        dn.init_project(root)
        orig = upgrade.work_panel_check
        upgrade.work_panel_check = lambda target: {"ok": False, "errors": ["x"], "node_count": 0}
        try:
            result = upgrade.verify(root)
        finally:
            upgrade.work_panel_check = orig
        fixes = [c["fix"] for c in result["checks"] if "work_panel" in str(c.get("fix"))]
        self.assertTrue(fixes, [c["id"] for c in result["checks"]])
        toks = shlex.split(fixes[0])
        self.assertEqual(toks[1], str(ROOT / "scripts" / "work_panel.py"))
        self.assertEqual(toks[toks.index("--target") + 1], str(root))

    def test_ast_scan_covers_scripts_and_templates_and_every_assembly_style(self):
        paths = sorted((ROOT / "scripts").glob("*.py")) + sorted((ROOT / "templates").glob("*.py"))
        self.assertEqual(command_assemblers(paths), [])
        probes = {
            "fstring": 'x = f"python3 {p} --root ."',
            "percent": 'x = "python3 %s --root ." % p',
            "format": 'x = "python3 {} --root .".format(p)',
            "plus_nonconst_left": 'x = prefix + "python3 " + p',
            "join": 'x = " ".join(["python3", p, "--root", "."])',
        }
        tmp = dn.tmpdir()
        for name, code in probes.items():
            f = tmp / f"probe_{name}.py"
            f.write_text(code + "\n", encoding="utf-8")
            self.assertTrue(command_assemblers([f]), name)

    def test_printed_script_paths_are_absolute_and_exist(self):
        bad, seen = [], 0
        for name, text in RuntimeSamples().items():
            for word in printed_script_paths(text):
                seen += 1
                if not (word.startswith("/") and Path(word).is_file()):
                    bad.append(f"{name}: {word}")
        self.assertGreaterEqual(seen, 8)
        self.assertEqual(bad, [])


def RuntimeSamples() -> dict[str, str]:
    out: dict[str, str] = {}
    root = dn.tmpdir() / "with space" / "hints8"
    out["init_project"] = dn.init_project(root).stdout
    dn.write_registry(root, dn.CAPS)
    dn.git(root, "add", "-A")
    dn.git(root, "commit", "-qm", "x")
    v = dn.run(BUNDLE, "verify", "--target", root, "--json")
    out["asset_bundle verify"] = "\n".join(json_strings(json.loads(v.stdout)))
    u = dn.run(dn.script("upgrade.py"), "--target", root, "verify", "--json")
    out["upgrade verify"] = "\n".join(json_strings(json.loads(u.stdout)))
    pl = dn.run(dn.script("upgrade.py"), "--target", root, "plan")
    out["upgrade plan (人读)"] = pl.stdout
    r = dn.run(dn.script("rebuild_all.py"), "--target", root, "--check")
    out["rebuild_all"] = r.stdout + r.stderr
    c = dn.run(dn.script("ledger_control.py"), "plan", "--target", dn.tmpdir() / "with space" / "nope",
               "--intent", "新建项目")
    out["ledger_control"] = c.stdout + c.stderr
    legacy = dn.tmpdir() / "with space" / "legacy8"
    dn.init_project(legacy)
    (legacy / "governance" / "LEGACY_DECISIONS.json").unlink()
    dn.git(legacy, "add", "-A")
    dn.git(legacy, "commit", "-qm", "x")
    a = dn.run(dn.script("ledger_append_only.py"), "--root", legacy)
    out["ledger_append_only"] = a.stdout + a.stderr
    bad = dn.tmpdir() / "with space" / "bad8"
    dn.init_project(bad)
    dn.write_registry(bad, dn.CAPS)
    (bad / "notes").mkdir()
    dn.git(bad, "add", "-A")
    dn.git(bad, "commit", "-qm", "x")
    f = dn.run(dn.script("ledger_finish.py"), "--root", bad, "--approved-by", "O'Brien")
    out["ledger_finish"] = f.stdout + f.stderr
    return out


class RegressionGuardsTest(unittest.TestCase):
    def test_generated_next_step_hint_parses(self):  # round5 回归防护
        spec = importlib.util.spec_from_file_location("bcm_r8", ROOT / "templates" / "build_capability_model.py")
        mod = importlib.util.module_from_spec(spec)
        sys.modules["bcm_r8"] = mod
        spec.loader.exec_module(mod)
        hint = mod.stagnation_next_action("governance", 5, 1, ["governance"])
        calls = analyze_output(hint, "stagnation_next_action")
        self.assertTrue([c for c in calls if c.script == "ledger_runtime"], hint[-300:])
        self.assertEqual(check_calls(calls), [])

    def test_agent_gateway_target_after_request_is_red(self):  # round6 回归防护
        bad = verdict(fence("python3 scripts/agent_gateway.py request --target P --agent a --action decide"))
        self.assertTrue(bad and "--target" in " ".join(bad), bad)
        self.assertEqual(verdict(fence(
            "python3 scripts/agent_gateway.py --target P request --agent a --action decide")), [])

    def test_repair_command_survives_paths_with_spaces(self):  # round6 回归防护
        sys.path.insert(0, str(ROOT / "scripts"))
        import asset_bundle
        target = Path("/tmp/my project/notes cli")
        method = Path("/opt/ledger driven dev")
        parts = shlex.split(asset_bundle.repair_command(target, method))
        self.assertEqual(parts[1], str(method / "scripts" / "asset_bundle.py"))
        self.assertEqual(parts[parts.index("--target") + 1], str(target.resolve()))

    def test_upgrade_verify_apply_fix_round_trips_a_target_with_spaces(self):  # round6 回归防护
        root = dn.tmpdir() / "with space" / "notes cli"
        self.assertEqual(dn.init_project(root).returncode, 0)
        u = dn.run(dn.script("upgrade.py"), "--target", root, "verify", "--json")
        fixes = [s for s in json_strings(json.loads(u.stdout))
                 if s.startswith(PY + " ") and "upgrade.py" in s and "apply" in s and "--target" in s]
        self.assertTrue(fixes)
        for fix in fixes:
            toks = shlex.split(fix)
            self.assertEqual(toks[toks.index("--target") + 1], str(root))


class DocsWordingTest(unittest.TestCase):
    def test_file_layout_strict_comment_is_complete(self):
        text = (ROOT / "docs" / "06-升级与安装.md").read_text(encoding="utf-8")
        self.assertIn("越界文件判失败，缺少必需文件时也判失败", text)


if __name__ == "__main__":
    unittest.main()
