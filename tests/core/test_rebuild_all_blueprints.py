"""全链重算 S8「图纸派生」阶段：图也必须被当作派生物管。

归属模块：core。

背景（2026-11-30 实测）：6 张图里 5 张的页脚 digest 与当前模型不符——
账本 tier 回正后图没重生成，用户打开看到旧数字，而 ``--check`` 全绿。
这正是「看着自洽其实撒谎」。S8 的判据是内容相等（digest 出现在 HTML 里），
不认 mtime。本文件锁死：

1. 阶段已注册且顺序正确（S6 之后、S7 之前）；
2. 判据按内容比，篡改图或模型都能判出 needs_run；
3. 出图命令失败 fail-closed，不假装新鲜；
4. 公共参数构造在 evaluate/execute 之间共用，不出现两套口径。
"""
from __future__ import annotations
MODULE_ID = "core"

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import rebuild_all  # noqa: E402
from _base import ROOT as BASE_ROOT  # noqa: E402,F401

S8 = rebuild_all.S8Blueprints
OUTS = rebuild_all.BLUEPRINT_OUTPUTS


class UntrackedTestFileGuardTest(unittest.TestCase):
    """未入庫的測試文件必須先入庫——否則證據分層會悄悄降級。

    2026-12-01 實測：新寫的測試文件產證後 39 秒才提交 → 全鏈跑完 tier
    全是 declared，賬本與「重算」看著一致（重算同樣降級）→ 入口判綠，
    而證據分層已經變差。這是**正確的保守行為**（報告綁定了別人拿不到的
    文件就不該采信），但必須提前說清，否則人只會看到「跑完 tier 全降了」。
    """

    def _ctx_with_untracked(self, tmp: Path):
        """假倉：有一個未跟蹤的測試文件。"""
        (tmp / "tests").mkdir(parents=True, exist_ok=True)
        (tmp / "tests" / "test_new.py").write_text("x = 1\n", encoding="utf-8")

        class Runner:
            def __init__(self):
                self.calls = []

            def run(self, argv, cwd=None, timeout=None):
                argv = [str(a) for a in argv]
                self.calls.append(argv)
                joined = " ".join(argv)
                if "ls-files" in joined and "--others" in joined:
                    return rebuild_all.CommandResult(argv, 0, "tests/test_new.py\n")
                return rebuild_all.CommandResult(argv, 0, "{}")

        class Ctx:
            target = tmp
            runner = Runner()
            report = None
            options = type("O", (), {"check": True})()

        return Ctx()

    def test_untracked_test_file_blocks_with_actionable_message(self):
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            ctx = self._ctx_with_untracked(Path(td))
            result = rebuild_all.S3Evidence().evaluate(ctx)
            self.assertEqual(result["status"], "needs_run")
            self.assertFalse(result["criteria_ok"])
            self.assertIn("tests/test_new.py", result["reason"])
            self.assertIn("先提交", result["reason"])
            self.assertIn("git add", result["evidence"]["fix"])

    def test_tracked_repo_is_not_blocked(self):
        """没有未跟蹤文件时不拦（正常路径不受影响）。"""
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)

            class Runner:
                def run(self, argv, cwd=None, timeout=None):
                    argv = [str(a) for a in argv]
                    joined = " ".join(argv)
                    if "ls-files" in joined and "--others" in joined:
                        return rebuild_all.CommandResult(argv, 0, "")
                    return rebuild_all.CommandResult(argv, 0, "{}")

            class Ctx:
                target = tmp
                runner = Runner()
                report = None
                options = type("O", (), {"check": True})()

            result = rebuild_all.S3Evidence().evaluate(Ctx())
            # 不是「未入库文件」这条理由（报告缺失是另一回事）
            self.assertNotIn("尚未入库", result.get("reason", ""))

    def test_guard_ignores_non_test_untracked_files(self):
        """非測試文件的未跟蹤產物不攔（文檔/圖等隨時會有）。"""
        import tempfile
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            (tmp / "docs").mkdir(parents=True, exist_ok=True)
            (tmp / "docs" / "note.md").write_text("x", encoding="utf-8")

            class Runner:
                def run(self, argv, cwd=None, timeout=None):
                    argv = [str(a) for a in argv]
                    joined = " ".join(argv)
                    if "ls-files" in joined and "--others" in joined:
                        return rebuild_all.CommandResult(argv, 0, "docs/note.md\n")
                    return rebuild_all.CommandResult(argv, 0, "{}")

            class Ctx:
                target = tmp
                runner = Runner()
                report = None
                options = type("O", (), {"check": True})()

            result = rebuild_all.S3Evidence().evaluate(Ctx())
            self.assertNotIn("尚未入库", result.get("reason", ""))


class BlueprintStageContractTest(unittest.TestCase):
    def test_stage_registered_in_right_order(self):
        ids = rebuild_all.STAGE_IDS
        self.assertIn("S8", ids)
        self.assertLess(ids.index("S6"), ids.index("S8"))
        self.assertLess(ids.index("S8"), ids.index("S7"))
        stages = rebuild_all.build_stages()
        self.assertEqual([s.id for s in stages], list(ids))

    def test_estimate_is_registered(self):
        self.assertIn("S8", rebuild_all.STAGE_ESTIMATE_S)

    def test_human_next_covers_s8(self):
        """失败时给人可执行下一步，不是「看原因」。"""
        src = (Path(ROOT) / "scripts" / "rebuild_all.py").read_text(encoding="utf-8")
        self.assertIn('"S8":', src)
        self.assertIn("--stages S8", src)

    def test_all_six_blueprints_registered(self):
        names = [x[0] for x in OUTS]
        self.assertEqual(names, ["module-row", "goal-snapshot", "evidence-map",
                                 "data-flow", "ontology-map", "index"])
        rels = [x[1] for x in OUTS]
        self.assertEqual(len(rels), len(set(rels)))
        for rel in rels:
            self.assertTrue(rel.startswith(("docs/generated/", "verification/generated/")))
            self.assertTrue(rel.endswith(".html"))

    def test_argv_is_shared_and_complete(self):
        """evaluate 与 execute 共用 _argv，且每个命令都有必需输入。"""
        for cmd, _, _ in OUTS:
            argv = S8._argv(cmd)
            self.assertEqual(argv[:4], [sys.executable, "-m", "blueprint.cli", cmd])
            joined = " ".join(argv)
            if cmd in ("module-row", "data-flow", "ontology-map"):
                self.assertIn("verification/generated/BLUEPRINT_GRAPH.json", joined)
            if cmd in ("module-row", "data-flow", "goal-snapshot", "evidence-map", "index"):
                self.assertIn("DECISION_LEDGER.json", joined)

    def test_planned_writes_match_artifacts(self):
        # planned_writes 是实例方法；用未初始化实例直接调用（它不读 self）。
        obj = object.__new__(S8)
        self.assertEqual(obj.planned_writes(None),
                         [rel for _, rel, _ in OUTS])


class BlueprintStageEvaluateTest(unittest.TestCase):
    """用一个最小假仓验证判据：内容相等才算同代。"""

    def setUp(self):
        import tempfile
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)

    def _ctx(self, responses: dict | None = None):
        class Runner:
            def __init__(self, responses):
                self.responses = responses or {}
                self.calls = []
            def run(self, argv, cwd=None, timeout=None):
                argv = [str(a) for a in argv]
                self.calls.append(argv)
                joined = " ".join(argv)
                for key, (rc, out) in self.responses.items():
                    if key in joined:
                        return rebuild_all.CommandResult(argv, rc, out)
                return rebuild_all.CommandResult(argv, 0, "{}")

        class Ctx:
            target = self.root
            tool = staticmethod(lambda rel: self.root / rel
                                if (self.root / rel).is_file() else None)
            runner = Runner(responses)
            report = {}

        # 让 tool() 认出 blueprint/cli.py
        (self.root / "blueprint").mkdir(exist_ok=True)
        (self.root / "blueprint" / "cli.py").write_text("# stub", encoding="utf-8")
        return Ctx()

    def _fresh_ctx(self):
        """六张图都含有自己的模型 digest → 判据全绿。"""
        responses = {}
        for cmd, rel, key in OUTS:
            digest = "d" * 64
            responses[cmd] = (0, json.dumps({key: digest}))
            path = self.root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f"<html>digest {digest}</html>", encoding="utf-8")
        graph = self.root / "verification" / "generated" / "BLUEPRINT_GRAPH.json"
        graph.parent.mkdir(parents=True, exist_ok=True)
        graph.write_text("{}", encoding="utf-8")
        return self._ctx(responses)

    def test_all_fresh_is_skipped(self):
        result = S8().evaluate(self._fresh_ctx())
        self.assertEqual(result["status"], "skipped")
        self.assertTrue(result["criteria_ok"])
        self.assertTrue(result["evidence"]["checks"]["all_blueprints_fresh"])

    def test_tampered_html_is_needs_run(self):
        """图被手改（digest 不在 HTML 里）→ 判需要重算。"""
        ctx = self._fresh_ctx()
        path = ctx.target / OUTS[0][1]
        path.write_text("<html>被手改过</html>", encoding="utf-8")
        result = S8().evaluate(ctx)
        self.assertEqual(result["status"], "needs_run")
        self.assertFalse(result["criteria_ok"])
        self.assertIn(OUTS[0][0], result["reason"])

    def test_command_failure_is_needs_run(self):
        """出图命令失败 → 不假装新鲜，判需要重算并点名命令。"""
        ctx = self._fresh_ctx()
        ctx.runner.responses[OUTS[1][0]] = (1, "[FAIL] 参数错误")
        result = S8().evaluate(ctx)
        self.assertEqual(result["status"], "needs_run")
        self.assertIn(OUTS[1][0], result["reason"])

    def test_missing_graph_artifact_is_needs_run(self):
        """图纸扫描产物缺失 → 判需要重算，不把命令报错当判据。"""
        ctx = self._fresh_ctx()
        (ctx.target / "verification" / "generated" / "BLUEPRINT_GRAPH.json").unlink()
        result = S8().evaluate(ctx)
        self.assertEqual(result["status"], "needs_run")
        self.assertTrue(all(
            x.get("reason") == "图纸扫描产物缺失"
            for x in result["evidence"]["checked"]))

    def test_domain_view_drift_is_needs_run(self):
        """有领域模型且 views --check 失败时，图纸阶段不能报同代。"""
        ctx = self._fresh_ctx()
        domain = ctx.target / "domain"
        domain.mkdir()
        (domain / "DOMAIN_MODEL.json").write_text("{}", encoding="utf-8")
        ctx.runner.responses["views"] = (2, "{\"status\":\"drift\"}")
        result = S8().evaluate(ctx)
        self.assertEqual(result["status"], "needs_run")
        self.assertIn("views", result["reason"])

    def test_without_domain_model_views_are_not_checked(self):
        ctx = self._fresh_ctx()
        S8().evaluate(ctx)
        joined = "\n".join(" ".join(call) for call in ctx.runner.calls)
        self.assertNotIn(" views ", f" {joined} ")
        self.assertNotIn(" rows ", f" {joined} ")

    def test_behavior_sources_drift_is_needs_run(self):
        ctx = self._fresh_ctx()
        (ctx.target / "contracts").mkdir()
        (ctx.target / "behavior").mkdir()
        ctx.runner.responses[" rows "] = (2, "{\"status\":\"invalid\"}")
        result = S8().evaluate(ctx)
        self.assertEqual(result["status"], "needs_run")
        self.assertIn("rows", result["reason"])

    def test_missing_tool_is_na(self):
        ctx = self._ctx()
        (ctx.target / "blueprint" / "cli.py").unlink()
        result = S8().evaluate(ctx)
        self.assertEqual(result["status"], "n/a")
        self.assertTrue(result["criteria_ok"])


if __name__ == "__main__":
    unittest.main()
