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
from unittest.mock import patch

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

#: 历史三条红灯的能力码（2026-12-01 已收口为 pass）。
#: 负向夹具仍用它们合成「红灯未进待办」场景，避免测试依赖仓库现状。
FAIL_CODES = ("METHOD.GOV.BOARD.11", "METHOD.GOV.VISUAL.12",
              "METHOD.GOV.WORKBENCH.13")

_ORIGINAL_EVALUATE = None


def _injected_red_rows() -> list[dict]:
    """基于真实诊断行合成三红灯 + 一个未启用模块，保留证据图闭环的负向证明。

    idle 卡必须自造：真实仓全部能力启用后不再有 idle 行，若靠现状提供，
    渲染层的「默认折叠未启用模块」分支就会随项目推进失去覆盖。
    """
    global _ORIGINAL_EVALUATE
    if _ORIGINAL_EVALUATE is None:
        from evidence_strength import evaluate as probe
        _ORIGINAL_EVALUATE = probe
    rows = copy.deepcopy(_ORIGINAL_EVALUATE(REPO_ROOT, REGISTRY))
    idle_injected = False
    for row in rows:
        if row["code"] in FAIL_CODES:
            row["verdict"] = "fail"
            row["s1"] = row["s2"] = row["s3"] = "fail"
            row["s1_detail"] = "合成红灯：证据撞车"
            row["s2_detail"] = "合成红灯：载体不可核对"
            row["s3_detail"] = "合成红灯：断言错领"
        elif not idle_injected:
            row["verdict"] = "na"
            row["s1"] = row["s2"] = row["s3"] = "na"
            row["s1_detail"] = "合成未启用：判据未触发"
            row["s2_detail"] = "合成未启用：判据未触发"
            row["s3_detail"] = "合成未启用：判据未触发"
            idle_injected = True
    return rows


def _ledger_without_red_tracking() -> dict:
    """基线账本：红灯**没有**工作项。

    为什么不用真实账本当夹具：真实账本会随项目推进变化（红灯一旦进待办，
    断言「未进待办」就红了）。测试必须自己构造状态，不能依赖仓库现状。
    """
    ledger = copy.deepcopy(LEDGER)
    ledger["work_items"] = [
        w for w in ledger.get("work_items") or []
        if w.get("scope") not in FAIL_CODES
    ]
    ledger["capability_model"]["next_queue"] = [
        q for q in ledger["capability_model"].get("next_queue") or []
        if q.get("code") not in FAIL_CODES
    ]
    return ledger


def _ledger_with_red_tracking() -> dict:
    """红灯都进了待办的账本。"""
    ledger = _ledger_without_red_tracking()
    for code in FAIL_CODES:
        ledger["work_items"].append({
            "id": f"W-TEST-{code}", "scope": code, "status": "open",
            "severity": "high", "title": "确认归属"})
    return ledger


def _build(*, red: bool = False, **overrides) -> dict:
    # 默认读真实诊断（当前零红灯）；red=True 时注入合成三红灯，
    # 专门验证「红灯 → 待办缺口 → 方案」的闭环，不依赖仓库现状。
    args = {"root": REPO_ROOT, "registry": REGISTRY,
            "ledger": _ledger_without_red_tracking(),
            "sources": {"governance/registry.json": "d" * 64}}
    args.update(overrides)
    if red:
        with patch("blueprint.evidence_map.strength_evaluate",
                   side_effect=lambda *_a, **_k: _injected_red_rows()):
            return build_evidence_map(**args)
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

    def test_real_repo_has_no_failing_green_lights(self):
        """真实仓事实：历史三条红灯已收口为 pass，当前零 fail。"""
        rows = _build()["rows"]
        self.assertEqual([r for r in rows if r["verdict"] == "fail"], [])
        by_code = {r["code"]: r for r in rows}
        for code in FAIL_CODES:
            self.assertEqual(by_code[code]["verdict"], "pass", code)

    def test_failures_are_unplanned_and_reported(self):
        """关键：三个红灯没有工作项/队列，必须报为迭代入口。"""
        m = _build(red=True, ledger=_ledger_without_red_tracking())
        self.assertEqual(m["summary"]["unplanned_failures"], 3)
        self.assertEqual(len(m["summary"]["unplanned_codes"]), 3)
        for row in m["rows"]:
            if row["verdict"] == "fail":
                self.assertFalse(row["in_plan"])
                self.assertIn("未进待办", row["next_action"])

    def test_tracked_failures_are_not_unplanned(self):
        """红灯进了待办 → 不再算「未进待办」，但仍是 fail（红灯本身没消失）。"""
        m = _build(red=True, ledger=_ledger_with_red_tracking())
        self.assertEqual(m["summary"]["unplanned_failures"], 0)
        fails = [r for r in m["rows"] if r["verdict"] == "fail"]
        self.assertEqual(len(fails), 3)
        for row in fails:
            self.assertTrue(row["in_plan"])
            self.assertIn("已在待办", row["next_action"])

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
        self.assertEqual(_build(red=True)["rows"][0]["health"], "attention")

    def test_work_item_linked_when_present(self):
        """待办确实接上时会显示（不是永远报未进待办）。"""
        ledger = _ledger_without_red_tracking()
        ledger["work_items"].append({
            "id": "W-TEST", "scope": "METHOD.GOV.BOARD.11",
            "status": "open", "severity": "high", "title": "拆分共用证据",
        })
        row = next(r for r in _build(red=True, ledger=ledger)["rows"]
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
        row = m["rows"][0]
        want = HEALTH_OF[row["verdict"]][0]
        # 篡改成一个与判定必然对不上的档位：不能依赖「第一行恰好是红灯」。
        row["health"] = next(h for h in ("solid", "attention", "idle") if h != want)
        problems = check_evidence_map(m)
        self.assertTrue(any("健康档" in p for p in problems))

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
        # 用合成「红灯未进待办」基线——渲染的两种分支各自独立断言。
        self.model = _build(red=True, ledger=_ledger_without_red_tracking())
        self.html = render_evidence_map(self.model)

    def test_single_file_no_external_resource(self):
        self.assertNotIn("<script src=", self.html)
        self.assertNotIn("<link rel=\"stylesheet\"", self.html)
        self.assertNotIn("http://", self.html)
        self.assertNotIn("https://", self.html)

    def test_iteration_entry_explained_when_unplanned(self):
        """红灯**没有**工作项时：标为迭代入口，并说明须人批准才能落账。"""
        self.assertIn("迭代入口", self.html)
        self.assertIn("未进待办", self.html)
        self.assertIn("METHOD.GOV.BOARD.11", self.html)
        self.assertIn("人批准", self.html)

    def test_failure_list_always_visible(self):
        """红灯清单始终显示——「名不副实的绿灯」本身就是要看的事实，
        不能因为进了待办就消失（否则页面从「有 3 个问题」变成「没问题」）。"""
        self.assertIn("名不副实的绿灯", self.html)
        self.assertIn("METHOD.GOV.VISUAL.12", self.html)

    def test_tracked_failures_say_so(self):
        """红灯都在待办时：显示「已被跟踪」与工作项 id，而不是「迭代入口」。"""
        html = render_evidence_map(_build(red=True, ledger=_ledger_with_red_tracking()))
        self.assertIn("红灯已被跟踪", html)
        self.assertNotIn("迭代入口", html)
        self.assertIn("W-TEST-METHOD.GOV.BOARD.11", html)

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
        self.assertEqual(
            render_evidence_map(_build(
                red=True, ledger=_ledger_without_red_tracking())), self.html)


class EvidenceMapIterationTest(unittest.TestCase):
    """迭代闭环：红灯 → 工作项方案 → planner 预演，图不写账本。"""

    def test_to_plan_emits_planner_schema(self):
        from planner.plan import SCHEMA as PLAN_SCHEMA, TODO_CONFIRM_OWNER
        plan = to_plan(_build(red=True))
        self.assertEqual(plan["schema"], PLAN_SCHEMA)
        self.assertTrue(plan["matched"])
        self.assertEqual(len(plan["targets"]), 3)
        for target in plan["targets"]:
            self.assertEqual(target["todos"][0]["kind"], TODO_CONFIRM_OWNER)
            self.assertIn("证据图判红", target["todos"][0]["detail"])

    def test_to_plan_only_unplanned_failures(self):
        """已进待办的红灯不再重复出方案（幂等）。"""
        ledger = _ledger_without_red_tracking()
        ledger["work_items"].append({
            "id": "W-TEST", "scope": "METHOD.GOV.BOARD.11",
            "status": "open", "severity": "high", "title": "拆分",
        })
        plan = to_plan(_build(red=True, ledger=ledger))
        codes = [t["code"] for t in plan["targets"]]
        self.assertEqual(len(codes), 2)
        self.assertNotIn("METHOD.GOV.BOARD.11", codes)

    def test_to_plan_carries_source_digest(self):
        m = _build()
        plan = to_plan(m)
        self.assertEqual(plan["source"]["evidence_map_digest"], m["digest"])

    def test_plan_dry_runs_into_work_items(self):
        """方案能被既有 planner work-items 预演，且不写账本。

        用「红灯未进待办」的基线：真实仓此刻红灯已落账（闭环生效），
        所以这里必须自己构造状态，不能拿真实账本断言 3 条。
        """
        from scripts.work_item import plan_work_items
        ledger = _ledger_without_red_tracking()
        plan = to_plan(_build(red=True, ledger=ledger))
        report = plan_work_items(ledger, plan)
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
        """CLI 读真实账本：unplanned 数必须与真实账本的跟踪状态一致。"""
        proc = self._run("evidence-map", "--root", str(REPO_ROOT),
                         "--ledger", str(REPO_ROOT / "governance" / "DECISION_LEDGER.json"),
                         "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["schema"], SCHEMA)
        # 实算：红灯里还没被工作项/队列覆盖的数量
        tracked = {w.get("scope") for w in LEDGER.get("work_items") or []}
        queued = {q.get("code") for q in
                  LEDGER["capability_model"].get("next_queue") or []}
        expected = len([c for c in FAIL_CODES if c not in tracked and c not in queued])
        self.assertEqual(payload["summary"]["unplanned_failures"], expected)

    def test_cli_plan_outputs_planner_schema(self):
        """CLI 读真实账本：红灯已进待办 → 不再产出方案（闭环生效的证明）。"""
        from planner.plan import SCHEMA as PLAN_SCHEMA
        proc = self._run("evidence-map", "--root", str(REPO_ROOT),
                         "--ledger", str(REPO_ROOT / "governance" / "DECISION_LEDGER.json"),
                         "--plan")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["schema"], PLAN_SCHEMA)
        # 真实仓此刻红灯已全部落账 → 方案为空，且不应有红灯被重复提出
        planned = {t["code"] for t in payload["targets"]}
        tracked = {w.get("scope") for w in
                   LEDGER.get("work_items") or []}
        self.assertFalse(planned & tracked - set(), "已进待办的红灯不该再出方案")


if __name__ == "__main__":
    unittest.main()
