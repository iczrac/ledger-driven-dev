"""item 122 第六轮：命令示例抽取器补洞——范围、丢弃规则、漏抽写法、运行时提示、路径含空格。"""
MODULE_ID = "adoption"
import json
import shlex
import sys
import unittest
from pathlib import Path

import _downstream as dn
from _base import ROOT
from _cmdexamples import (SCRIPTS, Example, argparse_scripts, check_all, crude_mentions, extract,
                          extract_output, json_strings)

BUNDLE = dn.script("asset_bundle.py")
CODE = "NOTES.CORE.STORE.01"


def doc_files() -> list[Path]:
    files = [ROOT / "README.md", ROOT / "CONTRIBUTING.md", ROOT / "RELEASE_CHECKLIST.md",
             ROOT / "docs" / "STANDARD.md", *sorted((ROOT / "docs").glob("0*.md")),
             *sorted((ROOT / "skills").glob("*/SKILL.md"))]
    return [f for f in files if f.is_file()]


def problems_of(text: str) -> list[str]:
    return check_all(extract(text, "t"))


class ScopeTest(unittest.TestCase):
    def test_scope_is_every_argparse_script_not_a_whitelist(self):
        self.assertEqual(list(SCRIPTS), argparse_scripts())
        for name in ("agent_gateway", "lifecycle", "doc_lifecycle", "ledger_feedback",
                     "goal_loop", "rebuild_all", "ledger_decide", "ledger_runtime"):
            self.assertIn(name, SCRIPTS)

    def test_agent_gateway_target_after_request_is_caught(self):
        bad = problems_of("```bash\npython3 scripts/agent_gateway.py request --target P --agent a --action decide\n```")
        self.assertTrue(bad and "--target" in bad[0], bad)
        ok = problems_of("```bash\npython3 scripts/agent_gateway.py --target P request --agent a --action decide\n```")
        self.assertEqual(ok, [])

    def test_bare_explanation_is_excluded_narrowly(self):
        text = "照抄 `python3 scripts/agent_gateway.py` 一类命令会 file not found"
        self.assertEqual(problems_of(text), [])
        self.assertTrue(extract(text)[0].bare_note)
        # 同一支脚本的其它示例仍要查；没有「照抄」的裸命令也要查
        self.assertTrue(problems_of(text + "\n`python3 scripts/agent_gateway.py`"))
        self.assertTrue(problems_of(text + "\n```\npython3 scripts/agent_gateway.py request --bogus 1\n```"))


class NothingIsDroppedTest(unittest.TestCase):
    def test_unparseable_quoting_is_a_failure_not_a_skip(self):
        ex = extract('```\npython3 scripts/ledger_decide.py --title "未闭合 --bogus 1\n```', "t")
        self.assertEqual(len(ex), 1)
        self.assertTrue(ex[0].error)
        self.assertTrue(check_all(ex))

    def test_paren_inside_quotes_does_not_truncate(self):
        bad = problems_of('```\npython3 scripts/ledger_runtime.py record --root . --code C --run "f(x)" '
                          '--approved-by a --reason r --bogus 1\n```')
        self.assertTrue(bad and "--bogus" in bad[0], bad)

    def test_hash_inside_quotes_does_not_truncate(self):
        bad = problems_of('```\npython3 scripts/ledger_runtime.py record --root . --code C --run x '
                          '--approved-by a --reason "fix #1" --bogus\n```')
        self.assertTrue(bad and "--bogus" in bad[0], bad)

    def test_semicolon_inside_quotes_does_not_split(self):
        bad = problems_of('```\npython3 scripts/ledger_runtime.py record --root . --code C --run "a; b" '
                          '--approved-by a --reason r --bogus 1\n```')
        self.assertTrue(bad and "--bogus" in bad[0], bad)

    def test_real_separators_still_end_the_command(self):
        self.assertEqual(problems_of("```\npython3 scripts/ledger_runtime.py status --root . && echo done\n```"), [])


class MissedFormsTest(unittest.TestCase):
    CMD = "scripts/ledger_runtime.py status --root . --bogus"

    def _caught(self, text):
        ex = extract(text, "t")
        self.assertEqual(len(ex), 1, text)
        self.assertTrue(check_all(ex), text)

    def test_versioned_python(self):
        self._caught(f"```\npython3.11 {self.CMD}\n```")

    def test_env_var_interpreter(self):
        self._caught(f"```\n$PY {self.CMD}\n```")
        self._caught(f"```\n${{PYTHON}} {self.CMD}\n```")

    def test_tilde_fence(self):
        self._caught(f"~~~bash\npython3 {self.CMD}\n~~~")

    def test_indented_code_block(self):
        self._caught(f"说明：\n\n    python3 {self.CMD}\n\n后文")

    def test_cd_into_scripts_then_bare_name(self):
        self._caught("```\ncd /x/ledger-driven-dev/scripts && python3 ledger_runtime.py status --root . --bogus\n```")

    def test_fence_last_line_ending_with_backslash(self):
        self._caught("```\npython3 scripts/ledger_runtime.py status \\\n    --root . --bogus \\\n```")

    def test_comment_line_example(self):
        self._caught("```\n# 或者：python3 scripts/ledger_runtime.py status --root . --bogus\n```")


class CoverageTest(unittest.TestCase):
    def test_every_script_with_an_example_in_a_doc_yields_at_least_one(self):
        missing = []
        for f in doc_files():
            text = f.read_text(encoding="utf-8")
            got = {e.script for e in extract(text, f.name)}
            for name in sorted(crude_mentions(text) - got):
                missing.append(f"{f.relative_to(ROOT)}: {name}")
        self.assertEqual(missing, [])

    def test_all_docs_skills_readme_standard_checklist_parse(self):
        examples: list[Example] = []
        for f in doc_files():
            examples += extract(f.read_text(encoding="utf-8"), str(f.relative_to(ROOT)))
        names = {f.name for f in doc_files()}
        for needed in ("README.md", "STANDARD.md", "CONTRIBUTING.md", "RELEASE_CHECKLIST.md"):
            self.assertIn(needed, names)
        self.assertGreaterEqual(len(examples), 100)
        self.assertEqual(check_all(examples), [])


class RuntimeHintsTest(unittest.TestCase):
    """脚本运行时印出的提示命令（hint／fix／下一步）同样要能被解析器接受。"""

    def _outputs(self) -> dict[str, str]:
        out: dict[str, str] = {}
        root = dn.tmpdir() / "hints"
        p = dn.init_project(root)
        out["init_project"] = p.stdout
        dn.write_registry(root, dn.CAPS)
        dn.write_sources(root)
        dn.git(root, "add", "-A")
        dn.git(root, "commit", "-qm", "x")
        v = dn.run(BUNDLE, "verify", "--target", root, "--json")
        out["asset_bundle verify"] = "\n".join(json_strings(json.loads(v.stdout)))
        u = dn.run(dn.script("upgrade.py"), "--target", root, "verify", "--json")
        out["upgrade verify"] = "\n".join(json_strings(json.loads(u.stdout)))
        bad = dn.tmpdir() / "bad"
        dn.init_project(bad)
        dn.write_registry(bad, dn.CAPS)
        dn.write_sources(bad)
        (bad / "tests/unit/test_store.py").write_text(
            "import unittest\n\n\nclass T(unittest.TestCase):\n    def test_bad(self):\n        self.assertTrue(False)\n")
        dn.git(bad, "add", "-A")
        dn.git(bad, "commit", "-qm", "x")
        f = dn.run(dn.script("ledger_finish.py"), "--root", bad, "--approved-by", "t")
        out["ledger_finish"] = f.stdout + f.stderr
        legacy = dn.tmpdir() / "legacy"
        dn.init_project(legacy)
        (legacy / "governance" / "LEGACY_DECISIONS.json").unlink()
        dn.git(legacy, "add", "-A")
        dn.git(legacy, "commit", "-qm", "x")
        a = dn.run(dn.script("ledger_append_only.py"), "--root", legacy)
        out["ledger_append_only"] = a.stdout + a.stderr
        r = dn.run(dn.script("rebuild_all.py"), "--target", root, "--check")
        out["rebuild_all"] = r.stdout + r.stderr
        c = dn.run(dn.script("ledger_control.py"), "plan", "--target", dn.tmpdir() / "nope",
                   "--intent", "新建项目")
        out["ledger_control"] = c.stdout + c.stderr
        return out

    def test_commands_printed_by_scripts_parse(self):
        bad, total = [], 0
        for name, text in self._outputs().items():
            ex = extract_output(text, name)
            total += len(ex)
            bad += check_all(ex)
        self.assertGreaterEqual(total, 8, "运行时提示抽取器漏抽")
        self.assertEqual(bad, [])


class QuotedPathsTest(unittest.TestCase):
    def test_repair_command_survives_paths_with_spaces(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import asset_bundle
        target = Path("/tmp/my project/notes cli")
        method = Path("/opt/ledger driven dev")
        parts = shlex.split(asset_bundle.repair_command(target, method))
        self.assertEqual(parts[1], str(method / "scripts" / "asset_bundle.py"))
        self.assertEqual(parts[parts.index("--target") + 1], str(target.resolve()))

    def test_verify_and_upgrade_outputs_quote_a_target_with_spaces(self):
        root = dn.tmpdir() / "with space" / "notes cli"
        self.assertEqual(dn.init_project(root).returncode, 0)
        v = dn.run(BUNDLE, "verify", "--target", root, "--json")
        hint = json.loads(v.stdout)["hint"]
        self.assertEqual(shlex.split(hint)[shlex.split(hint).index("--target") + 1], str(root))
        u = dn.run(dn.script("upgrade.py"), "--target", root, "verify", "--json")
        fixes = [s for s in json_strings(json.loads(u.stdout)) if s.startswith("python3 ") and "upgrade.py" in s and "apply" in s and "--target" in s]
        self.assertTrue(fixes, "ontology_binding 的 fix 应出现在 verify 输出里")
        for fix in fixes:
            toks = shlex.split(fix)
            self.assertEqual(toks[toks.index("--target") + 1], str(root))


if __name__ == "__main__":
    unittest.main()
