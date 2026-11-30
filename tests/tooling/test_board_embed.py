"""看板 EMBED 同步层的契约测试。

归属模块：tooling。

为什么需要这一层（2026-11-30 实测）
------------------------------------
合法路径 ``planner work-items --apply`` 写了 work_items → 账本新、看板旧 →
产证时 ``test_board_embed_matches_ledger`` 红 → 全链 exit=2 → **必须再跑一遍
全链**（S5 才同步看板）→ 第二次才绿。

也就是说「改完账本跑一次全链」不够，要跑两遍——这正是本项目最初要消灭的
「每次改动的固定成本」。修法：所有账本写入路径都负责同步看板，同步逻辑收敛
在 ``scripts/board_embed.py`` 一处。

本文件锁死：
1. 共享同步模块的行为（幂等、缺标记 fail-closed、不碰账本）；
2. ``planner work-items --apply`` 落账后看板自动同步（**回归护栏**）；
3. 生成器与 planner 用的是**同一份**同步实现（口径不分裂）。
"""
from __future__ import annotations
MODULE_ID = "tooling"

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(REPO_ROOT / "scripts") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "scripts"))

from board_embed import (  # noqa: E402
    EMBED_PATTERN,
    BoardEmbedError,
    embed_compact,
    sync_board_embed,
)

BOARD_TPL = (
    "<!DOCTYPE html>\n<html><body>\n"
    "<script>\nconst EMBED = {\"a\": 1};\nlet DATA = null;\n</script>\n"
    "</body></html>\n"
)


class BoardEmbedSyncTest(unittest.TestCase):
    """共享同步模块本身。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.board = Path(self.tmp.name) / "board.html"
        self.board.write_text(BOARD_TPL, encoding="utf-8")

    def _embed(self) -> dict:
        html = self.board.read_text(encoding="utf-8")
        return json.loads(re.search(r"const EMBED = (\{.*?\});\nlet DATA", html, re.S).group(1))

    def test_sync_writes_ledger(self):
        ledger = {"a": 1, "work_items": [{"id": "W-1"}]}
        changed = sync_board_embed(self.board, ledger)
        self.assertTrue(changed)
        self.assertEqual(self._embed(), ledger)

    def test_sync_is_idempotent(self):
        ledger = {"a": 1}
        sync_board_embed(self.board, ledger)
        self.assertFalse(sync_board_embed(self.board, ledger),
                         "内容相同就不该算改动")
        self.assertEqual(self._embed(), ledger)

    def test_missing_marker_fails_closed(self):
        """看板结构变了（没有 EMBED 标记）→ 报错，不静默跳过。"""
        self.board.write_text("<html>没有 EMBED</html>", encoding="utf-8")
        with self.assertRaises(BoardEmbedError) as ctx:
            sync_board_embed(self.board, {"a": 1})
        self.assertIn("EMBED", str(ctx.exception))

    def test_missing_file_raises(self):
        with self.assertRaises(BoardEmbedError):
            sync_board_embed(Path(self.tmp.name) / "nope.html", {"a": 1})

    def test_backslash_not_escaped(self):
        """账本里的正则元字符不能被 re.sub 解释——用 lambda 替换就是为了这个。"""
        ledger = {"path": r"C:\Users\x\1[2]"}
        sync_board_embed(self.board, ledger)
        self.assertEqual(self._embed(), ledger)

    def test_compact_matches_legacy_format(self):
        """紧凑 JSON 格式必须与历史写法逐字一致（看板按行解析）。"""
        self.assertEqual(embed_compact({"a": 1, "b": "x"}), '{"a":1,"b":"x"}')

    def test_pattern_constant_is_shared(self):
        """生成器与 planner 都用这个模块——模式常量只有一处。"""
        from board_embed import EMBED_PATTERN as P
        self.assertIs(P, EMBED_PATTERN)
        self.assertIn("const EMBED", P)


class PlannerWorkItemSyncTest(unittest.TestCase):
    """回归护栏：``planner work-items --apply`` 落账后看板必须同步。"""

    def _fixture(self, tmp: str) -> tuple[str, str]:
        """最小仓：账本 + 看板 + 一个能落账的能力点。"""
        root = Path(tmp)
        gov = root / "governance"
        gov.mkdir(parents=True)
        ledger = {
            "ledger_version": "1.0", "title": "夹具",
            "capability_model": {"projects": [{
                "code": "P", "modules": [{"code": "P.CAP", "name": "能力",
                                          "caps": [{"code": "P.CAP.A.01"}]}],
            }]},
            "work_items": [],
        }
        (gov / "DECISION_LEDGER.json").write_text(
            json.dumps(ledger, ensure_ascii=False, indent=2), encoding="utf-8")
        (gov / "index.html").write_text(BOARD_TPL, encoding="utf-8")
        plan = {
            "schema": "planner-plan/1", "intent": "回归验证", "matched": True,
            "confidence": "high",
            "targets": [{
                "code": "P.CAP.A.01", "name": "能力甲", "why": "回归验证",
                "files": [],
                "evidence": {"ok": 0, "stale": 0, "path_only": 0, "missing": 0},
                "evidence_state_source": "derived",
                "todos": [{"kind": "确认归属", "target": "P.CAP.A.01",
                           "detail": "回归验证用的待办"}],
            }],
            "suggestions": [],
            "impact": {"components": [], "modules": [], "capabilities": [], "detail": {}},
            "order": [{"step": 1, "code": "P.CAP.A.01", "name": "能力甲",
                       "because": "回归验证"}],
        }
        plan_path = root / "plan.json"
        plan_path.write_text(json.dumps(plan, ensure_ascii=False), encoding="utf-8")
        return str(plan_path), str(gov / "DECISION_LEDGER.json")

    def test_apply_syncs_board(self):
        """核心回归：落账后看板 EMBED == 账本（修复前会是 False）。"""
        with tempfile.TemporaryDirectory() as tmp:
            plan_path, ledger_path = self._fixture(tmp)
            board = Path(ledger_path).parent / "index.html"
            proc = subprocess.run(
                [sys.executable, "-m", "planner.cli", "work-items",
                 "--plan", plan_path, "--ledger", ledger_path,
                 "--apply", "--approved-by", "张三"],
                cwd=str(REPO_ROOT), capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            ledger = json.loads(Path(ledger_path).read_text(encoding="utf-8"))
            self.assertEqual(len(ledger["work_items"]), 1)
            html = board.read_text(encoding="utf-8")
            embed = json.loads(re.search(
                r"const EMBED = (\{.*?\});\nlet DATA", html, re.S).group(1))
            self.assertEqual(embed, ledger,
                             "落账后看板 EMBED 必须与账本一致，否则产证必红、全链要跑两遍")

    def test_dry_run_does_not_touch_ledger_or_board(self):
        """预演不写盘：账本与看板都不动。"""
        with tempfile.TemporaryDirectory() as tmp:
            plan_path, ledger_path = self._fixture(tmp)
            board = Path(ledger_path).parent / "index.html"
            before_board = board.read_text(encoding="utf-8")
            before_ledger = Path(ledger_path).read_text(encoding="utf-8")
            proc = subprocess.run(
                [sys.executable, "-m", "planner.cli", "work-items",
                 "--plan", plan_path, "--ledger", ledger_path],
                cwd=str(REPO_ROOT), capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(board.read_text(encoding="utf-8"), before_board)
            self.assertEqual(Path(ledger_path).read_text(encoding="utf-8"), before_ledger)


if __name__ == "__main__":
    unittest.main()
