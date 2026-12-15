"""账本控制入口（只读）契约：意图投影、未知不猜、批准门、只读性与缺档标记。"""
MODULE_ID = "routing"
import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
from ledger_control import (APPROVAL_KEYWORDS, INTENT_RULES, SCHEMA,  # noqa: E402
                            WRITE_ENTRY, main, plan, status)

LEDGER = {
    "ledger_version": "1.0",
    "state": "governed",
    "lifecycle": {"state": "active"},
    "retired_caps": [],
    "access": {"schema": "access/1", "revision": 3,
               "agents": [{"id": "ci-agent", "role": "loop-executor",
                           "approved_by": "张三"}],
               "audit": []},
    "governance_meta": {"installed_assets": {
        "schema": "installed-assets-binding/1",
        "digest": "a" * 64, "file_count": 35,
        "counts": {"experts": 9, "skills": 26}}},
    "capability_model": {"next_queue": [{"code": "DEMO.API.QUERY.01"},
                                        {"code": "DEMO.CORE.PRICE.02"}]},
}
REGISTRY = {"project": {"code": "DEMO"}, "modules": []}


def fake_repo(root: Path, *, ledger: dict | None = LEDGER,
              registry: dict | None = REGISTRY) -> Path:
    """最小假仓：只放权威档，不放任何方法仓工具副本。"""
    gov = root / "governance"
    gov.mkdir(parents=True, exist_ok=True)
    if ledger is not None:
        (gov / "DECISION_LEDGER.json").write_text(
            json.dumps(ledger, ensure_ascii=False), encoding="utf-8")
    if registry is not None:
        (gov / "registry.json").write_text(
            json.dumps(registry, ensure_ascii=False), encoding="utf-8")
    return root


class LedgerControlPlanTest(unittest.TestCase):

    def test_three_intents_hit_expected_next_skills(self):
        with tempfile.TemporaryDirectory() as td:
            target = fake_repo(Path(td))
            cases = {
                "校验账本": ["ledger-guard", "ledger-verify"],
                "初始化项目": ["project-bootstrap"],
                "冻结项目": ["lifecycle"],
            }
            for intent, expect in cases.items():
                out = plan(target, intent)
                self.assertEqual(out["schema"], SCHEMA)
                self.assertEqual(out["intent_status"], "matched", intent)
                self.assertEqual(out["next_skills"], expect, intent)
                self.assertTrue(out["readonly"])
                self.assertEqual(out["write_entry"], WRITE_ENTRY)
                self.assertIn(out["phase"],
                              ("observe", "decide", "guard", "act", "verify", "record"))

    def test_unknown_intent_does_not_guess(self):
        with tempfile.TemporaryDirectory() as td:
            out = plan(fake_repo(Path(td)), "今天天气怎么样")
            self.assertEqual(out["intent_status"], "unknown")
            self.assertEqual(out["next_skills"], [])
            self.assertEqual(out["matched_rules"], [])
            self.assertFalse(out["approval_required"])
            self.assertTrue(any("不猜" in s for s in out["stop_conditions"]))

    def test_approval_required_for_archive_and_unfreeze(self):
        with tempfile.TemporaryDirectory() as td:
            target = fake_repo(Path(td))
            for intent in ("归档交付", "解冻继续开发", "退役旧能力", "下一轮该做什么"):
                out = plan(target, intent)
                self.assertTrue(out["approval_required"], intent)
                self.assertTrue(out["approval_who"], intent)
                self.assertTrue(any("批准" in s for s in out["stop_conditions"]), intent)
            # 只读校验与纯冻结不需要人批准（冻结按 lifecycle.py 只需 reason/actor）
            for intent in ("校验账本", "冻结项目"):
                self.assertFalse(plan(target, intent)["approval_required"], intent)

    def test_next_skills_only_point_at_existing_skills(self):
        """关键词表里的每个技能都必须真实存在；不得凭空虚构技能 id。"""
        for rule in INTENT_RULES:
            for skill in rule["skills"]:
                self.assertTrue((ROOT / "skills" / skill / "SKILL.md").is_file(),
                                f"{rule['id']} 指向不存在的技能 {skill}")
        with tempfile.TemporaryDirectory() as td:
            for rule in INTENT_RULES:
                out = plan(fake_repo(Path(td)), rule["keywords"][0])
                for skill in out["next_skills"]:
                    self.assertIn(skill, out["next_skills"])
                    self.assertTrue((ROOT / "skills" / skill / "SKILL.md").is_file())
                self.assertEqual(out["unavailable_skills"], [])

    def test_approval_keywords_are_declared_not_inferred(self):
        """批准门来自固定词表，不靠运行时推断。"""
        self.assertIn("归档", APPROVAL_KEYWORDS)
        self.assertIn("解冻", APPROVAL_KEYWORDS)
        self.assertIn("retire", APPROVAL_KEYWORDS)


class LedgerControlStatusTest(unittest.TestCase):

    def test_status_reports_ledger_fields_and_is_readonly(self):
        with tempfile.TemporaryDirectory() as td:
            target = fake_repo(Path(td))
            before = {p.relative_to(target).as_posix(): p.read_bytes()
                      for p in sorted(target.rglob("*")) if p.is_file()}
            out = status(target)
            after = {p.relative_to(target).as_posix(): p.read_bytes()
                     for p in sorted(target.rglob("*")) if p.is_file()}
            self.assertEqual(before, after, "status 不得写任何文件")
            self.assertEqual(out["schema"], SCHEMA)
            self.assertTrue(out["readonly"])
            self.assertEqual(out["ledger"]["state"], {"status": "present",
                                                     "value": "governed"})
            self.assertEqual(out["ledger"]["lifecycle"]["status"], "present")
            self.assertEqual(out["next_queue"]["count"], 2)
            self.assertEqual(out["installed_assets"]["digest"], "a" * 64)
            self.assertEqual(len(out["evidence_refs"]), 2)
            for ref in out["evidence_refs"]:
                self.assertEqual(ref["status"], "present")
                self.assertEqual(len(ref["sha16"]), 16)

    def test_missing_sources_are_marked_missing_not_guessed(self):
        with tempfile.TemporaryDirectory() as td:
            target = fake_repo(Path(td), ledger=None, registry=None)
            out = status(target)
            self.assertEqual(out["ledger"]["status"], "missing")
            self.assertEqual(out["registry"]["status"], "missing")
            self.assertEqual(out["ledger"]["state"]["status"], "missing")
            self.assertIsNone(out["installed_assets"]["digest"])
            # 缺档不得被当成 0：队列笔数与摘要都必须是 None
            self.assertEqual(out["next_queue"]["status"], "missing")
            self.assertIsNone(out["next_queue"]["count"])
            for ref in out["evidence_refs"]:
                self.assertEqual(ref["status"], "missing")
                self.assertIsNone(ref["sha16"])
            self.assertTrue(out["stop_conditions"])
            # CLI 退出码：有缺档 → 1，但输出仍完整
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = main(["status", "--target", str(target), "--json"])
            self.assertEqual(rc, 1)
            self.assertEqual(json.loads(buf.getvalue())["schema"], SCHEMA)

    def test_cli_plan_requires_intent_and_rejects_bad_target(self):
        with tempfile.TemporaryDirectory() as td:
            target = fake_repo(Path(td))
            sink = io.StringIO()
            with contextlib.redirect_stdout(sink), contextlib.redirect_stderr(sink):
                self.assertEqual(main(["plan", "--target", str(target), "--json"]), 2)
                self.assertEqual(main(["status", "--target", str(Path(td) / "nope")]), 2)
                self.assertEqual(main([]), 2)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                rc = main(["plan", "--target", str(target),
                           "--intent", "校验账本", "--json"])
            self.assertEqual(rc, 0)
            self.assertEqual(json.loads(out.getvalue())["next_skills"],
                             ["ledger-guard", "ledger-verify"])


if __name__ == "__main__":
    unittest.main()
