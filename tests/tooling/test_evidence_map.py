"""证据图的契约测试（含负向探针）。

归属模块：tooling。随全量门禁的 stage_tests 一同运行。

这一页要证明的事：**判定不在这里重造，且红灯必须暴露待办缺口**。所以锁死：

1. 判定来自 evidence_strength.evaluate，缺一个都不行；
2. 红灯没进工作项/队列时，必须标「未进待办」并报 unplanned_codes；
3. 健康档与判定一一对应，配色复用证据四态色板；
4. 图不自动写账本——它只是指出问题，人批准后才能建工作项。
"""
from __future__ import annotations
MODULE_ID = "tooling"

import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from blueprint.evidence_map import (  # noqa: E402
    CHECKS,
    HEALTH_OF,
    SCHEMA,
    EvidenceMapError,
    build_evidence_map,
    check_evidence_map,
    to_plan,
)
from blueprint.render_evidence_map import render_evidence_map  # noqa: E402

LEDGER = json.loads((REPO_ROOT / "governance" / "DECISION_LEDGER.json").read_text(
    encoding="utf-8"))
REGISTRY = json.loads((REPO_ROOT / "governance" / "registry.json").read_text(
    encoding="utf-8"))


def _build(**overrides) -> dict:
    args = {"root": REPO_ROOT, "registry": REGISTRY, "ledger": LEDGER,
            "sources": {"governance/registry.json": "d" * 64}}
    args.update(overrides)
    return build_evidence_map(**args)


class EvidenceMapModelTest(unittest.TestCase):
    """数据模型：判定来自探针，红灯暴露待办缺口。"""

    def test_schema_and_shape(self):
        m = _build()
        self.assertEqual(m["schema"], SCHEMA)
        self.assertEqual(m["root"], ".")
        self.assertTrue(m["rows"])

    def test_verdicts_come_from_probe_not_reimplemented(self):
        """每条 verdict 都来自 evidence_strength，图不自己判。"""
        sys.path.insert(0, str(REPO_ROOT / "scripts"))
        from evidence_strength import evaluate as probe
        raw = {r["code"]: r["verdict"] for r in probe(REPO_ROOT, REGISTRY)}
        for row in _build()["rows"]:
            self.assertEqual(row["verdict"], raw[row["code"]])

    def test_real_repo_has_three_failing_green_lights(self):
        """真实仓事实：三个 L5 能力点证据不独特。"""
        fails = [r for r in _build()["rows"] if r["verdict"] == "fail"]
        self.assertEqual(len(fails), 3)
        self.assertEqual(
            {r["code"] for r in fails},
            {"METHOD.GOV.BOARD.11", "METHOD.GOV.VISUAL.12",
             "METHOD.GOV.WORKBENCH.13"})
        for r in fails:
            self.assertEqual(r["level"], "L5")

    def test_failures_are_unplanned_and_reported(self):
        """关键：三个红灯没有工作项/队列，必须报为迭代入口。"""
        m = _build()
        self.assertEqual(m["summary"]["unplanned_failures"], 3)
        self.assertEqual(len(m["summary"]["unplanned_codes"]), 3)
        for row in m["rows"]:
            if row["verdict"] == "fail":
                self.assertFalse(row["in_plan"])
                self.assertIn("未进待办", row["next_action"])

    def test_three_checks_in_fixed_order(self):
        ids = [c[0] for c in CHECKS]
        self.assertEqual(ids, ["s1", "s2", "s3"])
        for row in _build()["rows"]:
            self.assertEqual([c["id"] for c in row["checks"]], ids)

    def test_health_matches_verdict(self):
        for row in _build()["rows"]:
            self.assertEqual(row["health"], HEALTH_OF[row["verdict"]][0])

    def test_sorted_by_health(self):
        order = {"attention": 0, "idle": 1, "solid": 2}
        ranks = [order[r["health"]] for r in _build()["rows"]]
        self.assertEqual(ranks, sorted(ranks))
        self.assertEqual(_build()["rows"][0]["health"], "attention")

    def test_work_item_linked_when_present(self):
        """待办确实接上时会显示（不是永远报未进待办）。"""
        ledger = copy.deepcopy(LEDGER)
        ledger["work_items"].append({
            "id": "W-TEST", "scope": "METHOD.GOV.BOARD.11",
            "status": "open", "severity": "high", "title": "拆分共用证据",
        })
        row = next(r for r in _build(ledger=ledger)["rows"]
                   if r["code"] == "METHOD.GOV.BOARD.11")
        self.assertTrue(row["in_plan"])
        self.assertEqual(row["work_items"][0]["id"], "W-TEST")
        self.assertIn("已在待办", row["next_action"])

    def test_digest_stable_and_changes_with_facts(self):
        self.assertEqual(_build()["digest"], _build()["digest"])
        ledger = copy.deepcopy(LEDGER)
        ledger["work_items"].append({
            "id": "W-TEST", "scope": "METHOD.GOV.VISUAL.12",
            "status": "open", "severity": "high", "title": "拆分",
        })
        self.assertNotEqual(_build()["digest"], _build(ledger=ledger)["digest"])

    def test_model_passes_own_check(self):
        self.assertEqual(check_evidence_map(_build()), [])


class EvidenceMapFalseGreenTest(unittest.TestCase):
    """**假绿/假红检测**：输入不自洽必须报错。"""

    def test_inconsistent_ledger_cap_codes_raise(self):
        ledger = copy.deepcopy(LEDGER)
        model = ledger["capability_model"]
        for project in model["projects"]:
            for module in project.get("modules") or []:
                for cap in module.get("caps") or []:
                    if isinstance(cap, dict) and cap.get("code") == "METHOD.GOV.BOARD.11":
                        cap["code"] = "METHOD.GOV.GHOST.99"
        with self.assertRaises(EvidenceMapError):
            _build(ledger=ledger)

    def test_check_catches_tampered_health(self):
        m = _build()
        m["rows"][0]["health"] = "solid"
        problems = check_evidence_map(m)
        self.assertTrue(any("健康档" in p or "摘要" in p for p in problems))

    def test_check_catches_missing_check(self):
        m = _build()
        m["rows"][0]["checks"] = m["rows"][0]["checks"][:2]
        self.assertTrue(any("判据不齐" in p for p in check_evidence_map(m)))

    def test_image_does_not_write_ledger(self):
        """出图前后账本逐字节相同——图只读，不替人建工作项。"""
        before = (REPO_ROOT / "governance" / "DECISION_LEDGER.json").read_bytes()
        _build()
        render_evidence_map(_build())
        after = (REPO_ROOT / "governance" / "DECISION_LEDGER.json").read_bytes()
        self.assertEqual(before, after)


class EvidenceMapRenderTest(unittest.TestCase):
    """HTML：单文件、红卡在前、待办缺口明示。"""

    def setUp(self):
        self.model = _build()
        self.html = render_evidence_map(self.model)

    def test_single_file_no_external_resource(self):
        self.assertNotIn("<script src=", self.html)
        self.assertNotIn("<link rel=\"stylesheet\"", self.html)
        self.assertNotIn("http://", self.html)
        self.assertNotIn("https://", self.html)

    def test_iteration_entry_explained(self):
        self.assertIn("迭代入口", self.html)
        self.assertIn("未进待办", self.html)
        self.assertIn("METHOD.GOV.BOARD.11", self.html)
        self.assertIn("人批准", self.html)

    def test_red_cards_first(self):
        self.assertLess(self.html.index("lv-attention"), self.html.index("lv-solid"))
        self.assertIn('class="hcard lv-idle hidden"', self.html)

    def test_three_checks_rendered(self):
        for title in ("证据独特", "载体行使", "断言归属"):
            self.assertIn(title, self.html)

    def test_focus_drill_present(self):
        self.assertIn("focusCard(", self.html)
        self.assertIn("closeFocus(", self.html)
        self.assertEqual(self.html.count('class="focus-doc hidden"'),
                         len(self.model["rows"]))

    def test_level_not_doubled(self):
        self.assertNotIn("LL5", self.html)

    def test_footer_has_digest(self):
        self.assertIn("模型摘要（sha256）", self.html)
        self.assertIn(self.model["digest"], self.html)

    def test_no_absolute_path_leaked(self):
        self.assertNotIn(str(REPO_ROOT), self.html)

    def test_render_deterministic(self):
        self.assertEqual(render_evidence_map(_build()), self.html)


class EvidenceMapIterationTest(unittest.TestCase):
    """迭代闭环：红灯 → 工作项方案 → planner 预演，图不写账本。"""

    def test_to_plan_emits_planner_schema(self):
        from planner.plan import SCHEMA as PLAN_SCHEMA, TODO_CONFIRM_OWNER
        plan = to_plan(_build())
        self.assertEqual(plan["schema"], PLAN_SCHEMA)
        self.assertTrue(plan["matched"])
        self.assertEqual(len(plan["targets"]), 3)
        for target in plan["targets"]:
            self.assertEqual(target["todos"][0]["kind"], TODO_CONFIRM_OWNER)
            self.assertIn("证据图判红", target["todos"][0]["detail"])

    def test_to_plan_only_unplanned_failures(self):
        """已进待办的红灯不再重复出方案（幂等）。"""
        ledger = copy.deepcopy(LEDGER)
        ledger["work_items"].append({
            "id": "W-TEST", "scope": "METHOD.GOV.BOARD.11",
            "status": "open", "severity": "high", "title": "拆分",
        })
        plan = to_plan(_build(ledger=ledger))
        codes = [t["code"] for t in plan["targets"]]
        self.assertEqual(len(codes), 2)
        self.assertNotIn("METHOD.GOV.BOARD.11", codes)

    def test_to_plan_carries_source_digest(self):
        m = _build()
        plan = to_plan(m)
        self.assertEqual(plan["source"]["evidence_map_digest"], m["digest"])

    def test_plan_dry_runs_into_work_items(self):
        """方案能被既有 planner work-items 预演，且不写账本。"""
        import tempfile as _tf
        from scripts.work_item import plan_work_items
        plan = to_plan(_build())
        report = plan_work_items(LEDGER, plan)
        self.assertEqual(report["created_count"], 3)
        self.assertEqual(report["rejected_count"], 0)

    def test_plan_generation_does_not_touch_ledger(self):
        before = (REPO_ROOT / "governance" / "DECISION_LEDGER.json").read_bytes()
        to_plan(_build())
        after = (REPO_ROOT / "governance" / "DECISION_LEDGER.json").read_bytes()
        self.assertEqual(before, after)


class EvidenceMapCliTest(unittest.TestCase):
    """CLI 层：登记在确认门名单。"""

    def _run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "blueprint.cli", *args],
            cwd=str(REPO_ROOT), capture_output=True, text=True)

    def test_registered_in_gated_commands(self):
        from blueprint.cli import GATED_COMMANDS
        self.assertIn("evidence-map", GATED_COMMANDS)

    def test_cli_renders_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.html"
            proc = self._run("evidence-map", "--root", str(REPO_ROOT),
                             "--ledger", str(REPO_ROOT / "governance" / "DECISION_LEDGER.json"),
                             "--out", str(out))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(out.is_file())
            self.assertIn("哪个绿灯名不副实", out.read_text(encoding="utf-8"))

    def test_cli_json_outputs_model(self):
        proc = self._run("evidence-map", "--root", str(REPO_ROOT),
                         "--ledger", str(REPO_ROOT / "governance" / "DECISION_LEDGER.json"),
                         "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["schema"], SCHEMA)
        self.assertEqual(payload["summary"]["unplanned_failures"], 3)

    def test_cli_plan_outputs_planner_schema(self):
        from planner.plan import SCHEMA as PLAN_SCHEMA
        proc = self._run("evidence-map", "--root", str(REPO_ROOT),
                         "--ledger", str(REPO_ROOT / "governance" / "DECISION_LEDGER.json"),
                         "--plan")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["schema"], PLAN_SCHEMA)
        self.assertEqual(len(payload["targets"]), 3)


if __name__ == "__main__":
    unittest.main()
