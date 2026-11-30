"""图系总览的契约测试（含负向探针）。

归属模块：tooling。

锁死：
1. 计数从各图模型取，不手写；没模型写「未提供」；
2. 覆盖矩阵如实标缺，不隐瞒没有图的对象维度；
3. 图构建失败标红且写原因，不让入口页假装一切正常；
4. 图不写盘、模型手改被自检抓到。
"""
from __future__ import annotations
MODULE_ID = "tooling"

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from blueprint.blueprint_index import (  # noqa: E402
    BLUEPRINTS, ROW_KEYS, SCHEMA, STATE_KEYS, build_index, check_index,
)
from blueprint.render_blueprint_index import render_blueprint_index  # noqa: E402

ALL_FILES = {bp["id"]: True for bp in BLUEPRINTS}


def _model(model: dict) -> dict:
    return build_index(models=model, files=ALL_FILES)


class BlueprintIndexModelTest(unittest.TestCase):
    def test_schema_and_shape(self):
        m = _model({})
        self.assertEqual(m["schema"], SCHEMA)
        self.assertEqual(len(m["cards"]), len(BLUEPRINTS))
        self.assertEqual(len(m["matrix"]), 7)
        self.assertEqual(m["summary"]["ready"], len(BLUEPRINTS))

    def test_counts_come_from_models(self):
        """计数从各图模型抽，不是写死的目录文案。"""
        m = build_index(
            models={
                "module_row": {"summary": {"modules": 24, "capabilities": 22},
                               "health_summary": {"critical": 1}},
                "data_flow": {"summary": {"components": 170, "depends_edges": 243,
                                          "hotspots": 9}},
            }, files=ALL_FILES)
        cards = {c["id"]: c for c in m["cards"]}
        self.assertIn("模块=24", [x["label"] + "=" + x["value"]
                                for x in cards["module"]["summary"]])
        self.assertIn("依赖边=243", [x["label"] + "=" + x["value"]
                                   for x in cards["dataflow"]["summary"]])

    def test_no_model_means_no_count(self):
        m = _model({})
        for card in m["cards"]:
            self.assertEqual(card["summary"], [])

    def test_missing_file_is_reported(self):
        files = dict(ALL_FILES)
        files["module"] = False
        m = build_index(files=files)
        card = next(c for c in m["cards"] if c["id"] == "module")
        self.assertEqual(card["status"], "missing")
        self.assertEqual(m["summary"]["missing"], 1)

    def test_build_error_reports_reason(self):
        m = build_index(files=ALL_FILES,
                        errors={"data_flow": "ValueError: 图纸 schema 不对"})
        card = next(c for c in m["cards"] if c["id"] == "dataflow")
        self.assertEqual(card["status"], "error")
        self.assertIn("图纸 schema 不对", card["error"])
        self.assertEqual(m["summary"]["error"], 1)

    def test_matrix_flags_unrepresented_rows(self):
        """没有图的行如实标缺，不伪装成覆盖。"""
        m = _model({})
        self.assertEqual(m["summary"]["unrepresented_rows"],
                         ["接口契约", "行为时序", "规则决策"])
        row = next(r for r in m["matrix"] if r["row"] == "接口契约")
        self.assertTrue(all(not c["covered_by"] for c in row["cells"]))

    def test_matrix_row_module_has_four_states(self):
        m = build_index(files=ALL_FILES)
        row = next(r for r in m["matrix"] if r["row"] == "模块")
        self.assertEqual([c["state"] for c in row["cells"]], list(STATE_KEYS))
        self.assertTrue(all(c["covered_by"] for c in row["cells"]))

    def test_slot_status_follows_file(self):
        files = dict(ALL_FILES)
        files["evidence"] = False
        m = build_index(files=files)
        slot = next(s for s in m["slots"] if s["id"] == "evidence")
        self.assertEqual(slot["status"], "missing")

    def test_digest_stable_and_changes(self):
        self.assertEqual(_model({})["digest"], _model({})["digest"])
        self.assertNotEqual(_model({})["digest"], build_index(files={})["digest"])

    def test_model_passes_own_check(self):
        self.assertEqual(check_index(_model({})), [])


class BlueprintIndexFalseGreenTest(unittest.TestCase):
    def test_check_catches_status_count_mismatch(self):
        m = _model({})
        m["summary"]["ready"] = 999
        self.assertTrue(any("对不上" in p for p in check_index(m)))

    def test_check_catches_error_without_reason(self):
        m = _model({})
        m["cards"][0]["status"] = "error"
        m["cards"][0]["error"] = ""
        self.assertTrue(any("没写原因" in p for p in check_index(m)))

    def test_check_catches_broken_matrix(self):
        m = _model({})
        m["matrix"][0]["cells"] = []
        self.assertTrue(any("状态列数不是 4" in p for p in check_index(m)))

    def test_check_catches_tampered_digest(self):
        m = _model({})
        m["cards"][0]["name"] = "被改过"
        self.assertTrue(any("摘要" in p for p in check_index(m)))


class BlueprintIndexRenderTest(unittest.TestCase):
    def setUp(self):
        m = build_index(
            models={"module_row": {"summary": {"modules": 24, "capabilities": 22},
                                   "health_summary": {"critical": 1}}},
            files=ALL_FILES)
        self.model = m
        self.html = render_blueprint_index(m)

    def test_single_file_no_external(self):
        self.assertNotIn("<script src=", self.html)
        self.assertNotIn("<link rel=\"stylesheet\"", self.html)
        self.assertNotIn("http://", self.html)
        self.assertNotIn("https://", self.html)

    def test_slots_and_matrix_present(self):
        self.assertIn("四张图位", self.html)
        self.assertIn("7 行对象维度", self.html)
        self.assertIn("覆盖矩阵", self.html)

    def test_missing_rows_explicitly_stated(self):
        self.assertIn("诚实边界", self.html)
        self.assertIn("接口契约", self.html)
        self.assertIn("行为时序", self.html)
        self.assertIn("规则决策", self.html)
        self.assertIn("真的没做", self.html)

    def test_real_counts_rendered(self):
        self.assertIn("模块 <b>24</b>", self.html)
        self.assertIn("未提供", self.html)

    def test_error_card_shows_reason(self):
        m = build_index(files=ALL_FILES,
                        errors={"module_row": "ValueError: 图纸坏了"})
        html = render_blueprint_index(m)
        self.assertIn("构建失败", html)
        self.assertIn("图纸坏了", html)

    def test_links_point_to_files(self):
        for bp in BLUEPRINTS:
            self.assertIn(bp["file"], self.html)

    def test_footer_has_digest(self):
        self.assertIn("模型摘要", self.html)
        self.assertIn(self.model["digest"], self.html)

    def test_render_deterministic(self):
        self.assertEqual(render_blueprint_index(self.model), self.html)


class BlueprintIndexCliTest(unittest.TestCase):
    def _run(self, *args: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, "-m", "blueprint.cli", *args],
                              cwd=str(REPO_ROOT), capture_output=True, text=True)

    def test_cli_renders_html_with_real_counts(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "index.html"
            proc = self._run("index", "--root", str(REPO_ROOT), "--out", str(out))
            self.assertEqual(proc.returncode, 0, proc.stderr)
            html = out.read_text(encoding="utf-8")
            self.assertIn("图系总览", html)
            self.assertIn("未提供", html)

    def test_cli_json_outputs_model(self):
        proc = self._run("index", "--root", str(REPO_ROOT), "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        payload = json.loads(proc.stdout)
        self.assertEqual(payload["schema"], SCHEMA)
        self.assertEqual(payload["summary"]["ready"], len(BLUEPRINTS))

    def test_cli_does_not_write_ledger(self):
        before = (REPO_ROOT / "governance" / "DECISION_LEDGER.json").read_bytes()
        self._run("index", "--root", str(REPO_ROOT), "--json")
        after = (REPO_ROOT / "governance" / "DECISION_LEDGER.json").read_bytes()
        self.assertEqual(before, after)


if __name__ == "__main__":
    unittest.main()
