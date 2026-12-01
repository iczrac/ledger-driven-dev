"""METHOD.GOV.WORKBENCH.13 专属契约：默认落点=工作台，给结论和入口。

从 test_board_views.py 拆出：让 WORKBENCH.13 的证据集合独立，
且自有断言行使可核对的 Python 载体（board_contract.py）。
"""
from __future__ import annotations
MODULE_ID = "views"

import sys
import unittest
from pathlib import Path

from _base import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
from board_contract import WORKBENCH_NEEDLES, view_contract_missing  # noqa: E402

TEMPLATE = ROOT / "templates" / "index.html.template"


class BoardWorkbenchViewsTest(unittest.TestCase):

    def test_board_workbench_contract(self):
        """v2.10.0：默认落点是工作台，而不是账本列表；工作台必须给结论和入口。"""
        html = TEMPLATE.read_text(encoding="utf-8")
        self.assertEqual(view_contract_missing(html, WORKBENCH_NEEDLES), [])
        self.assertLess(html.index('data-v="workbench"'),
                        html.index('data-v="all"'),
                        "工作台应排在全部条目之前")
        # 原有 data-v 一个不能少：突破框架不等于拆契约。
        for v in ('all', 'workbench', 'work', 'pending', 'design', 'diagram',
                  'flow', 'timeline', 'modules', 'arch', 'capability',
                  'history', 'lessons', 'glossary'):
            self.assertIn(f'data-v="{v}"', html, v)


if __name__ == "__main__":
    unittest.main()
