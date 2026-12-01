"""METHOD.GOV.ANALYTICS.14 专属看板契约：热力图/趋势/证据链/What-if。

从 test_board_views.py 拆出：`test_board_analytics_contract` 的方法名明确
归属 ANALYTICS.14，此前被 BOARD/VISUAL/WORKBENCH 三条记录重复领取。
"""
from __future__ import annotations
MODULE_ID = "views"

import unittest
from pathlib import Path

from _base import ROOT

TEMPLATE = ROOT / "templates" / "index.html.template"


class BoardAnalyticsViewsTest(unittest.TestCase):

    def test_board_analytics_contract(self):
        """v2.11.0：热力图 / 趋势 / 卡片墙 / 证据链 / What-if 都是契约。"""
        html = TEMPLATE.read_text(encoding="utf-8")
        for needle in (
            'data-v="heatmap"', 'data-v="trend"', 'data-v="lineage"', 'data-v="queue"',
            'function renderHeatmap(', 'function renderTrend(',
            'function renderLineage(', 'function renderLineageD3(',
            'function renderQueue(', 'function renderEvidenceChain(',
            'function ensureAnalytics(', 'function recomputeHealth(',
            'function applyWhatIf(', 'function markChanges(',
            'maturity-analytics/1', 'localStorage', 'whatIf',
            'data-tier="', 'data-whatif="', "classList.add('changed')",
            'health-dim', 'class="heat-grid"', 'class="queue-wall"',
        ):
            self.assertIn(needle, html, needle)
        for v in ('workbench', 'heatmap', 'trend', 'lineage', 'queue', 'work',
                  'capability', 'all', 'design', 'diagram', 'flow',
                  'timeline', 'modules', 'arch', 'history', 'lessons', 'glossary', 'pending'):
            self.assertIn(f'data-v="{v}"', html, v)


if __name__ == "__main__":
    unittest.main()
