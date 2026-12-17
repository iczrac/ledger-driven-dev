"""经验层消费路径：任务卡里的 confirmed 经验必须真的到达执行者。

背景
----
经验层的设计闭环是「历史产生信号 → 人确认结论 → 下一轮任务自带结论」。
但主仓曾把 ``next_queue[].lessons`` 直接丢弃在生成任务卡那一步：
经验被生成、被写进任务卡、被看板显示，却没有任何执行者读得到它。

本文件守住三件事：

1. **接得上**：生成器 → 任务卡 → goal_loop 的轮次记录与计划记录，逐跳都在；
2. **不外传**：只有 id/title/insight/action 四个字段离开账本，
   scope/source_events/evidence 是账本内部事实；
3. **不污染意图**：经验文本绝不进 intent——ledger_control 用固定关键词表
   匹配意图，经验里的「经验」「踩坑」「沉淀」会把实现任务误判成经验复盘。
"""
MODULE_ID = "core"
import json
import unittest
from contextlib import contextmanager
from pathlib import Path

from _base import ROOT, sample_copy, run_generator
from registry_codec import migrate_lesson_items
import goal_ledger as gl
import goal_loop

# 目标描述：必须含任务 code（goal_loop 按 code 命中选任务）。
GOAL_DESC = "目标循环推进 DEMO.API.QUERY.01 能力补齐"
# 本轮意图：命中 ledger_control 的固定关键词表（按任务卡开发），
# 且**不得**含「经验/踩坑/沉淀」这类关键词，否则本文件自己就污染了意图。
ROUND_INTENT = "按任务卡开发 DEMO.API.QUERY.01"
TASK_CODE = "DEMO.API.QUERY.01"
GOAL_ID = "G-L1"
CRIT = [{"id": "c1", "metric": "queue_empty", "target": "next_queue", "op": "eq"}]


def _lesson() -> dict:
    """一条 confirmed 经验。insight/action 故意含「踩坑」「经验」等意图关键词——
    只要它们被拼进 intent，下一步技能就会被带偏（这正是本文件要防的坑）。"""
    return {
        "id": "L-900",
        "status": "confirmed",
        "created_ts": "2026-11-27 00:00 HKT",
        "title": "测试记录文件名必须命中 registry hints",
        "insight": ("踩坑记录：测试记录文件名不命中 registry hints 时，"
                    "证据不被识别，能力停在 L2，经验沉淀不下来。"),
        "action": ("新增测试记录时以 <hint>_test_record.md 命名，"
                   "并在生成器 dry-run 输出中确认等级跃迁后再提交。"),
        "scope": {"projects": ["DEMO"], "capabilities": [],
                  "domains": [], "levels": []},
    }


def _write_lessons(ledger: Path, items: list[dict]) -> None:
    d = json.loads(ledger.read_text(encoding="utf-8"))
    d.setdefault("lessons", {"spec": {}, "candidates": []})
    # 经验只存放在 agent_notes：替换样本自带的经验笔记，经迁移函数写入。
    d.pop("agent_notes", None)
    d["lessons"]["items"] = [dict(x) for x in items]
    migrate_lesson_items(d, "批准人乙")
    ledger.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def _add_goal(ledger: Path) -> None:
    d = json.loads(ledger.read_text(encoding="utf-8"))
    gl.create_goal(d, goal_id=GOAL_ID, description=GOAL_DESC,
                   success_criteria=CRIT, max_loops=2,
                   authorized_by="授权人甲", approved_by="批准人乙")
    ledger.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")


def _fixture(root: Path, ledger: Path, reg: Path, board: Path,
             lessons: list[dict]) -> Path:
    """写经验 → 跑生成器 → 落目标，返回被治理项目根目录。"""
    _write_lessons(ledger, lessons)
    res = run_generator(root, ledger, reg, board)
    if res.returncode != 0:
        raise AssertionError(f"生成器失败：{res.stderr}")
    _add_goal(ledger)
    return root / "projects" / "sample-project"


class TaskCardLessonTest(unittest.TestCase):
    """第一跳：生成器把 confirmed 经验挂到任务卡上（且只挂白名单字段）。"""

    def test_generator_attaches_confirmed_lesson_to_task_card(self):
        with sample_copy() as (root, ledger, reg, board):
            _write_lessons(ledger, [_lesson()])
            res = run_generator(root, ledger, reg, board)
            self.assertEqual(res.returncode, 0, res.stderr)
            d = json.loads(ledger.read_text(encoding="utf-8"))
            task = next(t for t in d["capability_model"]["next_queue"]
                        if t["code"] == TASK_CODE)
            refs = task.get("lessons") or []
            self.assertEqual([r["id"] for r in refs], ["L-900"])
            # 账本内部事实不得出现在任务卡上
            self.assertEqual(set(refs[0]), {"id", "title", "insight", "action"})

    def test_unconfirmed_lesson_is_not_attached(self):
        draft = dict(_lesson(), status="draft")
        with sample_copy() as (root, ledger, reg, board):
            _write_lessons(ledger, [draft])
            res = run_generator(root, ledger, reg, board)
            self.assertEqual(res.returncode, 0, res.stderr)
            d = json.loads(ledger.read_text(encoding="utf-8"))
            task = next(t for t in d["capability_model"]["next_queue"]
                        if t["code"] == TASK_CODE)
            self.assertEqual(task.get("lessons") or [], [])


class LessonHandoffTest(unittest.TestCase):
    """第二跳：goal_loop 把经验交给执行侧（任务卡 → 轮次记录 → 计划记录）。"""

    def test_lesson_reaches_round_record_and_plan_context(self):
        with sample_copy() as (root, ledger, reg, board):
            target = _fixture(root, ledger, reg, board, [_lesson()])
            out = goal_loop.run(target, GOAL_ID, intent=ROUND_INTENT)
            self.assertTrue(out["rounds"], "没有任何轮次记录")
            r0 = out["rounds"][0]
            self.assertEqual(r0["task"]["code"], TASK_CODE)
            # 任务卡上的经验没被丢弃
            self.assertIn("L-900", [x["id"] for x in r0["task"]["lessons"]])
            # 计划记录真的带上了经验（独立 context 通道）
            ctx = r0["plan"]["task_context"]
            self.assertEqual(ctx["task_code"], TASK_CODE)
            self.assertIn("L-900", [x["id"] for x in ctx["lessons"]])
            self.assertEqual(ctx["total"], 1)
            self.assertFalse(ctx["truncated"])
            # 意图被识别为「按任务卡开发」，下一步技能是 execution
            self.assertEqual(r0["plan"]["intent_status"], "matched")
            self.assertIn("execution", r0["plan"]["next_skills"])

    def test_without_confirmed_lesson_both_places_are_empty(self):
        """负向：抽掉经验后两处皆空——证明不是硬编码。"""
        with sample_copy() as (root, ledger, reg, board):
            target = _fixture(root, ledger, reg, board, [])
            out = goal_loop.run(target, GOAL_ID, intent=ROUND_INTENT)
            r0 = out["rounds"][0]
            self.assertEqual(r0["task"]["lessons"], [])
            self.assertEqual(r0["plan"]["task_context"]["lessons"], [])

    def test_lesson_text_never_enters_intent(self):
        """意图不污染：经验走 context 通道，不进 intent。"""
        lesson = _lesson()
        with sample_copy() as (root, ledger, reg, board):
            target = _fixture(root, ledger, reg, board, [lesson])
            out = goal_loop.run(target, GOAL_ID, intent=ROUND_INTENT)
            r0 = out["rounds"][0]
            intent = r0["plan"]["intent"]
            self.assertNotIn(lesson["insight"], intent)
            self.assertNotIn(lesson["action"], intent)
            # 「踩坑」「经验」都是 ledger_control 的 lesson 意图关键词，
            # 一旦进 intent 就会把实现任务误判成经验复盘。
            self.assertNotIn("踩坑", intent)
            self.assertNotIn("经验", intent)
            self.assertNotIn("ledger-lesson", r0["plan"]["next_skills"])
            self.assertIn("L-900", [x["id"] for x in r0["plan"]["task_context"]["lessons"]])

    def test_unknown_intent_stops_before_planning(self):
        """未知即停：意图未命中固定关键词表时不猜，循环 fail-closed。"""
        with sample_copy() as (root, ledger, reg, board):
            target = _fixture(root, ledger, reg, board, [_lesson()])
            out = goal_loop.run(target, GOAL_ID, intent="今天天气怎么样")
            self.assertEqual(out["verdict"], "blocked")
            self.assertIn("计划停止", out["stop_reason"])
            r0 = out["rounds"][0]
            self.assertIn("plan-fail-closed", r0["checks"])
            self.assertEqual(r0["plan"]["next_skills"], [])
            self.assertEqual(out["commands"], [], "被拦住的一轮不得产出待批准命令")


class LessonRefTest(unittest.TestCase):
    """goal_loop._lesson_refs 的白名单与截断策略（纯函数级）。"""

    def test_whitelist_only(self):
        task = {"code": "C.1", "lessons": [{
            "id": "L-001", "title": "t", "insight": "i", "action": "a",
            "scope": {"projects": ["P"]}, "source_events": [1],
            "from_candidate": "LC-X", "evidence": ["docs/x.md"],
        }]}
        view = goal_loop._lesson_refs(task)
        self.assertEqual(len(view["lessons"]), 1)
        self.assertEqual(set(view["lessons"][0]), {"id", "title", "insight", "action"})

    def test_priority_puts_code_match_first(self):
        task = {"code": "C.1", "project": "P", "domain": "D", "level": "L2",
                "lessons": [
                    {"id": "L-002", "title": "t", "insight": "i", "action": "a",
                     "scope": {"projects": ["OTHER"]}},
                    {"id": "L-001", "title": "t", "insight": "i", "action": "a",
                     "scope": {"capabilities": ["C.1"]}},
                    {"id": "L-003", "title": "t", "insight": "i", "action": "a",
                     "scope": {"domains": ["D"]}},
                ]}
        view = goal_loop._lesson_refs(task)
        self.assertEqual([x["id"] for x in view["lessons"]],
                         ["L-001", "L-003", "L-002"])

    def test_cap_and_visible_truncation(self):
        task = {"code": "C.1", "lessons": [
            {"id": f"L-{i:03d}", "title": "t", "insight": "i", "action": "a"}
            for i in range(1, 16)]}
        view = goal_loop._lesson_refs(task)
        self.assertEqual(view["total"], 15)
        self.assertEqual(len(view["lessons"]), goal_loop.LESSON_MAX_REFS)
        self.assertTrue(view["truncated"])
        # 被截断的条目必须可见，不静默丢
        self.assertEqual(view["dropped"],
                         [f"L-{i:03d}" for i in range(11, 16)])

    def test_malformed_entries_are_skipped(self):
        task = {"code": "C.1", "lessons": [
            "not-a-dict", {"title": "无 id"}, {"id": "L-001", "title": "t",
                                                "insight": "i", "action": "a"}]}
        view = goal_loop._lesson_refs(task)
        self.assertEqual([x["id"] for x in view["lessons"]], ["L-001"])
        self.assertEqual(view["total"], 1)


if __name__ == "__main__":
    unittest.main()
