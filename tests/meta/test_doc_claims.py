"""行为主张绑测试：文档里的 claim 锚点必须解析到真实测试方法。"""
MODULE_ID = "meta"
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

# 单独执行本模块也要能找到 _base 与同目录的夹具模块，不指望别的测试先改过 sys.path。
_HERE = Path(__file__).resolve().parent
for _dir in (_HERE.parent, _HERE):
    if str(_dir) not in sys.path:
        sys.path.insert(0, str(_dir))

from _base import ROOT  # noqa: E402

ANCHOR = re.compile(r"<!--\s*claim:\s*(.*?)\s*-->")
TARGET = re.compile(r"^(tests/[\w./-]+\.py)::(\w+)\.(test_\w+)$")


def anchors() -> list[tuple[str, str]]:
    # 行内代码里的锚点是写法示例，不算主张。
    return [(path.name, target)
            for path in sorted((ROOT / "docs").glob("0*.md"))
            for target in ANCHOR.findall(
                re.sub(r"`[^`\n]*`", "", path.read_text(encoding="utf-8")))]


def resolves(target: str) -> bool:
    match = TARGET.match(target)
    if not match or not (ROOT / match.group(1)).is_file():
        return False
    tree = ast.parse((ROOT / match.group(1)).read_text(encoding="utf-8"))
    return any(isinstance(node, ast.ClassDef) and node.name == match.group(2)
               and any(isinstance(fn, ast.FunctionDef) and fn.name == match.group(3)
                       for fn in node.body)
               for node in tree.body)


class DocClaimAnchorTest(unittest.TestCase):
    def test_module_runs_alone_without_other_tests_priming_sys_path(self):
        if os.environ.get("DOC_CLAIMS_INNER"):
            self.skipTest("内层运行")
        env = {k: v for k, v in os.environ.items() if k != "PYTHONPATH"}
        proc = subprocess.run(
            [sys.executable, "-m", "unittest", "-q", Path(__file__).stem],
            cwd=_HERE, env={**env, "DOC_CLAIMS_INNER": "1"},
            capture_output=True, text=True, timeout=600)
        self.assertEqual(proc.returncode, 0, proc.stderr[-1500:])

    def test_every_anchor_resolves_to_a_test_method(self):
        for doc, target in anchors():
            with self.subTest(doc=doc, anchor=target):
                self.assertTrue(resolves(target))

    # 必须有锚点的主张：(文档, 紧跟在锚点之后的句子片段, 锚点)。新增行为描述也要加进来。
    REQUIRED = (
        ("03-证据与可信.md", "L1–L4 各看自己的证据，取达到的最高级",
         "tests/meta/test_doc_claims.py::DocumentedBehaviorTest.test_level_is_highest_evidence_not_a_ladder"),
        ("03-证据与可信.md", "L5 需要已达 L4",
         "tests/meta/test_doc_claims.py::DocumentedBehaviorTest.test_l5_requires_l4"),
        ("04-agent接入与网关.md", "能力码能在账本（能力模型",
         "tests/meta/test_doc_claims.py::DocumentedBehaviorTest.test_restate_gate_does_not_read_registry_codes"),
        ("04-agent接入与网关.md", "dry-run 不落审计",
         "tests/meta/test_doc_claims.py::DocumentedBehaviorTest.test_dry_run_leaves_no_audit"),
        ("04-agent接入与网关.md", "被拒请求也不落审计",
         "tests/meta/test_doc_claims.py::DocumentedBehaviorTest.test_denied_apply_leaves_no_audit"),
        ("05-视图与看板.md", "骨架摘要忽略上述数据段的内容",
         "tests/meta/test_doc_claims.py::DocumentedBehaviorTest.test_skeleton_digest_ignores_exactly_the_data_segments"),
        ("06-升级与安装.md", "`upgrade_complete` 只在没有 `block`",
         "tests/meta/test_doc_claims.py::DocumentedBehaviorTest.test_upgrade_complete_allows_not_applicable"),
        ("03-证据与可信.md", "多个提交一起推送时看的是整个范围，不是每个提交各自看",
         "tests/meta/test_doc_live_gate.py::CodeChangeRule.test_range_is_the_whole_push_not_each_commit"),
        ("03-证据与可信.md", "范围内某篇活文档监看的文件有改动，而该文档正文没有实质变化，且没有覆盖这些文件的 Doc-Ack",
         "tests/meta/test_doc_live_gate.py::CodeChangeRule.test_code_change_without_doc_or_ack_is_red"),
        ("03-证据与可信.md", "orphan、uncovered、obligation_missing、stale、stale_unknown、incomplete 或信任告警",
         "tests/meta/test_doc_live_gate.py::CodeChangeRule.test_expired_review_blocks_live_doc_only"),
        ("03-证据与可信.md", "没有监看文件改动时，文档怎么改都不挡",
         "tests/meta/test_doc_live_gate.py::CodeChangeRule.test_no_watched_change_never_blocks_whatever_the_doc_does"),
        ("03-证据与可信.md", "范围内改了又还原的文件不算改动",
         "tests/meta/test_doc_live_gate.py::FourKnownBypasses.test_4_pure_revert_does_not_block"),
        ("03-证据与可信.md", "在账本里伪造基线或事件没有任何作用",
         "tests/meta/test_doc_live_gate.py::FourKnownBypasses.test_1_forged_baseline_and_event_in_the_ledger_changes_nothing"),
        ("03-证据与可信.md", "展不开的提及（占位符、找不到、过宽的顶层目录）不会默默丢掉，而是在 live 输出里警告",
         "tests/meta/test_doc_live_gate.py::Mentions.test_unexpandable_mentions_warn_instead_of_vanishing"),
        ("03-证据与可信.md", "没有 covers 的文档照样被监看",
         "tests/meta/test_doc_live_gate.py::Mentions.test_doc_without_covers_is_still_watched_by_its_mentions"),
        ("03-证据与可信.md", "只加空白",
         "tests/meta/test_doc_live_gate.py::CodeChangeRule.test_whitespace_only_doc_edit_is_not_an_update"),
        ("03-证据与可信.md", "只加注释或锚点",
         "tests/meta/test_doc_live_gate.py::FourKnownBypasses.test_2_html_comment_and_claim_anchor_are_not_a_doc_change"),
        ("03-证据与可信.md", "只重生区块",
         "tests/meta/test_doc_live_gate.py::CodeChangeRule.test_regenerated_block_alone_does_not_satisfy"),
        ("03-证据与可信.md", "文档内容回到范围外的某个旧版本，仍算有变化",
         "tests/meta/test_doc_live_gate.py::CodeChangeRule.test_doc_reverted_to_an_older_version_counts_as_change"),
        ("03-证据与可信.md", "范围内每个改动的监看文件都要列出，少一个就红",
         "tests/meta/test_doc_live_gate.py::FourKnownBypasses.test_3_ack_naming_one_of_two_changed_files_is_red"),
        ("03-证据与可信.md", "理由至少 12 个字符",
         "tests/meta/test_doc_live_gate.py::AckTrailer.test_reason_must_be_at_least_12_characters"),
        ("03-证据与可信.md", "只负责打印该贴的 trailer，不写账本",
         "tests/meta/test_doc_live_gate.py::AckTrailer.test_ack_command_only_prints_the_trailer_and_writes_no_ledger"),
        ("03-证据与可信.md", "改名不洗白",
         "tests/meta/test_doc_live_gate.py::RenameAndAckOrder.test_renaming_the_doc_cannot_launder_a_code_change"),
        ("03-证据与可信.md", "找不到 base、退回后范围为空、或在默认分支上退回，一律判红",
         "tests/meta/test_doc_live_gate.py::WorktreeAndBase.test_no_base_in_ci_is_red"),
        ("03-证据与可信.md", "本机没有 CI 时只警告",
         "tests/meta/test_doc_live_gate.py::WorktreeAndBase.test_no_base_locally_only_warns"),
        ("03-证据与可信.md", "ack 要写在该文件最后一次改动的提交或其后的提交里，更早的 ack 不算",
         "tests/meta/test_doc_live_gate.py::RenameAndAckOrder.test_ack_before_the_last_change_of_that_file_does_not_count"),
        ("03-证据与可信.md", "只写文件名时，该名称在这篇文档的监看清单里要唯一，否则写全路径",
         "tests/meta/test_doc_live_gate.py::RenameAndAckOrder.test_file_name_alone_must_be_unique_among_the_docs_watched_files"),
        ("03-证据与可信.md", "本机待贴的 trailer 绑定当下 HEAD 与文件内容，HEAD 变了或文件又改了即失效",
         "tests/meta/test_doc_live_gate.py::RenameAndAckOrder.test_pending_ack_dies_when_head_moves_or_the_file_changes_again"),
        ("03-证据与可信.md", "检查范围：系统模型各投影（含 REVIEW_REPORT）、rebuild_all 的 S1/S4/S5/S6（本体、测试记录、账本与看板内嵌账本 `governance/ledger-driven-dev.html`、证据账本）、`rebuild_docs --check`（含 ARCHITECTURE_MAP.html）",
         "tests/meta/test_ci_committed_state.py::CommittedProjectionsTest.test_each_listed_derived_file_is_caught_when_it_drifts"),
    )

    def test_each_required_claim_is_anchored_right_before_its_sentence(self):
        for doc, fragment, target in self.REQUIRED:
            with self.subTest(doc=doc, claim=fragment):
                text = (ROOT / "docs" / doc).read_text(encoding="utf-8")
                self.assertIn(fragment, text)
                self.assertRegex(text, re.escape(f"<!-- claim: {target} -->") + r"\s*" + re.escape(fragment))
                self.assertTrue(resolves(target))

    def test_every_anchor_in_the_docs_is_in_the_fixed_list(self):
        listed = {target for _, _, target in self.REQUIRED}
        self.assertEqual(sorted({t for _, t in anchors()} - listed), [], "新锚点要登记进 REQUIRED")

    def test_missing_method_does_not_resolve(self):
        self.assertFalse(resolves("tests/meta/test_doc_claims.py::DocClaimAnchorTest.test_nope"))


class DocumentedBehaviorTest(unittest.TestCase):
    """既有用例没有直接断言的文档主张。"""

    def test_level_is_highest_evidence_not_a_ladder(self):
        from build_capability_model import judge_level
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "test_x.py").write_text("pass\n", encoding="utf-8")
            level, ev = judge_level(root, root, ".", {}, [], [],
                                    declared_tests=["test_x.py"], declared_records=[])
        self.assertEqual(ev["impl"], [])
        self.assertEqual(level, 3)

    def test_l5_requires_l4(self):
        from build_capability_model import judge_level
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "governance").mkdir()
            cfg = {"governance_gate": True}
            level, ev = judge_level(root, root, ".", cfg, [], [],
                                    declared_tests=["t.py"], declared_records=[])
            self.assertEqual((level, ev["governance"]), (3, []), "有治理门禁但没有 L4 记录，不能是 L5")
            level, _ = judge_level(root, root, ".", cfg, [], [],
                                   declared_tests=["t.py"], declared_records=["r.md"],
                                   code="A.B.C.01")
            self.assertEqual(level, 4, "开关开着，但没有独立运行证据，不能是 L5")
            level, _ = judge_level(root, root, ".", {"governance_gate": False}, [], [],
                                   declared_tests=["t.py"], declared_records=["r.md"])
            self.assertEqual(level, 4)

    def test_denied_apply_leaves_no_audit(self):
        from test_agent_gateway import base_req, governed_copy, ns, tree_hash
        from agent_gateway import request
        from ledger_io import load_ledger
        with governed_copy() as (_tmp, target):
            before, audit = tree_hash(target), load_ledger(target / "governance")["access"]["audit"]
            res = request(target, ns(**{**base_req(target), "apply": True}))
            self.assertEqual(res["decision"], "deny", res)
            self.assertIn("agent_identity", res["denied_by"], "拒绝的原因是 agent 未登记，不是别的")
            self.assertEqual(load_ledger(target / "governance")["access"]["audit"], audit)
            self.assertEqual(tree_hash(target), before)

    def test_dry_run_leaves_no_audit(self):
        from test_agent_gateway import base_req, governed_copy, ns
        from agent_gateway import register, request
        from ledger_io import load_ledger, write_ledger
        with governed_copy() as (_tmp, target):
            gov = target / "governance"
            ledger = load_ledger(gov)
            register(ledger, "ci-agent", "writer", "张三")
            write_ledger(gov, ledger)
            audit = load_ledger(gov)["access"]["audit"]
            res = request(target, ns(**base_req(target)))
            self.assertEqual((res["decision"], res["applied"]), ("allow", False))
            self.assertEqual(load_ledger(gov)["access"]["audit"], audit)

    def test_restate_gate_does_not_read_registry_codes(self):
        from intent_restate import validate
        code = "DEMO.API.QUERY.01"
        registry = {"modules": [{"code": "API", "caps": [{"code": code}]}]}
        ledger = {"capability_model": {"projects": [], "next_queue": []}, "work_items": []}
        intent = {"schema": "intent-restate/0", "raw_intent": f"帮我补 {code}",
                  "restatement": f"对 {code} 补测试记录。", "intents": ["code"],
                  "capabilities": [code], "write_scope": ["docs/test_records/**"],
                  "open_questions": []}
        result = validate(intent, registry, ledger)
        self.assertEqual(result["verdict"], "reject")
        verdicts = {c["id"]: c["status"] for c in result["checks"]}
        self.assertEqual(verdicts["cap_anchored"], "reject", "拒绝必须来自能力码锚定，不是别的检查")
        self.assertEqual([k for k, v in verdicts.items() if v != "pass"], ["cap_anchored"])
        ledger["capability_model"]["next_queue"] = [{"code": code}]
        self.assertEqual(validate(intent, registry, ledger)["verdict"], "allow",
                         "同一声明只要账本里有这个码就放行：读的是账本而不是 registry")

    def test_skeleton_digest_ignores_exactly_the_data_segments(self):
        from board_contract import skeleton_digest
        html = (ROOT / "templates/index.html.template").read_text(encoding="utf-8")
        baseline = skeleton_digest(html)
        for old, new in (("const EMBED = {", 'const EMBED = {"x":1,'),
                         ("const ONTO_TERMS = [", "const ONTO_TERMS = [1,")):
            with self.subTest(segment=old):
                self.assertIn(old, html)
                self.assertEqual(skeleton_digest(html.replace(old, new, 1)), baseline)
        from goal_window import GOAL_WINDOW_RE, inject
        self.assertRegex(html, GOAL_WINDOW_RE)
        self.assertEqual(skeleton_digest(inject(html, {"x": 1})), baseline)
        self.assertNotEqual(skeleton_digest(html.replace("<style>", "<style>a{}", 1)), baseline)

    def test_upgrade_complete_allows_not_applicable(self):
        from test_upgrade import project_copy
        from upgrade import apply, verify
        with project_copy() as (_tmp, target):
            apply(target, "张三")
            (target / "governance" / "test_report.json").unlink(missing_ok=True)
            result = verify(target)
        states = {c["id"]: c["status"] for c in result["checks"]}
        self.assertEqual(states["evidence_rebaseline"], "na", states)
        self.assertTrue(result["upgrade_complete"], states)


if __name__ == "__main__":
    unittest.main()
