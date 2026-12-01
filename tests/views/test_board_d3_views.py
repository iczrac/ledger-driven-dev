"""METHOD.GOV.D3.15 专属看板契约：本地 D3 离线、可降级、无 CDN。

从 test_board_views.py 拆出：`test_local_d3_contract` 的方法名明确
归属 D3.15，此前被多条记录重复领取。
"""
from __future__ import annotations
MODULE_ID = "views"

import unittest
from pathlib import Path

from _base import ROOT

TEMPLATE = ROOT / "templates" / "index.html.template"


class BoardD3ViewsTest(unittest.TestCase):

    def test_local_d3_contract(self):
        """v2.12.0：D3 必须本地、离线、可降级；不允许 CDN 或运行时下载。"""
        html = TEMPLATE.read_text(encoding="utf-8")
        vendor = ROOT / "templates" / "vendor" / "d3.v7.min.js"
        self.assertTrue(vendor.is_file(), "缺少本地 D3 文件")
        self.assertIn('<script src="vendor/d3.v7.min.js"></script>', html)
        self.assertNotIn("https://cdn.jsdelivr.net", html)
        self.assertNotIn("https://d3js.org/d3", html)
        body = vendor.read_text(encoding="utf-8")
        self.assertIn("v7.", body[:120], "D3 版本标记缺失")
        self.assertGreater(len(body), 200_000, "D3 文件疑似截断")
        for needle in ('function hasD3(', 'function renderTrendD3(',
                       'function renderHeatmapD3(', 'function renderLineageD3(',
                       'function deriveLineage(', 'trace-lineage/1'):
            self.assertIn(needle, html, needle)


if __name__ == "__main__":
    unittest.main()
