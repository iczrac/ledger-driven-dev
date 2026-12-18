"""item 122 第五轮：文档／技能／提示里的命令示例必须能被脚本自己的 argparse 解析通过。"""
MODULE_ID = "adoption"
import json
import sys
import unittest
from pathlib import Path

import _downstream as dn
from _base import ROOT
from _cmdexamples import check_all, extract, json_strings, parse_problem

BUNDLE = dn.script("asset_bundle.py")
RUNTIME = dn.script("ledger_runtime.py")
CODE = "NOTES.CORE.STORE.01"


def sources() -> dict[str, str]:
    out = {}
    files = [ROOT / "README.md", *sorted((ROOT / "docs").glob("0*.md")),
             *sorted((ROOT / "skills").glob("*/SKILL.md"))]
    for p in files:
        out[str(p.relative_to(ROOT))] = p.read_text(encoding="utf-8")
    sys.path.insert(0, str(ROOT / "templates"))
    import importlib.util
    spec = importlib.util.spec_from_file_location("bcm_r5", ROOT / "templates" / "build_capability_model.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["bcm_r5"] = mod
    spec.loader.exec_module(mod)
    out["生成的任务提示(governance)"] = "```\n" + mod.stagnation_next_action(
        "governance", 5, 1, ["governance"]).replace("`", "\n") + "\n```"
    return out


class CommandExamplesTest(unittest.TestCase):
    def test_every_documented_method_repo_command_parses(self):
        examples = []
        for name, text in sources().items():
            examples += extract(text, name)
        self.assertGreaterEqual(len(examples), 15, "抽取器漏抽")
        self.assertEqual(check_all(examples), [])

    def test_extractor_catches_the_original_mistake(self):
        ex = extract("```bash\npython3 <方法仓>/scripts/ledger_runtime.py record --root . --code <能力码> \\\n"
                     "    --run \"<命令>\" --approved-by <人>\n```")
        self.assertEqual(len(ex), 1)
        self.assertIn("--reason", parse_problem(ex[0].script, ex[0].args))


class SmallFixesTest(unittest.TestCase):
    def test_verify_hint_and_upgrade_fix_use_absolute_paths(self):
        root = dn.planned_project()
        p = dn.run(BUNDLE, "verify", "--target", root, "--json")
        hint = json.loads(p.stdout)["hint"]
        self.assertIn(f"python3 {BUNDLE} install", hint)
        self.assertNotIn("python3 scripts/", hint)
        u = dn.run(dn.script("upgrade.py"), "--target", root, "verify", "--json")
        fixes = [x for x in json_strings(json.loads(u.stdout))
                 if x.startswith("python3 ") and "upgrade.py" in x and "apply" in x]
        self.assertTrue(fixes, u.stdout[-300:])
        for fix in fixes:
            self.assertIn(f"python3 {dn.script('upgrade.py')}", fix)
            self.assertNotIn("python3 scripts/", fix)

    def test_whitespace_signer_and_reason_are_rejected(self):
        root = dn.planned_project(sources=True)
        for who, why in (("   ", "ok"), ("alice", "  \t")):
            p = dn.run(RUNTIME, "record", "--root", root, "--code", CODE, "--run",
                       "python3 -c 'import notes.store'", "--approved-by", who, "--reason", why)
            self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
            self.assertNotIn("Traceback", p.stdout + p.stderr)
        self.assertFalse((root / "governance" / "runtime" / f"{CODE}.json").exists())

    def test_verify_rejects_blank_signer_fields(self):
        sys.path.insert(0, str(ROOT / "templates"))
        from registry_codec import validate_runtime_record
        run = {"command": "x", "started_at": "a", "finished_at": "b", "exit_code": 0,
               "result": "pass", "env": {"python": "3", "platform": "p"}, "source_digest": "d",
               "output_summary": "", "approved_by": "  ", "reason": "ok"}
        rec = {"schema": "ledger-runtime-evidence/1", "code": CODE, "runs": [run]}
        self.assertTrue(any("approved_by" in p for p in validate_runtime_record(rec, CODE)))
        run.update(approved_by="alice", reason=" ")
        self.assertTrue(any("reason" in p for p in validate_runtime_record(rec, CODE)))

    def test_docs_02_describes_merge_judgement_and_conflict_resolution(self):
        text = (ROOT / "docs" / "02-账本与本体格式.md").read_text(encoding="utf-8")
        for needle in ("三方判定", "合并基线", "解冲突", "checkout --ours"):
            self.assertIn(needle, text)


if __name__ == "__main__":
    unittest.main()
