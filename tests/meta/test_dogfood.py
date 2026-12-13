"""方法仓自举闭环守门测试（A→B）。

A：账本必须反映真实开发历史——含治理版本绑定 + v2.4/2.5/2.6 三条发版决策。
B：看板术语视图必须消费本体投影，而非纯硬编码常量。

这两条在 v2.7.0 之前都是红的：账本停在 v2.3.0、无 governance_meta，
看板 GLOSSARY 是模板内写死的 21 条概念解说。
"""
MODULE_ID = "meta"
import json
import re
import sys
import unittest
from pathlib import Path

from _base import ROOT, existing_board

sys.path.insert(0, str(ROOT / "scripts"))
from goal_window import build_goal_window, timeline_projection  # noqa: E402
from upgrade import METHOD_VERSION  # noqa: E402

GOV = ROOT / "governance"
LEDGER = GOV / "DECISION_LEDGER.json"
BOARD = existing_board(GOV)
TEMPLATE = ROOT / "templates" / "index.html.template"
ONTO_JSON = ROOT / "verification" / "generated" / "ONTOLOGY.json"


class SelfHostingLedger(unittest.TestCase):
    """A：账本 = 真实开发历史。"""

    def _ledger(self):
        return json.loads(LEDGER.read_text(encoding="utf-8"))

    def test_governance_meta_bound(self):
        d = self._ledger()
        gm = d.get("governance_meta")
        self.assertIsInstance(gm, dict, "方法仓账本缺 governance_meta（未走过 M1-M8）")
        self.assertEqual(gm.get("method_version"), METHOD_VERSION)
        for key in ("method_assets", "board_skeleton", "installed_assets", "ontology_digest"):
            self.assertIn(key, gm, f"governance_meta 缺绑定轴 {key}")

    def test_release_decisions_recorded(self):
        d = self._ledger()
        titles = " | ".join(str(e.get("title", "")) for e in d.get("entries", []))
        for ver in ("2.4.0", "2.5.0", "2.6.0", "2.8.0", "2.9.0", "2.10.0", "2.11.0"):
            self.assertIn(ver, titles, f"账本未记录发版决策 {ver}")

    def test_release_decisions_are_done(self):
        d = self._ledger()
        rel = [e for e in d.get("entries", [])
               if any(v in str(e.get("title", "")) for v in
                      ("2.4.0", "2.5.0", "2.6.0", "2.8.0", "2.9.0", "2.10.0", "2.11.0"))]
        self.assertEqual(len(rel), 7, "应有七条发版决策")
        for e in rel:
            self.assertEqual(e.get("status"), "done", f"{e['id']} 未完成流转")

    def test_board_embed_matches_ledger(self):
        d = self._ledger()
        html = BOARD.read_text(encoding="utf-8")
        embed = json.loads(re.search(r"const EMBED = (\{.*?\});\nlet DATA", html, re.S).group(1))
        self.assertEqual(embed, d, "看板 EMBED 与账本不一致")


class SelfHostingBoardOntology(unittest.TestCase):
    """B：术语视图消费本体投影。"""

    def test_template_has_ontology_terms_marker(self):
        tpl = TEMPLATE.read_text(encoding="utf-8")
        self.assertIn("ONTO_TERMS", tpl, "权威模板缺 ONTO_TERMS 注入标记")
        self.assertIn("本体投影词表", tpl, "术语视图缺本体投影词表区")

    def test_board_embeds_ontology_terms(self):
        html = BOARD.read_text(encoding="utf-8")
        m = re.search(r"const ONTO_TERMS = (\[.*?\]);\nlet ONTO_DATA", html, re.S)
        self.assertIsNotNone(m, "看板缺 ONTO_TERMS 内嵌数据")
        terms = json.loads(m.group(1))
        onto = json.loads(ONTO_JSON.read_text(encoding="utf-8"))
        want = {x["term"] for x in onto["ubiquitous_language"]}
        got = {x["term"] for x in terms}
        self.assertEqual(got, want, "看板本体术语与权威投影不一致")


class SelfHostingGoalWindow(unittest.TestCase):
    """v2.32.0：目标对齐数据段必须由权威源逐字节可复算。"""

    def test_goal_window_matches_sources(self):
        html = BOARD.read_text(encoding="utf-8")
        m = re.search(r"const GOAL_WINDOW = (\{.*?\});\nlet GOAL_DATA", html, re.S)
        self.assertIsNotNone(m, "看板缺 GOAL_WINDOW 内嵌数据")
        got = json.loads(m.group(1))
        want = build_goal_window(ROOT, self._ledger())
        self.assertEqual(got, want, "目标对齐数据段与权威源不同代")

    @staticmethod
    def _ledger():
        return json.loads(LEDGER.read_text(encoding="utf-8"))

    def test_goal_window_sources_have_digests(self):
        data = build_goal_window(ROOT, self._ledger())
        by_path = {s["path"]: s for s in data["sources"]}
        for rel in ("intent.json", "feedback/DESIGN-FIRST-PRINCIPLES-2026-11-27.md",
                    "governance/DECISION_LEDGER.json", "CHANGELOG.md"):
            self.assertTrue(by_path.get(rel, {}).get("exists"), f"缺目标对齐来源：{rel}")
            self.assertEqual(len(by_path[rel]["sha256"]), 64, f"{rel} 摘要不完整")
        self.assertTrue(all(c["ok"] for c in data["alignment"]),
                        "方法仓原始意图与 targets.goals 不对齐")

    def test_timeline_is_deterministic_and_anchored(self):
        """v2.33.0：事件贴轴可复算、下钻锚点落在既有卡片，不造新事实。"""
        data = build_goal_window(ROOT, self._ledger())
        tl = data["timeline"]
        self.assertEqual(tl, build_goal_window(ROOT, self._ledger())["timeline"],
                         "贴轴投影非确定性")
        self.assertTrue(tl["axis"] and tl["events"], "版本轴或目标事件为空")
        self.assertTrue(all(e["version"] for e in tl["events"]), "存在未贴轴事件")
        self.assertTrue(all(e["anchor"] in {"gw-origin", "gw-decisions", "gw-goal"}
                            for e in tl["events"]), "存在无效下钻锚点")
        self.assertEqual([e["seq"] for e in tl["events"]],
                         sorted(e["seq"] for e in tl["events"]), "事件未按时间排序")

    def test_timeline_semver_order_not_lexicographic(self):
        """v2.34.0（P0 回归）：同日多版本必须按语义序，事件贴语义最新版本。

        11-20 当天有 2.9.0~2.13.0 共 11 个版本，字典序末位是 2.9.0，
        语义最新是 2.13.0；旧实现会把该日事件贴错到 2.9.0。
        """
        versions = [
            {"version": "2.13.0", "date": "2026-11-20", "summary": "s13", "relevant": True},
            {"version": "2.10.0", "date": "2026-11-20", "summary": "s10", "relevant": False},
            {"version": "2.9.0", "date": "2026-11-20", "summary": "s9", "relevant": False},
            {"version": "2.30.0", "date": "2026-12-01", "summary": "s30", "relevant": True},
        ]
        goals = [{"goal_id": "G", "audit": [
            {"seq": 1, "at": "2026-11-20T10:00:00Z", "action": "advance", "detail": "落在多版同日"},
            {"seq": 2, "at": "2026-11-25T10:00:00Z", "action": "achieve", "detail": "落在两版之间"},
        ]}]
        tl = timeline_projection(goals, versions)
        same_day = [v["version"] for v in tl["axis"] if v["date"] == "2026-11-20"]
        self.assertEqual(same_day, ["2.9.0", "2.10.0", "2.13.0"],
                         f"版本轴非语义序：{same_day}")
        self.assertEqual(tl["events"][0]["version"], "2.13.0",
                         "同日事件贴到字典序末位而非语义最新版本")
        self.assertEqual(tl["events"][1]["version"], "2.13.0",
                         "两版之间的事件应贴到已发布的最新版本")

    def test_timeline_tolerates_bad_seq(self):
        """P2 回归：非数字 seq 不抛 ValueError，事件仍按时间排序。"""
        versions = [{"version": "1.0.0", "date": "2026-01-01", "summary": "s", "relevant": True}]
        goals = [{"goal_id": "G", "audit": [
            {"seq": "n/a", "at": "2026-01-02", "action": "advance"},
            {"seq": 2, "at": "2026-01-03", "action": "achieve"},
        ]}]
        tl = timeline_projection(goals, versions)
        self.assertEqual([e["action"] for e in tl["events"]], ["advance", "achieve"])

    def test_semver_prerelease_before_release(self):
        """v2.35.0（P2 回归）：预发布版排在同名正式版之前，且不抛错。"""
        versions = [
            {"version": "2.10.0", "date": "2026-11-20", "summary": "正式"},
            {"version": "2.10.0-rc.1", "date": "2026-11-20", "summary": "候选"},
            {"version": "2.9.0", "date": "2026-11-20", "summary": "旧"},
            {"version": "bad", "date": "2026-11-20", "summary": "脏数据"},
        ]
        tl = timeline_projection([], versions)
        order = [v["version"] for v in tl["axis"]]
        self.assertLess(order.index("2.10.0-rc.1"), order.index("2.10.0"),
                        f"预发布版应排在正式版之前：{order}")
        self.assertLess(order.index("2.9.0"), order.index("2.10.0-rc.1"),
                        f"语义序错乱：{order}")

    def test_views_are_real_generated_files(self):
        """v2.35.0：第②层只投影 docs/generated 实存文件，不造视图、不嵌内容摘要。"""
        data = build_goal_window(ROOT, self._ledger())
        views = data["views"]
        self.assertTrue(views, "方法仓应有实有 generated 视图")
        for v in views:
            self.assertTrue((ROOT / v["path"]).is_file(), f"投影了不存在的视图：{v['path']}")
            self.assertTrue(v["path"].startswith("docs/generated/"), v["path"])
            self.assertNotIn("sha256", v, "第②层不应嵌图内容摘要（S5/S8 顺序漂移）")
        self.assertEqual([v["id"] for v in views], sorted(v["id"] for v in views),
                         "视图清单顺序不稳定")


if __name__ == "__main__":
    unittest.main()
