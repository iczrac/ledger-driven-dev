"""METHOD.GOV.VISUAL.12 专属契约：理念可见、架构与数据流可复算。

从 test_board_views.py 拆出：让 VISUAL.12 的证据集合不再与 BOARD.11 /
WORKBENCH.13 撞车，且自有断言行使可核对的 Python 载体（board_contract.py）。
"""
from __future__ import annotations
MODULE_ID = "views"

import sys
import unittest
from pathlib import Path

from _base import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
from board_contract import (GOAL_WINDOW_NEEDLES, VISUAL_NEEDLES,  # noqa: E402
                            view_contract_missing)

TEMPLATE = ROOT / "templates" / "index.html.template"


class BoardVisualViewsTest(unittest.TestCase):

    def test_board_visual_contract(self):
        """v2.9.0：理念可见、架构与数据流可复算，不能退化成手写装饰图。"""
        html = TEMPLATE.read_text(encoding="utf-8")
        self.assertEqual(view_contract_missing(html, VISUAL_NEEDLES), [])

    def test_goal_alignment_window_contract(self):
        """v2.32.0：目标对齐窗口必须落在模板/Python 载体上，不是口头承诺。"""
        html = TEMPLATE.read_text(encoding="utf-8")
        self.assertEqual(view_contract_missing(html, GOAL_WINDOW_NEEDLES), [])


if __name__ == "__main__":
    unittest.main()
