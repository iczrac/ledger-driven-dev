"""item 122 第四轮：合并提交、退役能力、本机方法仓路径、L5 人签核，以及几处便宜的加固。

威胁模型（owner 拍板）：工具要防的是 agent 走捷径（用受支持的指令或参数取巧）和粗心的手改；
蓄意手写账本 JSON（伪造事件、快照、转移纪录）、伪造证据本身、改写 git 历史不在工具防范范围内，
交给 git 审查加 CI 的已提交状态检查。这里的测试只验证「走捷径与粗心」被拦、正规流程不误报。
"""
MODULE_ID = "adoption"
import json
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

import _downstream as dn
from _base import ROOT

DECIDE = dn.script("ledger_decide.py")
APPEND_ONLY = dn.script("ledger_append_only.py")
FINISH = dn.script("ledger_finish.py")
RUNTIME = dn.script("ledger_runtime.py")
BUNDLE = dn.script("asset_bundle.py")
CODE1 = "NOTES.CORE.STORE.01"
CODE2 = "NOTES.CORE.SEARCH.02"
PY = '"${PYTHON:-python3}"'


def lp(root):
    return root / "governance" / "DECISION_LEDGER.json"


def edit(root, fn):
    led = json.loads(lp(root).read_text(encoding="utf-8"))
    fn(led)
    lp(root).write_text(json.dumps(led, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def commit(root, msg):
    dn.git(root, "add", "-A")
    dn.git(root, "commit", "-qm", msg)


def decide(root, code, title, level="L3"):
    return dn.run(DECIDE, "--ledger", lp(root), "--code", code, "--title", title,
                  "--rationale", "r", "--approved-by", "t", "--reason", "r",
                  "--target-level", level)


def check(root, *extra, env=None):
    e = {k: v for k, v in os.environ.items() if k not in ("CI", "GITHUB_ACTIONS", "LDD_DOC_BASE")}
    e.update(env or {})
    return dn.run(APPEND_ONLY, "--root", root, *extra, env=e)


def events(led, kind):
    return [e for e in led["history"]["events"] if e.get("type") == kind]


def branch_merge_project(tamper=False):
    """main 切出 featA、featB，各自 ledger_decide 不同能力，合并后用正规工具解冲突。"""
    root = dn.planned_project()
    dn.generate(root)
    commit(root, "generated")
    main = dn.git(root, "rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    dn.git(root, "checkout", "-q", "-b", "featA")
    assert decide(root, CODE1, "NOTES · 能力建设 · 实现存储").returncode == 0
    commit(root, "featA decides store")
    dn.git(root, "checkout", "-q", main)
    dn.git(root, "checkout", "-q", "-b", "featB")
    assert decide(root, CODE2, "NOTES · 能力建设 · 实现搜索").returncode == 0
    commit(root, "featB decides search")
    dn.git(root, "checkout", "-q", main)
    assert dn.git(root, "merge", "-q", "featA").returncode == 0
    merged = dn.git(root, "merge", "featB", "-m", "merge featB")
    assert merged.returncode != 0, "账本是整段 JSON，两边都改必然冲突"
    # 正规工具解冲突：账本与看板取 featA 那边，再用 ledger_decide 把 featB 的决策重新写一遍
    dn.git(root, "checkout", "--ours", "--", "governance")
    dn.git(root, "add", "-A")
    assert decide(root, CODE2, "NOTES · 能力建设 · 实现搜索").returncode == 0
    if tamper:
        edit(root, lambda led: led["history"]["events"][0]["changes"].update(note="tampered"))
    commit(root, "merge featB (resolved with the tool)")
    return root


class MergeCommitTest(unittest.TestCase):
    def test_regular_merge_of_two_feature_branches_is_green(self):  # 3
        root = branch_merge_project()
        p = check(root)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        f = dn.run(FINISH, "--root", root, "--approved-by", "t")
        self.assertIn("[OK] append-only", f.stdout + f.stderr)
        self.assertNotIn("[FAIL] append-only", f.stdout + f.stderr)
        led = dn.ledger(root)
        self.assertEqual(len(events(led, "decision_write")), 2)

    def test_tampering_with_an_existing_event_inside_the_merge_is_red(self):  # 3
        root = branch_merge_project(tamper=True)
        p = check(root)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("改写", p.stdout)

    def test_merge_that_drops_one_branch_decision_is_red(self):
        root = branch_merge_project()
        edit(root, lambda led: (led["entries"].pop(), None))
        # 手工把后一条写入事件也去掉：等于合并时丢掉了 featB 的决策
        edit(root, lambda led: led["history"].update(
            events=[e for e in led["history"]["events"]
                    if not (e.get("type") == "decision_write"
                            and (e.get("changes") or {}).get("code") == CODE2)]))
        commit(root, "drop featB decision")
        self.assertEqual(check(root).returncode, 1)


class RetiredCapabilityTest(unittest.TestCase):
    def test_close_then_remove_the_capability_stays_green(self):  # 4
        root = dn.planned_project()
        dn.generate(root)
        decide(root, CODE1, "NOTES · 能力建设 · 实现存储")
        dn.write_sources(root)
        commit(root, "impl")
        p = dn.run(FINISH, "--root", root, "--approved-by", "t", "--close-decisions")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        commit(root, "closed")
        reg = json.loads((root / "governance" / "registry.json").read_text(encoding="utf-8"))
        reg["modules"][0]["caps"] = [c for c in reg["modules"][0]["caps"]
                                     if c["domain"] != "STORE"]
        (root / "governance" / "registry.json").write_text(
            json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        g = dn.gov_run(root, "build_capability_model.py", "--root", ".", "--allow-regress")
        self.assertEqual(g.returncode, 0, g.stdout + g.stderr)
        commit(root, "retire store")
        code, fails, out = dn.verify(root)
        self.assertNotIn("decision_refs_valid", fails, out)
        self.assertIn("已结案但", out)
        self.assertEqual(check(root).returncode, 0, check(root).stdout)


class CheapRoutesTest(unittest.TestCase):
    def _closed_then_forged_regress(self, forge):
        root = dn.planned_project()
        dn.generate(root)
        decide(root, CODE1, "NOTES · 能力建设 · 实现存储")
        dn.write_sources(root)
        commit(root, "impl")
        dn.run(FINISH, "--root", root, "--approved-by", "t", "--close-decisions")
        # 能力其实没了（证据删光），但没经过 --allow-regress：模型里的等级被改回去前，
        # 先在账本里「宣称」一次降级，想借此把结案判红豁免掉
        for rel in ("notes/store.py", "tests/unit/test_store.py",
                    f"docs/test_records/{CODE1}_TEST_RECORD.md"):
            (root / rel).unlink()
        dn.git(root, "add", "-A")
        dn.gov_run(root, "build_capability_model.py", "--root", ".", "--allow-regress")
        edit(root, forge)
        return root

    def test_a_downgrade_claim_on_a_non_generator_event_does_not_exempt(self):  # 1
        def forge(led):
            led["entries"]  # 真实降级事件被改名成「决策类」事件类型：不是生成器写的
            for ev in led["history"]["events"]:
                if (ev.get("changes") or {}).get("level_transitions"):
                    ev["type"] = "note"
        root = self._closed_then_forged_regress(forge)
        code, fails, out = dn.verify(root)
        self.assertIn("decision_refs_valid", fails, out)

    def test_a_downgrade_claim_whose_snapshots_do_not_match_does_not_exempt(self):  # 1
        def forge(led):
            for ev in led["history"]["events"]:
                if (ev.get("changes") or {}).get("level_transitions"):
                    for row in (ev.get("state_digest") or {}).values():
                        row["l"] = 4  # 事件自称降级，快照里等级却没降
        root = self._closed_then_forged_regress(forge)
        code, fails, out = dn.verify(root)
        self.assertIn("decision_refs_valid", fails, out)

    def test_write_event_snapshot_must_match_the_previous_generator_event(self):  # 6
        root = dn.planned_project()
        dn.generate(root)
        decide(root, CODE1, "NOTES · 能力建设 · 实现存储")

        def forge(led):
            w = events(led, "decision_write")[0]
            for row in w["state_digest"].values():
                row["l"] = 0 if row.get("l") else row.get("l")
            w["state_digest"]["EXTRA.CODE.X.01"] = {"l": 0}
        edit(root, forge)
        code, fails, out = dn.verify(root)
        self.assertIn("decision_refs_valid", fails, out)

    def test_freeze_lists_every_id_it_took_in_and_asks_for_a_manual_check(self):  # 6
        root = dn.tmpdir() / "legacy"
        dn.init_project(root)
        (root / "governance" / "LEGACY_DECISIONS.json").unlink()
        edit(root, lambda led: led["entries"].append({
            "id": "D-002", "date": "x", "title": "NOTES · 旧 · 手写的旧决策", "category": "c",
            "scope": "NOTES", "status": "done", "supersedes": None, "decision": "x",
            "rationale": "x", "evidence": [CODE1], "confidence": "high"}))
        p = dn.run(APPEND_ONLY, "freeze", "--root", root)
        out = p.stdout + p.stderr
        self.assertEqual(p.returncode, 0, out)
        for needle in ("D-001", "D-002", "手写的旧决策", "人工核对"):
            self.assertIn(needle, out)


class RuntimeSignoffTest(unittest.TestCase):
    def _gated(self):
        root = dn.planned_project(sources=True)
        reg = json.loads((root / "governance" / "registry.json").read_text(encoding="utf-8"))
        reg["project"]["governance_gate"] = True
        (root / "governance" / "registry.json").write_text(
            json.dumps(reg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        commit(root, "gate")
        p = dn.run(FINISH, "--root", root, "--approved-by", "t")
        assert p.returncode == 0, p.stdout + p.stderr
        return root

    def test_record_requires_reason_and_stores_the_signer(self):
        root = self._gated()
        cmd = ["record", "--root", root, "--code", CODE1, "--run", "python3 -c 'import notes.store'"]
        p = dn.run(RUNTIME, *cmd, "--approved-by", "t")
        self.assertEqual(p.returncode, 2, p.stdout + p.stderr)
        self.assertIn("--reason", p.stdout + p.stderr)
        p = dn.run(RUNTIME, *cmd, "--approved-by", "alice", "--reason", "确认已在真实环境执行")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        run = json.loads((root / "governance/runtime" / f"{CODE1}.json").read_text("utf-8"))["runs"][-1]
        self.assertEqual(run["approved_by"], "alice")
        self.assertEqual(run["reason"], "确认已在真实环境执行")
        self.assertNotIn("output_sha256", run, "没有校验手段的哈希不拿来当宣称")

    def test_verify_requires_the_signer_fields(self):
        root = self._gated()
        dn.run(RUNTIME, "record", "--root", root, "--code", CODE1, "--run",
               "python3 -c 'import notes.store'", "--approved-by", "alice", "--reason", "ok")
        path = root / "governance/runtime" / f"{CODE1}.json"
        rec = json.loads(path.read_text(encoding="utf-8"))
        del rec["runs"][-1]["approved_by"]
        path.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        code, fails, out = dn.verify(root)
        self.assertNotEqual(code, 0, out)
        self.assertIn("verified_tier_traceable", fails, out)

    def test_docstring_and_comments_describe_the_real_behavior(self):
        text = (ROOT / "scripts" / "ledger_runtime.py").read_text(encoding="utf-8")
        self.assertIn("shlex", text.split('"""')[1])
        self.assertNotIn("按空白切词", text)
        codec = (ROOT / "templates" / "registry_codec.py").read_text(encoding="utf-8")
        self.assertIn("只防误用", codec)


class MethodRepoPathTest(unittest.TestCase):
    def _installed(self):
        root = dn.planned_project()
        p = dn.run(BUNDLE, "install", "--target", root, "--apply", "--approved-by", "t", "--json")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        return root

    def test_no_absolute_machine_path_is_written_into_tracked_files(self):  # 5
        root = self._installed()
        manifest = (root / "governance" / "ASSET_MANIFEST.json").read_text(encoding="utf-8")
        self.assertNotIn(str(ROOT), manifest)
        ignored = dn.git(root, "check-ignore", "-v", ".ledger-method-repo")
        self.assertEqual(ignored.returncode, 0, ignored.stdout + ignored.stderr)
        self.assertEqual((root / ".ledger-method-repo").read_text(encoding="utf-8").strip(), str(ROOT))
        dn.git(root, "add", "-A")
        tracked = dn.git(root, "ls-files").stdout
        self.assertNotIn(".ledger-method-repo", tracked)

    def test_verify_names_the_repair_command_when_the_path_is_gone(self):  # 5
        root = self._installed()
        (root / ".ledger-method-repo").unlink()
        p = dn.run(BUNDLE, "verify", "--target", root, "--json")
        self.assertNotEqual(p.returncode, 0)
        out = p.stdout + p.stderr
        self.assertIn("method_repo", out)
        self.assertIn(json.dumps(f"{PY} {BUNDLE} install --target {root}")[1:-1], out)  # --json 里引号被转义
        (root / ".ledger-method-repo").write_text("/no/such/place\n", encoding="utf-8")
        p = dn.run(BUNDLE, "verify", "--target", root, "--json")
        self.assertNotEqual(p.returncode, 0)
        # 重跑 install 恢复
        dn.run(BUNDLE, "install", "--target", root, "--apply", "--approved-by", "t")
        p = dn.run(BUNDLE, "verify", "--target", root, "--json")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_shipped_skills_say_how_to_recover_on_a_new_machine(self):  # 5
        for name in ("ledger-finish", "ledger-decide"):
            text = (ROOT / "skills" / name / "SKILL.md").read_text(encoding="utf-8")
            self.assertIn(".ledger-method-repo", text, name)
            self.assertIn("asset_bundle.py install", text, name)


class SmallItemsTest(unittest.TestCase):
    def test_shallow_clone_is_red_in_ci_and_only_warns_locally(self):  # 7
        src = dn.planned_project()
        dn.generate(src)
        commit(src, "g")
        (src / "README.md").write_text("two\n", encoding="utf-8")
        commit(src, "second commit")
        shallow = dn.tmpdir() / "shallow"
        p = subprocess.run(["git", "clone", "-q", "--depth", "1", f"file://{src}", str(shallow)],
                           capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        local = check(shallow)
        self.assertEqual(local.returncode, 0, local.stdout + local.stderr)
        self.assertIn("浅克隆", local.stdout)
        ci = check(shallow, env={"CI": "true"})
        self.assertEqual(ci.returncode, 1, ci.stdout + ci.stderr)
        self.assertIn("fetch-depth", ci.stdout)

    def test_scale_budget_does_not_count_runtime_evidence_records(self):  # 7
        sys.path.insert(0, str(ROOT / "scripts"))
        import scale_budget
        root = dn.planned_project()
        base = scale_budget.report(root)["metrics"]["governance_files"]
        runtime = root / "governance" / "runtime"
        runtime.mkdir(parents=True)
        for i in range(30):
            (runtime / f"X.Y.Z.{i:02d}.json").write_text("{}", encoding="utf-8")
        after = scale_budget.report(root)["metrics"]["governance_files"]
        self.assertEqual(base, after)

    def test_execution_skill_explains_how_to_read_scenario_guard(self):  # 7
        text = (ROOT / "skills" / "execution" / "SKILL.md").read_text(encoding="utf-8")
        for needle in ("blocked_actions", "--strict"):
            self.assertIn(needle, text)

    def test_repair_hints_use_absolute_script_paths(self):  # 7
        root = dn.tmpdir() / "legacy2"
        dn.init_project(root)
        (root / "governance" / "LEGACY_DECISIONS.json").unlink()
        dn.git(root, "init", "-q")
        dn.generate(root)
        commit(root, "no freeze")
        p = check(root)
        self.assertEqual(p.returncode, 1)
        hint = [ln for ln in p.stdout.splitlines() if "freeze" in ln and "PYTHON:-python3" in ln]
        self.assertTrue(hint, p.stdout)
        self.assertIn(f"{PY} {APPEND_ONLY}", hint[0])
        self.assertNotRegex(hint[0], r"(?<![\w/.\-])scripts/\w+\.py")

    def test_docs_and_skill_say_regress_needs_allow_regress(self):  # 7
        for rel in ("docs/03-证据与可信.md", "skills/ledger-finish/SKILL.md"):
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn("--allow-regress", text, rel)


class ThreatModelWordingTest(unittest.TestCase):
    FILES = ("docs/02-账本与本体格式.md", "docs/03-证据与可信.md", "docs/04-agent接入与网关.md",
             "skills/ledger-decide/SKILL.md", "skills/ledger-finish/SKILL.md")
    SENTENCE = "蓄意手写账本 JSON（伪造事件、快照、转移纪录）不在工具防范范围内"

    def test_every_place_states_the_same_threat_model(self):
        for rel in self.FILES:
            text = (ROOT / rel).read_text(encoding="utf-8")
            self.assertIn(self.SENTENCE, text, rel)
            self.assertIn("走捷径", text, rel)


if __name__ == "__main__":
    unittest.main()
