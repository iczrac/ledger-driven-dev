"""item 122 第三轮：结案只看生成器算出的真实等级；整段 git 历史逐对比对；旧决策用冻结名单。

上一版的防线都建立在账本里的字段上（decision_close 的 level_reached、write 事件的标记），
agent 手写一笔就能让 verify 与只追加检查都判绿。这里证明：自填的等级一律不采信，
竄改即使先提交也躲不过整段历史的比对。
"""
MODULE_ID = "adoption"
import copy
import json
import unittest

import _downstream as dn
from _base import ROOT

DECIDE = dn.script("ledger_decide.py")
APPEND_ONLY = dn.script("ledger_append_only.py")
FINISH = dn.script("ledger_finish.py")
TITLE = "NOTES · 能力建设 · 实现存储"
CODE = "NOTES.CORE.STORE.01"


def lp(root):
    return root / "governance" / "DECISION_LEDGER.json"


def edit(root, fn):
    led = json.loads(lp(root).read_text(encoding="utf-8"))
    fn(led)
    lp(root).write_text(json.dumps(led, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def commit(root, msg):
    dn.git(root, "add", "-A")
    dn.git(root, "commit", "-qm", msg)


def decide(root, level="L3", title=TITLE):
    return dn.run(DECIDE, "--ledger", lp(root), "--code", CODE, "--title", title,
                  "--rationale", "r", "--approved-by", "t", "--reason", "r",
                  "--target-level", level)


def check(root, *extra, env=None):
    import os
    e = {k: v for k, v in os.environ.items() if k not in ("CI", "GITHUB_ACTIONS", "LDD_DOC_BASE")}
    e.update(env or {})
    return dn.run(APPEND_ONLY, "--root", root, *extra, env=e)


def committed_with_decision():
    root = dn.planned_project()
    dn.generate(root)
    assert decide(root).returncode == 0
    commit(root, "decision")
    return root


def forge_close(led, did="D-002", claimed="L5"):
    """手写一笔结案：自填 level_reached，再把条目改成 done。"""
    seq = max(int(e.get("seq", 0)) for e in led["history"]["events"]) + 1
    last = led["history"]["events"][-1]
    led["history"]["events"].append({
        "id": f"EV-DEC-{seq:03d}", "seq": seq, "ts": "2026-12-18T10:00:00+08:00",
        "type": "decision_close", "fingerprint_before": last["fingerprint_after"],
        "fingerprint_after": last["fingerprint_after"], "state_digest": last["state_digest"],
        "changes": {"decisions": [did], "approved_by": "x", "reason": "x", "code": CODE,
                    "target_level": "L3", "level_reached": claimed, "evidence_tier": "verified"}})
    next(e for e in led["entries"] if e["id"] == did)["status"] = "done"


class ClosureUsesRealLevelTest(unittest.TestCase):
    def test_forged_close_with_self_reported_l5_is_red_in_verify_and_append_only(self):  # 1
        root = committed_with_decision()
        edit(root, forge_close)
        dn.generate(root)
        code, fails, out = dn.verify(root)
        self.assertNotEqual(code, 0, out)
        self.assertIn("decision_refs_valid", fails, out)
        p = check(root)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)

    def test_hand_added_done_entry_without_any_event_is_red(self):  # 3a
        root = committed_with_decision()
        edit(root, lambda led: led["entries"].append({
            "id": "D-003", "date": "2026-12-18", "title": "NOTES · 能力建设 · 手写",
            "category": "能力建设", "scope": "NOTES", "status": "done", "supersedes": None,
            "decision": "x", "rationale": "x", "evidence": [CODE], "confidence": "high"}))
        code, fails, out = dn.verify(root)
        self.assertIn("decision_refs_valid", fails, out)
        self.assertEqual(check(root).returncode, 1)

    def test_hand_added_l0_entry_with_write_and_close_events_is_red(self):  # 3b
        root = committed_with_decision()

        def mutate(led):
            events = led["history"]["events"]
            last = events[-1]
            for kind, extra in (("decision_write", {"closure": "required"}),
                                ("decision_close", {"level_reached": "L0"})):
                seq = int(events[-1]["seq"]) + 1
                events.append({
                    "id": f"EV-DEC-{seq:03d}", "seq": seq, "ts": "2026-12-18T10:00:00+08:00",
                    "type": kind, "fingerprint_before": last["fingerprint_after"],
                    "fingerprint_after": last["fingerprint_after"],
                    "state_digest": last["state_digest"],
                    "changes": {"decisions": ["D-003"], "approved_by": "x", "reason": "x",
                                "code": CODE, "target_level": "L0", **extra}})
            led["entries"].append({
                "id": "D-003", "date": "2026-12-18", "title": "NOTES · 能力建设 · 假",
                "category": "能力建设", "scope": "NOTES", "status": "done", "supersedes": None,
                "decision": "x", "rationale": "x", "evidence": [CODE], "confidence": "high",
                "target_level": "L0"})
        edit(root, mutate)
        code, fails, out = dn.verify(root)
        self.assertIn("decision_refs_valid", fails, out)
        self.assertEqual(check(root).returncode, 1)

    def test_closure_gap_is_one_shared_function(self):
        import registry_codec
        import ledger_decide
        self.assertIs(ledger_decide.closure_gap, registry_codec.closure_gap)
        self.assertIsNone(registry_codec.closure_gap(3, "verified", 3))
        self.assertIn("低于目标", registry_codec.closure_gap(0, "declared", 3))
        self.assertIsNone(registry_codec.closure_gap(3, None, 3), "verify 只看等级")

    def test_regressed_after_legit_close_is_a_note_not_red(self):
        root = dn.planned_project()
        dn.generate(root)
        decide(root)
        dn.write_sources(root)
        commit(root, "impl")
        p = dn.run(FINISH, "--root", root, "--approved-by", "t", "--close-decisions")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        commit(root, "closed")
        for rel in ("notes/store.py", "tests/unit/test_store.py",
                    f"docs/test_records/{CODE}_TEST_RECORD.md"):
            (root / rel).unlink()
        dn.git(root, "add", "-A")
        g = dn.gov_run(root, "build_capability_model.py", "--root", ".", "--allow-regress")
        self.assertEqual(g.returncode, 0, g.stdout + g.stderr)
        code, fails, out = dn.verify(root)
        self.assertNotIn("decision_refs_valid", fails, out)
        self.assertIn("已结案但", out)


class HistoryWalkTest(unittest.TestCase):
    def test_committing_the_tampering_does_not_launder_it_through_finish(self):  # 2
        root = committed_with_decision()
        edit(root, forge_close)
        commit(root, "forged")
        p = dn.run(FINISH, "--root", root, "--approved-by", "t")
        self.assertNotEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("[FAIL] append-only", p.stdout + p.stderr)

    def test_tamper_in_the_middle_of_history_is_caught_after_later_clean_commits(self):  # 6
        root = committed_with_decision()
        edit(root, lambda led: led["history"]["events"][-1]["changes"].update(target_level="L1"))
        commit(root, "tamper")
        (root / "README.md").write_text("later\n", encoding="utf-8")
        edit(root, lambda led: led.update(last_updated="later"))
        commit(root, "later clean commit")
        p = check(root)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual(check(root, "--base", "HEAD").returncode, 0,
                         "只比 HEAD 与工作树的旧做法看不到中间那次竄改")

    def test_ledger_first_appearing_with_a_forged_decision_is_checked(self):  # 5
        root = dn.tmpdir() / "p"
        dn.init_project(root)
        dn.write_registry(root, dn.CAPS)
        dn.git(root, "init", "-q")
        dn.generate(root)

        def mutate(led):
            led["entries"].append({
                "id": "D-002", "date": "2026-12-18", "title": TITLE, "category": "能力建设",
                "scope": "NOTES", "status": "done", "supersedes": None, "decision": "x",
                "rationale": "x", "evidence": [CODE], "confidence": "high", "target_level": "L3"})
        edit(root, mutate)
        commit(root, "first appearance of the ledger, already forged")
        p = check(root)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertEqual(check(root, "--base", "HEAD").returncode, 1,
                         "起点没有账本时，第一次出现那版也要过检查")

    def test_base_that_predates_the_ledger_is_still_checked(self):
        root = dn.tmpdir() / "q"
        root.mkdir()
        dn.git(root, "init", "-q")
        (root / "README.md").write_text("x\n", encoding="utf-8")
        commit(root, "no ledger yet")
        dn.init_project(root)
        dn.write_registry(root, dn.CAPS)
        dn.generate(root)
        edit(root, lambda led: led["entries"].append({
            "id": "D-002", "date": "x", "title": TITLE, "category": "c", "scope": "NOTES",
            "status": "done", "supersedes": None, "decision": "x", "rationale": "x",
            "evidence": [CODE], "confidence": "high"}))
        commit(root, "ledger appears with a hand-written done entry")
        first = dn.git(root, "rev-list", "--max-parents=0", "HEAD").stdout.split()[0]
        p = check(root, "--base", first)
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)


class LegacyFreezeTest(unittest.TestCase):
    def test_init_freezes_only_d001_and_it_is_green(self):
        root = dn.planned_project()
        data = json.loads((root / "governance" / "LEGACY_DECISIONS.json").read_text("utf-8"))
        self.assertEqual(data["ids"], ["D-001"])
        self.assertEqual(check(root).returncode, 0)

    def test_freeze_list_cannot_change_after_it_is_committed(self):  # D
        root = committed_with_decision()
        path = root / "governance" / "LEGACY_DECISIONS.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["ids"].append("D-003")
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        edit(root, lambda led: led["entries"].append({
            "id": "D-003", "date": "x", "title": TITLE, "category": "c", "scope": "NOTES",
            "status": "done", "supersedes": None, "decision": "x", "rationale": "x",
            "evidence": [CODE], "confidence": "high"}))
        p = check(root, "--base", "HEAD")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("冻结名单", p.stdout)

    def test_existing_ledger_can_be_frozen_once_and_then_passes(self):
        root = dn.tmpdir() / "legacy"
        dn.init_project(root)
        (root / "governance" / "LEGACY_DECISIONS.json").unlink()
        dn.write_registry(root, dn.CAPS)
        dn.git(root, "init", "-q")
        dn.generate(root)
        commit(root, "ledger without freeze list")
        self.assertEqual(check(root).returncode, 1)
        p = dn.run(APPEND_ONLY, "freeze", "--root", root)
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        again = dn.run(APPEND_ONLY, "freeze", "--root", root)
        self.assertEqual(again.returncode, 2)
        commit(root, "freeze legacy decisions")
        self.assertEqual(check(root).returncode, 0, check(root).stdout)

    def test_tool_events_from_bfef193_era_stay_green(self):
        root = dn.planned_project()
        dn.generate(root)
        decide(root)

        def age(led):
            for ev in led["history"]["events"]:
                if ev.get("type") in ("decision_write", "decision_close"):
                    ev["audit_hash"] = "0123456789abcdef"
        edit(root, age)
        dn.generate(root)
        commit(root, "aged events")
        code, fails, out = dn.verify(root)
        self.assertEqual((code, fails), (0, []), out)
        self.assertEqual(check(root).returncode, 0)


class RegularFlowAcrossCommitsTest(unittest.TestCase):
    def test_decide_implement_finish_close_release_over_many_commits(self):
        root = dn.planned_project()
        dn.generate(root)
        self.assertEqual(decide(root).returncode, 0)
        commit(root, "decide")
        dn.write_sources(root)
        commit(root, "implement")
        p = dn.run(FINISH, "--root", root, "--approved-by", "t", "--close-decisions")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        commit(root, "finish and close")
        r = dn.run(DECIDE, "--ledger", lp(root), "--release", "--title", "NOTES · 发版 · 首版",
                   "--rationale", "r", "--evidence", "governance/registry.json",
                   "--approved-by", "t", "--reason", "r")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        dn.generate(root)
        commit(root, "release")
        code, fails, out = dn.verify(root)
        self.assertEqual((code, fails), (0, []), out)
        w = check(root)
        self.assertEqual(w.returncode, 0, w.stdout + w.stderr)
        self.assertEqual(check(root, env={"CI": "true"}).returncode, 0)


if __name__ == "__main__":
    unittest.main()
