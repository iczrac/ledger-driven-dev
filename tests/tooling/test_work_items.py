"""tests/tooling/test_work_items.py — planner 待办 → 账本 work_items 的落地纪律。

覆盖三层：
1. 纯函数层（scripts/work_item.py）：确定性 id / 幂等 / fail-closed / 关闭条件；
2. 编排层（planner.cli work-items）：dry-run 不写盘、--apply 需批准人、原子落盘；
3. 治理红线：能力码不在账本里一条都不落；人填字段不被机器覆盖。

MODULE_ID = "tooling"
"""
from __future__ import annotations

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from scripts.work_item import (          # noqa: E402
    CLOSE_CONDITION,
    ID_PREFIX,
    SOURCE_PLANNED,
    build_work_items,
    fingerprint,
    plan_work_items,
    sync_work_items,
    work_item_id,
)
from planner.plan import (               # noqa: E402
    SCHEMA as PLAN_SCHEMA,
    TODO_ADD_FILE,
    TODO_BIND_DIGEST,
    TODO_CONFIRM_OWNER,
    TODO_RETAKE,
)

MODULE_ID = "tooling"

CODE = "METHOD.GOV.EVIDENCE.20"


def _cap(code: str = CODE) -> dict:
    """账本里一个最小能力点：cap_index / valid_scopes 能认出来。"""
    parts = code.split(".")
    return {
        "code": code,
        "title": "证据能力",
        "doc_index": {"unit_tests": [{"path": "tests/tooling/test_work_items.py"}]},
        "_project": parts[0] + "." + parts[1],
        "_module": ".".join(parts[:3]),
    }


def _ledger(codes: list[str] | None = None) -> dict:
    codes = codes if codes is not None else [CODE]
    caps = [_cap(c) for c in codes]
    return {
        "schema": "decision-ledger/6",
        "capability_model": {
            "projects": [{
                "code": "METHOD",
                "name": "方法论",
                "modules": [{
                    "code": "METHOD.GOV.EVIDENCE",
                    "name": "证据",
                    "caps": caps,
                }],
            }],
        },
        "work_items": [],
    }


def _plan(code: str = CODE, kind: str = TODO_ADD_FILE,
          target: str = "docs/evidence/foo.md") -> dict:
    return {
        "schema": PLAN_SCHEMA,
        "intent": "补一份缺失的证据文件",
        "confidence": 0.9,
        "targets": [{
            "code": code,
            "todos": [{"kind": kind, "target": target,
                       "detail": "证据文件不在仓库里，账本却说它支撑着能力"}],
        }],
    }


class BuildWorkItemsTest(unittest.TestCase):
    """纯函数层：id 确定性、fail-closed、关闭条件。"""

    def test_id_is_deterministic_and_prefixed(self):
        a = build_work_items(_plan())
        b = build_work_items(_plan())
        self.assertEqual(a, b)                      # 同一 plan 重跑 → 逐字节一致
        self.assertTrue(a[0]["id"].startswith(f"{ID_PREFIX}METHOD-GOV-EVIDENCE-20-FILE-"))
        self.assertNotIn("2026", a[0]["id"])        # 没有时间戳
        self.assertNotEqual(a[0]["id"], work_item_id(CODE, TODO_RETAKE, "x"))

    def test_unknown_kind_raises(self):
        plan = _plan(kind="not_a_kind")
        with self.assertRaises(ValueError):
            build_work_items(plan)

    def test_bad_schema_raises(self):
        plan = _plan()
        plan["schema"] = "planner-plan/999"
        with self.assertRaises(ValueError):
            build_work_items(plan)

    def test_bad_targets_raises(self):
        plan = _plan()
        plan["targets"] = "nope"
        with self.assertRaises(ValueError):
            build_work_items(plan)
        plan["targets"] = [{"code": ""}]
        with self.assertRaises(ValueError):
            build_work_items(plan)

    def test_close_condition_matches_kind(self):
        items = build_work_items(_plan(kind=TODO_ADD_FILE,
                                       target="docs/evidence/foo.md"))
        self.assertEqual(items[0]["close_condition"],
                         {"kind": "file_exists", "path": "docs/evidence/foo.md"})
        items = build_work_items(_plan(kind=TODO_CONFIRM_OWNER,
                                       target=CODE))
        cc = items[0]["close_condition"]
        self.assertEqual(cc["kind"], "manual")
        self.assertEqual(cc["gate"], "owner_confirmed")
        self.assertEqual(cc["capability"], CODE)
        # 四种待办的关闭条件互不相同（不抄成同一个 capability_verified）
        kinds = {TODO_ADD_FILE, TODO_RETAKE, TODO_BIND_DIGEST, TODO_CONFIRM_OWNER}
        gates = {json.dumps(CLOSE_CONDITION[k], sort_keys=True) for k in kinds}
        self.assertEqual(len(gates), len(kinds))

    def test_severity_honest(self):
        self.assertEqual(build_work_items(_plan(kind=TODO_ADD_FILE))[0]["severity"], "high")
        self.assertEqual(build_work_items(_plan(kind=TODO_RETAKE))[0]["severity"], "high")
        self.assertEqual(build_work_items(_plan(kind=TODO_BIND_DIGEST))[0]["severity"], "med")
        # 「归属不清」与缺文件/重取证据同级：证据被冒领时，L5 绿灯是假的
        # （实测 BOARD.11 / VISUAL.12 / WORKBENCH.13 三个共用同一份证据）。
        self.assertEqual(build_work_items(_plan(kind=TODO_CONFIRM_OWNER))[0]["severity"], "high")

    def test_duplicate_todo_in_plan_deduped(self):
        plan = _plan()
        plan["targets"][0]["todos"].append(
            {"kind": TODO_ADD_FILE, "target": "docs/evidence/foo.md",
             "detail": "同一条待办说两遍"})
        items = build_work_items(plan)
        self.assertEqual(len(items), 1)

    def test_confirmation_left_empty_if_not_given(self):
        item = build_work_items(_plan())[0]
        self.assertEqual(item["confirmation"],
                         {"approved_by": "", "at": "",
                          "restatement_sha256": "", "goal_sha256": ""})

    def test_source_is_planned_not_derived(self):
        """规划待办不挂 source=derived——不被绑定门禁顺手改写或关闭。"""
        item = build_work_items(_plan())[0]
        self.assertEqual(item["source"], SOURCE_PLANNED)


class PlanWorkItemsTest(unittest.TestCase):
    """预演报告：四类结果一类都不静默吞掉。"""

    def test_created_rejected_skipped_stale(self):
        ledger = _ledger([CODE, "METHOD.GOV.BOARD.11"])
        items = build_work_items(_plan())
        wid = items[0]["id"]

        report = plan_work_items(ledger, _plan())
        self.assertEqual(report["created_count"], 1)
        self.assertEqual(report["rejected_count"], 0)

        # 未知能力码 → 拒绝，一条都不给建
        report = plan_work_items(ledger, _plan(code="METHOD.GOV.NOPE.99"))
        self.assertEqual(report["created_count"], 0)
        self.assertEqual(report["rejected_count"], 1)

        # 已落过账 → skipped；内容摘要没变 → 不报漂移
        ledger["work_items"] = items
        report = plan_work_items(ledger, _plan())
        self.assertEqual(report["skipped_count"], 1)
        self.assertEqual(report["stale_count"], 0)

        # 同 id 内容漂移 → 报 stale，但不覆盖
        drifted = copy.deepcopy(items)
        drifted[0]["detail"] = "措辞变了"
        drifted[0]["derived_from"]["fingerprint"] = fingerprint(drifted[0])
        ledger["work_items"] = drifted
        report = plan_work_items(ledger, _plan())
        self.assertEqual(report["skipped_count"], 1)
        self.assertEqual(report["stale_count"], 1)


class SyncWorkItemsTest(unittest.TestCase):
    """落账：只写新增、幂等、人填字段不被机器抹掉。"""

    def test_sync_then_idempotent(self):
        ledger = _ledger()
        new_ledger, report = sync_work_items(ledger, _plan())
        self.assertEqual(report["created_count"], 1)
        self.assertEqual(len(new_ledger["work_items"]), 1)

        # 第二次跑同一份 plan：不重复落（幂等判据是 id 存在性）
        again_ledger, report = sync_work_items(copy.deepcopy(new_ledger), _plan())
        self.assertEqual(report["created_count"], 0)
        self.assertEqual(len(again_ledger["work_items"]), 1)
        self.assertEqual(again_ledger["work_items"][0]["id"],
                         new_ledger["work_items"][0]["id"])

    def test_human_fields_survive_drift(self):
        """id 已存在但内容漂移：不自动覆盖已落账条目（人填的 owner 不能被抹）。"""
        ledger = _ledger()
        ledger, _ = sync_work_items(ledger, _plan())
        ledger["work_items"][0]["owner"] = "iczrac"
        drifted_plan = _plan()
        drifted_plan["targets"][0]["todos"][0]["detail"] = "规划侧改了措辞"
        again, report = sync_work_items(ledger, drifted_plan)
        self.assertEqual(report["created_count"], 0)
        self.assertEqual(again["work_items"][0]["owner"], "iczrac")
        self.assertEqual(report["stale_count"], 1)   # 漂移报出来，不覆盖

    def test_rejected_never_enters_ledger(self):
        ledger = _ledger([CODE])
        new_ledger, report = sync_work_items(ledger, _plan(code="METHOD.GOV.NOPE.99"))
        self.assertEqual(report["rejected_count"], 1)
        self.assertEqual(new_ledger.get("work_items"), [])   # 一条都不落


class CliWorkItemsTest(unittest.TestCase):
    """编排层：dry-run / --apply 纪律 / 原子落盘。"""

    def _write(self, dir_: Path, name: str, data: dict) -> str:
        p = dir_ / name
        p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return str(p)

    def _run(self, *cli_args: str) -> subprocess.CompletedProcess:
        return subprocess.run(
            [sys.executable, "-m", "planner.cli", "work-items", *cli_args],
            capture_output=True, text=True, cwd=str(_ROOT))

    def test_dry_run_does_not_touch_ledger(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            plan_p = self._write(d, "plan.json", _plan())
            led_p = self._write(d, "DECISION_LEDGER.json", _ledger())
            before = Path(led_p).read_text(encoding="utf-8")
            r = self._run("--plan", plan_p, "--ledger", led_p)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertIn("created=1", r.stdout)
            self.assertEqual(Path(led_p).read_text(encoding="utf-8"), before)

    def test_apply_requires_approved_by(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            plan_p = self._write(d, "plan.json", _plan())
            led_p = self._write(d, "DECISION_LEDGER.json", _ledger())
            r = self._run("--plan", plan_p, "--ledger", led_p, "--apply")
            self.assertEqual(r.returncode, 1)          # 不擅自代批
            self.assertNotIn("created=1", r.stdout)    # 没落账

    def test_apply_writes_and_is_idempotent(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            plan_p = self._write(d, "plan.json", _plan())
            led_p = self._write(d, "DECISION_LEDGER.json", _ledger())
            r1 = self._run("--plan", plan_p, "--ledger", led_p,
                           "--apply", "--approved-by", "iczrac")
            self.assertEqual(r1.returncode, 0, r1.stderr)
            ledger = json.loads(Path(led_p).read_text(encoding="utf-8"))
            self.assertEqual(len(ledger["work_items"]), 1)
            self.assertEqual(ledger["work_items"][0]["confirmation"]["approved_by"],
                             "iczrac")
            # 没有 .tmp 残留（原子替换）
            self.assertEqual([p.name for p in d.iterdir() if "tmp" in p.name], [])
            # 再跑一遍：幂等，不重复落
            r2 = self._run("--plan", plan_p, "--ledger", led_p,
                           "--apply", "--approved-by", "iczrac")
            self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertIn("created=0", r2.stdout)
            ledger2 = json.loads(Path(led_p).read_text(encoding="utf-8"))
            self.assertEqual(len(ledger2["work_items"]), 1)

    def test_apply_rejects_unknown_capability(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            plan_p = self._write(d, "plan.json", _plan(code="METHOD.GOV.NOPE.99"))
            led_p = self._write(d, "DECISION_LEDGER.json", _ledger())
            before = Path(led_p).read_text(encoding="utf-8")
            r = self._run("--plan", plan_p, "--ledger", led_p,
                          "--apply", "--approved-by", "iczrac")
            self.assertEqual(r.returncode, 2)          # fail-closed：校验失败
            self.assertEqual(Path(led_p).read_text(encoding="utf-8"), before)

    def test_bad_plan_schema_is_check_failure(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            bad = _plan()
            bad["schema"] = "planner-plan/999"
            plan_p = self._write(d, "plan.json", bad)
            led_p = self._write(d, "DECISION_LEDGER.json", _ledger())
            r = self._run("--plan", plan_p, "--ledger", led_p)
            self.assertEqual(r.returncode, 2)

    def test_missing_files_are_usage_error(self):
        r = self._run("--plan", "/no/such/plan.json",
                      "--ledger", "/no/such/ledger.json")
        self.assertEqual(r.returncode, 1)

    def test_no_tmp_left_behind_on_success(self):
        """os.replace 之后同目录不允许残留临时文件（防孤儿半份账本）。"""
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            plan_p = self._write(d, "plan.json", _plan())
            led_p = self._write(d, "DECISION_LEDGER.json", _ledger())
            self._run("--plan", plan_p, "--ledger", led_p,
                      "--apply", "--approved-by", "iczrac")
            leftovers = [p.name for p in d.iterdir()
                         if p.name.endswith(".tmp-workitems")]
            self.assertEqual(leftovers, [])


if __name__ == "__main__":
    unittest.main()
