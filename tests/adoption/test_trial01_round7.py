"""item 122 第七轮：命令示例改成「格式约定＋严格检查」，脚本印出的命令统一由 _cmdline 生成。

不再从散文里猜命令：可照抄的方法仓脚本命令只放在 ```bash／```sh 围栏里；围栏外出现「解释器＋脚本」
或「脚本＋参数」一律判失败；围栏内按 shell 解析，解析不了也判失败，不跳过。
"""
MODULE_ID = "adoption"
import ast
import json
import shlex
import sys
import unittest
from pathlib import Path

import _downstream as dn
from _base import ROOT
from _cmdexamples import (SCRIPTS, analyze, analyze_output, argparse_scripts, check_calls,
                          coverage_gaps, json_strings, verdict)

BUNDLE = dn.script("asset_bundle.py")
RT = "scripts/ledger_runtime.py"
GOOD = f"python3 {RT} status --root ."


def fence(*lines: str, lang: str = "bash") -> str:
    return f"```{lang}\n" + "\n".join(lines) + "\n```"


def doc_files() -> list[Path]:
    files = [ROOT / "README.md", ROOT / "CONTRIBUTING.md", ROOT / "RELEASE_CHECKLIST.md",
             ROOT / "docs" / "STANDARD.md", *sorted((ROOT / "docs").glob("0*.md")),
             *sorted((ROOT / "skills").glob("*/SKILL.md"))]
    return [f for f in files if f.is_file()]


class ScopeTest(unittest.TestCase):
    def test_scope_is_every_argparse_script(self):
        self.assertEqual(list(SCRIPTS), argparse_scripts())
        for name in ("agent_gateway", "lifecycle", "doc_lifecycle", "ledger_feedback",
                     "goal_loop", "rebuild_all", "ledger_decide", "ledger_runtime"):
            self.assertIn(name, SCRIPTS)


class HiddenFormsAreRedTest(unittest.TestCase):
    """复核列出的各种藏法：每一种都必须被判失败。"""

    def assertRed(self, text: str, needle: str = ""):
        bad = verdict(text)
        self.assertTrue(bad, f"这种写法没被抓到：\n{text}")
        if needle:
            self.assertTrue(any(needle in b for b in bad), bad)

    def test_absolute_versioned_python(self):
        self.assertRed(fence(f"/opt/homebrew/bin/python3.11 {RT} status --root . --bogus"), "--bogus")

    def test_python_with_value_option(self):
        self.assertRed(fence(f"python3 -X utf8 {RT} status --root . --bogus"), "--bogus")

    def test_venv_python(self):
        self.assertRed(fence(f".venv/bin/python {RT} status --root . --bogus"), "--bogus")

    def test_env_var_interpreter(self):
        self.assertRed(fence(f"$PY {RT} status --root . --bogus"), "--bogus")

    def test_prose(self):
        self.assertRed(f"先跑 python3 {RT} status --root . 再往下。", "围栏外")

    def test_inline_code_with_interpreter(self):
        self.assertRed(f"用 `python3 {RT} status --root .` 查看。", "围栏外")

    def test_html_code_tag(self):
        self.assertRed(f"<code>python3 {RT} status --bogus</code>", "围栏外")

    def test_indented_block_right_after_a_list(self):
        self.assertRed(f"- 第一步\n    python3 {RT} status --bogus\n- 第二步", "围栏外")

    def test_tilde_fence(self):
        self.assertRed(f"~~~bash\npython3 {RT} status --root . --bogus\n~~~", "围栏外")

    def test_untagged_and_other_language_fences(self):
        self.assertRed(fence(GOOD, lang=""), "围栏外")
        self.assertRed(fence(GOOD, lang="text"), "围栏外")

    def test_hash_inside_a_word_is_not_a_comment(self):
        self.assertRed(fence(f"python3 {RT} record --root a#b --code C --run x --approved-by a "
                             "--reason r --bogus 1"), "--bogus")

    def test_old_exemption_keyword_is_gone(self):
        self.assertRed("照抄 `python3 scripts/agent_gateway.py` 一类命令会 file not found", "围栏外")
        self.assertRed("照抄 `python3 scripts/agent_gateway.py request --bogus`", "围栏外")
        self.assertRed("照抄 `python3 scripts/ledger_runtime.py status && python3 scripts/agent_gateway.py "
                       "request --bogus`", "围栏外")

    def test_script_with_arguments_but_no_interpreter(self):
        self.assertRed("跑 board_contract.py --target . normalize 即可", "围栏外")
        self.assertRed("跑 `board_contract.py --target . normalize`", "围栏外")
        self.assertRed(fence("scripts/ledger_runtime.py status --root . --bogus"), "--bogus")

    def test_comment_tricks_inside_the_fence(self):
        self.assertRed(fence(f"{GOOD}  # 查看"), "注释")
        self.assertRed(fence(f"# 或者：{GOOD}"), "注释")

    def test_unparseable_line_is_a_failure_not_a_skip(self):
        self.assertRed(fence(f'python3 {RT} record --run "未闭合 --bogus 1'), "无法按 shell 解析")

    def test_dangling_backslash_at_fence_end(self):
        self.assertRed(fence(f"python3 {RT} status \\"), "反斜杠")

    def test_quotes_protect_parens_hashes_and_semicolons(self):
        for run in ('"f(x)"', '"a; b"', "'x # y'"):
            self.assertRed(fence(f"python3 {RT} record --root . --code C --run {run} "
                                 "--approved-by a --reason r --bogus 1"), "--bogus")
        self.assertRed(fence(f'python3 {RT} record --root . --code C --run x --approved-by a '
                             '--reason "fix #1" --bogus'), "--bogus")

    def test_coverage_counts_per_file_and_script(self):
        text = f"{fence(GOOD)}\n再来一条 python3 {RT} status --root ."
        calls, _ = analyze(text, "t")
        gaps = coverage_gaps(text, calls, "t")
        self.assertTrue(gaps and "ledger_runtime" in gaps[0], gaps)


class ValidFormsAreGreenTest(unittest.TestCase):
    def assertGreen(self, text: str):
        self.assertEqual(verdict(text), [], text)

    def test_plain_conforming_fence(self):
        self.assertGreen(fence("# 只读查看", GOOD))

    def test_script_name_alone_in_inline_code(self):
        self.assertGreen("见 `scripts/agent_gateway.py` 与 `ledger_runtime.py` 的说明。")

    def test_three_redirect_forms_are_stripped(self):
        self.assertGreen(fence(f"{GOOD} 2>/dev/null"))
        self.assertGreen(fence(f"{GOOD} 2>&1"))
        self.assertGreen(fence(f"{GOOD} &>/dev/null"))
        self.assertGreen(fence(f"{GOOD} > out.txt 2>&1"))
        self.assertGreen(fence(f"{GOOD} < /dev/null"))

    def test_pipes_and_chains_end_the_command(self):
        self.assertGreen(fence(f"{GOOD} | head -3", f"{GOOD} && echo ok", f"{GOOD} || true",
                               f"{GOOD}; echo done"))

    def test_continuation_lines_and_interpreter_variants(self):
        self.assertGreen(fence(f"python3.11 {RT} record --root . --code C --run x \\",
                               "    --approved-by a --reason r",
                               f"$PY {RT} status --root .",
                               f"python3 -X utf8 {RT} status --root ."))

    def test_hash_in_the_middle_of_a_word_and_quoted_specials_are_values(self):
        self.assertGreen(fence(f'python3 {RT} record --root a#b --code C --run "f(x)" '
                               '--approved-by a --reason "fix #1; ok"'))

    def test_cd_into_scripts_then_bare_name(self):
        self.assertGreen(fence("cd <方法仓>/scripts && python3 ledger_runtime.py status --root ."))

    def test_project_local_copies_are_not_method_repo_scripts(self):
        self.assertGreen(fence("python3 governance/run_tests.py --dir tests --out governance/test_report.json"))


class RealDocsConformTest(unittest.TestCase):
    def test_every_doc_skill_readme_standard_checklist_conforms_and_parses(self):
        names = {f.name for f in doc_files()}
        for needed in ("README.md", "STANDARD.md", "CONTRIBUTING.md", "RELEASE_CHECKLIST.md"):
            self.assertIn(needed, names)
        bad, total = [], 0
        for f in doc_files():
            text = f.read_text(encoding="utf-8")
            calls, problems = analyze(text, str(f.relative_to(ROOT)))
            total += len(calls)
            bad += problems + coverage_gaps(text, calls, f.name) + check_calls(calls)
        self.assertGreaterEqual(total, 100)
        self.assertEqual(bad, [])

    def test_the_convention_is_written_down(self):
        text = (ROOT / "docs" / "03-证据与可信.md").read_text(encoding="utf-8")
        self.assertIn("文档命令格式约定", text)
        for needle in ("```bash", "一行一条", "围栏外", "只有脚本名"):
            self.assertIn(needle, text)


class OneHelperBuildsPrintedCommandsTest(unittest.TestCase):
    def test_method_cmd_quotes_everything(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        from _cmdline import method_cmd
        cmd = method_cmd("ledger_finish", "--root", "/tmp/my proj/x", "--approved-by", "O'Brien",
                         method_repo=Path("/opt/ledger driven dev"))
        parts = shlex.split(cmd)
        self.assertEqual(parts[:2], ["${PYTHON:-python3}", "/opt/ledger driven dev/scripts/ledger_finish.py"])
        self.assertEqual(parts[-3:], ["/tmp/my proj/x", "--approved-by", "O'Brien"])

    def test_no_other_script_assembles_python_script_command_strings(self):
        offenders = []
        for path in sorted((ROOT / "scripts").glob("*.py")):
            if path.name == "_cmdline.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                template = None
                if isinstance(node, ast.JoinedStr):
                    template = "".join(v.value if isinstance(v, ast.Constant) else "{}" for v in node.values)
                elif (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add)
                      and isinstance(node.left, ast.Constant) and isinstance(node.left.value, str)):
                    template = node.left.value + "{}"
                if template and __import__("re").search(r"python3\s+\S*\{\}", template):
                    offenders.append(f"{path.name}:{node.lineno}: {template[:70]}")
        self.assertEqual(offenders, [])


class RuntimeHintsUseRealPathsTest(unittest.TestCase):
    """目标路径含空格也要能照抄；印出的脚本路径必须真的存在。"""

    def _outputs(self) -> dict[str, str]:
        out: dict[str, str] = {}
        root = dn.tmpdir() / "with space" / "hints"
        out["init_project"] = dn.init_project(root).stdout
        dn.write_registry(root, dn.CAPS)
        dn.write_sources(root)
        dn.git(root, "add", "-A")
        dn.git(root, "commit", "-qm", "x")
        v = dn.run(BUNDLE, "verify", "--target", root, "--json")
        out["asset_bundle verify"] = "\n".join(json_strings(json.loads(v.stdout)))
        u = dn.run(dn.script("upgrade.py"), "--target", root, "verify", "--json")
        out["upgrade verify"] = "\n".join(json_strings(json.loads(u.stdout)))
        bad = dn.tmpdir() / "with space" / "bad"
        dn.init_project(bad)
        dn.write_registry(bad, dn.CAPS)
        (bad / "notes").mkdir()
        dn.git(bad, "add", "-A")
        dn.git(bad, "commit", "-qm", "x")
        f = dn.run(dn.script("ledger_finish.py"), "--root", bad, "--approved-by", "O'Brien")
        out["ledger_finish"] = f.stdout + f.stderr
        legacy = dn.tmpdir() / "with space" / "legacy"
        dn.init_project(legacy)
        (legacy / "governance" / "LEGACY_DECISIONS.json").unlink()
        dn.git(legacy, "add", "-A")
        dn.git(legacy, "commit", "-qm", "x")
        a = dn.run(dn.script("ledger_append_only.py"), "--root", legacy)
        out["ledger_append_only"] = a.stdout + a.stderr
        r = dn.run(dn.script("rebuild_all.py"), "--target", root, "--check")
        out["rebuild_all"] = r.stdout + r.stderr
        c = dn.run(dn.script("ledger_control.py"), "plan", "--target", dn.tmpdir() / "with space" / "nope",
                   "--intent", "新建项目")
        out["ledger_control"] = c.stdout + c.stderr
        return out

    def test_printed_commands_parse_and_their_paths_exist(self):
        total, bad = 0, []
        for name, text in self._outputs().items():
            calls = analyze_output(text, name)
            total += len(calls)
            bad += check_calls(calls)
            for line in text.splitlines():
                if "python3 " not in line:
                    continue
                try:
                    toks = shlex.split(line[line.index("python3 "):].split("：")[0].split(" 并提交")[0]
                                       .split(" 查看详情")[0])
                except ValueError:
                    continue
                if len(toks) > 1 and toks[1].endswith(".py") and toks[1].startswith("/"):
                    if not Path(toks[1]).is_file():
                        bad.append(f"{name}: 印出的脚本路径不存在 {toks[1]}")
        self.assertGreaterEqual(total, 8, "运行时提示漏抽")
        self.assertEqual(bad, [])

    def test_target_with_spaces_survives_a_round_trip(self):
        root = dn.tmpdir() / "with space" / "rt"
        dn.init_project(root)
        v = dn.run(BUNDLE, "verify", "--target", root, "--json")
        hint = json.loads(v.stdout)["hint"]
        toks = shlex.split(hint)
        self.assertEqual(toks[toks.index("--target") + 1], str(root))


if __name__ == "__main__":
    unittest.main()
