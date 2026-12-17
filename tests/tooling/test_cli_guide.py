"""CLI 上手指南（gen_cli_guide.py + ledger_cli/cli.py）守门测试。

权威源：cli_manifest.json（命令数以清单为准）+ 各脚本真实 --help。
本文件只验证「生成物可逐字节复算 / 分组双射 / 引导可达 / 不越静态边界」，
不重复实现生成器逻辑，也不把 46 这个数字写死成硬编码判据。
"""
MODULE_ID = "tooling"
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT, private_repo

sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "ledger_cli"))
from gen_cli_guide import OUTPUT, help_info, render  # noqa: E402
from guide_groups import GROUPS, QUICKSTART, validate  # noqa: E402


class CliGuideDerivation(unittest.TestCase):
    def _manifest_names(self):
        return [r["command"] for r in json.loads((ROOT / "cli_manifest.json").read_text(encoding="utf-8"))["commands"]]

    def test_generation_is_byte_deterministic(self):
        first, info = render(ROOT)
        second, _ = render(ROOT)
        self.assertEqual(first, second, "两次生成结果逐字节不同")
        self.assertTrue(first.startswith("<!DOCTYPE html>"))
        self.assertIn("cli_manifest.json sha256", first)
        self.assertEqual(len(info["manifest_sha256"]), 64)

    def test_check_detects_drift(self):
        # 在仓库副本里把产物篡改一字节，验证 --check fail-closed；用 try/finally 还原。
        repo = private_repo()
        out = repo / OUTPUT
        original = out.read_text(encoding="utf-8")
        try:
            out.write_text(original + "\n", encoding="utf-8")
            p = subprocess.run(
                [sys.executable, str(repo / "scripts" / "gen_cli_guide.py"),
                 "--target", str(repo), "--check"],
                capture_output=True, text=True,
            )
            self.assertEqual(p.returncode, 1, "产物漂移未被 --check 判红")
            self.assertIn("漂移", p.stderr)
        finally:
            out.write_text(original, encoding="utf-8")

    def test_all_commands_and_usages_rendered_once(self):
        text, _ = render(ROOT)
        names = self._manifest_names()
        for name in names:
            self.assertEqual(text.count(f'data-name="{name}"'), 1, f"{name} 卡片不唯一")
        # 每条命令 --help 的 usage 首行都来自真实脚本，至少出现一次。
        self.assertGreaterEqual(text.count("usage:"), len(names))

    def test_groups_are_bijective_and_ordered(self):
        names = self._manifest_names()
        self.assertEqual(validate(names), [], "分组未双射覆盖 manifest")
        mapped = [c for _, cs in GROUPS for c in cs]
        self.assertEqual(len(mapped), len(set(mapped)), "组内有重复命令")
        self.assertEqual(set(mapped), set(names), "分组与 manifest 不相等")
        self.assertEqual([n for n, _ in GROUPS], [
            "起步接入", "生成重建", "校验门禁", "测试产证",
            "看板可视化", "账本推进", "接入控制", "本体契约",
        ], "分组顺序与设计不符")

    def test_twin_commands_keep_tier_and_script(self):
        text, _ = render(ROOT)
        for name in ("board_path", "governance_board_path", "run_tests", "governance_run_tests"):
            self.assertIn(f'data-name="{name}"', text)
        self.assertIn("部署副本", text)

    def test_no_absolute_paths_or_timestamps(self):
        text, _ = render(ROOT)
        # docstring 里可能有源码写死的日期（如版本说明），那是确定性的；
        # 这里只禁运行时才产生的字段与路径。
        for needle in (str(ROOT), "/Users/", "/Volumes/", "generated_at", "datetime.now"):
            self.assertNotIn(needle, text, f"生成物含不稳定内容 {needle!r}")

    def test_render_is_independent_of_checkout_path(self):
        """换到另一个长度、含连字符的 checkout 路径，生成物必须逐字节相同。

        回归 2026-12-16：argparse 按终端列数折行，把 --onto 默认值的绝对路径从
        中间切开，旧的前缀正则归一漏掉残片——同一份源码换个目录就判红。
        """
        base, _ = render(ROOT)
        with tempfile.TemporaryDirectory() as td:
            moved = (Path(td) / "a-much-longer-hyphenated-checkout-path-for-ledger-driven-dev"
                     / "repo")
            shutil.copytree(ROOT, moved,
                            ignore=shutil.ignore_patterns(".git", "__pycache__", "*.pyc"))
            self.assertGreater(len(str(moved)), len(str(ROOT)))
            moved_text, _ = render(moved)
        self.assertEqual(base, moved_text, "生成物随 checkout 路径漂移")

    def test_default_path_under_root_is_normalised_and_leak_is_fail_closed(self):
        """根内默认值归一为 <repo>；根外（随机器漂移）的绝对路径必须 fail-closed。"""
        with tempfile.TemporaryDirectory() as td:
            # 多包一层：根的「上级目录」深度 ≥ 2，残留检查才认得出根外的同级路径。
            root = Path(td) / "outer" / "fake-repo"
            (root / "scripts").mkdir(parents=True)
            (root / "scripts" / "inside.py").write_text(
                "import argparse\n"
                "ap = argparse.ArgumentParser()\n"
                "ap.add_argument('--onto', default=__file__, help='默认 %(default)s')\n"
                "ap.parse_args()\n", encoding="utf-8")
            (root / "scripts" / "outside.py").write_text(
                "import argparse\n"
                "from pathlib import Path\n"
                "ap = argparse.ArgumentParser()\n"
                "ap.add_argument('--onto', default=str(Path(__file__).resolve().parents[2] / 'x.json'),\n"
                "                help='默认 %(default)s')\n"
                "ap.parse_args()\n", encoding="utf-8")
            inside = help_info(root, "scripts/inside.py")
            self.assertIn(f"<repo>/scripts/inside.py", dict(inside["options"])["--onto ONTO"])
            with self.assertRaises(ValueError) as ctx:
                help_info(root, "scripts/outside.py")
        self.assertIn("outside.py", str(ctx.exception))

    def test_quickstart_commands_exist(self):
        names = set(self._manifest_names())
        for cmd, _ in QUICKSTART:
            self.assertIn(cmd, names, f"典型闭环引用不存在命令 {cmd}")


class CliEntryPoint(unittest.TestCase):
    def _run(self, *argv):
        return subprocess.run([sys.executable, "-m", "ledger_cli", *argv],
                              cwd=str(ROOT), capture_output=True, text=True)

    def test_help_has_onboarding(self):
        p = self._run("--help")
        self.assertEqual(p.returncode, 0)
        for needle in ("--list", "<command> --help", "CLI_GUIDE.html"):
            self.assertIn(needle, p.stdout)

    def test_list_is_grouped_and_complete(self):
        p = self._run("--list")
        self.assertEqual(p.returncode, 0)
        for name, _ in GROUPS:
            self.assertIn(f"[{name}]", p.stdout)
        names = [r["command"] for r in
                 json.loads((ROOT / "cli_manifest.json").read_text(encoding="utf-8"))["commands"]]
        for cmd in names:
            self.assertIn(cmd, p.stdout)

    def test_unknown_command_suffix_hint(self):
        p = self._run("verify_ledger")
        self.assertEqual(p.returncode, 2)
        self.assertIn("governance_verify_ledger", p.stderr)

    def test_no_domain_imports_in_dispatcher(self):
        banned = ("verify_ledger", "build_capability_model", "ledger_io",
                  "doc_lifecycle", "evidence_strength", "acceptance", "rebuild_all")
        for src in (ROOT / "ledger_cli").rglob("*.py"):
            for i, line in enumerate(src.read_text(encoding="utf-8").splitlines(), 1):
                s = line.strip()
                if s.startswith(("import ", "from ")) and any(b in s for b in banned):
                    self.fail(f"{src}:{i} 领域模块导入：{s}")


if __name__ == "__main__":
    unittest.main()
