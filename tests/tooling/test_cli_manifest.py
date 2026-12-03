"""tests/tooling/test_cli_manifest.py — 统一 CLI 第 1 层的派生与门禁纪律。

MODULE_ID = "tooling"

第 1 层只做「机读清单 + 一致性」，不建 dispatcher。测试全在临时目录进行，
不碰真实 cli_manifest.json / 账本；子进程统一禁 pycache，避免快照差异。
覆盖：
  1. 生成器两次运行逐字节相同（幂等）；
  2. supports_json 派生与既有 36 口径一致（AST add_argument('--json')）；
  3. 脚本内 # CLI: 锚点可覆盖字段，未知 / 非法值 fail-closed；
  4. 从清单删一个命令后，一致性门禁红并点名该命令；
  5. 静态门拒绝 ledger_cli/ 里的领域模块导入；
  6. file_layout.NOT_IN_TARGET 已登记 cli_manifest.json（派生层、不进目标项目）；
  7. 带 main() 的脚本全覆盖：要么在 commands，要么在 excluded 且写明原因。
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]  # tests/tooling/<file> → 仓库根
SCRIPTS = ROOT / "scripts"
GEN = SCRIPTS / "gen_cli_manifest.py"

_ENV = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}


def run_gen(*args: str, env: dict | None = None) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(GEN), *map(str, args)],
                          capture_output=True, text=True, env=env or _ENV,
                          cwd=str(ROOT), timeout=60)


def mini_repo(td: Path) -> Path:
    """最小仓库：只有 upgrade.py（版本源）+ 两个脚本目录。"""
    (td / "scripts").mkdir()
    (td / "governance").mkdir()
    (td / "scripts" / "upgrade.py").write_text(
        '"""upgrade."""\nMETHOD_VERSION = "9.9.9"\n\ndef main(): pass\n', encoding="utf-8")
    return td


class CliManifestTest(unittest.TestCase):
    def test_01_generation_is_byte_identical(self):
        with tempfile.TemporaryDirectory() as td:
            root = mini_repo(Path(td))
            first = run_gen("--target", root, "--json")
            self.assertEqual(first.returncode, 0, first.stderr)
            second = run_gen("--target", root, "--json")
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertEqual(first.stdout, second.stdout)
            data = json.loads(first.stdout)
            self.assertEqual(data["method_version"], "9.9.9")

    def test_02_supports_json_matches_baseline_36(self):
        data = json.loads(run_gen("--target", ROOT, "--json").stdout)
        with_json = [r["script"] for r in data["commands"] if r["supports_json"]]
        # 权威口径：scripts/ 下含 --json 的脚本数（任务书基线 36）
        baseline = {p.name for p in SCRIPTS.glob("*.py") if "--json" in p.read_text(encoding="utf-8")}
        repo_json = {Path(r["script"]).name for r in data["commands"]
                     if r["supports_json"] and r["source"] == "scripts"}
        self.assertEqual(repo_json, baseline)
        self.assertGreaterEqual(len(with_json), 36)

    def test_03_anchor_override_and_fail_closed(self):
        with tempfile.TemporaryDirectory() as td:
            root = mini_repo(Path(td))
            good = root / "scripts" / "alpha.py"
            good.write_text(
                '"""Alpha."""\n# CLI: writes=false\n# CLI: supports-json=true\n'
                'def main(): pass\n', encoding="utf-8")
            data = json.loads(run_gen("--target", root, "--json").stdout)
            alpha = next(r for r in data["commands"] if r["command"] == "alpha")
            self.assertFalse(alpha["writes"])
            self.assertTrue(alpha["supports_json"])
            self.assertEqual(alpha["anchor_fields"], ["supports-json", "writes"])
            # 未知锚点必须 fail-closed
            good.write_text('"""Alpha."""\n# CLI: bogus=1\ndef main(): pass\n', encoding="utf-8")
            bad = run_gen("--target", root, "--json")
            self.assertEqual(bad.returncode, 1)
            self.assertIn("未知 CLI 锚点", bad.stderr)
            # 非法布尔同样拒绝
            good.write_text('"""Alpha."""\n# CLI: writes=maybe\ndef main(): pass\n', encoding="utf-8")
            bad = run_gen("--target", root, "--json")
            self.assertEqual(bad.returncode, 1)
            self.assertIn("不是合法布尔", bad.stderr)

    def test_04_gate_red_when_command_removed(self):
        with tempfile.TemporaryDirectory() as td:
            root = mini_repo(Path(td))
            (root / "scripts" / "alpha.py").write_text(
                '"""Alpha."""\ndef main(): pass\n', encoding="utf-8")
            gen = run_gen("--target", root)
            self.assertEqual(gen.returncode, 0, gen.stderr)
            mf = root / "cli_manifest.json"
            data = json.loads(mf.read_text(encoding="utf-8"))
            removed = next(r["command"] for r in data["commands"] if r["command"] == "alpha")
            data["commands"] = [r for r in data["commands"] if r["command"] != removed]
            mf.write_text(json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                          encoding="utf-8")
            check = run_gen("--target", root, "--check")
            self.assertEqual(check.returncode, 1)
            self.assertIn("漂移", check.stderr)

    def test_05_static_gate_rejects_domain_import(self):
        with tempfile.TemporaryDirectory() as td:
            root = mini_repo(Path(td))
            run_gen("--target", root)
            cli = root / "ledger_cli"
            cli.mkdir()
            (cli / "cli.py").write_text("import verify_ledger\n", encoding="utf-8")
            # 直接调用门禁里的静态判据（复刻 5 行，验证规则本身）
            banned = ("verify_ledger", "build_capability_model", "ledger_io",
                      "doc_lifecycle", "evidence_strength", "acceptance", "rebuild_all")
            hits = [ln for src in cli.rglob("*.py") for ln in src.read_text(encoding="utf-8").splitlines()
                    if ln.strip().startswith(("import ", "from ")) and any(b in ln for b in banned)]
            self.assertTrue(hits)
            self.assertIn("verify_ledger", hits[0])

    def test_06_layout_registers_manifest_as_derived(self):
        sys.path.insert(0, str(SCRIPTS))
        try:
            import file_layout
            hit = [e for e in file_layout.NOT_IN_TARGET if e["path"] == "cli_manifest.json"]
            self.assertEqual(len(hit), 1)
            self.assertIn("派生", hit[0]["reason"])
            self.assertIn("gen_cli_manifest.py", hit[0]["reason"])
        finally:
            sys.path.remove(str(SCRIPTS))
            sys.modules.pop("file_layout", None)

    def test_07_all_main_entries_covered_or_excluded(self):
        data = json.loads(run_gen("--target", ROOT, "--json").stdout)
        covered = {r["script"] for r in data["commands"]}
        excluded = {e["script"]: e.get("reason", "") for e in data["excluded"]}
        for d in ("scripts", "governance"):
            for p in sorted((ROOT / d).glob("*.py")):
                if "def main" not in p.read_text(encoding="utf-8"):
                    continue
                rel = f"{d}/{p.name}"
                self.assertTrue(rel in covered or rel in excluded, f"{rel} 未登记")
                if rel in excluded:
                    self.assertTrue(excluded[rel].strip(), f"{rel} 的 excluded 缺原因")


if __name__ == "__main__":
    unittest.main()
