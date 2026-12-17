"""教训只有一个存放处：agent_notes（kind=lesson）。

覆盖：确认候选写入笔记区、任务卡与控制面只读笔记区、match 形状的 scope、
旧账本 lessons.items 的无损迁移与不变量拦截。
"""
from __future__ import annotations
MODULE_ID = "meta"

import copy
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import _base  # 注入 scripts/ 与 templates/
from ledger_io import load_ledger, write_ledger

sys.path.insert(0, str(Path(__file__).resolve().parent))  # 复用同目录的受治理夹具
from test_agent_notes import CODE, call, checks, generate, governed, note, wrap  # noqa: E402

from ledger_control import plan  # noqa: E402
from registry_codec import migrate_lesson_items, note_errors  # noqa: E402
from upgrade import apply as upgrade_apply, plan as upgrade_plan  # noqa: E402

OLD = {
    "id": "L-007", "status": "confirmed", "created_ts": "2026-11-27 00:00 HKT",
    "title": "标题", "insight": "为什么会错", "action": "下次先跑契约测试",
    "scope": {"projects": ["DEMO"], "capabilities": [], "domains": [], "levels": []},
    "source_events": [1], "from_candidate": "LC-OLD",
}


def lessons_on(ledger: dict, code: str) -> list[dict]:
    queue = ledger["capability_model"]["next_queue"]
    return next(t for t in queue if t["code"] == code)["lessons"]


class ConfirmWritesNotesTest(unittest.TestCase):

    def test_lesson_confirm_writes_a_confirmed_lesson_note(self):
        with governed() as (tmp, target):
            gov = target / "governance"
            cand = load_ledger(gov)["lessons"]["candidates"][0]
            before = len((load_ledger(gov).get("agent_notes") or {}).get("items", []))
            kw = dict(candidate=cand["id"], title="标题", insight="为什么",
                      action_text="下次这么做")
            for approver in ("", "ci-agent"):
                res = call(target, "lesson-confirm", approved_by=approver, **kw)
                self.assertIn("human_approval", res["denied_by"], res)
            res = call(target, "lesson-confirm", approved_by="张三", **kw)
            self.assertEqual(res["decision"], "allow", res)
            ledger = load_ledger(gov)
            self.assertNotIn("items", ledger["lessons"])
            self.assertEqual(len(ledger["agent_notes"]["items"]), before + 1)
            row = ledger["agent_notes"]["items"][-1]
            self.assertEqual(
                (row["kind"], row["status"], row["confirmed_by"], row["author"],
                 row["action"], row["from_candidate"]),
                ("lesson", "confirmed", "张三", "ci-agent", "下次这么做", cand["id"]))
            self.assertIn("为什么", row["text"])
            self.assertEqual(note_errors(ledger, None), [])
            generate(target)
            after = load_ledger(gov)
            self.assertNotIn(cand["id"], [c["id"] for c in after["lessons"]["candidates"]])
            self.assertNotIn("items", after["lessons"])
            self.assertNotIn("items", after["capability_model"]["lessons"])


class CardsReadNotesTest(unittest.TestCase):

    def test_match_scope_lesson_reaches_task_card_and_plan(self):
        with governed() as (tmp, target):
            gov = target / "governance"
            ledger = load_ledger(gov)
            ledger["agent_notes"] = wrap(
                note("AN-001", {"projects": ["DEMO"]}, title="项目级",
                     text="原因\n做法", action="做法"),
                note("AN-002", {"capabilities": ["NOPE.A.B.01"]}, action="x"),
                note("AN-003", {}, kind="observation"),
                note("AN-004", CODE, "proposed", action="x"))
            write_ledger(gov, ledger)
            generate(target)
            after = load_ledger(gov)
            self.assertEqual(lessons_on(after, CODE), [
                {"id": "AN-001", "title": "项目级", "insight": "原因", "action": "做法"}])
            ids = [n["id"] for n in plan(target, "校验账本", [CODE])["agent_notes"]]
            self.assertEqual(ids, ["AN-001", "AN-003"])


class ScopeShapeTest(unittest.TestCase):

    def test_both_scope_shapes_are_validated(self):
        with governed() as (tmp, target):
            ledger = load_ledger(target / "governance")
            ledger["agent_notes"] = wrap(
                note("AN-001", {"levels": ["L1"]}, kind="plan"), note("AN-002", CODE))
            self.assertEqual(note_errors(ledger, None), [])
            for bad in ({"nope": []}, {"projects": "DEMO"}, {"domains": [1]}, [1], 3):
                ledger["agent_notes"] = wrap(note("AN-001", bad, kind="plan"))
                self.assertTrue(note_errors(ledger, None), bad)

    def test_lesson_note_requires_action(self):
        with governed() as (tmp, target):
            res = call(target, "note-add", kind="lesson", note_scope=CODE,
                       text="没有做法", model="m-1")
            self.assertEqual(res["decision"], "deny", res)
            gov = target / "governance"
            generate(target)
            ledger = load_ledger(gov)
            ledger["agent_notes"] = wrap(note("AN-001", CODE, action=""))
            write_ledger(gov, ledger)
            self.assertEqual(checks(tmp, target)["lesson_actionable"]["status"], "fail")


class MigrationTest(unittest.TestCase):

    def test_migration_is_lossless_and_idempotent(self):
        rows = [OLD, dict(OLD, id="L-008", status="draft"),
                dict(OLD, id="L-009", status="retired", extra="保留",
                     scope={"decisions": ["D-001", "D-002"]})]
        ledger = {"lessons": {"spec": {}, "items": copy.deepcopy(rows), "candidates": []}}
        self.assertEqual(migrate_lesson_items(ledger, "张三"), 3)
        self.assertNotIn("items", ledger["lessons"])
        got = ledger["agent_notes"]["items"]
        self.assertEqual([(n["id"], n["status"]) for n in got], [
            ("L-007", "confirmed"), ("L-008", "proposed"), ("L-009", "archived")])
        first = got[0]
        self.assertEqual(first["scope"], OLD["scope"])
        for key in ("title", "action", "source_events", "from_candidate", "created_ts"):
            self.assertEqual(first[key], OLD[key])
        self.assertIn(OLD["insight"], first["text"])
        self.assertEqual((first["author"], first["model"], first["confirmed_by"],
                          first["date"]), ("migration", "migration", "张三", "2026-11-27"))
        self.assertEqual(got[2]["scope"], {})
        self.assertEqual(got[2]["evidence_refs"], ["D-001", "D-002"])
        self.assertEqual(got[2]["extra"], "保留")
        self.assertEqual(note_errors(ledger, None), [])
        self.assertEqual(migrate_lesson_items(ledger, "张三"), 0)

    def test_upgrade_moves_old_items_and_verifier_blocks_until_then(self):
        with governed() as (tmp, target):
            gov = target / "governance"
            generate(target)
            ledger = load_ledger(gov)
            ledger["lessons"]["items"] = [dict(OLD, source_events=[])]
            ledger.pop("agent_notes", None)
            write_ledger(gov, ledger)
            self.assertEqual(checks(tmp, target)["lessons_valid"]["status"], "fail")
            planned = upgrade_plan(target)
            self.assertIn("M11-lesson-notes", [m["id"] for m in planned["migrations"]])
            upgrade_apply(target, "张三")
            after = load_ledger(gov)
            self.assertNotIn("items", after["lessons"])
            self.assertEqual([n["id"] for n in after["agent_notes"]["items"]], ["L-007"])

    def test_upgrade_creates_empty_notes_container_so_invariant_is_not_na(self):
        # 没有经验可搬时 M11 不触发；M12 仍须建空容器，否则 agent_notes_valid 永远 na。
        with governed() as (tmp, target):
            gov = target / "governance"
            generate(target)
            ledger = load_ledger(gov)
            ledger.pop("agent_notes", None)
            write_ledger(gov, ledger)
            self.assertEqual(checks(tmp, target)["agent_notes_valid"]["status"], "na")
            ids = [m["id"] for m in upgrade_plan(target)["migrations"]]
            self.assertIn("M12-agent-notes", ids)
            self.assertNotIn("M11-lesson-notes", ids)
            upgrade_apply(target, "张三")
            self.assertEqual(load_ledger(gov)["agent_notes"],
                             {"schema": "agent-notes/1", "items": []})
            self.assertEqual(checks(tmp, target)["agent_notes_valid"]["status"], "pass")
            self.assertNotIn("M12-agent-notes",
                             [m["id"] for m in upgrade_plan(target)["migrations"]])

    def test_migration_keeps_colliding_and_odd_values(self):
        row = dict(OLD, action="做法\n", title=None, status="weird", author="甲",
                   date="不是日期", evidence_refs=["docs/a.md"],
                   scope={"projects": "DEMO", "decisions": ["D-001"]})
        ledger = {"lessons": {"items": [row]}}
        migrate_lesson_items(ledger, "张三")
        got = ledger["agent_notes"]["items"][0]
        self.assertEqual(note_errors(ledger, None), [])
        self.assertEqual((got["action"], got["status"], got["legacy_status"]),
                         ("做法", "proposed", "weird"))
        self.assertEqual((got["legacy_author"], got["legacy_date"]), ("甲", "不是日期"))
        self.assertEqual(got["evidence_refs"], ["docs/a.md", "D-001"])
        self.assertEqual(got["scope"], {"projects": ["DEMO"]})
        self.assertNotIn("title", got)
        ledger = {"lessons": {"items": [dict(OLD, evidence_refs="docs/a.md")]}}
        migrate_lesson_items(ledger, "张三")
        self.assertEqual(ledger["agent_notes"]["items"][0]["evidence_refs"], ["docs/a.md"])


class ViewConsumersTest(unittest.TestCase):

    def test_plan_output_carries_action(self):
        with governed() as (tmp, target):
            gov = target / "governance"
            ledger = load_ledger(gov)
            ledger["agent_notes"] = wrap(note("AN-001", CODE, title="t", action="下一步"))
            write_ledger(gov, ledger)
            row = plan(target, "校验账本", [CODE])["agent_notes"][0]
            self.assertEqual((row["title"], row["action"]), ("t", "下一步"))

    @unittest.skipUnless(shutil.which("node"), "需要 node 执行看板脚本")
    def test_board_lists_only_confirmed_and_matches_module_scope(self):
        src = (_base.ROOT / "templates" / "index.html.template").read_text(encoding="utf-8")

        def function(name: str) -> str:
            start = src.index(f"function {name}(")
            return src[start:src.index("\n}\n", start) + 3]

        data = {
            "agent_notes": wrap(
                note("AN-001", "P.M1", action="模块级"),
                note("AN-002", "W-1", action="工作项级"),
                note("AN-003", {}, "proposed", action="未批准"),
                note("AN-004", {}, "archived", action="已封存")),
            "work_items": [{"id": "W-1", "scope": "P.M1.D.01"}],
            "capability_model": {"projects": [{"modules": [
                {"code": "P.M1", "caps": [{"code": "P.M1.D.01"}]}]}]},
        }
        script = (f"const VIEW_DATA={json.dumps(data, ensure_ascii=False)};"
                  "const esc=String;" + function("lessonItems") + function("capLessonsHtml")
                  + "console.log(JSON.stringify([lessonItems().map(x=>x.id),"
                    "capLessonsHtml({code:'P.M1.D.01',level_code:'L1'})]))")
        out = subprocess.run(["node", "-e", script], capture_output=True, text=True)
        self.assertEqual(out.returncode, 0, out.stderr)
        ids, html = json.loads(out.stdout)
        self.assertEqual(ids, ["AN-001", "AN-002"])
        self.assertIn("AN-001", html)
        self.assertIn("AN-002", html)


if __name__ == "__main__":
    unittest.main()
