"""证据账本定向测试：小账本 + 小报告 + 假证据文件，不碰真实治理产物。"""
from __future__ import annotations
MODULE_ID = "tooling"

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from evidence.cli import explain_graph  # noqa: E402
from evidence.ledger import (ALL_STATES, STATE_BOUND_MATCH,  # noqa: E402
                             STATE_BOUND_MISMATCH, STATE_MISSING,
                             STATE_PATH_ONLY, build, check, classify_state, diff)

CODE = "METHOD.DEMO.01"


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fixture(root: Path) -> tuple[Path, Path]:
    (root / "src").mkdir(parents=True, exist_ok=True)
    (root / "governance").mkdir(parents=True, exist_ok=True)
    (root / "docs" / "test_records").mkdir(parents=True, exist_ok=True)

    impl = root / "src" / "demo.py"
    impl.write_text("value = 1\n", encoding="utf-8")
    unit = root / "src" / "test_demo.py"
    unit.write_text("assert True\n", encoding="utf-8")
    doc = root / "governance" / "demo.json"
    doc.write_text("{}\n", encoding="utf-8")
    record = root / "docs" / "test_records" / f"{CODE}_TEST_RECORD.md"
    record.write_text(
        "- schema: ledger-test-record/1\n"
        f"- cap_code: {CODE}\n"
        "- source_digest: 0123456789abcdef\n"
        f"- source_sha256: {'a' * 64}\n",
        encoding="utf-8",
    )

    ledger = {
        "capability_model": {
            "projects": [{
                "code": "DEMO",
                "modules": [{
                    "code": "DEMO.M",
                    "caps": [{
                        "code": CODE,
                        "name": "演示能力：把事实记下来",
                        "level": 3,
                        "evidence_tier": "verified",
                        "evidence": {
                            "impl": ["./src/demo.py"],
                            "unit_test": ["src/test_demo.py"],
                            "test_record": [
                                f"docs/test_records/{CODE}_TEST_RECORD.md"
                            ],
                            "governance": ["governance/demo.json"],
                        },
                    }],
                }],
            }],
        },
    }
    report = {
        "schema": "ledger-test-report/1",
        "evidence_binding": {
            "source_digest": "0123456789abcdef",
            "inputs": [
                {"path": "src/demo.py", "sha256": _sha(impl)},
                {"path": "src/test_demo.py", "sha256": _sha(unit)},
            ],
        },
    }
    ledger_path = root / "ledger.json"
    report_path = root / "report.json"
    ledger_path.write_text(json.dumps(ledger, ensure_ascii=False), encoding="utf-8")
    report_path.write_text(json.dumps(report, ensure_ascii=False), encoding="utf-8")
    return ledger_path, report_path


class LedgerTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.ledger_path, self.report_path = _fixture(self.root)
        self.graph = build(self.ledger_path, self.report_path, self.root)

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_build_extracts_evidence(self) -> None:
        self.assertEqual(self.graph["schema"], "evidence-ledger/1")
        self.assertEqual(self.graph["root"], ".")
        self.assertEqual(self.graph["summary"]["capabilities"], 1)
        self.assertEqual(self.graph["summary"]["sources"], 4)

        cap = self.graph["capabilities"][CODE]
        self.assertEqual(cap["level"], 3)
        self.assertEqual(cap["tier"], "verified")
        self.assertEqual(len(cap["evidence"]), 4)
        kinds = {item["path"]: item["kind"] for item in cap["evidence"]}
        self.assertEqual(kinds["src/demo.py"], "impl")
        self.assertEqual(kinds["src/test_demo.py"], "unit_test")
        self.assertEqual(
            kinds[f"docs/test_records/{CODE}_TEST_RECORD.md"], "test_record"
        )
        self.assertEqual(kinds["governance/demo.json"], "doc")
        self.assertTrue(cap["evidence_fresh"])
        self.assertEqual(cap["missing"], [])

        # ./ 前缀被规范化，报告中绑定的文件 report_bound=true
        self.assertIn("src/demo.py", self.graph["sources"])
        self.assertTrue(self.graph["sources"]["src/demo.py"]["report_bound"])
        record = self.graph["sources"][f"docs/test_records/{CODE}_TEST_RECORD.md"]
        self.assertEqual(record["record_source_digest"], "0123456789abcdef")
        self.assertTrue(check(self.graph)["ok"])

    def test_report_bound_false_when_not_in_report(self) -> None:
        source = self.graph["sources"]["governance/demo.json"]
        self.assertFalse(source["report_bound"])
        self.assertTrue(source["exists"])

    def test_unbound_evidence_has_no_fabricated_digest(self) -> None:
        """未绑定证据不能填当前文件摘要，否则「仅路径」会被误读成「有摘要且匹配」。"""
        items = {item["path"]: item for item in self.graph["capabilities"][CODE]["evidence"]}
        self.assertIsNotNone(items["src/demo.py"]["sha256"])
        self.assertIsNotNone(items["src/test_demo.py"]["sha256"])
        self.assertIsNone(items["governance/demo.json"]["sha256"])
        record_path = f"docs/test_records/{CODE}_TEST_RECORD.md"
        self.assertIsNone(items[record_path]["sha256"])
        # 报告锚点仍在 sources 里，事实不丢
        self.assertEqual(
            self.graph["sources"][record_path]["record_source_digest"],
            "0123456789abcdef",
        )

    # ---------- 四态：唯一判定处 ----------
    def test_build_freezes_four_states(self) -> None:
        """四态被冻结进账本：bound_match / bound_mismatch / path_only / missing。"""
        items = {item["path"]: item for item in self.graph["capabilities"][CODE]["evidence"]}
        self.assertEqual(items["src/demo.py"]["state"], STATE_BOUND_MATCH)
        self.assertEqual(items["src/test_demo.py"]["state"], STATE_BOUND_MATCH)
        self.assertEqual(items["governance/demo.json"]["state"], STATE_PATH_ONLY)
        record_path = f"docs/test_records/{CODE}_TEST_RECORD.md"
        self.assertEqual(items[record_path]["state"], STATE_PATH_ONLY)

        # 改了文件 → 摘要不符；删了文件 → 缺失
        (self.root / "src" / "demo.py").write_text("value = 2\n", encoding="utf-8")
        (self.root / "governance" / "demo.json").unlink()
        after = build(self.ledger_path, self.report_path, self.root)
        items2 = {item["path"]: item for item in after["capabilities"][CODE]["evidence"]}
        self.assertEqual(items2["src/demo.py"]["state"], STATE_BOUND_MISMATCH)
        self.assertEqual(items2["governance/demo.json"]["state"], STATE_MISSING)

        # 冻结值 == 同一套判定：消费方不必再判一遍
        for item in after["capabilities"][CODE]["evidence"]:
            self.assertEqual(item["state"],
                             classify_state(item, after["sources"].get(item["path"])))

    def test_frozen_state_covers_all_four_values(self) -> None:
        """四态取值集合固定，账本里出现的 state 必须都在集合内。"""
        seen = set()
        for item in self.graph["capabilities"][CODE]["evidence"]:
            self.assertIn(item["state"], ALL_STATES)
            seen.add(item["state"])
        self.assertTrue(seen <= set(ALL_STATES))

    def test_check_rejects_invalid_state(self) -> None:
        bad = json.loads(json.dumps(self.graph))
        bad["capabilities"][CODE]["evidence"][0]["state"] = "whatever"
        result = check(bad)
        self.assertFalse(result["ok"])
        self.assertTrue(any("state 非法" in err for err in result["errors"]))

    def test_check_rejects_state_inconsistent_with_facts(self) -> None:
        """冻结结论与事实不符 = 账本被手改过，必须被自检抓出来。"""
        bad = json.loads(json.dumps(self.graph))
        items = {item["path"]: item for item in bad["capabilities"][CODE]["evidence"]}
        items["governance/demo.json"]["state"] = STATE_BOUND_MATCH   # 该条其实是 path_only
        result = check(bad)
        self.assertFalse(result["ok"])
        self.assertTrue(any("与实际判定不符" in err for err in result["errors"]))

    def test_check_accepts_legacy_ledger_without_state(self) -> None:
        """旧账本（没有 state 字段）仍可校验：消费方按同一套判定补齐即可。"""
        legacy = json.loads(json.dumps(self.graph))
        for item in legacy["capabilities"][CODE]["evidence"]:
            item.pop("state", None)
        self.assertTrue(check(legacy)["ok"])

    def test_diff_catches_digest_and_freshness_change(self) -> None:
        before = self.graph
        (self.root / "src" / "demo.py").write_text("value = 2\n", encoding="utf-8")
        after = build(self.ledger_path, self.report_path, self.root)

        result = diff(before, after)
        changed_paths = [x["path"] for x in result["sources"]["digest_changed"]]
        self.assertIn("src/demo.py", changed_paths)
        self.assertEqual(result["freshness_changed"][0]["cap"], CODE)
        self.assertFalse(result["freshness_changed"][0]["after"])
        self.assertIn(CODE, result["changed_capabilities"])

        # 能力等级变化与证据变化并列呈现，可回答「判定为什么变了」
        ledger = json.loads(self.ledger_path.read_text(encoding="utf-8"))
        ledger["capability_model"]["projects"][0]["modules"][0]["caps"][0]["level"] = 5
        self.ledger_path.write_text(json.dumps(ledger, ensure_ascii=False), encoding="utf-8")
        bumped = build(self.ledger_path, self.report_path, self.root)
        level_diff = diff(after, bumped)["capabilities"]["level_changed"]
        self.assertEqual(level_diff, [{"cap": CODE, "before": 3, "after": 5}])

    def test_check_rejects_absolute_path(self) -> None:
        bad = json.loads(json.dumps(self.graph))
        bad["sources"]["/tmp/outside.py"] = {
            "sha256": "0" * 64,
            "exists": True,
            "tracked": False,
            "report_bound": False,
            "record_source_digest": None,
        }
        result = check(bad)
        self.assertFalse(result["ok"])
        self.assertTrue(any("绝对路径" in err for err in result["errors"]))

    def test_check_rejects_bad_sha256_and_wrong_summary(self) -> None:
        bad = json.loads(json.dumps(self.graph))
        bad["sources"]["src/demo.py"]["sha256"] = "not-a-sha256"
        bad["summary"]["sources"] = 999
        result = check(bad)
        self.assertFalse(result["ok"])
        self.assertTrue(any("sha256 格式错误" in err for err in result["errors"]))
        self.assertTrue(any("summary.sources" in err for err in result["errors"]))

    def test_missing_evidence_reported(self) -> None:
        (self.root / "src" / "demo.py").unlink()
        after = build(self.ledger_path, self.report_path, self.root)
        self.assertIn("src/demo.py", after["capabilities"][CODE]["missing"])
        self.assertFalse(after["sources"]["src/demo.py"]["exists"])
        self.assertIsNone(after["sources"]["src/demo.py"]["sha256"])
        self.assertEqual(after["summary"]["missing"], 1)
        self.assertTrue(check(after)["ok"])  # 文件缺失是可记录事实，不是结构错误

    def test_explain_is_human_chinese(self) -> None:
        text = explain_graph(self.graph, CODE)
        self.assertIn("演示能力", text)
        self.assertIn("证据链", text)
        self.assertIn("[有]", text)
        self.assertIn("第 3 级", text)
        self.assertNotIn(CODE, text.splitlines()[0])  # 主标签是中文名，不是能力码
        self.assertIn("无法独立核对", text)

    def test_explain_distinguishes_digest_states(self) -> None:
        text = explain_graph(self.graph, CODE)
        self.assertIn("有摘要且匹配 2", text)
        self.assertIn("摘要不符 0", text)
        self.assertIn("仅路径 2", text)
        self.assertIn("缺失 0", text)
        self.assertIn("[有]", text)
        self.assertIn("[仅路径]", text)
        self.assertIn("记录锚定报告摘要 0123456789abcdef", text)
        self.assertIn("没有内容摘要绑定", text)

        # 全部有摘要时，结论应回到「可复算」，不残留「仅路径」提示
        # （账本冻结的 state 是权威，所以这里重造一份「全部绑定」的账本，
        #   而不是手改 sha256 —— 手改会让 state 与事实不符，check 会报红）
        report = json.loads(self.report_path.read_text(encoding="utf-8"))
        report["evidence_binding"]["inputs"] = [
            {"path": rel, "sha256": _sha(self.root / rel)}
            for rel in ("src/demo.py", "src/test_demo.py",
                        f"docs/test_records/{CODE}_TEST_RECORD.md",
                        "governance/demo.json")
        ]
        self.report_path.write_text(json.dumps(report, ensure_ascii=False),
                                    encoding="utf-8")
        all_bound = build(self.ledger_path, self.report_path, self.root)
        fully_bound = explain_graph(all_bound, CODE)
        self.assertIn("可以随时复算", fully_bound)
        self.assertNotIn("[仅路径]", fully_bound)  # 统计行列出「仅路径 0」是正常的
        self.assertIn("有摘要且匹配 4", fully_bound)

    def test_explain_marks_missing_and_stale(self) -> None:
        (self.root / "src" / "demo.py").write_text("value = 2\n", encoding="utf-8")
        (self.root / "governance" / "demo.json").unlink()
        after = build(self.ledger_path, self.report_path, self.root)
        text = explain_graph(after, CODE)
        self.assertIn("[缺]", text)
        self.assertIn("[过期]", text)
        self.assertIn("重新取证", text)
        self.assertIn("无法完整复算", text)

    def test_explain_unknown_cap(self) -> None:
        self.assertEqual(explain_graph(self.graph, "NOT.EXIST"), "")


if __name__ == "__main__":
    unittest.main()
