"""多 Agent 接入网关：默认拒绝、最小权限、CAS、租约、批准门与审计的负向证明。"""
from __future__ import annotations
MODULE_ID = "meta"

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path

from _base import ROOT, run_verify, sample_project
from ledger_io import (board_synced, current_fingerprint, load_ledger,
                       registry_sha)

sys.path.insert(0, str(ROOT / "scripts"))
from agent_gateway import (ACTIONS, ROLE_POLICIES, check_definitions,  # noqa: E402
                           evaluate, register, request, status)
from upgrade import apply as upgrade_apply  # noqa: E402
from board_path import resolve as board_resolve  # noqa: E402

GATEWAY = ROOT / "scripts" / "agent_gateway.py"
CODE = "DEMO.API.QUERY.01"


@contextmanager
def governed_copy():
    """升级过的临时项目：access 登记已建立，但没有注册任何 Agent。"""
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        dst = tmp / "projects" / "sample-project"
        shutil.copytree(sample_project(), dst, ignore=shutil.ignore_patterns("__pycache__"))
        upgrade_apply(dst, "张三")
        yield tmp, dst


def tree_hash(root: Path) -> dict[str, str]:
    # .ledger-write.lock 是瞬态互斥锁，不属于项目状态，哈希比对时忽略
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts
            and p.name != ".ledger-write.lock"}


def ns(**kw) -> argparse.Namespace:
    base = dict(agent="ci-agent", action="claim", code=CODE,
                expect_fingerprint="", expect_registry_sha="", expect_revision=None,
                approved_by="", reason="", title="", rationale="", candidate="",
                insight="", action_text="", superseded_by="", apply=False)
    base.update(kw)
    return argparse.Namespace(**base)


def base_req(target: Path, **kw) -> dict:
    d = load_ledger(target / "governance")
    r = dict(agent="ci-agent", action="claim", code=CODE,
             expect_fingerprint=current_fingerprint(d),
             expect_registry_sha=registry_sha(target / "governance"),
             expect_revision=None, approved_by="", reason="", apply=False)
    r.update(kw)
    return r


class GatewayTest(unittest.TestCase):

    # ---------- 定义 ----------
    def test_definitions_selfcheck(self):
        self.assertEqual(check_definitions(), [])
        self.assertEqual(set(ROLE_POLICIES), {"reader", "writer", "releaser"})
        self.assertNotIn("route", ACTIONS, "专家路由动作已随专家组剔除")
        for a in ("decide", "lesson-confirm", "freeze", "claim"):
            self.assertEqual(ACTIONS[a]["kind"], "ledger-write")

    def test_writer_can_create_goal_but_only_with_human(self):
        """修缺口：目标创建/批准/驳回必须可达，但 agent 不得自批准。

        原缺口是三个动作只在 ACTIONS 里定义、没有任何角色持有，导致账本
        goals.items 永远写不进去。补授权后仍需过 human_approval——执行手
        与人批准是两件事，不能因为可达就放开方向锁。
        """
        for a in ("goal-create", "goal-approve", "goal-reject"):
            self.assertIn(a, ROLE_POLICIES["writer"])
            self.assertTrue(ACTIONS[a]["approval"], f"{a} 必须人批准")

        with governed_copy() as (tmp, target):
            from ledger_io import write_ledger
            d = load_ledger(target / "governance")
            register(d, "goal-agent", "writer", "张三")
            write_ledger(target / "governance", d)

            d = load_ledger(target / "governance")
            req = base_req(target, agent="goal-agent",
                           action="goal-create", goal_id="G-TEST.01",
                           title="测试目标",
                           criteria=[{"id": "c1", "metric": "queue_empty"}],
                           max_loops=3)
            # 没人批准 → deny，且明确点名 human_approval
            denied = evaluate(d, req, None, registry_sha(target / "governance"))
            self.assertEqual(denied["decision"], "deny")
            self.assertIn("human_approval", denied["denied_by"])

            # agent 自批准 → 一样 deny
            selfie = dict(req, approved_by="goal-agent")
            self.assertEqual(
                evaluate(d, selfie, None, registry_sha(target / "governance"))["decision"],
                "deny")

            # 人批准 → 放行（role_policy 不再挡路）
            allowed = evaluate(d, dict(req, approved_by="张三"), None,
                               registry_sha(target / "governance"))
            self.assertEqual(allowed["decision"], "allow")
            self.assertNotIn("role_policy", allowed.get("denied_by", []))

    def test_three_roles_are_least_privilege(self):
        """reader 只读；writer 不碰发版/冻结/升级；releaser 不碰账本写入。"""
        self.assertEqual(ROLE_POLICIES["reader"], ["status", "verify"])
        for a in ("claim", "decide", "code", "freeze", "decide-release", "upgrade-plan"):
            self.assertNotIn(a, ROLE_POLICIES["reader"], f"reader 不得持有 {a}")
        for a in ("freeze", "unfreeze", "archive", "decide-release", "upgrade-plan"):
            self.assertNotIn(a, ROLE_POLICIES["writer"], f"writer 不得持有 {a}")
        for a in ("decide", "claim", "release", "code", "lesson-confirm", "goal-advance"):
            self.assertNotIn(a, ROLE_POLICIES["releaser"], f"releaser 不得持有 {a}")

        with governed_copy() as (tmp, target):
            gov = target / "governance"
            d = load_ledger(gov)
            register(d, "ro-agent", "reader", "张三")
            register(d, "rw-agent", "writer", "张三")
            register(d, "rel-agent", "releaser", "张三")
            from ledger_io import write_ledger
            write_ledger(gov, d)
            d = load_ledger(gov)
            digest = registry_sha(gov)
            cases = [("ro-agent", "claim", "role_policy"),
                     ("ro-agent", "decide", "role_policy"),
                     ("rw-agent", "freeze", "role_policy"),
                     ("rw-agent", "decide-release", "role_policy"),
                     ("rel-agent", "claim", "role_policy"),
                     ("rel-agent", "decide", "role_policy")]
            for agent, action, gate in cases:
                res = evaluate(d, base_req(target, agent=agent, action=action,
                                           code=CODE if action == "claim" else ""),
                               None, digest)
                self.assertEqual(res["decision"], "deny", f"{agent}/{action}")
                self.assertIn(gate, res["denied_by"], f"{agent}/{action}")
            # 只读与发版动作在各自角色内可达
            for agent, action in (("ro-agent", "status"), ("ro-agent", "verify"),
                                  ("rel-agent", "upgrade-plan")):
                res = evaluate(d, base_req(target, agent=agent, action=action, code=""),
                               None, digest)
                self.assertNotIn("role_policy", res.get("denied_by", []), f"{agent}/{action}")

    # ---------- 默认拒绝 ----------
    def test_default_deny_without_access(self):
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td)
            dst = tmp / "projects" / "sample-project"
            shutil.copytree(sample_project(), dst, ignore=shutil.ignore_patterns("__pycache__"))
            d = load_ledger(dst / "governance")
            res = evaluate(d, base_req(dst), None, registry_sha(dst / "governance"))
            self.assertEqual(res["decision"], "deny")
            self.assertIn("access_registry", res["denied_by"])
            self.assertIn("agent_identity", res["denied_by"])
            self.assertIn("upgrade.py", " ".join(c["fix"] for c in res["checks"]))

    def test_register_requires_human_and_no_self_approval(self):
        with governed_copy() as (tmp, target):
            d = load_ledger(target / "governance")
            with self.assertRaises(ValueError):
                register(d, "ci-agent", "writer", "")
            with self.assertRaises(ValueError):
                register(d, "ci-agent", "writer", "ci-agent")
            with self.assertRaises(ValueError):
                register(d, "ci-agent", "unknown-role", "张三")
            self.assertEqual(d["access"]["agents"], [])

    def test_register_writes_audit_and_keeps_board_synced(self):
        with governed_copy() as (tmp, target):
            gov = target / "governance"
            d = load_ledger(gov)
            item = register(d, "ci-agent", "writer", "张三", ["DEMO.API."])
            from ledger_io import write_ledger
            write_ledger(gov, d)
            d2 = load_ledger(gov)
            self.assertEqual(item["approved_by"], "张三")
            self.assertEqual(d2["access"]["revision"], 1)
            self.assertEqual(len(d2["access"]["audit"]), 1)
            self.assertEqual(d2["access"]["audit"][0]["action"], "register")
            self.assertTrue(board_synced(gov, d2))
            r = run_verify(tmp, gov / "DECISION_LEDGER.json", gov / "registry.json",
                           board_resolve(gov))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_unregistered_and_unauthorized_denied(self):
        """G1 探针：身份、角色、scopes 三道门互不替代。"""
        with governed_copy() as (tmp, target):
            gov = target / "governance"
            d = load_ledger(gov)
            register(d, "ci-agent", "writer", "张三", ["DEMO.API."])
            from ledger_io import write_ledger
            write_ledger(gov, d)
            d = load_ledger(gov)
            digest = registry_sha(gov)
            unknown = evaluate(d, base_req(target, agent="rogue"), None, digest)
            self.assertEqual(unknown["decision"], "deny")
            self.assertIn("agent_identity", unknown["denied_by"])

            wrong_role = evaluate(d, base_req(target, action="archive"), None, digest)
            self.assertIn("role_policy", wrong_role["denied_by"])

            out_scope = evaluate(d, base_req(target, action="code",
                                             code="DEMO.CORE.PRICE.02"), None, digest)
            self.assertIn("scope_policy", out_scope["denied_by"])

    def test_cas_required_and_mismatch(self):
        with governed_copy() as (tmp, target):
            gov = target / "governance"
            d = load_ledger(gov)
            register(d, "ci-agent", "writer", "张三")
            from ledger_io import write_ledger
            write_ledger(gov, d)
            d = load_ledger(gov)
            digest = registry_sha(gov)
            no_fp = evaluate(d, base_req(target, expect_fingerprint=""), None, digest)
            self.assertIn("cas_fingerprint", no_fp["denied_by"])
            stale = evaluate(d, base_req(target, expect_fingerprint="deadbeef"), None, digest)
            self.assertIn("cas_fingerprint", stale["denied_by"])

    def test_registry_cas_detects_concurrent_edit(self):
        """F7 探针：手写清单改过即拒绝，但只检测不合并。"""
        with governed_copy() as (tmp, target):
            gov = target / "governance"
            d = load_ledger(gov)
            register(d, "ci-agent", "writer", "张三")
            from ledger_io import write_ledger
            write_ledger(gov, d)
            d = load_ledger(gov)
            no_sha = evaluate(d, base_req(target, action="code",
                                          expect_registry_sha=""), None, registry_sha(gov))
            self.assertIn("registry_cas", no_sha["denied_by"])
            stale = evaluate(d, base_req(target, action="code",
                                         expect_registry_sha="0" * 64), None, registry_sha(gov))
            self.assertIn("registry_cas", stale["denied_by"])

    def test_self_approval_and_self_register_denied(self):
        """G3 探针：权限授予者不能是被授权者。"""
        with governed_copy() as (tmp, target):
            gov = target / "governance"
            d = load_ledger(gov)
            register(d, "ci-agent", "releaser", "张三")
            from ledger_io import write_ledger
            write_ledger(gov, d)
            d = load_ledger(gov)
            self_approval = evaluate(
                d, base_req(target, action="unfreeze", code="",
                            approved_by="ci-agent"), None, registry_sha(gov))
            self.assertIn("human_approval", self_approval["denied_by"])
            no_approval = evaluate(
                d, base_req(target, action="archive", code=""), None, registry_sha(gov))
            self.assertIn("human_approval", no_approval["denied_by"])

    # ---------- 写入与审计 ----------
    def test_dry_run_does_not_write(self):
        with governed_copy() as (tmp, target):
            gov = target / "governance"
            d = load_ledger(gov)
            register(d, "ci-agent", "writer", "张三")
            from ledger_io import write_ledger
            write_ledger(gov, d)
            before = tree_hash(target)
            res = request(target, ns(**base_req(target)))
            self.assertEqual(res["decision"], "allow")
            self.assertFalse(res["applied"])
            self.assertEqual(tree_hash(target), before)

    def test_apply_writes_claim_audit_and_keeps_invariants(self):
        with governed_copy() as (tmp, target):
            gov = target / "governance"
            d = load_ledger(gov)
            register(d, "ci-agent", "writer", "张三")
            from ledger_io import write_ledger
            write_ledger(gov, d)
            res = request(target, ns(**{**base_req(target), "apply": True}))
            self.assertEqual(res["decision"], "allow", res)
            self.assertTrue(res["applied"])
            self.assertEqual(res["audit"]["outcome"], "applied")
            d2 = load_ledger(gov)
            self.assertTrue(any(c.get("code") == CODE
                                for c in d2["execution"]["claims"]))
            self.assertEqual(d2["access"]["revision"], 2)  # register + claim
            self.assertTrue(board_synced(gov, d2))
            r = run_verify(tmp, gov / "DECISION_LEDGER.json", gov / "registry.json",
                           board_resolve(gov))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_lease_blocks_concurrent_agent(self):
        """G2 探针：同编码租约在 TTL 内只属于先登记的 Agent。"""
        with governed_copy() as (tmp, target):
            gov = target / "governance"
            d = load_ledger(gov)
            register(d, "ci-agent", "writer", "张三")
            register(d, "ci-agent-2", "writer", "张三")
            from ledger_io import write_ledger
            write_ledger(gov, d)
            first = request(target, ns(**{**base_req(target), "apply": True}))
            self.assertTrue(first["applied"])
            second = request(target, ns(**base_req(target, agent="ci-agent-2")))
            self.assertEqual(second["decision"], "deny")
            self.assertIn("lease_free", second["denied_by"])

    def test_revision_detects_intervening_write(self):
        with governed_copy() as (tmp, target):
            gov = target / "governance"
            d = load_ledger(gov)
            register(d, "ci-agent", "writer", "张三")
            from ledger_io import write_ledger
            write_ledger(gov, d)
            res = evaluate(load_ledger(gov), base_req(target, expect_revision=99),
                           None, registry_sha(gov))
            self.assertIn("revision", res["denied_by"])

    def test_dispatch_rejects_invalid_lesson_candidate(self):
        """网关调用既有纯函数，不复制业务逻辑：非法候选必须被拒绝且不写盘。"""
        with governed_copy() as (tmp, target):
            gov = target / "governance"
            d = load_ledger(gov)
            register(d, "ci-agent", "writer", "张三")
            from ledger_io import write_ledger
            write_ledger(gov, d)
            before = tree_hash(target)
            res = request(target, ns(**{**base_req(
                target, action="lesson-confirm", code="", candidate="LC-NOPE",
                title="x", insight="y", action_text="z",
                approved_by="张三"), "apply": True}))
            self.assertEqual(res["decision"], "deny")
            self.assertIn("dispatch_rejected", res["denied_by"])
            self.assertEqual(tree_hash(target), before)

    def test_policy_point_boundary_is_declared(self):
        """G4 探针：网关是策略执行点，不冒充 OS 沙箱；编码动作只签许可。"""
        import agent_gateway
        self.assertEqual(ACTIONS["code"]["kind"], "permit-only")
        self.assertIn("不是操作系统沙箱", agent_gateway.__doc__)
        self.assertIn("策略执行点", agent_gateway.__doc__)

    # ---------- CLI ----------
    def test_cli_status_json_is_leak_free(self):
        with governed_copy() as (tmp, target):
            p = subprocess.run([sys.executable, str(GATEWAY), "--target", str(target),
                                "status", "--json"], capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            d = json.loads(p.stdout)
            self.assertEqual(d["access_schema"], "access/1")
            self.assertTrue(d["registry_sha256"])
            self.assertNotIn("/Users/", p.stdout)
            self.assertNotIn(str(ROOT), p.stdout)

    def test_cli_request_denies_unknown_agent(self):
        with governed_copy() as (tmp, target):
            p = subprocess.run([sys.executable, str(GATEWAY), "--target", str(target),
                                "request", "--agent", "rogue", "--action", "claim",
                                "--code", CODE, "--json"],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn("agent_identity", p.stdout)


class ReleaseDecisionTest(unittest.TestCase):
    """发版型决策走上正规通道（v2.30.0 新增）。

    为什么要有这条路径：既有 13 条发版决策历史上**全部是手工写进账本的**
    （git diff 里就是 ``+ "id": "D-014"``），绕过了网关的单写者 + CAS +
    人批准 + 审计链。这组用例锁死：发版决策也必须走网关，且语义与能力型
    决策不同（scope=METHOD、不绑 next_queue 能力码、落地即 done）。
    """

    def test_release_decision_is_registered_action(self):
        self.assertIn("decide-release", ACTIONS)
        self.assertEqual(ACTIONS["decide-release"]["kind"], "ledger-write")
        self.assertEqual(ACTIONS["decide-release"]["guard"], "decide")
        self.assertFalse(ACTIONS["decide-release"]["code"],
                         "发版决策不绑能力码")
        self.assertIn("decide-release", ROLE_POLICIES["releaser"])
        self.assertNotIn("decide-release", ROLE_POLICIES["writer"])

    def test_definitions_selfcheck_passes(self):
        self.assertEqual(check_definitions(), [])

    def test_release_decision_writes_done_and_scope_method(self):
        from ledger_decide import decide_release
        ledger = {"entries": []}
        entry = decide_release(
            ledger, "LEDGER · 发版 v2.30.0 · 测试", "为什么",
            ["feedback/DELIVERY-2.30.0.md", "docs/37-x.md"])
        self.assertEqual(entry["status"], "done")
        self.assertEqual(entry["scope"], "METHOD")
        self.assertEqual(entry["category"], "发版")
        self.assertEqual(entry["id"], "D-001")
        self.assertEqual(len(ledger["entries"]), 1)

    def test_release_decision_requires_evidence(self):
        """没有依据的发版决策必须拒绝——护栏 decision_refs_valid 不许悬空。"""
        from ledger_decide import decide_release
        ledger = {"entries": []}
        with self.assertRaises(ValueError):
            decide_release(ledger, "LEDGER · 发版 v2.30.0 · 测试", "为什么", [])
        self.assertEqual(ledger["entries"], [], "被拒时账本不变")

    def test_release_decision_requires_title_and_rationale(self):
        from ledger_decide import decide_release
        ledger = {"entries": []}
        for title, rationale in (("", "r"), ("t", "")):
            with self.assertRaises(ValueError):
                decide_release(ledger, title, rationale, ["a.md"])
        self.assertEqual(ledger["entries"], [])

    def test_decision_title_must_be_three_part(self):
        """决策标题必须是三段式「项目短名 · 类型 · 简述」。

        这是 ledger-driven-dev / julia-dev-squad 两仓的既有契约
        （``test_system_board`` 遍历账本逐条断言）。此前只靠「人工写时记得」
        保证——写错没有任何写入路径拦下。
        2026-12-01 实测踩到：发版决策少了「LEDGER · 」前缀 → 决策已写进
        账本却不合规 → 产证红。

        判据是**跟随本仓既有约定**：账本里已有条目全是三段式 → 新条目必须
        三段式；不是 → 不强加（sample-project 的标题就不是三段式，一刀切会把它
        整个拒掉——实测踩到）。
        """
        from ledger_decide import decide_release
        three_part_repo = {"entries": [{"id": "D-001",
                                        "title": "LEDGER · 发版 v2.29.0 · 旧版"}]}
        bad = [
            "发版 v2.30.0：只有一段",
            "LEDGER · 只有两段",
            " · 发版 · 简述",          # 首段空
            "LEDGER ·  · 简述",        # 中段空
            "LEDGER · 发版 ·  ",       # 末段空
        ]
        for title in bad:
            with self.assertRaises(ValueError, msg=f"标题应被拒：{title!r}"):
                decide_release(three_part_repo, title, "r", ["a.md"])
        self.assertEqual(len(three_part_repo["entries"]), 1, "被拒时账本不变")
        good = "LEDGER · 发版 v2.30.0 · 派生物同代纪律"
        entry = decide_release(three_part_repo, good, "r", ["a.md"])
        self.assertEqual(entry["title"], good)

    def test_title_contract_only_applies_to_three_part_repos(self):
        """不遵守三段式的仓（如 sample-project）不该被一刀切拒。"""
        from ledger_decide import decide_release
        plain_repo = {"entries": [{"id": "D-001", "title": "订单领域纳入 L5 生产闭环"}]}
        entry = decide_release(plain_repo, "定价服务暂不补单测", "r", ["a.md"])
        self.assertEqual(entry["title"], "定价服务暂不补单测")

    def test_capability_decision_also_checks_title(self):
        """能力型决策走同一套标题契约（且同样只对三段式仓生效）。"""
        from ledger_decide import decide
        ledger = {"capability_model": {"next_queue": [
            {"code": CODE, "action": "做点啥", "project": "P", "docs": {}}]},
            "entries": [{"id": "D-001", "title": "LEDGER · 能力建设 · 旧"}]}
        with self.assertRaises(ValueError):
            decide(ledger, CODE, "只有一段标题", "r")
        entry = decide(ledger, CODE, "LEDGER · 能力建设 · 做点啥", "r")
        self.assertEqual(entry["status"], "proposed")

    def test_release_decision_rejects_unknown_supersedes(self):
        from ledger_decide import decide_release
        ledger = {"entries": []}
        with self.assertRaises(ValueError):
            decide_release(ledger, "t", "r", ["a.md"], supersedes="D-999")

    def test_release_decision_backfills_supersede_chain(self):
        """supersede 链必须双向一致（护栏 supersede_chain_consistent）。"""
        from ledger_decide import decide_release
        ledger = {"entries": [{"id": "D-001", "title": "旧", "status": "done",
                                "supersedes": None}]}
        entry = decide_release(ledger, "LEDGER · 发版 v2.30.0 · 测试", "r", ["a.md"],
                           supersedes="D-001")
        self.assertEqual(entry["supersedes"], "D-001")
        self.assertEqual(ledger["entries"][0]["superseded_by"], entry["id"])

    def test_release_decision_needs_no_next_queue_capability(self):
        """发版决策的对象是方法论版本，不是能力点——不要求它在 next_queue。"""
        from ledger_decide import decide_release
        ledger = {"capability_model": {"next_queue": []}, "entries": []}
        entry = decide_release(ledger, "LEDGER · 发版 v2.30.0 · 测试", "r", ["a.md"])
        self.assertEqual(entry["status"], "done")

    def test_empty_strings_fall_back_to_defaults(self):
        """空串必须回落默认值——不能产出 category="" 的决策条目。

        2026-12-01 实测踩到：网关 CLI 的 --category/--confidence 默认就是空串，
        ``req.get("category", "发版")`` 拿到 "" 而**覆盖**掉函数默认值 →
        账本里出现一条 category="" / confidence="" 的发版决策。
        """
        from ledger_decide import decide_release
        ledger = {"entries": []}
        entry = decide_release(ledger, "LEDGER · 发版 v2.30.0 · 测试", "r",
                               ["a.md"], category="", scope="", confidence="")
        self.assertEqual(entry["category"], "发版")
        self.assertEqual(entry["scope"], "METHOD")
        self.assertEqual(entry["confidence"], "high")

    def test_gateway_denies_release_decision_without_identity(self):
        """没登记身份 → 拒绝（与其它动作同纪律）。"""
        with governed_copy() as (tmp, target):
            p = subprocess.run([sys.executable, str(GATEWAY), "--target", str(target),
                                "request", "--agent", "rogue",
                                "--action", "decide-release",
                                "--title", "LEDGER · 发版 v2.30.0 · 测试", "--rationale", "r",
                                "--evidence", "a.md", "--json"],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn("agent_identity", p.stdout)

    def test_gateway_release_decision_writes_with_cas(self):
        """登记 + CAS + 批准 → 决策真的写进账本，且看板同步。"""
        with governed_copy() as (tmp, target):
            gov = target / "governance"
            reg = subprocess.run([sys.executable, str(GATEWAY), "--target", str(target),
                                  "register", "--agent", "steward", "--role",
                                  "releaser", "--approved-by", "张三",
                                  "--scope", "METHOD", "--apply", "--json"],
                                 capture_output=True, text=True)
            self.assertEqual(reg.returncode, 0, reg.stderr)
            ledger = load_ledger(gov)
            fp = current_fingerprint(ledger)
            p = subprocess.run([sys.executable, str(GATEWAY), "--target", str(target),
                                "request", "--agent", "steward",
                                "--action", "decide-release",
                                "--expect-fingerprint", fp,
                                "--title", "LEDGER · 发版 v2.30.0 · 测试",
                                "--rationale", "为什么",
                                "--evidence", "feedback/DELIVERY-2.30.0.md",
                                "--apply", "--json"],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            out = json.loads(p.stdout)
            self.assertEqual(out["decision"], "allow")
            after = load_ledger(gov)
            entries = after.get("entries") or []
            self.assertTrue(entries, "决策应已写进账本")
            self.assertEqual(entries[-1]["status"], "done")
            self.assertEqual(entries[-1]["scope"], "METHOD")
            self.assertEqual(entries[-1]["category"], "发版")
            self.assertEqual(entries[-1]["confidence"], "high")
            self.assertTrue(board_synced(gov, after),
                            "看板 EMBED 必须与账本同步")


if __name__ == "__main__":
    unittest.main()
