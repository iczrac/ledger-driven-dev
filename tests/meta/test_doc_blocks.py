"""主题文档里列举程序事实的段落由生成器渲染，手改或源码变了即判红。"""
MODULE_ID = "meta"
import ast
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT, private_repo

GEN = "scripts/gen_doc_blocks.py"


def gen(root: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(root / GEN), "--target", str(root), *args],
                          capture_output=True, text=True)


class DocBlocksTest(unittest.TestCase):
    def edit(self, rel: str, old: str, new: str) -> Path:
        root = private_repo()
        path = root / rel
        original = path.read_text(encoding="utf-8")
        self.assertIn(old, original)
        path.write_text(original.replace(old, new, 1), encoding="utf-8")
        self.addCleanup(path.write_text, original, encoding="utf-8")
        return root

    def test_repo_blocks_match_the_code(self):
        proc = gen(ROOT, "--check")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_hand_edited_block_is_red_and_regeneration_restores_it(self):
        doc = "docs/04-agent接入与网关.md"
        root = self.edit(doc, "<!-- gen:gateway-roles -->\n", "<!-- gen:gateway-roles -->\n手改\n")
        proc = gen(root, "--check")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("gateway-roles", proc.stdout)
        self.assertEqual(gen(root).returncode, 0)
        self.assertNotIn("手改", (root / doc).read_text(encoding="utf-8"))
        self.assertEqual(gen(root, "--check").returncode, 0)

    def test_source_change_is_red(self):
        root = self.edit("scripts/agent_gateway.py", '"reader": ["status", "verify"],',
                         '"reader": ["status", "verify", "claim"],')
        proc = gen(root, "--check")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("gateway-roles", proc.stdout)

    def test_new_invariant_without_group_fails_closed(self):
        root = self.edit("templates/verify_ledger.py", 'add("encoding_unique"',
                         'add("brand_new_check", True, "")\n    add("encoding_unique"')
        proc = gen(root, "--check")
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("brand_new_check", proc.stdout + proc.stderr)

    def test_removed_marker_is_red(self):
        root = self.edit("docs/06-升级与安装.md", "<!-- gen:migrations -->\n", "")
        proc = gen(root, "--check")
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("migrations", proc.stdout)

    @staticmethod
    def executed_order(source: str) -> list[str]:
        """evaluate() 里 add(\"id\") 按源码（即执行）先后的首次出现顺序。"""
        tree = ast.parse(source)
        fn = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "evaluate")
        calls = sorted((c for c in ast.walk(fn)
                        if isinstance(c, ast.Call) and getattr(c.func, "id", "") == "add"),
                       key=lambda c: (c.lineno, c.col_offset))
        return list(dict.fromkeys(c.args[0].value for c in calls))

    def test_gate_table_has_the_execution_order_of_evaluate(self):
        from agent_gateway import GATES
        source = (ROOT / "scripts" / "agent_gateway.py").read_text(encoding="utf-8")
        self.assertEqual([cid for ids, _ in GATES for cid in ids], self.executed_order(source))

    def test_reordering_gates_is_red(self):
        root = self.edit("scripts/agent_gateway.py",
                         '    (("known_action",), "动作在白名单"),\n    (("agent_identity",),',
                         '    (("agent_identity",),')
        path = root / "scripts/agent_gateway.py"
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace(
            '"agent 已登记且启用"),', '"agent 已登记且启用"),\n    (("known_action",), "动作在白名单"),', 1),
            encoding="utf-8")
        proc = gen(root, "--check")
        self.assertNotEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("执行顺序", proc.stdout + proc.stderr)

    def test_hand_written_columns_are_labelled_inside_the_block(self):
        text = (ROOT / "docs/04-agent接入与网关.md").read_text(encoding="utf-8")
        gates = text.split("<!-- gen:gateway-gates -->")[1].split("<!-- /gen -->")[0]
        self.assertIn("人写", gates)
        inv = (ROOT / "docs/03-证据与可信.md").read_text(encoding="utf-8")
        inv = inv.split("<!-- gen:invariants -->")[1].split("<!-- /gen -->")[0]
        self.assertIn("防什么（人写）", inv)
        skills = text.split("<!-- gen:skills -->")[1].split("<!-- /gen -->")[0]
        self.assertIn("分组（人写）", skills)

    def test_finalize_and_check_run_the_generator(self):
        self.assertIn("gen_doc_blocks.py", (ROOT / "scripts/finalize.sh").read_text(encoding="utf-8"))
        self.assertIn("gen_doc_blocks.py --target . --check",
                      (ROOT / "scripts/check.sh").read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
