"""不变量条数「自证失真」回归：修前漏检面与修后负向闭环。

v2.30.0 的事实是校验器运行时有 34 条不变量，而 check.sh / docs/08 /
evidence_strength 文档字符串仍写 32。旧 literal_drift 只认紧跟单位的
「不变量」三字，且扫描范围不含 check.sh 与子目录技能，于是这轮漂移
**一处都没扫出来**。本文件只增不减：把每种漏检形态都变成可复现红灯。
"""
from __future__ import annotations
MODULE_ID = "meta"

import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT, declared_check_count

sys.path.insert(0, str(ROOT / "scripts"))
from acceptance import constants, scan_literals  # noqa: E402

# 期望值从校验器 AST 派生，测试里不抄 32/34（抄了就又造第二事实源）。
EXPECT = constants(ROOT)["expect"]
TAMPER = EXPECT["invariants"] - 1


class InvariantLiteralDriftTest(unittest.TestCase):

    def _scan(self, *files: tuple[str, str]) -> dict:
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            for rel, text in files:
                p = root / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(text, encoding="utf-8")
            return scan_literals(root, EXPECT)

    def test_authority_count_is_single_derived_point(self):
        """验收契约、权威 verifier、示例 verifier 三处同源于同一 AST 口径。"""
        self.assertEqual(EXPECT["invariants"], declared_check_count())
        self.assertGreaterEqual(EXPECT["invariants"], 20)

    def test_gate_short_name_takes_the_derived_variable(self):
        """check.sh 阶段表短名必须引用派生变量，不得抄成数字。"""
        text = (ROOT / "scripts" / "check.sh").read_text(encoding="utf-8")
        self.assertIn('"账本校验|stage_verify|1|${INVARIANTS} 条三态不变量"', text)
        self.assertIn("from acceptance import constants", text)
        self.assertNotIn("32 条三态不变量", text)

    def test_tampered_check_sh_stage_label_reports_file_and_line(self):
        """check.sh 阶段表短名写错条数 → 必须点名文件和行号。"""
        body = '#!/usr/bin/env bash\n"账本校验|stage_verify|1|%d 条三态不变量"\n' % TAMPER
        r = self._scan(("scripts/check.sh", body))
        self.assertEqual(r["drift_count"], 1, r["drifts"])
        d = r["drifts"][0]
        self.assertEqual(d["path"], "scripts/check.sh")
        self.assertEqual(d["line"], 2)
        self.assertEqual(d["actual"], TAMPER)
        self.assertEqual(d["expected"], EXPECT["invariants"])

    def test_tampered_check_sh_note_and_echo_are_caught(self):
        r = self._scan(("scripts/check.sh",
                        "note '账本不变量（%d 条 · pass / fail / na 三态）'\n"
                        "echo '默认拒绝、%d 条三态不变量均通过'\n" % (TAMPER, TAMPER)))
        self.assertEqual(r["drift_count"], 2, r["drifts"])
        self.assertEqual([d["line"] for d in r["drifts"]], [1, 2])

    def test_tampered_evidence_strength_docstring_is_caught(self):
        r = self._scan(("scripts/evidence_strength.py",
                        '"""证据强度探针。\n\n现有 %d 条护栏查的是证据在不在。\n"""\n' % TAMPER))
        self.assertEqual(r["drift_count"], 1, r["drifts"])
        self.assertEqual(r["drifts"][0]["path"], "scripts/evidence_strength.py")
        self.assertEqual(r["drifts"][0]["line"], 3)

    def test_tampered_nested_skill_doc_is_caught(self):
        """skills/** 子目录必须进扫描范围，不能只扫一层 SKILL.md。"""
        r = self._scan(("skills/family/ledger/SKILL.md",
                        "账本的\"体检\"。%d 条检查一次跑完。\n" % TAMPER))
        self.assertEqual(r["drift_count"], 1, r["drifts"])
        self.assertEqual(r["drifts"][0]["path"], "skills/family/ledger/SKILL.md")

    def test_tampered_doc_prose_is_caught(self):
        r = self._scan(("docs/08-可信性校验.md",
                        "当前权威清单是 `verify_ledger.py` 头部的 %d 条。\n" % TAMPER))
        self.assertEqual(r["drift_count"], 1, r["drifts"])

    def test_ordinal_is_not_a_total(self):
        """「第 N 条」是序号，不能因为写错就当成总数漂移。"""
        r = self._scan(("docs/08-可信性校验.md", "### 第 %d 条：something\n" % TAMPER))
        self.assertEqual(r["drift_count"], 0, r["drifts"])

    def test_current_repo_has_no_invariant_drift(self):
        """修后真实仓必须零漂移；这是「清偿完成」的绿灯断言。"""
        r = scan_literals(ROOT, EXPECT)
        self.assertEqual(r["drift_count"], 0, r["drifts"][:5])


if __name__ == "__main__":
    unittest.main()
