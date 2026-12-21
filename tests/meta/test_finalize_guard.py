"""原子收尾回归：CLI 双派生链接线 + 版本锚守卫判据。

每条用例对应 feedback/observations.jsonl 里一条真实观察（triage=regression）：
- OBS-1e03fc930c3f：finalize 不覆盖 cli_manifest / CLI_GUIDE → 升版后判红；
- OBS-2ae54522193e：S3 跳过判据不看版本 → 报告 method_version 陈旧判红。

边界：只锁「接线 + 判据」，不跑全链产证（8 分钟）也不写真实账本。
静态断言抽 finalize.sh 文本；行为断言用临时报告复演守卫的 Python 判据。
红→绿可重放：删除任一步骤或改坏判据，本文件即红。
"""
from __future__ import annotations
MODULE_ID = "meta"

import json
import re
import subprocess
import sys
import tempfile
import shutil
import unittest
from pathlib import Path

from _base import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
from acceptance import constants  # noqa: E402


FINALIZE = ROOT / "scripts" / "finalize.sh"


class FinalizeDoubleDerivationTest(unittest.TestCase):
    """OBS-1e03fc930c3f：四链归零接线与顺序必须完整。"""

    @classmethod
    def setUpClass(cls):
        cls.text = FINALIZE.read_text(encoding="utf-8")

    def test_cli_manifest_recompute_and_check_wired(self):
        """清单必须有重算与 --check 两步，缺一即回归。"""
        self.assertIn("gen_cli_manifest.py --target .", self.text)
        self.assertIn("gen_cli_manifest.py --check --target .", self.text)

    def test_cli_guide_recompute_and_check_wired(self):
        """指南必须有重算与 --check 两步，缺一即回归。"""
        self.assertIn("gen_cli_guide.py --target .", self.text)
        self.assertIn("gen_cli_guide.py --target . --check", self.text)

    def test_all_four_checks_before_git_add(self):
        """四条 --check 必须全部排在 git add -A 之前（任一步非 0 即不暂存）。"""
        # 定位实际执行行，不用裸 "git add -A"——头部注释里也出现了同样的字串。
        add_at = self.text.index("step '14/14 git add -A'")
        for needle in (
            "rebuild_docs.py --target . --check",
            "rebuild_all.py --target . --check",
            "gen_cli_manifest.py --check --target .",
            "gen_cli_guide.py --target . --check",
        ):
            with self.subTest(needle=needle):
                self.assertLess(self.text.index(needle), add_at,
                                f"{needle} 必须排在 git add -A 之前")

    def test_overlays_are_regenerated_after_the_chain_is_accepted(self):
        """3p：施工链回填之后、产证之前须有一步显式重生执行覆盖层。

        只能断言接线：3o2 的 capacity 目前顺带重写覆盖层，拿掉 3p 产物逐字节
        不变；但那是 capacity 的副作用，不该是收口顺序唯一的依靠。
        """
        accept_at = self.text.index("step '3o/14")
        evidence_at = self.text.index("step '4/14")
        self.assertRegex(
            self.text[accept_at:evidence_at],
            r"(?m)^step '[^']*' \\\n\s*python3 scripts/system_model\.py execution --apply ")

    def test_docs_prerefresh_before_rebuild_all(self):
        """S2→文檔→看板→S3：改文件後第一次 finalize 就該綠，不靠跑兩次。"""
        s2_at = self.text.index("step '1/14 治理骨架自舉")
        docs_at = self.text.index("step '2/14 rebuild_docs 預刷新")
        board_at = self.text.index("step '3/14 看板預刷新")
        evidence_at = self.text.index("step '4/14 rebuild_all 全链产证'")
        self.assertLess(s2_at, docs_at)
        self.assertLess(docs_at, board_at)
        self.assertLess(board_at, evidence_at)
        self.assertIn("rebuild_docs.py --target . --with-blueprint --force",
                      self.text[docs_at:board_at])
        self.assertIn("test_modules.py --emit-md verification/generated/TEST_MODULES.md",
                      self.text[docs_at:board_at])
        self.assertIn("file_layout.py --emit-md verification/generated/FILE_LAYOUT.md",
                      self.text[docs_at:board_at])

    def test_pending_ref_is_temporary(self):
        """提交前暫借 pending ref，不會留下假 tag；CI clone 仍認真 tag。"""
        self.assertIn("refs/pending-release/", self.text)
        self.assertIn("cleanup_pending", self.text)
        self.assertLess(self.text.index("git update-ref \"$PENDING_REF\" HEAD"),
                        self.text.index("step '14/14 git add -A'"))

    def test_envelope_sync_is_after_evidence_and_before_checks(self):
        """描述檔必須與報告同代重算，且排在四條 --check 之前。"""
        evidence_at = self.text.index("step '4/14 rebuild_all 全链产证'")
        sync_at = self.text.index("step '5/14 artifact_envelope 描述檔同步")
        check_at = self.text.index("rebuild_docs.py --target . --check")
        self.assertLess(evidence_at, sync_at)
        self.assertLess(sync_at, check_at)
        self.assertIn("artifact_envelope.py sync --apply --approved-by", self.text)

    def test_coverage_map_is_recomputed_in_finalize(self):
        """R13 覆蓋圖必須在 commit 前重算，不能靠人手動跑。"""
        self.assertIn("step '5b/14 覆蓋圖重算", self.text)
        sync_at = self.text.index("step '5/14 artifact_envelope 描述檔同步")
        cov_at = self.text.index("step '5b/14 覆蓋圖重算")
        add_at = self.text.index("step '14/14 git add -A'")
        self.assertLess(sync_at, cov_at)
        self.assertLess(cov_at, add_at)
        self.assertIn("coverage_map.py --apply", self.text)

    def test_model_binding_precedes_evidence_and_execution(self):
        """charter 改動後先修 goal_ref／view drift，再產證與執行覆蓋層。"""
        self.assertIn("step '3d/14 charter digest 綁定", self.text)
        self.assertIn("step '3e/14 視圖重生", self.text)
        bind_at = self.text.index("step '3d/14 charter digest 綁定")
        evidence_at = self.text.index("step '4/14 rebuild_all 全链产证")
        overlay_at = self.text.index("step '5f/14 執行槽位與覆蓋層")
        self.assertLess(bind_at, evidence_at)
        self.assertLess(evidence_at, overlay_at)
        self.assertIn("system_model.py bind --apply --approved-by", self.text[bind_at:evidence_at])
        self.assertIn("system_model.py views --apply --approved-by", self.text[bind_at:evidence_at])
        self.assertIn("step '3n/14 施工鏈重 bind", self.text[bind_at:evidence_at])
        self.assertIn("step '3o/14 施工鏈人審回填", self.text[bind_at:evidence_at])

    def test_execution_overlays_recomputed_in_finalize(self):
        """執行槽位是宣告、覆蓋層是值；兩者都要在 commit 前同代。"""
        self.assertIn("step '5f/14 執行槽位與覆蓋層", self.text)
        ex_at = self.text.index("step '5f/14 執行槽位與覆蓋層")
        prod_at = self.text.index("step '5a/14 六產物投影重算")
        self.assertLess(ex_at, prod_at)
        self.assertIn("system_model.py execution --apply --approved-by", self.text)

    def test_m5_status_is_computed_before_product_views(self):
        """M5 狀態必須在產品投影前計算，且保持 shadow。"""
        self.assertIn("step '5d/14 M5 產物狀態計算", self.text)
        status_at = self.text.index("step '5d/14 M5 產物狀態計算")
        prod_at = self.text.index("step '5a/14 六產物投影重算")
        self.assertLess(status_at, prod_at)
        self.assertIn("artifact_envelope.py status --apply --approved-by", self.text)

    def test_capacity_binding_before_coverage_and_edges(self):
        """容量宣告必須在覆蓋圖／治理邊前綁定，且不能假造數值。"""
        self.assertIn("step '5a2/14 容量資料綁定", self.text)
        prod_at = self.text.index("step '5a/14 六產物投影重算")
        cap_at = self.text.index("step '5a2/14 容量資料綁定")
        cov_at = self.text.index("step '5b/14 覆蓋圖重算")
        self.assertLess(prod_at, cap_at)
        self.assertLess(cap_at, cov_at)
        self.assertIn("system_model.py capacity --apply --approved-by", self.text)

    def test_product_views_recomputed_before_edges(self):
        """六產物必須先投影，governance_edges 才會把它們標為 present。"""
        self.assertIn("step '5a/14 六產物投影重算", self.text)
        prod_at = self.text.index("step '5a/14 六產物投影重算")
        edges_at = self.text.index("step '5c/14 治理邊重算")
        self.assertLess(prod_at, edges_at)
        self.assertIn("system_model.py products --apply --approved-by", self.text)

    def test_governance_edges_recomputed_in_finalize(self):
        """R1–R13／產物邊必須在 commit 前重算，不能靠手動。"""
        self.assertIn("step '5c/14 治理邊重算", self.text)
        cov_at = self.text.index("step '5b/14 覆蓋圖重算")
        edges_at = self.text.index("step '5c/14 治理邊重算")
        add_at = self.text.index("step '14/14 git add -A'")
        self.assertLess(cov_at, edges_at)
        self.assertLess(edges_at, add_at)
        self.assertIn("system_model.py edges --apply --approved-by", self.text)

    def test_cli_prerefresh_before_rebuild_all(self):
        """guide_groups／manifest 改動後，S3 必須看到同代 CLI 產物。"""
        pre_at = self.text.index("step '3c/14 CLI 清單／指南預刷新")
        evidence_at = self.text.index("step '4/14 rebuild_all 全链产证'")
        self.assertLess(pre_at, evidence_at)
        self.assertIn("gen_cli_manifest.py --target .", self.text[pre_at:evidence_at])
        self.assertIn("gen_cli_guide.py --target .", self.text[pre_at:evidence_at])

    def test_cli_recompute_after_rebuild_all(self):
        """清单/指南依赖 METHOD_VERSION 与治理副本，必须排在 rebuild_all 产证之后。"""
        evidence_at = self.text.index("step '4/14 rebuild_all 全链产证'")
        manifest_at = self.text.index("step '8/14 gen_cli_manifest CLI 清单重算'")
        guide_at = self.text.index("step '9/14 gen_cli_guide CLI 指南重算'")
        self.assertLess(evidence_at, manifest_at)
        self.assertLess(manifest_at, guide_at)

    def test_all_steps_declared(self):
        """步骤标签 1/14..14/14 齐全，防止删步后编号仍停在旧值。"""
        for i in range(1, 15):
            with self.subTest(step=i):
                self.assertIn(f"'{i}/14 ", self.text)


class VersionAnchorGuardTest(unittest.TestCase):
    """OBS-2ae54522193e：版本锚守卫判据必须同代跳过、落后触发。"""

    # 与 finalize.sh 1b 内联 Python 完全同构，只是把 report 路径改成入参。
    GUARD = """
import json, sys
from pathlib import Path
report = Path(sys.argv[1])
want = sys.argv[2]
got = json.loads(report.read_text(encoding='utf-8')).get('method_version') if report.exists() else None
if got == want:
    sys.exit(0)
sys.exit(1)
"""

    def _guard_rc(self, got):
        with tempfile.TemporaryDirectory() as td:
            report = Path(td) / "test_report.json"
            if got is not None:
                report.write_text(json.dumps({"method_version": got}),
                                  encoding="utf-8")
            else:
                missing = Path(td) / "missing.json"
                report = missing
            return subprocess.run([sys.executable, "-c", self.GUARD,
                                   str(report), constants()["version"]],
                                  capture_output=True, text=True).returncode

    def test_same_version_skips(self):
        """报告与权威同代 → 守卫 exit 0，不触发强制 S3。"""
        self.assertEqual(self._guard_rc(constants()["version"]), 0)

    def test_stale_version_triggers(self):
        """报告落后 → 守卫 exit 1，finalize 的 if ! 分支强制 S3。"""
        self.assertEqual(self._guard_rc("0.0.0-stale"), 1)

    def test_missing_report_triggers(self):
        """报告缺失也视为落后，fail-closed 触发强制产证。"""
        self.assertEqual(self._guard_rc(None), 1)

    def test_guard_wired_to_force_s3(self):
        """守卫触发分支必须真的调用 --stages S3 --force，不能只打印。"""
        text = FINALIZE.read_text(encoding="utf-8")
        guard_at = text.index("1b 版本锚守卫")
        force_at = text.index("--stages S3 --force")
        self.assertLess(guard_at, force_at)
        self.assertIn("if ! python3 - <<'PY'", text)


class ApproverRequiredTest(unittest.TestCase):
    """批准人沒有預設值：不帶就回 2，什麼都不寫。"""

    def test_missing_or_blank_approver_exits_2_without_writing(self):
        for args in ((), ("",), ("  ",)):
            with self.subTest(args=args), tempfile.TemporaryDirectory() as td:
                repo = Path(td)
                (repo / "scripts").mkdir()
                for name in ("finalize.sh", "select_python.sh"):
                    shutil.copy2(ROOT / "scripts" / name, repo / "scripts" / name)
                subprocess.run(["git", "init", "-q", str(repo)], check=True)
                before = sorted(p.as_posix() for p in repo.rglob("*"))
                res = subprocess.run(["bash", str(repo / "scripts" / "finalize.sh"), *args],
                                     capture_output=True, text=True, timeout=120)
                self.assertEqual(res.returncode, 2, res.stdout + res.stderr)
                self.assertIn("批准人", res.stderr)
                self.assertEqual(sorted(p.as_posix() for p in repo.rglob("*")), before)


if __name__ == "__main__":
    unittest.main()
