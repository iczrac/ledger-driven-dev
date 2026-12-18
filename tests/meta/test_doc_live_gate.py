"""活文档门禁：信任来源是 git 历史与 CI，不是被推送的账本。

范围内（base..HEAD）某篇活文档监看的文件变了，而正文没有实质变化、范围内也没有
覆盖这些文件的 Doc-Ack 提交 trailer，就判红。账本里没有基线，也没有可伪造的事件。
"""
MODULE_ID = "meta"
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT

SCRIPT = ROOT / "scripts" / "doc_lifecycle.py"
DOC = "docs/01-topic.md"
CODE = "T.CORE.X.01"
BODY = "# 主题\n\n说明。\n\n<!-- gen:x -->\n1\n<!-- /gen -->\n"


class GitProject(unittest.TestCase):
    """暂存 git 仓：base 提交里有一篇活文档和它监看的文件。"""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.write("src/a.py", "A = 1\n")
        self.write("src/b.py", "B = 1\n")
        self.write("scripts/mentioned.py", "M = 1\n")
        self.write("scripts/bare.sh", "echo 1\n")
        self.write("tests/t_anchor.py", "pass\n")
        self.write(DOC, BODY)
        self.write("docs/plans/P_PLAN.md", "# 计划\n")
        self.write("governance/registry.json", json.dumps({"modules": [
            {"code": "T.CORE", "caps": [{"code": CODE, "impl": ["src/*.py"]}]}]}))
        self.meta = {"kind": "rationale", "status": "current", "owner": "h", "role": "writer",
                     "stale_after": "2030-01-01", "source_hash": "0" * 16,
                     "verified": {"signed_by": "h"}, "generated_from": "x",
                     "covers": {"codes": [CODE], "decisions": []}}
        self.write("governance/DECISION_LEDGER.json", json.dumps({
            "ledger_version": "1", "last_updated": "2026-12-01 00:00 HKT", "entries": [],
            "capability_model": {"projects": [], "next_queue": []},
            "history": {"events": []}, "docs": {"registry": {DOC: self.meta}}}))
        self.git("init", "-q", "-b", "main")
        self.base = self.commit("base")

    # ---- helpers ----
    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def git(self, *args: str) -> str:
        return subprocess.run(["git", "-C", str(self.root), "-c", "user.name=t",
                               "-c", "user.email=t@t", *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    def commit(self, message: str) -> str:
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", message)
        return self.git("rev-parse", "HEAD")

    def run_cmd(self, *args: str, env: dict | None = None):
        proc = subprocess.run([sys.executable, str(SCRIPT), *args, "--target", str(self.root),
                               "--json"], capture_output=True, text=True,
                              env={**os.environ, "CI": "", "LDD_DOC_BASE": "",
                                   "LDD_DOC_BASE_SOURCE": "", **(env or {})})
        try:
            return proc.returncode, json.loads(proc.stdout or "{}"), proc.stderr
        except json.JSONDecodeError:
            self.fail(proc.stdout + proc.stderr)

    def live(self, *extra: str, base: str | None = None, env: dict | None = None):
        return self.run_cmd("live", "--base", base or self.base, *extra, env=env)

    def statuses(self, **kw) -> list[str]:
        return [i["status"] for i in self.live(**kw)[1]["issues"]]

    def ledger_bytes(self) -> bytes:
        return (self.root / "governance/DECISION_LEDGER.json").read_bytes()


class CodeChangeRule(GitProject):
    def test_no_watched_change_never_blocks_whatever_the_doc_does(self):
        self.write(DOC, BODY.replace("说明。", "说明改了很多。"))
        self.commit("doc only")
        self.assertEqual(self.live()[0], 0)

    def test_code_change_without_doc_or_ack_is_red(self):
        self.write("src/a.py", "A = 2\n")
        self.commit("code")
        code, data, _ = self.live()
        self.assertEqual(code, 1)
        self.assertEqual((data["issues"][0]["path"], data["issues"][0]["status"],
                          data["issues"][0]["files"]), (DOC, "code_changed", ["src/a.py"]))

    def test_added_and_deleted_files_count(self):
        self.write("src/c.py", "C = 1\n")
        self.commit("add")
        self.assertEqual(self.statuses(), ["code_changed"])
        (self.root / "src/c.py").unlink()
        (self.root / "src/a.py").unlink()
        self.commit("delete")
        self.assertEqual(self.live()[1]["issues"][0]["files"], ["src/a.py"])

    def test_substantive_doc_edit_in_the_same_range_satisfies(self):
        self.write("src/a.py", "A = 2\n")
        self.write(DOC, BODY.replace("说明。", "说明改了。"))
        self.commit("code and doc")
        self.assertEqual(self.live()[0], 0)

    def test_doc_edit_in_a_later_commit_of_the_range_also_satisfies(self):
        self.write("src/a.py", "A = 2\n")
        self.commit("code")
        self.write(DOC, BODY.replace("说明。", "说明改了。"))
        self.commit("doc")
        self.assertEqual(self.live()[0], 0)

    def test_range_is_the_whole_push_not_each_commit(self):
        self.write("src/a.py", "A = 2\n")
        self.write(DOC, BODY.replace("说明。", "说明改了。"))
        self.commit("code and doc")
        self.write(DOC, BODY)
        self.commit("undo doc")
        self.assertEqual(self.statuses(), ["code_changed"], "每个提交各看会放过")

    def test_doc_reverted_to_an_older_version_counts_as_change(self):
        self.write(DOC, BODY.replace("说明。", "说明二。"))
        newer = self.commit("v2")
        self.write("src/a.py", "A = 2\n")
        self.write(DOC, BODY)
        self.commit("code and back to v1")
        self.assertEqual(self.live(base=newer)[0], 0)

    def test_whitespace_only_doc_edit_is_not_an_update(self):
        self.write("src/a.py", "A = 2\n")
        self.write(DOC, BODY.replace("说明。", "说明。  \n\n\n"))
        self.commit("code + whitespace")
        self.assertEqual(self.statuses(), ["code_changed"])

    def test_regenerated_block_alone_does_not_satisfy(self):
        self.write("src/a.py", "A = 2\n")
        self.write(DOC, BODY.replace("\n1\n", "\n2\n"))
        self.commit("code + regenerated block")
        self.assertEqual(self.statuses(), ["code_changed"])

    def test_expired_review_blocks_live_doc_only(self):
        ledger = json.loads(self.ledger_bytes())
        ledger["docs"]["registry"][DOC]["stale_after"] = "2026-01-01"
        ledger["docs"]["registry"]["docs/plans/P_PLAN.md"] = {
            **self.meta, "stale_after": "2026-01-01"}
        self.write("governance/DECISION_LEDGER.json", json.dumps(ledger))
        self.commit("stale")
        code, data, _ = self.live()
        self.assertEqual((code, [i["status"] for i in data["issues"]]), (1, ["stale"]))
        self.assertEqual([i["path"] for i in data["issues"]], [DOC], "计划文档仍是 shadow")

    def test_missing_base_commit_is_an_error_not_a_pass(self):
        self.assertEqual(self.live(base="deadbeef" * 5)[0], 2)


class FourKnownBypasses(GitProject):
    """复核者的四个绕过，要得到正确结果：前三个判红，纯还原不挡。"""

    def test_1_forged_baseline_and_event_in_the_ledger_changes_nothing(self):
        ledger = json.loads(self.ledger_bytes())
        ledger["docs"]["sync"] = {DOC: {"v": 2, "body": "x", "files": {"src/a.py": "f" * 16},
                                        "seen": []}}
        ledger["history"]["events"].append({"seq": 1, "type": "doc_baseline_move",
                                            "changes": {"doc": DOC, "baseline_digest": "x"}})
        self.write("governance/DECISION_LEDGER.json", json.dumps(ledger))
        self.write("src/a.py", "A = 2\n")
        self.commit("code + forged ledger")
        self.assertEqual(self.statuses(), ["code_changed"])

    def test_2_html_comment_and_claim_anchor_are_not_a_doc_change(self):
        self.write("src/a.py", "A = 2\n")
        self.write(DOC, BODY + "<!-- 随便一句 -->\n<!-- claim: tests/x.py::C.test_y -->\n")
        self.commit("code + comments")
        self.assertEqual(self.statuses(), ["code_changed"])

    def test_3_ack_naming_one_of_two_changed_files_is_red(self):
        self.write("src/a.py", "A = 2\n")
        self.write("src/b.py", "B = 2\n")
        self.commit(f"code\n\nDoc-Ack: {DOC} | a.py | 只改了常量，不影响本文的说明")
        code, data, _ = self.live()
        self.assertEqual((code, data["issues"][0]["files"]), (1, ["src/b.py"]))
        self.commit(f"more\n\nDoc-Ack: {DOC} | b.py | b 也只是常量，不影响本文的说明")
        self.assertEqual(self.live()[0], 0, "范围内多个提交的 ack 合起来覆盖即可")

    def test_4_pure_revert_does_not_block(self):
        self.write("src/a.py", "A = 2\n")
        self.commit("code")
        self.write("src/a.py", "A = 1\n")
        self.commit("revert")
        self.assertEqual(self.live()[0], 0)


class AckTrailer(GitProject):
    def test_reason_must_be_at_least_12_characters(self):
        self.write("src/a.py", "A = 2\n")
        self.commit(f"code\n\nDoc-Ack: {DOC} | a.py | 太短了")
        code, data, _ = self.live()
        self.assertEqual(code, 1)
        self.assertIn("理由", data["issues"][0]["reason"])

    def test_ack_must_name_this_doc(self):
        self.write("src/a.py", "A = 2\n")
        self.commit("code\n\nDoc-Ack: docs/09-other.md | a.py | 只改了常量，不影响本文的说明")
        self.assertEqual(self.statuses(), ["code_changed"])

    def test_ack_before_the_range_does_not_count(self):
        self.write("src/a.py", "A = 2\n")
        self.commit(f"early\n\nDoc-Ack: {DOC} | a.py | 只改了常量，不影响本文的说明")
        later = self.git("rev-parse", "HEAD")
        self.write("src/b.py", "B = 2\n")
        self.commit("code")
        self.assertEqual(self.live(base=later)[1]["issues"][0]["files"], ["src/b.py"])

    def test_ack_command_only_prints_the_trailer_and_writes_no_ledger(self):
        self.write("src/a.py", "A = 2\n")
        self.write("src/b.py", "B = 2\n")
        self.commit("code")
        before = self.ledger_bytes()
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), "ack", "--target", str(self.root), "--base", self.base,
             "--doc", DOC, "--reason", "常量调整，不影响本文的说明"],
            capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn(f"Doc-Ack: {DOC} | a.py, b.py | 常量调整，不影响本文的说明", proc.stdout)
        self.assertEqual(self.ledger_bytes(), before)
        self.assertEqual(self.git("status", "--porcelain"), "")

    def test_ack_command_rejects_short_reason_and_no_pending_change(self):
        args = [sys.executable, str(SCRIPT), "ack", "--target", str(self.root),
                "--base", self.base, "--doc", DOC]
        self.assertEqual(subprocess.run([*args, "--reason", "没有改动的理由足够长"],
                                        capture_output=True, text=True).returncode, 2)
        self.write("src/a.py", "A = 2\n")
        self.commit("code")
        self.assertEqual(subprocess.run([*args, "--reason", "短"],
                                        capture_output=True, text=True).returncode, 2)

    def test_trailer_pasted_into_the_commit_satisfies_what_ack_printed(self):
        self.write("src/a.py", "A = 2\n")
        self.commit("code")
        out = subprocess.run(
            [sys.executable, str(SCRIPT), "ack", "--target", str(self.root), "--base", self.base,
             "--doc", DOC, "--reason", "常量调整，不影响本文的说明"],
            capture_output=True, text=True).stdout
        trailer = next(line for line in out.splitlines() if line.startswith("Doc-Ack:"))
        self.commit(f"ack\n\n{trailer}")
        self.assertEqual(self.live()[0], 0)

    def test_sync_is_disabled_and_ledger_has_no_baseline(self):
        before = self.ledger_bytes()
        code, data, _ = self.run_cmd("sync")
        self.assertEqual(code, 0)
        self.assertEqual(data["status"], "disabled")
        self.assertEqual(self.ledger_bytes(), before)

    def test_repo_ledger_carries_no_baseline_field(self):
        ledger = json.loads((ROOT / "governance/DECISION_LEDGER.json").read_text("utf-8"))
        self.assertNotIn("sync", ledger["docs"])


class WorktreeAndBase(GitProject):
    def test_worktree_mode_sees_uncommitted_changes_and_pending_acks(self):
        self.write("src/a.py", "A = 2\n")
        self.assertEqual(self.live()[0], 0, "默认只看已提交内容")
        code, data, _ = self.live("--worktree")
        self.assertEqual((code, data["issues"][0]["files"]), (1, ["src/a.py"]))
        subprocess.run([sys.executable, str(SCRIPT), "ack", "--target", str(self.root),
                        "--base", self.base, "--worktree", "--doc", DOC,
                        "--reason", "常量调整，不影响本文的说明"], capture_output=True, text=True)
        self.assertEqual(self.live("--worktree")[0], 0, "本机待贴 trailer 只在 --worktree 下算数")
        self.commit("code, trailer forgotten")
        self.assertEqual(self.live()[0], 1, "没贴进提交信息，已提交范围里就是红")

    def test_env_base_is_used_and_reported(self):
        self.write("src/a.py", "A = 2\n")
        head = self.commit("code")
        code, data, err = self.run_cmd("live", env={"LDD_DOC_BASE": self.base,
                                                    "LDD_DOC_BASE_SOURCE": "github.event.before"})
        self.assertEqual(code, 1)
        self.assertEqual(data["base"], self.base)
        self.assertIn("source=github.event.before", err)
        self.assertIn(f"base={self.base[:12]}", err)
        self.assertNotEqual(head, self.base)

    def test_zero_env_base_falls_back_to_merge_base_with_origin_main(self):
        self.git("update-ref", "refs/remotes/origin/main", self.base)
        self.write("src/a.py", "A = 2\n")
        self.commit("code")
        code, data, err = self.run_cmd("live", env={"LDD_DOC_BASE": "0" * 40})
        self.assertEqual(code, 1)
        self.assertEqual(data["base"], self.base)
        self.assertIn("merge-base(origin/main, HEAD)", err)

    def test_no_base_locally_only_warns(self):
        code, data, _ = self.run_cmd("live")
        self.assertEqual(code, 0)
        self.assertTrue(any(w["status"] == "no_base" for w in data["warnings"]))

    def test_no_base_in_ci_is_red(self):
        code, data, _ = self.run_cmd("live", env={"CI": "true"})
        self.assertEqual(code, 1)
        self.assertEqual([i["status"] for i in data["issues"]], ["no_base"])

    def test_zero_before_in_ci_falling_back_to_head_is_red(self):
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        code, data, _ = self.run_cmd("live", env={"CI": "true", "LDD_DOC_BASE": "0" * 40})
        self.assertEqual(code, 1)
        self.assertEqual([i["status"] for i in data["issues"]], ["base_fallback"])

    def test_fallback_on_the_default_branch_in_ci_is_red_even_if_range_is_not_empty(self):
        self.git("update-ref", "refs/remotes/origin/main", self.base)
        self.write("src/a.py", "A = 2\n")
        self.write(DOC, BODY.replace("说明。", "说明改了。"))
        self.commit("work on main")
        code, data, _ = self.run_cmd("live", env={"CI": "true"})
        self.assertEqual((code, [i["status"] for i in data["issues"]]), (1, ["base_fallback"]))

    def test_fallback_locally_with_empty_range_only_warns(self):
        self.git("update-ref", "refs/remotes/origin/main", "HEAD")
        code, data, _ = self.run_cmd("live")
        self.assertEqual(code, 0)
        self.assertTrue(any(w["status"] == "empty_range" for w in data["warnings"]))

    def test_valid_base_in_ci_is_fine(self):
        self.write("src/a.py", "A = 2\n")
        self.write(DOC, BODY.replace("说明。", "说明改了。"))
        self.commit("code and doc")
        code, _, _ = self.run_cmd("live", env={"CI": "true", "LDD_DOC_BASE": self.base})
        self.assertEqual(code, 0)


class RenameAndAckOrder(GitProject):
    def ack_cmd(self) -> list[str]:
        return [sys.executable, str(SCRIPT), "ack", "--target", str(self.root), "--base", self.base,
                "--worktree", "--doc", DOC, "--reason", "常量调整，不影响本文的说明"]

    def test_renaming_the_doc_cannot_launder_a_code_change(self):
        self.write("src/a.py", "A = 2\n")
        self.git("mv", DOC, "docs/01-topicx.md")
        ledger = json.loads(self.ledger_bytes())
        ledger["docs"]["registry"]["docs/01-topicx.md"] = ledger["docs"]["registry"].pop(DOC)
        self.write("governance/DECISION_LEDGER.json", json.dumps(ledger))
        self.commit("rename + code")
        code, data, _ = self.live()
        self.assertEqual((code, data["issues"][0]["path"]), (1, "docs/01-topicx.md"))

    def test_a_doc_with_no_counterpart_number_in_base_is_new(self):
        self.write("docs/02-new.md", "# 新\n\n说明。 见 `scripts/mentioned.py`。\n")
        ledger = json.loads(self.ledger_bytes())
        ledger["docs"]["registry"]["docs/02-new.md"] = {**self.meta}
        self.write("governance/DECISION_LEDGER.json", json.dumps(ledger))
        self.write("scripts/mentioned.py", "M = 2\n")
        self.commit("new doc")
        code, data, _ = self.live()
        self.assertEqual(code, 0, "新文档的正文在范围内是新的")

    def test_ack_before_the_last_change_of_that_file_does_not_count(self):
        self.write("src/a.py", "A = 2\n")
        self.commit(f"first\n\nDoc-Ack: {DOC} | a.py | 第一次只改了常量，不影响本文")
        self.write("src/a.py", "A = 3\n")
        self.commit("changed again, no new ack")
        self.assertEqual(self.live()[1]["issues"][0]["files"], ["src/a.py"])

    def test_ack_in_or_after_the_last_change_counts(self):
        self.write("src/a.py", "A = 2\n")
        self.commit("first")
        self.write("src/a.py", "A = 3\n")
        self.commit(f"second\n\nDoc-Ack: {DOC} | a.py | 两次都只改了常量，不影响本文")
        self.assertEqual(self.live()[0], 0)
        self.commit(f"later\n\nDoc-Ack: {DOC} | a.py | 之后补的 ack 同样覆盖这次改动")
        self.assertEqual(self.live()[0], 0)

    def test_file_name_alone_must_be_unique_among_the_docs_watched_files(self):
        self.write("src/x/util.py", "U = 1\n")
        self.write("src/y/util.py", "U = 1\n")
        base = self.commit("two util.py")
        self.write("src/x/util.py", "U = 2\n")
        self.write("src/y/util.py", "U = 2\n")
        self.commit(f"edit\n\nDoc-Ack: {DOC} | util.py | 同名文件都只改了常量，不影响本文")
        code, data, _ = self.live(base=base)
        self.assertEqual((code, data["issues"][0]["files"]), (1, ["src/x/util.py", "src/y/util.py"]))
        self.commit(f"full\n\nDoc-Ack: {DOC} | src/x/util.py, src/y/util.py | 写全路径就覆盖这两个同名文件")
        self.assertEqual(self.live(base=base)[0], 0)

    def test_unique_file_name_alone_still_works(self):
        self.write("src/a.py", "A = 2\n")
        self.commit(f"edit\n\nDoc-Ack: {DOC} | a.py | 只改了常量，不影响本文的说明")
        self.assertEqual(self.live()[0], 0)

    def test_pending_ack_dies_when_head_moves_or_the_file_changes_again(self):
        self.write("src/a.py", "A = 2\n")
        subprocess.run(self.ack_cmd(), capture_output=True, text=True)
        self.assertEqual(self.live("--worktree")[0], 0)
        self.write("src/a.py", "A = 3\n")
        self.assertEqual(self.live("--worktree")[0], 1, "文件又改了，待贴的 ack 失效")
        subprocess.run(self.ack_cmd(), capture_output=True, text=True)
        self.assertEqual(self.live("--worktree")[0], 0)
        self.commit("code, trailer forgotten")
        self.assertEqual(self.live("--worktree")[0], 1, "HEAD 变了，待贴的 ack 失效")

    def test_legacy_or_garbled_pending_lines_are_dropped_not_fatal(self):
        pending = Path(self.git("rev-parse", "--absolute-git-dir")) / "doc-ack-pending"
        pending.write_text(f"Doc-Ack: {DOC} | a.py | 旧格式的纯文本行，不带 HEAD 绑定\n{{坏的\n", "utf-8")
        self.write("src/a.py", "A = 2\n")
        proc = subprocess.run(self.ack_cmd(), capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(self.live("--worktree")[0], 0)
        self.assertEqual(len(pending.read_text("utf-8").splitlines()), 1)

    def test_stale_pending_entries_are_pruned_by_the_next_ack(self):
        self.write("src/a.py", "A = 2\n")
        subprocess.run(self.ack_cmd(), capture_output=True, text=True)
        self.commit("code")
        self.write("src/b.py", "B = 2\n")
        subprocess.run(self.ack_cmd(), capture_output=True, text=True)
        pending = Path(self.git("rev-parse", "--absolute-git-dir")) / "doc-ack-pending"
        heads = {json.loads(x)["head"] for x in pending.read_text("utf-8").splitlines() if x.strip()}
        self.assertEqual(heads, {self.git("rev-parse", "HEAD")})


class ModuleHygiene(unittest.TestCase):
    def test_docstring_describes_the_current_mechanism(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import doc_lifecycle
        text = doc_lifecycle.__doc__
        for stale in ("baseline_tampered", "--expect-sha", ".ledger-write.lock", "落基线", "acked_by"):
            self.assertNotIn(stale, text, f"模块说明还在讲已停用的做法：{stale}")
        for current in ("Doc-Ack", "base..HEAD", "LDD_DOC_BASE"):
            self.assertIn(current, text)

    def test_block_syntax_has_one_definition(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import doc_blocks_syntax
        import doc_lifecycle
        import gen_doc_blocks
        self.assertIs(gen_doc_blocks.BLOCK, doc_blocks_syntax.BLOCK)
        self.assertIs(doc_lifecycle.GENERATED_BLOCK, doc_blocks_syntax.BLOCK)

    def test_inline_marker_text_is_not_swallowed_as_a_block(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import doc_lifecycle
        one = "说明里提到 <!-- gen:x -->行内这句<!-- /gen --> 的写法。\n"
        self.assertNotEqual(doc_lifecycle.body_digest(one),
                            doc_lifecycle.body_digest(one.replace("行内这句", "行内那句")))


class Mentions(GitProject):
    def watch(self, text: str) -> tuple[set, list]:
        sys.path.insert(0, str(ROOT / "scripts"))
        import doc_lifecycle
        universe = set(self.git("ls-files").splitlines())
        paths, warns = doc_lifecycle.extract_mentions(text, universe)
        return paths, [w["mention"] for w in warns]

    def test_prefixes_and_governance_py_are_extracted(self):
        self.write("governance/tool.py", "X = 1\n")
        self.git("add", "-A")
        paths, warns = self.watch("见 ./scripts/mentioned.py、$ROOT/scripts/bare.sh、"
                                  "`governance/tool.py`、${ROOT}/scripts/mentioned.py。")
        self.assertEqual(paths, {"scripts/mentioned.py", "scripts/bare.sh", "governance/tool.py"})
        self.assertEqual(warns, [])

    def test_globs_and_directories_are_expanded(self):
        self.write("templates/vendor/lib.js", "1\n")
        self.write("templates/vendor/map.py", "1\n")
        self.git("add", "-A")
        paths, warns = self.watch("`scripts/*.py` 与 `templates/vendor/` 都要看")
        self.assertIn("scripts/mentioned.py", paths)
        self.assertIn("templates/vendor/map.py", paths)
        self.assertEqual(warns, [])

    def test_unexpandable_mentions_warn_instead_of_vanishing(self):
        paths, warns = self.watch("`scripts/<name>.py`、`scripts/nothing_here.py`、`scripts/`、"
                                  "`scripts/zzz*.py`")
        self.assertEqual(paths, set())
        self.assertEqual(sorted(warns), sorted([
            "scripts/<name>.py", "scripts/nothing_here.py", "scripts/", "scripts/zzz*.py"]))

    def test_live_output_carries_the_warnings(self):
        self.write(DOC, BODY + "见 `scripts/nothing_here.py`。\n")
        self.commit("mention missing file")
        _, data, _ = self.live()
        self.assertIn("scripts/nothing_here.py",
                      [w.get("mention") for w in data["warnings"] if w["status"] == "unexpanded_mention"])

    def test_watch_list_is_covers_plus_mentions_plus_sources(self):
        self.write(DOC, BODY + "见 `scripts/mentioned.py`，也用 bare.sh。\n"
                              "<!-- claim: tests/t_anchor.py::C.test_x -->\n")
        base = self.commit("mention things")
        for rel in ("scripts/mentioned.py", "scripts/bare.sh", "tests/t_anchor.py", "src/b.py"):
            with self.subTest(rel=rel):
                self.write(rel, "changed\n")
                self.commit(f"edit {rel}")
                self.assertEqual(self.live(base=base)[1]["issues"][0]["files"], [rel])
                self.git("reset", "-q", "--hard", base)

    def test_doc_without_covers_is_still_watched_by_its_mentions(self):
        ledger = json.loads(self.ledger_bytes())
        ledger["docs"]["registry"][DOC]["covers"] = {"codes": [], "decisions": ["D-001"]}
        self.write("governance/DECISION_LEDGER.json", json.dumps(ledger))
        self.write(DOC, BODY + "见 scripts/mentioned.py。\n")
        base = self.commit("setup")
        self.write("scripts/mentioned.py", "M = 2\n")
        self.commit("edit")
        self.assertEqual(self.statuses(base=base), ["code_changed"])

    def test_real_repo_docs_watch_what_a_human_reading_them_expects(self):
        """期望清单是照着文档正文人工列的，不是实现 regex 的复本。"""
        sys.path.insert(0, str(ROOT / "scripts"))
        import doc_lifecycle
        universe = set(subprocess.run(["git", "-C", str(ROOT), "ls-files"], capture_output=True,
                                      text=True, check=True).stdout.splitlines())
        expected = {
            "01-概念与快速上手.md": {
                "scripts/ledger_control.py", "scripts/init_project.py", "scripts/discover_project.py",
                "governance/build_capability_model.py", "governance/verify_ledger.py",
                "governance/run_tests.py", "governance/board_path.py"},
            "02-账本与本体格式.md": {"scripts/ontology.py", "scripts/ledger_decide.py",
                                    "scripts/work_panel.py", "scripts/lifecycle.py"},
            "03-证据与可信.md": {"templates/verify_ledger.py", "scripts/run_tests.py", "scripts/gen_test_records.py",
                                "scripts/check.sh", "scripts/finalize.sh", "scripts/rebuild_docs.py",
                                "scripts/trace_git.py", "scripts/doc_lifecycle.py",
                                "governance/verify_ledger.py", "scripts/gen_doc_blocks.py"},
            "04-agent接入与网关.md": {"scripts/agent_gateway.py", "scripts/intent_restate.py",
                                     "scripts/scenario_guard.py", "scripts/goal_loop.py",
                                     "scripts/lifecycle.py",
                                     # 生成区块的来源，正文里没有直接提到
                                     "scripts/goal_ledger.py", "scripts/agent_gateway.py"},
            "05-视图与看板.md": {"templates/goal_window.py", "templates/index.html.template",
                                "scripts/work_panel.py", "scripts/board_contract.py",
                                "scripts/scale_budget.py", "scripts/scale_probe.py",
                                "scripts/build_system_board.py", "scripts/board_path.py"},
            "06-升级与安装.md": {"scripts/upgrade.py", "scripts/asset_bundle.py",
                                "scripts/file_layout.py", "scripts/ledger_feedback.py",
                                "scripts/rebuild_all.py", "scripts/check.sh", "scripts/method_assets.py"},
        }
        for doc, wanted in expected.items():
            text = (ROOT / "docs" / doc).read_text(encoding="utf-8")
            covers = json.loads((ROOT / "governance/DECISION_LEDGER.json").read_text("utf-8"))[
                "docs"]["registry"]["docs/" + doc]["covers"]["codes"]
            paths, _ = doc_lifecycle.watched_for(
                [text], covers, (ROOT / "governance/registry.json").read_text("utf-8"), universe)
            with self.subTest(doc=doc):
                self.assertEqual(sorted(wanted - paths), [])


class Wiring(unittest.TestCase):
    def test_check_sh_finalize_and_ci_are_wired(self):
        check = (ROOT / "scripts/check.sh").read_text(encoding="utf-8")
        self.assertIn("doc_lifecycle.py live --target .", check)
        self.assertIn("--worktree", check)
        finalize = (ROOT / "scripts/finalize.sh").read_text(encoding="utf-8")
        self.assertIn("doc_lifecycle.py live --target . --worktree", finalize)
        self.assertNotIn("doc_lifecycle.py sync", finalize)
        ci = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")
        self.assertIn("github.event.before", ci)
        self.assertIn("LDD_DOC_BASE", ci)


if __name__ == "__main__":
    unittest.main()
