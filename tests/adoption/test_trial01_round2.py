"""item 122 第二轮复核：单一写入点、verify 只做账本内一致性、只追加交给 git。

上一版把 audit_hash 放在 agent 写得到的账本里、还散在各写入点，结果 --release 与网关路径写坏、
摘要「有才检」可绕过。这里证明：各写入路径写出的账本 verify 都绿；旧时代事件仍绿；
手改靠 git 范围检查（ledger_append_only）抓。
"""
MODULE_ID = "adoption"
import json
import os
import sys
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


def decide(root, level="L3"):
    return dn.run(DECIDE, "--ledger", lp(root), "--code", CODE, "--title", TITLE,
                  "--rationale", "r", "--approved-by", "t", "--reason", "r",
                  "--target-level", level)


def edit(root, fn):
    led = json.loads(lp(root).read_text(encoding="utf-8"))
    fn(led)
    lp(root).write_text(json.dumps(led, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def committed_with_decision():
    root = dn.planned_project()
    dn.generate(root)
    assert decide(root).returncode == 0
    dn.git(root, "add", "-A")
    dn.git(root, "commit", "-qm", "decision")
    return root


def events(led, kind):
    return [e for e in led["history"]["events"] if e.get("type") == kind]


def append_only(root, *extra, env=None):
    e = {k: v for k, v in os.environ.items() if k not in ("CI", "GITHUB_ACTIONS", "LDD_DOC_BASE")}
    e.update(env or {})
    return dn.run(APPEND_ONLY, "--root", root, *extra, env=e)


class WritePathsStayGreenTest(unittest.TestCase):
    def test_release_decision_leaves_verify_green(self):
        root = dn.planned_project()
        dn.generate(root)
        p = dn.run(DECIDE, "--ledger", lp(root), "--release", "--title",
                   "NOTES · 发版 · 首个版本", "--rationale", "r",
                   "--evidence", "governance/registry.json",
                   "--approved-by", "t", "--reason", "r")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        dn.generate(root)
        code, fails, out = dn.verify(root)
        self.assertEqual((code, fails), (0, []), out)

    def test_gateway_decide_writes_a_write_event_and_verify_is_green(self):
        sys.path.insert(0, str(ROOT / "scripts"))
        import agent_gateway
        root = dn.planned_project()
        dn.generate(root)
        led = dn.ledger(root)
        agent_gateway.dispatch(led, {"action": "decide", "agent": "agent-x", "code": CODE,
                                     "title": TITLE, "rationale": "r",
                                     "approved_by": "human-a", "reason": "规划"})
        lp(root).write_text(json.dumps(led, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        dn.generate(root)
        led2 = dn.ledger(root)
        writes = events(led2, "decision_write")
        self.assertEqual(len(writes), 1, "网关立项也要追加立项事件")
        self.assertEqual(writes[0]["changes"]["code"], CODE)
        code, fails, out = dn.verify(root)
        self.assertEqual((code, fails), (0, []), out)

    def test_events_written_by_previous_tool_versions_stay_green(self):
        """e37c5c8–bfef193 期间的事件带 closure / audit_hash；新 verify 不看摘要、也不判红。"""
        root = dn.planned_project()
        dn.generate(root)
        decide(root)
        dn.run(DECIDE, "--ledger", lp(root), "--release", "--title", "NOTES · 发版 · 旧",
               "--rationale", "r", "--evidence", "governance/registry.json",
               "--approved-by", "t", "--reason", "r")

        def age(led):
            for ev in led["history"]["events"]:
                if ev.get("type") in ("decision_write", "decision_close"):
                    ev["audit_hash"] = "0123456789abcdef"  # 旧工具写的摘要，新代码不再认
                    ev["changes"].pop("release", None)      # 旧发版事件没有 release 标记
        edit(root, age)
        dn.generate(root)
        code, fails, out = dn.verify(root)
        self.assertEqual((code, fails), (0, []), out)


class AppendOnlyTest(unittest.TestCase):
    def test_untouched_ledger_passes(self):
        root = committed_with_decision()
        p = append_only(root, "--base", "HEAD")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_only_changing_write_event_target_level_is_caught(self):
        root = committed_with_decision()

        def mutate(led):
            events(led, "decision_write")[0]["changes"]["target_level"] = "L0"
        edit(root, mutate)  # 不碰 status、不碰条目
        p = append_only(root, "--base", "HEAD")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("改写", p.stdout)

    def test_dropping_closure_and_marking_done_is_caught(self):
        root = committed_with_decision()

        def mutate(led):
            ev = events(led, "decision_write")[0]
            for k in ("closure", "audit_hash", "code", "target_level"):
                ev["changes"].pop(k, None)
                ev.pop(k, None)
            e = next(x for x in led["entries"] if x["id"] == "D-002")
            e.pop("target_level", None)
            e["status"] = "done"
        edit(root, mutate)
        dn.generate(root)
        code, fails, _ = dn.verify(root)
        self.assertEqual(code, 0, "条目与事件改成一致后 verify 看不出来——这正是要靠 git 的原因")
        p = append_only(root, "--base", "HEAD")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)

    def test_marking_done_without_close_event_is_caught(self):
        root = committed_with_decision()
        edit(root, lambda led: next(x for x in led["entries"] if x["id"] == "D-002")
             .update(status="done"))
        p = append_only(root, "--base", "HEAD")
        self.assertEqual(p.returncode, 1, p.stdout + p.stderr)
        self.assertIn("decision_close", p.stdout)

    def test_regular_close_passes(self):
        root = dn.planned_project()
        dn.generate(root)
        decide(root)
        dn.write_sources(root)
        dn.git(root, "add", "-A")
        dn.git(root, "commit", "-qm", "impl")
        p = dn.run(FINISH, "--root", root, "--approved-by", "t", "--close-decisions")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
        self.assertIn("append-only", p.stdout)
        p = append_only(root, "--base", "HEAD")
        self.assertEqual(p.returncode, 0, p.stdout + p.stderr)

    def test_default_walks_git_history_so_no_origin_or_base_is_needed(self):
        """第三轮起：默认沿 git log 逐对比对，不再依赖起点；本机、CI 都一样可用。"""
        root = committed_with_decision()
        local = append_only(root)
        self.assertEqual(local.returncode, 0, local.stdout + local.stderr)
        ci = append_only(root, env={"CI": "true"})
        self.assertEqual(ci.returncode, 0, ci.stdout + ci.stderr)

    def test_finish_stops_on_tampered_ledger_and_says_next_step(self):
        root = committed_with_decision()
        edit(root, lambda led: events(led, "decision_write")[0]["changes"]
             .update(target_level="L0"))
        p = dn.run(FINISH, "--root", root, "--approved-by", "t")
        out = p.stdout + p.stderr
        self.assertNotEqual(p.returncode, 0, out)
        self.assertIn("append-only", out)
        self.assertIn("下一步", out)


if __name__ == "__main__":
    unittest.main()
