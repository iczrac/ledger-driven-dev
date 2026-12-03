"""文档生命周期核心逻辑：五项不变量的可复算判据。

与 test_doc_lifecycle_skill.py 的分工：那里测 CLI / 技能契约（subprocess），
这里直接 import 实现模块，测纯函数、lint 开关、check 投影与人签名门禁——
让符号级证据绑定（binding_status=bound）真正落到 scripts/doc_lifecycle.py。
"""
from __future__ import annotations

MODULE_ID = "routing"
import json
import tempfile
import unittest
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import _base  # noqa: F401 — 触发 scripts/ 路径注入（与其他测试一致）
from doc_lifecycle import (  # noqa: E402
    CONTRACT_COVERAGE,
    CONTRACT_OBLIGATION,
    DEFAULT_CONTRACTS,
    PLACEHOLDER,
    _classify,
    _parse_day,
    _sha,
    _stale_after_expired,
    active_contracts,
    approve,
    as_of_date,
    check,
    has_covers,
    is_blank_meta,
    lint,
)

TEXT = "# 规格：DOCLIFE\n\n正文。\n"
AS_OF = "2026-01-01"


@contextmanager
def minimal_repo(text: str = TEXT, meta: dict | None = None):
    """最小仓：一个文档 + 账本 docs.registry；不触碰真实仓库。"""
    with tempfile.TemporaryDirectory() as td:
        root = Path(td)
        (root / "docs").mkdir()
        (root / "governance").mkdir()
        (root / "docs" / "spec.md").write_text(text, encoding="utf-8")
        ledger = {
            "last_updated": "2026-01-01T00:00:00Z",
            "docs": {"registry": meta if meta is not None else {}},
        }
        (root / "governance" / "DECISION_LEDGER.json").write_text(
            json.dumps(ledger, ensure_ascii=False), encoding="utf-8")
        yield root


def registered_meta(**overrides) -> dict:
    """一份满足五项不变量的登记元数据（可局部覆盖做负向测试）。"""
    meta = {
        "role": "rationale",
        "owner": "ledger-steward",
        "stale_after": "2030-01-01",
        "covers": {"codes": ["METHOD.GOV.DOCLIFE.17"]},
    }
    meta.update(overrides)
    return {"docs/spec.md": meta}


class PureContractTest(unittest.TestCase):
    def test_contract_defaults_and_explicit_off_switch(self):
        self.assertEqual(active_contracts(None), DEFAULT_CONTRACTS)
        self.assertEqual(active_contracts(set()), set())
        self.assertEqual(active_contracts({CONTRACT_COVERAGE}), {CONTRACT_COVERAGE})
        self.assertIn(CONTRACT_OBLIGATION, DEFAULT_CONTRACTS)

    def test_blank_meta_rejects_placeholder_blank_and_non_string(self):
        for bad in (None, 0, True, "", "   ", PLACEHOLDER, f"x {PLACEHOLDER}"):
            self.assertTrue(is_blank_meta(bad), bad)
        self.assertFalse(is_blank_meta("ledger-steward"))

    def test_has_covers_requires_nonempty_codes_or_decisions(self):
        for bad in (None, [], "covers", {}, {"covers": {}},
                    {"covers": {"codes": []}}, {"covers": {"decisions": []}}):
            self.assertFalse(has_covers(bad), bad)
        self.assertTrue(has_covers({"covers": {"codes": ["METHOD.GOV.DOCLIFE.17"]}}))
        self.assertTrue(has_covers({"covers": {"decisions": ["D-1"]}}))

    def test_as_of_date_prefers_explicit_and_never_uses_system_clock(self):
        ledger = {"last_updated": "2026-11-01T00:00:00Z"}
        self.assertEqual(as_of_date(ledger=ledger, as_of="2025-01-01"), date(2025, 1, 1))
        self.assertEqual(as_of_date(ledger=ledger), date(2026, 11, 1))
        self.assertEqual(as_of_date(ledger=ledger, as_of=PLACEHOLDER), date(2026, 11, 1))
        self.assertIsNone(as_of_date(ledger={}))
        self.assertEqual(_parse_day("2026-11-01T09:00:00Z"), date(2026, 11, 1))

    def test_stale_after_expired_is_tristate(self):
        base = date(2026, 1, 1)
        self.assertEqual(_stale_after_expired("2020-01-01", base), "expired")
        self.assertEqual(_stale_after_expired("2030-01-01", base), "fresh")
        for bad in (None, "", PLACEHOLDER, "not-a-date"):
            self.assertEqual(_stale_after_expired(bad, base), "unknown", bad)
        self.assertEqual(_stale_after_expired("2020-01-01", None), "unknown")

    def test_classify_routes_derived_plan_rationale_reference(self):
        self.assertEqual(_classify("docs/generated/PROJECT_STATE.md", ""), "derived")
        self.assertEqual(_classify("docs/test_records/METHOD.X_TEST_RECORD.md", ""), "derived")
        self.assertEqual(_classify("docs/plans/x_PLAN.md", ""), "plan")
        self.assertEqual(_classify("docs/15-文件架构.md", ""), "rationale")
        self.assertEqual(_classify("misc.md", ""), "reference")
        self.assertEqual(_classify("misc.md", "计划：改版"), "plan")


class LintProjectionTest(unittest.TestCase):
    def test_lint_reports_orphan_uncovered_and_obligation_missing(self):
        with minimal_repo() as root:
            out = lint(root)
            statuses = {i["status"] for i in out["issues"]}
            self.assertIn("orphan", statuses)
            self.assertIn("uncovered", statuses)
            self.assertIn("obligation_missing", statuses)
            self.assertEqual(out["status"], "incomplete")

    def test_contract_toggle_only_silences_declared_contracts(self):
        with minimal_repo() as root:
            off = lint(root, contracts=set())
            statuses = {i["status"] for i in off["issues"]}
            self.assertNotIn("uncovered", statuses)
            self.assertNotIn("obligation_missing", statuses)
            self.assertIn("orphan", statuses)  # 无孤儿不在两项契约开关内
            self.assertEqual(lint(root, contracts={CONTRACT_COVERAGE})["metrics"]["coverage"]["id"],
                             "covers.codes / covers.decisions")


class CheckProjectionTest(unittest.TestCase):
    def test_check_five_invariants_pass_on_registered_doc(self):
        with minimal_repo(meta=registered_meta()) as root:
            out = check(root, as_of=AS_OF)
            self.assertEqual(out["status"], "ok")
            self.assertEqual([c["status"] for c in out["checks"]], ["pass"] * 5)
            self.assertEqual([c["id"] for c in out["checks"]], [
                "doc_coverage", "doc_derived", "doc_trust",
                "doc_obligation", "doc_no_orphan"])

    def test_check_flags_suspect_when_body_drifted_from_source_hash(self):
        meta = registered_meta(source_hash=_sha(TEXT),
                               generated_from="人工复核正文（签名背书）",
                               verified={"signed_by": "iczrac", "reason": "复核"})
        with minimal_repo(meta=meta) as root:
            self.assertEqual(check(root, as_of=AS_OF)["status"], "ok")
            (root / "docs" / "spec.md").write_text(TEXT + "\n手改一行。\n", encoding="utf-8")
            out = check(root, as_of=AS_OF)
            self.assertEqual(out["status"], "warn")
            self.assertTrue(any(i["status"] == "suspect" for i in out["issues"]))
            self.assertEqual(out["metrics"]["suspect"]["count"], 1)

    def test_check_reports_stale_and_unknown_without_touching_ledger(self):
        expired = registered_meta(stale_after="2020-01-01")
        with minimal_repo(meta=expired) as root:
            out = check(root, as_of=AS_OF)
            self.assertIn("stale", {i["status"] for i in out["issues"]})
            self.assertEqual(out["metrics"]["stale"]["count"], 1)
        unknown = registered_meta(stale_after=PLACEHOLDER)
        with minimal_repo(meta=unknown) as root:
            out = check(root, as_of=AS_OF)
            self.assertIn("stale_unknown", {i["status"] for i in out["issues"]})


class ApprovalGateTest(unittest.TestCase):
    def test_approve_requires_registration_signature_and_matching_hash(self):
        with minimal_repo() as root:
            self.assertEqual(approve(root, "docs/spec.md", "current", "iczrac", "ok")["status"],
                             "error")
        with minimal_repo(meta=registered_meta()) as root:
            self.assertEqual(approve(root, "docs/spec.md", "current", "", "ok")["status"], "error")
            bad = approve(root, "docs/spec.md", "current", "iczrac", "ok", "0" * 16)
            self.assertEqual(bad["status"], "error")
            good = approve(root, "docs/spec.md", "current", "iczrac", "已复核正文")
            self.assertEqual(good["status"], "current")
            self.assertEqual(good["source_hash"], _sha(TEXT))
            ledger = json.loads((root / "governance" / "DECISION_LEDGER.json").read_text())
            meta = ledger["docs"]["registry"]["docs/spec.md"]
            self.assertEqual(meta["verified"]["signed_by"], "iczrac")
            self.assertEqual(ledger["history"]["events"][-1]["type"], "doc_registry_approve")


if __name__ == "__main__":
    unittest.main()
