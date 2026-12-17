"""确认门（画图纸前人必须点头）的契约测试，含负向探针。

归属模块：tooling（辅助工具链）。随全量门禁的 stage_tests 一同运行。

为什么要有这些测试
------------------
确认门此前是「造好了但没人消费」的死代码：``blueprint/cli.py`` 的出图命令
零校验，谁都能画。本测试把「没确认不许画图」这个行为**锁死**，防止后续
迭代悄悄退化成可绕过。

负向探针是本项目反复踩过的坑所在：只测正常路径的门禁等于没有门禁。所以
每条放行路径都配一条阻断路径。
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

from blueprint.gate import (  # noqa: E402
    EXIT_BLOCKED, GATE_SCHEMA, STATE_CONFIRMED, STATE_STALE, STATE_UNCONFIRMED,
    evaluate, gate_note, load_intent, require_confirmation,
)
from blueprint.render_intent import goal_sha256, restatement_sha256  # noqa: E402


def _base_intent() -> dict:
    """一份最小但完整的 intent：原话、复述、目标、判据、四张图。"""
    return {
        "schema": "intent-restate/0",
        "raw_intent": "画模块图这一行做样板",
        "restatement": "用现成的 contains 边做模块图样板，验证四状态可比。",
        "intents": ["code"],
        "capabilities": [],
        "write_scope": ["none"],
        "open_questions": [],
        "goal": {
            "description": "验证统一布局与四状态可比",
            "success_criteria": [
                {"id": "c1", "metric": "invariant_all", "op": "eq", "target": True},
            ],
        },
        "blueprints": [
            {"id": "goal", "name": "目标图", "audience": "你", "question": "要达成什么"},
            {"id": "map", "name": "架构地图", "audience": "开发者", "question": "长什么样"},
            {"id": "evidence", "name": "证据图", "audience": "审计", "question": "靠什么撑着"},
            {"id": "work", "name": "工作图", "audience": "执行者", "question": "做什么"},
        ],
    }


def _confirmed_intent() -> dict:
    """在 _base_intent 上写入一份与当前内容一致的确认（模拟人点头）。"""
    intent = _base_intent()
    intent["confirmation"] = {
        "approved_by": "tester",
        "at": "2026-01-01T00:00:00Z",
        "restatement_sha256": restatement_sha256(intent),
        "goal_sha256": goal_sha256(intent),
    }
    return intent


class GateEvaluateTest(unittest.TestCase):
    """三态判定本身。"""

    def test_unconfirmed_blocks(self):
        result = evaluate(_base_intent())
        self.assertEqual(result["state"], STATE_UNCONFIRMED)
        self.assertTrue(result["blocked"])
        self.assertTrue(result["reasons"])

    def test_confirmed_passes(self):
        result = evaluate(_confirmed_intent())
        self.assertEqual(result["state"], STATE_CONFIRMED)
        self.assertFalse(result["blocked"])
        self.assertEqual(result["approved_by"], "tester")

    def test_restatement_change_makes_stale(self):
        intent = _confirmed_intent()
        intent["restatement"] = intent["restatement"] + "（改了）"
        result = evaluate(intent)
        self.assertEqual(result["state"], STATE_STALE)
        self.assertTrue(result["blocked"])
        self.assertIn("restatement", result["stale_reasons"])

    def test_goal_change_makes_stale(self):
        intent = _confirmed_intent()
        intent["goal"]["success_criteria"][0]["target"] = False
        result = evaluate(intent)
        self.assertEqual(result["state"], STATE_STALE)
        self.assertTrue(result["blocked"])
        self.assertIn("goal", result["stale_reasons"])

    def test_schema_is_stable(self):
        self.assertEqual(evaluate(_base_intent())["schema"], GATE_SCHEMA)

    def test_note_mentions_reason(self):
        note = gate_note(evaluate(_base_intent()))
        self.assertIn("确认门阻断", note)
        note_ok = gate_note(evaluate(_confirmed_intent()))
        self.assertIn("确认门通过", note_ok)


class GateLoadTest(unittest.TestCase):
    """读文件的失败路径必须 fail-closed，不得当成「已确认」。"""

    def test_missing_file_blocks(self):
        result = require_confirmation("/tmp/definitely-not-exist-intent.json")
        self.assertTrue(result["blocked"])
        self.assertEqual(result["state"], STATE_UNCONFIRMED)

    def test_non_object_root_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "bad.json"
            p.write_text("[1, 2, 3]", encoding="utf-8")
            result = require_confirmation(p)
        self.assertTrue(result["blocked"])

    def test_broken_json_blocks(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "broken.json"
            p.write_text("{not json", encoding="utf-8")
            result = require_confirmation(p)
        self.assertTrue(result["blocked"])

    def test_load_intent_raises_on_missing(self):
        with self.assertRaises(ValueError):
            load_intent("/tmp/definitely-not-exist-intent.json")


class GateCliTest(unittest.TestCase):
    """CLI 层：gate 子命令 + 出图命令真的被拦住。"""

    def _run(self, *args: str, cwd: str | None = None) -> subprocess.CompletedProcess:
        # cwd 决定「默认消费哪份 intent.json」；换目录时用 PYTHONPATH 找包。
        import os
        env = dict(os.environ, PYTHONPATH=str(REPO_ROOT))
        return subprocess.run(
            [sys.executable, "-m", "blueprint.cli", *args],
            cwd=cwd or str(REPO_ROOT), capture_output=True, text=True, env=env)

    def _write(self, tmp: str, name: str, data: dict) -> str:
        p = Path(tmp) / name
        p.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return str(p)

    def test_gate_subcommand_confirmed_exit_zero(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp, "ok.json", _confirmed_intent())
            proc = self._run("gate", "--intent-file", path)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("确认门通过", proc.stdout)

    def test_gate_subcommand_unconfirmed_exit_two(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp, "no.json", _base_intent())
            proc = self._run("gate", "--intent-file", path)
        self.assertEqual(proc.returncode, EXIT_BLOCKED)
        self.assertIn("确认门阻断", proc.stdout)

    def test_gate_json_output_has_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = self._write(tmp, "ok.json", _confirmed_intent())
            proc = self._run("gate", "--intent-file", path, "--json")
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["state"], STATE_CONFIRMED)
        self.assertFalse(payload["blocked"])

    def _graph(self, tmp: str) -> str:
        graph = {
            "schema": "blueprint-graph/1",
            "root": ".",
            "nodes": [{"id": "system:root", "type": "system", "label": "根",
                       "path": None, "meta": {}}],
            "edges": [],
        }
        return self._write(tmp, "g.json", graph)

    def test_map_blocked_when_unconfirmed(self):
        """核心负向探针：人没点头，map 必须拒绝出图。"""
        with tempfile.TemporaryDirectory() as tmp:
            graph = self._graph(tmp)
            intent = self._write(tmp, "no.json", _base_intent())
            out = Path(tmp) / "out.html"
            proc = self._run("map", "--graph", graph, "--intent-file", intent,
                             "--out", str(out))
            self.assertEqual(proc.returncode, EXIT_BLOCKED, proc.stderr)
            # 关键：阻断时不得产出任何图纸文件。
            self.assertFalse(out.exists(), "确认门阻断后仍产出了图纸")

    def test_render_blocked_when_stale(self):
        """核心负向探针：确认已失锁，render 必须拒绝出图。"""
        with tempfile.TemporaryDirectory() as tmp:
            graph = self._graph(tmp)
            intent = _confirmed_intent()
            intent["restatement"] = intent["restatement"] + "（事后偷改）"
            path = self._write(tmp, "stale.json", intent)
            out = Path(tmp) / "out.svg"
            proc = self._run("render", "--graph", graph, "--intent-file", path,
                             "--out", str(out))
            self.assertEqual(proc.returncode, EXIT_BLOCKED, proc.stderr)
            self.assertFalse(out.exists(), "确认失锁后仍产出了图纸")

    def test_map_allowed_when_confirmed(self):
        with tempfile.TemporaryDirectory() as tmp:
            graph = self._graph(tmp)
            intent = self._write(tmp, "ok.json", _confirmed_intent())
            out = Path(tmp) / "out.html"
            proc = self._run("map", "--graph", graph, "--intent-file", intent,
                             "--out", str(out))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(out.exists())

    def test_no_intent_anywhere_does_not_block_but_warns(self):
        """不提供 intent 且当前目录也没有时不阻断，但必须明确提示未走门。"""
        with tempfile.TemporaryDirectory() as tmp:
            graph = self._graph(tmp)
            out = Path(tmp) / "out.html"
            proc = self._run("map", "--graph", graph, "--out", str(out), cwd=tmp)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("未走确认门", proc.stderr)
            self.assertTrue(out.exists())

    def test_omitted_flag_still_consumes_cwd_intent(self):
        """不带 --intent-file 不再是绕门捷径：当前目录 intent.json 失锁照样阻断。"""
        with tempfile.TemporaryDirectory() as tmp:
            graph = self._graph(tmp)
            intent = _confirmed_intent()
            intent["restatement"] += "（事后偷改）"
            self._write(tmp, "intent.json", intent)
            out = Path(tmp) / "out.html"
            proc = self._run("map", "--graph", graph, "--out", str(out), cwd=tmp)
            self.assertEqual(proc.returncode, EXIT_BLOCKED, proc.stderr)
            self.assertIn("默认消费", proc.stderr)
            self.assertFalse(out.exists(), "缺省参数绕过了确认门")
            self._write(tmp, "intent.json", _confirmed_intent())
            proc = self._run("map", "--graph", graph, "--out", str(out), cwd=tmp)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertTrue(out.exists())

    def test_focus_and_diff_also_gated(self):
        """所有出图命令都受门禁管辖——不是只有 map。"""
        with tempfile.TemporaryDirectory() as tmp:
            graph = self._graph(tmp)
            intent = self._write(tmp, "no.json", _base_intent())
            proc = self._run("focus", "--graph", graph, "--node", "system:root",
                             "--intent-file", intent)
            self.assertEqual(proc.returncode, EXIT_BLOCKED, proc.stderr)
            proc = self._run("diff", "--before", graph, "--after", graph,
                             "--intent-file", intent)
            self.assertEqual(proc.returncode, EXIT_BLOCKED, proc.stderr)


class GateSecurityBoundaryTest(unittest.TestCase):
    """安全边界的诚实记录：确认门是什么，不是什么。

    本项目的纪律是「不许撒谎」。确认门若被误以为是防篡改机制，那就是
    一种撒谎。所以这里把「挡得住」与「挡不住」都写成断言——挡不住的那条
    将来若改成真签名机制，本测试会失败并提醒更新文档。
    """

    def test_cannot_detect_self_signed_forgery(self):
        """**已知边界**：能写 intent.json 的人可自造「已确认」并重算摘要。

        本门挡的是意外漂移与流程未走完，不是恶意篡改。问责载体是 git 历史。
        若将来引入真签名机制，此测试应失败——那正是我们要的信号。
        """
        from blueprint.render_intent import goal_sha256, restatement_sha256

        intent = _confirmed_intent()
        intent["restatement"] = "偷偷改掉的目标"
        intent["confirmation"] = {
            "approved_by": "not-really-a-human",
            "at": "2026-01-01T00:00:00Z",
            "restatement_sha256": restatement_sha256(intent),
            "goal_sha256": goal_sha256(intent),
        }
        result = evaluate(intent)
        # 现状：挡不住，如实记录。
        self.assertFalse(result["blocked"])
        self.assertEqual(result["state"], STATE_CONFIRMED)

    def test_blocks_accidental_drift(self):
        """对照项：意外漂移确实被挡住——这才是本门的实际职责。"""
        intent = _confirmed_intent()
        intent["restatement"] = "不小心改了个字"
        self.assertTrue(evaluate(intent)["blocked"])

    def test_blocks_missing_approver(self):
        """对照项：批准人缺失时即便摘要正确也挡住。"""
        intent = _confirmed_intent()
        intent["confirmation"].pop("approved_by")
        self.assertTrue(evaluate(intent)["blocked"])

    def test_blocks_tampered_digest(self):
        """对照项：摘要被篡改（伪造但没重算）时挡住。"""
        intent = _confirmed_intent()
        intent["confirmation"]["restatement_sha256"] = "0" * 64
        self.assertTrue(evaluate(intent)["blocked"])


class GateNoRegressionTest(unittest.TestCase):
    """既有行为不许被门禁改坏。"""

    def test_confirm_subcommand_still_works(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "i.json"
            p.write_text(json.dumps(_base_intent(), ensure_ascii=False),
                         encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-m", "blueprint.cli", "confirm",
                 "--intent-file", str(p), "--json"],
                cwd=str(REPO_ROOT), capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("confirmed", proc.stdout)

    def test_impact_not_gated(self):
        """impact 是计算不是出图，不受门禁管辖（否则会误伤既有流程）。"""
        with tempfile.TemporaryDirectory() as tmp:
            graph = {
                "schema": "blueprint-graph/1", "root": ".",
                "nodes": [{"id": "system:root", "type": "system", "label": "根",
                           "path": None, "meta": {}}],
                "edges": [],
            }
            p = Path(tmp) / "g.json"
            p.write_text(json.dumps(graph), encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-m", "blueprint.cli", "impact",
                 "--graph", str(p), "--node", "system:root"],
                cwd=str(REPO_ROOT), capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)


if __name__ == "__main__":
    unittest.main()
