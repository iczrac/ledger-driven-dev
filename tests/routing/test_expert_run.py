"""expert-run 编排器契约：零判定权、命令分类、批准包、fail-closed、可复算、零执行。"""
MODULE_ID = "routing"
import json
import unittest
from pathlib import Path

from _base import ROOT
import route_expert as route
import expert_run as er

REAL_TARGET = ROOT


class ClassifyCommandTest(unittest.TestCase):
    def test_approval_tokens_win(self):
        # 即使含只读标志，写授权动作优先判 approval（fail-closed）。
        for cmd in (
            "python3 scripts/upgrade.py --target P apply --approved-by 张三",
            "python3 scripts/lifecycle.py --target P unfreeze --approved-by 张三",
            "python3 scripts/agent_gateway.py register --agent x --apply",
        ):
            self.assertEqual(er.classify_command(cmd)["class"], "approval", cmd)

    def test_write_commands_without_readonly_flag_are_approval(self):
        for cmd in (
            "python3 scripts/init_project.py --target P --code X --name Y",
            "python3 scripts/discover_project.py --target P",
            "python3 scripts/rebuild_docs.py --target P",
        ):
            self.assertEqual(er.classify_command(cmd)["class"], "approval", cmd)

    def test_readonly_commands(self):
        for cmd in (
            "bash scripts/check.sh",
            "cd P && python3 governance/verify_ledger.py --root . --strict --json",
            "python3 scripts/file_layout.py --diff --target P --strict",
            "python3 scripts/scenario_guard.py --target P --json",
            "python3 scripts/route_expert.py --target P --check-assets --json",
        ):
            self.assertEqual(er.classify_command(cmd)["class"], "readonly", cmd)

    def test_unknown_command_is_manual(self):
        self.assertEqual(er.classify_command("echo hi && curl evil")["class"], "manual")

    def test_dry_run_init_project_is_readonly(self):
        self.assertEqual(
            er.classify_command("python3 scripts/discover_project.py --target P --dry-run")["class"],
            "readonly")


class OrchestrateTest(unittest.TestCase):
    def test_ready_intent_produces_chain(self):
        out = er.run(REAL_TARGET, "校验账本不变量")
        self.assertEqual(out["verdict"], "ready")
        self.assertEqual(out["schema"], er.SCHEMA)
        self.assertEqual(out["mode"], "dry-run")
        self.assertGreaterEqual(len(out["chain"]), 2)
        for i, s in enumerate(out["chain"]):
            self.assertEqual(s["index"], i)
            self.assertIn("contract", s)
            self.assertIn("expert_md", s["contract"])
            self.assertTrue((ROOT / s["contract"]["expert_md"]).is_file())

    def test_chain_matches_route_handoff(self):
        intent = "校验账本不变量"
        out = er.run(REAL_TARGET, intent)
        expected = route.build(REAL_TARGET, intent, "auto", str(REAL_TARGET))[
            "route"]["handoff"]["chain"]
        self.assertEqual([s["expert"] for s in out["chain"]], expected)

    def test_target_display_transmitted_to_commands(self):
        out = er.run(REAL_TARGET, "升级治理骨架")
        # 方法仓自检命令天然不带 target（check.sh / *_assets.py --check / test_modules --check）。
        # 其余面向目标的命令必须携带真实 target，而不是硬编码占位符。
        SELF_CHECK = ("check.sh", "method_assets.py --check",
                      "asset_bundle.py --check", "test_modules.py --check")
        all_cmds = [c["command"] for s in out["chain"] for c in s["commands"]]
        target_cmds = [c for c in all_cmds
                       if not any(marker in c for marker in SELF_CHECK)]
        self.assertTrue(target_cmds)
        self.assertTrue(all(str(REAL_TARGET) in c for c in target_cmds),
                        "有面向目标的命令未携带真实 target")

    def test_hardcoded_placeholder_absent(self):
        out = er.run(REAL_TARGET, "升级治理骨架")
        all_cmds = [c["command"] for s in out["chain"] for c in s["commands"]]
        # 绝不应残留 commands_for 的占位符 "target P"（真实 target 已透传）。
        for c in all_cmds:
            self.assertNotIn("--target P ", c)

    def test_approval_bundle_aggregates_write_commands(self):
        # 直接展开含写入动作的专家，验证分类→批准包的聚合，不依赖路由可达性。
        step = er._step(0, "platform-steward", ["platform-steward"], str(REAL_TARGET))
        self.assertGreater(step["approval_count"], 0)
        approvals = [c for c in step["commands"] if c["class"] == "approval"]
        self.assertTrue(all("--approved-by" in c["command"] or
                            "--apply" in c["command"] or
                            "register" in c["command"] for c in approvals))
        # 只读命令不得混入批准包。
        self.assertTrue(all(c["class"] != "readonly" for c in approvals))

    def test_fail_closed_on_meta_intent(self):
        out = er.run(REAL_TARGET, "让专家团接管全流程")
        self.assertEqual(out["verdict"], "needs_clarification")
        self.assertEqual(out["chain"], [])
        self.assertEqual(out["approval_bundle"]["count"], 0)
        self.assertTrue(out["halt_reason"])

    def test_deterministic_bytes(self):
        a = json.dumps(er.run(REAL_TARGET, "校验账本不变量"), ensure_ascii=False,
                       sort_keys=True)
        b = json.dumps(er.run(REAL_TARGET, "校验账本不变量"), ensure_ascii=False,
                       sort_keys=True)
        self.assertEqual(a, b)

    def test_no_new_judgement_authority(self):
        # 编排结果的负责人必须等于路由负责人，不允许自行改写。
        intent = "校验账本不变量"
        out = er.run(REAL_TARGET, intent)
        r = route.build(REAL_TARGET, intent, "auto", str(REAL_TARGET))["route"]
        self.assertEqual(out["route"]["expert"], r["expert"])
        self.assertEqual(out["route"]["confidence"], r["confidence"])

    def test_intent_file_only_recorded_as_source(self):
        out = er.run(REAL_TARGET, "校验账本不变量", intent_file="intent.json")
        self.assertEqual(out["restate_source"], "intent.json")


class RenderTest(unittest.TestCase):
    def test_render_ready(self):
        out = er.run(REAL_TARGET, "校验账本不变量")
        text = er.render(out)
        self.assertIn("编排", text)
        self.assertIn("交接", text)
        self.assertIn("批准包", text)

    def test_render_halt(self):
        out = er.run(REAL_TARGET, "让专家团接管全流程")
        text = er.render(out)
        self.assertIn("停止原因", text)


class NewSkillRoutingTest(unittest.TestCase):
    """2026-12-15：新技能封面要真的被路由卡引用，不是只存在於 skills/。"""

    def test_execution_and_lifecycle_linked_in_expert_cards(self):
        self.assertIn("execution", route.EXPERT_CARDS["loop-executor"]["skills"])
        self.assertIn("lifecycle", route.EXPERT_CARDS["release-steward"]["skills"])
        # 既有技能不可被移除（向後相容）
        self.assertIn("test-map", route.EXPERT_CARDS["loop-executor"]["skills"])
        self.assertIn("ledger-verify", route.EXPERT_CARDS["release-steward"]["skills"])

    def test_archive_intent_routes_to_release_steward(self):
        out = route.build(REAL_TARGET, "归档交付", "auto", str(REAL_TARGET))
        self.assertEqual(out["route"]["expert"], "release-steward")
        self.assertEqual(out["route"]["confidence"], "high")
        self.assertTrue(any("archive" in x for x in out["intents"]))

    def test_task_card_intent_routes_to_loop_executor(self):
        out = route.build(REAL_TARGET, "按任务卡开发", "auto", str(REAL_TARGET))
        self.assertEqual(out["route"]["expert"], "loop-executor")
        self.assertTrue(any("code" in x for x in out["intents"]))

    def test_check_assets_still_ok_with_linked_skills(self):
        out = route.check_assets(REAL_TARGET)
        self.assertTrue(out["ok"], out["errors"])
        self.assertEqual(out["skill_count"], 27)

    def test_skill_first_projection_maps_intent_to_real_skills(self):
        cases = {
            "归档交付": "lifecycle",
            "按任务卡开发": "execution",
            "校验账本": "ledger-guard",
        }
        for intent, expected in cases.items():
            out = route.build(REAL_TARGET, intent, "auto", str(REAL_TARGET))
            sf = out["skill_first"]
            self.assertIn(expected, sf["primary_skills"], intent)
            self.assertEqual(sf["expert_alias"], out["route"]["expert"])
            self.assertIn("gateway", sf["role_label"])
            # 既有路由欄位未被取代
            self.assertEqual(out["route"]["expert"],
                             route.build(REAL_TARGET, intent, "auto",
                                         str(REAL_TARGET))["route"]["expert"])

    def test_render_shows_skill_first(self):
        out = route.build(REAL_TARGET, "归档交付", "auto", str(REAL_TARGET))
        text = route.render(out)
        self.assertIn("首選技能：lifecycle", text)
        self.assertIn("路由 → release-steward", text)

    def test_skill_first_marks_low_confidence_as_advisory(self):
        # governed 專案收到 new 意圖：既有路由是 ledger-steward + low confidence
        # （先確認範圍，不覆蓋既有帳本）。技能是建議，不能解讀成裁決。
        out = route.build(REAL_TARGET, "初始化项目", "auto", str(REAL_TARGET))
        sf = out["skill_first"]
        self.assertEqual(out["route"]["confidence"], "low")
        self.assertIs(sf["advisory_only"], True)
        self.assertIn("project-bootstrap", sf["primary_skills"])
        self.assertIn("建議", sf["note"])
        high = route.build(REAL_TARGET, "校验账本", "auto", str(REAL_TARGET))["skill_first"]
        self.assertIs(high["advisory_only"], False)

    def test_skill_first_never_invents_skills(self):
        out = route.build(REAL_TARGET, "今天天气怎么样", "auto", str(REAL_TARGET))
        sf = out["skill_first"]
        for sid in sf["primary_skills"]:
            self.assertTrue((ROOT / "skills" / sid / "SKILL.md").is_file(), sid)

    def test_normal_route_output_omits_per_file_hashes(self):
        # 2026-12-16：正常路由只給摘要，逐檔 sha256 只在 --check-assets 對帳。
        out = route.build(REAL_TARGET, "校验账本", "auto", str(REAL_TARGET))
        assets = out["assets"]
        self.assertNotIn("files", assets)
        for key in ("digest", "asset_count", "expert_count", "skill_count", "status"):
            self.assertIn(key, assets)
        # 決策欄位不受影響
        self.assertEqual(out["route"]["expert"], "evidence-auditor")


if __name__ == "__main__":
    unittest.main()
