"""「整体目标 × 现状」快照的契约测试（含负向探针）。

归属模块：tooling。随全量门禁的 stage_tests 一同运行。

这一页要证明的事：目标侧来自**人已点头**的 intent，现状侧来自账本派生事实，
判据达成度由既有判据函数实算。所以本文件锁死四件事：

1. **不编目标**：目标缺失 / 未确认 / 与账本冲突时 fail-closed，不出图；
2. **不撒绿**：判据 met 一律来自 evaluate_criteria，护栏未提供则未达成；
3. **诚实边界**：目标未登记进账本 goals.items 时，页面必须写明来源；
4. **可复算**：同输入必得同摘要，手改模型必被自检抓到。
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

from blueprint.goal_snapshot import (  # noqa: E402
    SCHEMA,
    GoalSnapshotError,
    build_goal_snapshot,
    check_goal_snapshot,
)
from blueprint.render_goal_snapshot import render_goal_snapshot  # noqa: E402

# 真实意图：人已点头（confirmation 摘要一致），是唯一可信的目标来源。
INTENT = json.loads((REPO_ROOT / "intent.json").read_text(encoding="utf-8"))

LEDGER = {
    "governance_meta": {"method_version": "2.29.0"},
    "capability_model": {
        "projects": [{"code": "P", "modules": [{
            "code": "M",
            "caps": [{"code": "METHOD.GOV.GATE.22", "level": 5}],
        }]}],
        "summary": {
            "overall_completion": 0.95,
            "level_distribution": {"L5": 21, "L0": 1},
        },
        "next_queue": [],
    },
    "entries": [{"id": f"D-{i}"} for i in range(3)],
    "work_items": [{"id": "W-1"}],
    "goals": {"schema": "goals/1", "items": []},
}

CHECKS = [
    {"id": "V1", "status": "pass", "detail": ""},
    {"id": "V2", "status": "na", "detail": ""},
]


def _build(**overrides) -> dict:
    args = {
        "intent": copy.deepcopy(INTENT),
        "ledger": copy.deepcopy(LEDGER),
        "verify_checks": copy.deepcopy(CHECKS),
        "sources": {"intent.json": "d" * 64},
    }
    args.update(overrides)
    return build_goal_snapshot(**args)


class GoalSnapshotModelTest(unittest.TestCase):
    """数据模型：目标来自 intent，现状来自账本，判据实算。"""

    def test_schema_and_root(self):
        m = _build()
        self.assertEqual(m["schema"], SCHEMA)
        self.assertEqual(m["root"], ".")

    def test_goal_description_comes_from_intent(self):
        m = _build()
        self.assertEqual(m["goal"]["description"], INTENT["goal"]["description"])
        self.assertEqual(m["goal"]["approved_by"], "iczrac")

    def test_gate_confirmed_and_locked(self):
        """目标摘要与点头时一致才算确认，否则模型根本建不出来。"""
        m = _build()
        self.assertEqual(m["gate"]["state"], "confirmed")
        self.assertTrue(m["gate"]["locked"])

    def test_criteria_are_evaluated_not_copied(self):
        """判据 met 由实算得出：版本 2.29 < 2.30 → 红；队列空 / 护栏全绿 → 绿。"""
        rows = {c["id"]: c for c in _build()["goal"]["criteria"]}
        self.assertFalse(rows["c2"]["met"])    # method_version 2.29 < 2.30
        self.assertIn("2.29.0", rows["c2"]["current"])
        self.assertTrue(rows["c3"]["met"])     # invariant_all，护栏 pass
        self.assertEqual(_build()["verdict"]["met_count"], 2)
        self.assertEqual(_build()["verdict"]["total"], 3)

    def test_criteria_without_verify_fails_closed(self):
        """护栏结果未提供 → invariant_all 判未达成，不猜一个绿。"""
        rows = {c["id"]: c for c in _build(verify_checks=None)["goal"]["criteria"]}
        self.assertFalse(rows["c3"]["met"])

    def test_current_facts_come_from_ledger(self):
        cur = _build()["current"]
        self.assertEqual(cur["completion"], 0.95)
        self.assertEqual(cur["decisions"], 3)
        self.assertEqual(cur["capabilities"], 1)
        self.assertEqual(cur["method_version"], "2.29.0")

    def test_verify_counts_from_checks(self):
        v = _build()["verify"]
        self.assertTrue(v["available"])
        self.assertEqual((v["pass"], v["fail"], v["na"]), (1, 0, 1))

    def test_registered_flag_is_false_when_goals_empty(self):
        self.assertFalse(_build()["registered"])

    def test_registered_flag_true_when_ledger_has_matching_goal(self):
        ledger = copy.deepcopy(LEDGER)
        ledger["goals"]["items"] = [{
            "goal_id": "G-1",
            "description": INTENT["goal"]["description"],
        }]
        self.assertTrue(_build(ledger=ledger)["registered"])

    def test_digest_is_stable(self):
        self.assertEqual(_build()["digest"], _build()["digest"])

    def test_digest_changes_when_fact_changes(self):
        ledger = copy.deepcopy(LEDGER)
        ledger["governance_meta"]["method_version"] = "2.31.0"
        self.assertNotEqual(_build()["digest"], _build(ledger=ledger)["digest"])

    def test_model_passes_its_own_check(self):
        self.assertEqual(check_goal_snapshot(_build()), [])


class GoalSnapshotFalseGreenTest(unittest.TestCase):
    """**假绿检测**：注入不自洽输入，必须真的报错而不是照画。"""

    def test_empty_goal_description_raises(self):
        intent = copy.deepcopy(INTENT)
        intent["goal"]["description"] = ""
        with self.assertRaises(GoalSnapshotError) as ctx:
            _build(intent=intent)
        self.assertTrue(any("description" in p for p in ctx.exception.problems))

    def test_no_criteria_raises(self):
        intent = copy.deepcopy(INTENT)
        intent["goal"]["success_criteria"] = []
        with self.assertRaises(GoalSnapshotError) as ctx:
            _build(intent=intent)
        self.assertTrue(any("判据" in p for p in ctx.exception.problems))

    def test_unconfirmed_intent_raises(self):
        """人没点头 → 拒绝出图。"""
        intent = copy.deepcopy(INTENT)
        intent.pop("confirmation")
        with self.assertRaises(GoalSnapshotError) as ctx:
            _build(intent=intent)
        self.assertTrue(any("unconfirmed" in p for p in ctx.exception.problems))

    def test_stale_goal_raises(self):
        """目标被改动、原确认失效 → 拒绝出图。"""
        intent = copy.deepcopy(INTENT)
        intent["goal"]["description"] += "（偷偷改一句）"
        with self.assertRaises(GoalSnapshotError) as ctx:
            _build(intent=intent)
        self.assertTrue(any("stale" in p for p in ctx.exception.problems))

    def test_conflicting_ledger_goal_raises(self):
        """账本目标与 intent 目标不一致 → 拒绝，不私自选一个。"""
        ledger = copy.deepcopy(LEDGER)
        ledger["goals"]["items"] = [{"goal_id": "G-1", "description": "另一套目标"}]
        with self.assertRaises(GoalSnapshotError) as ctx:
            _build(ledger=ledger)
        self.assertTrue(any("不一致" in p for p in ctx.exception.problems))

    def test_check_catches_tampered_model(self):
        m = _build()
        m["goal"]["criteria"][0]["met"] = not m["goal"]["criteria"][0]["met"]
        problems = check_goal_snapshot(m)
        self.assertTrue(any("达成计数" in p or "摘要" in p for p in problems))


class GoalSnapshotRenderTest(unittest.TestCase):
    """HTML 产出：单文件、来源诚实、判据对照清楚。"""

    def setUp(self):
        self.model = _build()
        self.html = render_goal_snapshot(self.model)

    def test_single_file_no_external_resource(self):
        self.assertNotIn("<script src=", self.html)
        self.assertNotIn("<link rel=\"stylesheet\"", self.html)
        self.assertNotIn("http://", self.html)
        self.assertNotIn("https://", self.html)

    def test_goal_and_current_cards_present(self):
        self.assertIn("目标 · 人已点头", self.html)
        self.assertIn("现状 · 账本派生", self.html)
        self.assertIn("95%", self.html)

    def test_honest_boundary_when_not_registered(self):
        self.assertIn("诚实边界", self.html)
        self.assertIn("goals.items", self.html)
        self.assertIn("尚未登记进账本", self.html)

    def test_no_boundary_warning_when_registered(self):
        ledger = copy.deepcopy(LEDGER)
        ledger["goals"]["items"] = [{
            "goal_id": "G-1", "description": INTENT["goal"]["description"]}]
        html = render_goal_snapshot(_build(ledger=ledger))
        self.assertNotIn("诚实边界", html)

    def test_criteria_table_has_expect_and_current(self):
        self.assertIn("目标（期望）", self.html)
        self.assertIn("现状（实算）", self.html)
        self.assertIn("未达成", self.html)
        self.assertIn("已达成", self.html)

    def test_footer_has_digest(self):
        self.assertIn("模型摘要（sha256）", self.html)
        self.assertIn(self.model["digest"], self.html)

    def test_no_absolute_path_leaked(self):
        self.assertNotIn(str(REPO_ROOT), self.html)

    def test_render_is_deterministic(self):
        self.assertEqual(render_goal_snapshot(_build()), self.html)


class GoalSnapshotCliTest(unittest.TestCase):
    """CLI 层：goal-snapshot 子命令登记在确认门名单内。"""

    def _run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "blueprint.cli", *args],
            cwd=str(REPO_ROOT), capture_output=True, text=True)

    def test_goal_snapshot_is_registered_in_gated_commands(self):
        from blueprint.cli import GATED_COMMANDS
        self.assertIn("goal-snapshot", GATED_COMMANDS)

    def test_cli_renders_html(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "out.html"
            proc = self._run("goal-snapshot",
                             "--intent-file", str(REPO_ROOT / "intent.json"),
                             "--ledger", str(REPO_ROOT / "governance" / "DECISION_LEDGER.json"),
                             "--out", str(out))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(out.is_file())
            self.assertIn("整体目标 × 现状", out.read_text(encoding="utf-8"))

    def test_cli_json_outputs_model(self):
        proc = self._run("goal-snapshot",
                         "--intent-file", str(REPO_ROOT / "intent.json"),
                         "--ledger", str(REPO_ROOT / "governance" / "DECISION_LEDGER.json"),
                         "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["schema"], SCHEMA)
        self.assertIn("verdict", payload)

    def test_cli_blocks_unconfirmed_intent(self):
        """人没点头的意图不许出图，也不许产出文件。"""
        with tempfile.TemporaryDirectory() as tmp:
            intent = copy.deepcopy(INTENT)
            intent.pop("confirmation")
            p = Path(tmp) / "intent.json"
            p.write_text(json.dumps(intent, ensure_ascii=False), encoding="utf-8")
            out = Path(tmp) / "out.html"
            proc = self._run("goal-snapshot", "--intent-file", str(p),
                             "--ledger", str(REPO_ROOT / "governance" / "DECISION_LEDGER.json"),
                             "--out", str(out))
            self.assertNotEqual(proc.returncode, 0)
            self.assertFalse(out.exists())


if __name__ == "__main__":
    unittest.main()
