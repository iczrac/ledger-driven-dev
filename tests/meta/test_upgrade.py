"""升级与迁移：只读计划、人批准、备份/回滚、复验与证据重绑的负向证明。

所有用例都在临时副本上跑，绝不修改 projects/sample-project 的真实账本。
"""
from __future__ import annotations
MODULE_ID = "meta"

import copy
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
from ledger_io import current_fingerprint, load_ledger, write_ledger

sys.path.insert(0, str(ROOT / "scripts"))
from upgrade import (METHOD_VERSION, POST_UPGRADE, PRE_UPGRADE, TOOLING, _version_tuple,  # noqa: E402
                     apply, check_definitions, plan, rollback, verify)
from board_path import resolve as board_resolve  # noqa: E402

UPGRADE = ROOT / "scripts" / "upgrade.py"
POLICY = {"schema": "projection-policy/1", "test_results": "opt-out",
          "reason": "消费方刻意不投影节点测试结果", "approved_by": "iczrac"}


@contextmanager
def project_copy():
    with tempfile.TemporaryDirectory() as td:
        tmp = Path(td)
        dst = tmp / "projects" / "sample-project"
        shutil.copytree(sample_project(), dst, ignore=shutil.ignore_patterns("__pycache__"))
        yield tmp, dst


def tree_hash(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*"))
            if p.is_file() and "__pycache__" not in p.parts}


def ledger_of(target: Path) -> dict:
    return load_ledger(target / "governance")


class UpgradeTest(unittest.TestCase):

    # ---------- 定义与计划 ----------
    def test_two_digit_minor_is_semver_not_string(self):
        """2.10.0 必须大于 2.9.0，否则旧账本会被误判为「来自未来」。"""
        self.assertGreater(_version_tuple("2.10.0"), _version_tuple("2.9.0"))
        self.assertGreaterEqual(_version_tuple(METHOD_VERSION), (2, 10, 0),
                                "当前方法版本不得退回 2.10.0 之前")

    def test_definitions_selfcheck(self):
        self.assertEqual(check_definitions(), [])
        self.assertEqual(plan.__name__, "plan")
        self.assertEqual(len(POST_UPGRADE), 17)
        self.assertEqual(len(TOOLING), 9)
        self.assertEqual(TOOLING["governance/vendor/d3.v7.min.js"],
                         "templates/vendor/d3.v7.min.js")
        self.assertEqual(TOOLING["governance/goal_window.py"],
                         "templates/goal_window.py")
        self.assertEqual(len(PRE_UPGRADE), 1)
        self.assertIn("ledger_feedback.py export", PRE_UPGRADE[0])
        self.assertIn("ledger_feedback.py export", POST_UPGRADE[-1])

    def test_plan_is_read_only_deterministic_and_leak_free(self):
        with project_copy() as (tmp, target):
            before = tree_hash(target)
            a = plan(target)
            b = plan(target)
            self.assertEqual(tree_hash(target), before)
            self.assertEqual(a, b)
            self.assertEqual(a["schema"], "upgrade-plan/1")
            self.assertEqual(a["from_method"], "pre-1.0.0")
            self.assertEqual(a["to_method"], METHOD_VERSION)
            self.assertFalse(a["noop"])
            self.assertTrue(a["approval_required"])
            self.assertNotIn("/Users/", json.dumps(a, ensure_ascii=False))
            self.assertNotIn(str(ROOT), json.dumps(a, ensure_ascii=False))

    def test_plan_detects_tool_drift(self):
        """U1 探针：已交付项目的工具副本漂移必须被 plan 发现。"""
        with project_copy() as (tmp, target):
            tool = target / "governance" / "verify_ledger.py"
            tool.write_text(tool.read_text(encoding="utf-8") + "\n# local patch\n",
                            encoding="utf-8")
            p = plan(target)
            row = next(r for r in p["tools"] if r["path"] == "governance/verify_ledger.py")
            self.assertEqual(row["state"], "drifted")
            self.assertIn("M3-tool-sync", [m["id"] for m in p["migrations"]])
            self.assertEqual(p["risk"], "medium")

    def test_unsupported_version_and_frozen_block(self):
        with project_copy() as (tmp, target):
            gov = target / "governance"
            d = ledger_of(target)
            d["ledger_version"] = "2.0"
            (gov / "DECISION_LEDGER.json").write_text(json.dumps(d, ensure_ascii=False))
            p = plan(target)
            self.assertIn("unsupported_ledger_version", [b["id"] for b in p["blocks"]])
            with self.assertRaises(ValueError):
                apply(target, "张三", p=p)

            d["ledger_version"] = "1.0"
            d["lifecycle"] = {"state": "frozen", "approved_by": "张三"}
            (gov / "DECISION_LEDGER.json").write_text(json.dumps(d, ensure_ascii=False))
            self.assertIn("lifecycle_not_writable",
                          [b["id"] for b in plan(target)["blocks"]])

    # ---------- 应用 ----------
    def test_apply_requires_human_approval(self):
        with project_copy() as (tmp, target):
            before = tree_hash(target)
            with self.assertRaises(ValueError):
                apply(target, "")
            self.assertEqual(tree_hash(target), before)

    def test_apply_is_approved_backed_up_and_verifiable(self):
        """T2 探针：兼容版本的升级有完整闭环，且 24 条不变量仍全绿。"""
        with project_copy() as (tmp, target):
            fp_before = current_fingerprint(ledger_of(target))
            n_events = len(ledger_of(target)["history"]["events"])
            res = apply(target, "张三")
            self.assertFalse(res["noop"])
            self.assertEqual(res["approved_by"], "张三")
            d = ledger_of(target)
            meta = d["governance_meta"]
            self.assertEqual(meta["method_version"], METHOD_VERSION)
            self.assertEqual(meta["upgraded_from"], "pre-1.0.0")
            self.assertEqual(meta["upgrade_log"][-1]["approved_by"], "张三")
            self.assertEqual(d["access"]["schema"], "access/1")
            self.assertEqual(d["access"]["agents"], [])
            self.assertEqual(current_fingerprint(d), fp_before)
            self.assertEqual(len(d["history"]["events"]), n_events)

            bdir = target / ".ledger-upgrade" / "backups" / res["backup"]
            manifest = json.loads((bdir / "manifest.json").read_text(encoding="utf-8"))
            self.assertTrue(manifest["files"])
            for item in manifest["files"]:
                self.assertFalse(Path(item["path"]).is_absolute())
                self.assertNotIn("..", Path(item["path"]).parts)
                self.assertTrue((bdir / item["path"]).is_file())

            v = verify(target)
            self.assertEqual(v["overall"], "pass")
            self.assertTrue(v["upgrade_complete"])
            gov = target / "governance"
            r = run_verify(tmp, gov / "DECISION_LEDGER.json", gov / "registry.json",
                           board_resolve(gov))
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_apply_is_idempotent(self):
        with project_copy() as (tmp, target):
            first = apply(target, "张三")
            before = tree_hash(target)
            backups_after_first = {p.name for p in
                                   (target / ".ledger-upgrade" / "backups").iterdir()}
            second = apply(target, "张三")
            self.assertTrue(second["noop"])
            self.assertEqual(tree_hash(target), before)
            self.assertEqual(len(ledger_of(target)["governance_meta"]["upgrade_log"]), 1)
            backups = list((target / ".ledger-upgrade" / "backups").iterdir())
            # M6 骨架归一可能另存一份 board-*.html；关键是第二次 apply 不再新增备份。
            self.assertEqual({p.name for p in backups}, backups_after_first)
            self.assertIn(first["backup"], backups_after_first)

    def test_verify_flags_stale_evidence(self):
        """U2 探针：升级后改了测试源码，verify 必须拒绝宣布完成。"""
        with project_copy() as (tmp, target):
            apply(target, "张三")
            test_file = target / "tests" / "unit" / "test_order.py"
            test_file.write_text(test_file.read_text(encoding="utf-8")
                                 + "\n# changed after upgrade\n", encoding="utf-8")
            v = verify(target)
            ev = next(c for c in v["checks"] if c["id"] == "evidence_rebaseline")
            self.assertEqual(ev["status"], "warn")
            self.assertIn("run_tests.py", ev["fix"])
            self.assertFalse(v["upgrade_complete"])
            self.assertEqual(v["overall"], "pass")  # warn 不是 block，但仍不能宣布完成

    # ---------- 回滚 ----------
    def test_rollback_restores_state_and_writes_receipt(self):
        with project_copy() as (tmp, target):
            gov = target / "governance"
            original = (gov / "DECISION_LEDGER.json").read_bytes()
            res = apply(target, "张三")
            self.assertNotEqual((gov / "DECISION_LEDGER.json").read_bytes(), original)
            out = rollback(target, res["backup"], "李四")
            self.assertEqual(out["approved_by"], "李四")
            self.assertEqual((gov / "DECISION_LEDGER.json").read_bytes(), original)
            receipt = json.loads((target / ".ledger-upgrade" / "backups" / res["backup"]
                                  / "rollback-receipt.json").read_text(encoding="utf-8"))
            self.assertEqual(receipt["approved_by"], "李四")
            self.assertNotIn("/Users/", json.dumps(receipt, ensure_ascii=False))
            with self.assertRaises(ValueError):
                rollback(target, "not-a-backup-id", "李四")
            with self.assertRaises(ValueError):
                rollback(target, res["backup"], "")

    # ---------- CLI ----------
    def test_cli_plan_json_is_deterministic_and_leak_free(self):
        with project_copy() as (tmp, target):
            cmd = [sys.executable, str(UPGRADE), "--target", str(target),
                   "plan", "--json"]
            a = subprocess.run(cmd, capture_output=True, text=True)
            b = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(a.returncode, 0, a.stderr)
            self.assertEqual(a.stdout, b.stdout)
            self.assertNotIn("/Users/", a.stdout)
            self.assertNotIn(str(ROOT), a.stdout)
            self.assertEqual(json.loads(a.stdout)["schema"], "upgrade-plan/1")

    def test_cli_apply_without_approval_is_rejected(self):
        with project_copy() as (tmp, target):
            p = subprocess.run([sys.executable, str(UPGRADE), "--target", str(target),
                                "apply", "--json"], capture_output=True, text=True)
            self.assertEqual(p.returncode, 1)
            self.assertIn("approved-by", p.stderr)


class UpgradeV130Test(unittest.TestCase):
    """v1.3.0：无实测报告的项目不得让 M8 永久 pending。"""

    def test_plan_converges_without_test_report(self):
        with project_copy() as (tmp, target):
            gov = target / "governance"
            report = gov / "test_report.json"
            if report.is_file():
                report.unlink()
            d = ledger_of(target)
            d.pop("test_results", None)
            write_ledger(gov, d)
            apply(target, "张三")
            second = plan(target)
            self.assertTrue(second["noop"], second["migrations"])
            self.assertNotIn("M8-work-panel",
                             [m["id"] for m in second["migrations"]])
            v = verify(target)
            self.assertEqual(v["summary"]["na"], 1)
            self.assertTrue(v["upgrade_complete"])

    def test_plan_reports_ontology_rebind_need(self):
        """plan 必须把「本体摘要要重绑」说出来——noop 不等于什么都不用做。

        apply 在 plan.noop=true 时仍可能只碰 ``governance_meta.ontology_digest``
        一个字段（本体摘要重绑定）。如果 plan 不报这件事，调用方（rebuild_all
        S2）只看 noop 就跳过 apply → 重绑定永远不发生 → S1 的
        ``ledger_digest_match`` 永久判红。

        2026-12-01 实测踩到：plan.noop=true → S2 skipped → 摘要没回写 →
        S1 needs_run → 全链 exit=2。
        """
        p = plan(ROOT)
        self.assertIn("ontology_rebind_needed", p,
                      "plan 必须报告本体摘要重绑需求")
        self.assertIsInstance(p["ontology_rebind_needed"], bool)
        # 摘要一致时不该报需要重绑。
        if p["noop"]:
            self.assertFalse(p["ontology_rebind_needed"],
                             "摘要已一致时不该要求重绑")

    def test_post_upgrade_report_is_generated_in_target(self):
        self.assertTrue(POST_UPGRADE[0].startswith("cd P && "))
        self.assertIn("governance/run_tests.py", POST_UPGRADE[0])
        self.assertNotIn("scripts/run_tests.py", POST_UPGRADE[0])

    def test_post_upgrade_steps_are_conditional(self):
        """v1.7.0：取证与 sync-tests 三步在无报告项目上必须可审计地 skip。

        v2.29.0：升级后流程重排为「产证 → 刷新 L4 记录 + 投影测试结果 → 生成器」，
        条件化降级的三步从第 1/2/15 步变为第 1/2/3 步（步数当时是 19，专家组剔除后为 17）。
        """
        for i in (1, 2, 3):
            cmd = POST_UPGRADE[i - 1]
            self.assertIn("if [", cmd)
            self.assertIn("SKIP", cmd)
            self.assertIn("status=na", cmd)
        self.assertEqual(len(POST_UPGRADE), 17)

    def test_m8_writes_activation_placeholder_without_report(self):
        """v1.7.0：无报告时写 activation 占位，不伪造报告与投影，且 plan 收敛。"""
        with project_copy() as (tmp, target):
            gov = target / "governance"
            report = gov / "test_report.json"
            if report.is_file():
                report.unlink()
            d = ledger_of(target)
            d.pop("test_results", None)
            write_ledger(gov, d)
            apply(target, "张三")
            after = ledger_of(target)
            act = after["governance_meta"].get("activation")
            self.assertIsInstance(act, dict)
            self.assertEqual(act["state"], "unbound")
            self.assertFalse(act["all_active"])
            self.assertFalse(report.exists())
            self.assertNotIn("test_results", after)
            second = plan(target)
            self.assertTrue(second["noop"], second["migrations"])
            self.assertNotIn("M8-work-panel",
                             [m["id"] for m in second["migrations"]])


class ProjectionPolicyTest(unittest.TestCase):
    """P2：投影 opt-out 宣告只有一个 codec，升级 / 工作台 / 校验共用。"""

    @staticmethod
    def _load(path: Path, name: str):
        import importlib.util
        spec = importlib.util.spec_from_file_location(name, path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    def test_codec_copies_agree(self):
        paths = (ROOT / "templates", ROOT / "governance",
                 sample_project() / "governance")
        mods = [self._load(p / "registry_codec.py", f"rc_{i}")
                for i, p in enumerate(paths)]
        variants = (
            {},
            {"governance_meta": {"projection_policy": dict(POLICY)}},
            {"governance_meta": {"projection_policy": dict(POLICY, test_results="inherit")}},
            {"governance_meta": {"projection_policy": {"schema": "bogus"}}},
        )
        for variant in variants:
            for mod in mods[1:]:
                self.assertEqual(mod.projection_opted_out(variant),
                                 mods[0].projection_opted_out(variant))
                self.assertEqual(mod.policy_error(variant), mods[0].policy_error(variant))
        self.assertFalse(mods[0].projection_opted_out(variants[0]))
        self.assertIsNone(mods[0].policy_error(variants[0]))
        self.assertTrue(mods[0].projection_opted_out(variants[1]))
        self.assertFalse(mods[0].projection_opted_out(variants[2]))
        self.assertTrue(mods[0].projection_opted_out(variants[3]))
        self.assertIsNotNone(mods[0].policy_error(variants[3]))

    def test_opted_out_report_does_not_trigger_m8(self):
        with project_copy() as (tmp, target):
            gov = target / "governance"
            self.assertTrue((gov / "test_report.json").is_file())
            d = ledger_of(target)
            d.pop("test_results", None)
            meta = d.setdefault("governance_meta", {})
            meta["activation"] = {"schema": "evidence-activation/1",
                                  "state": "unbound", "reason": "opt-out",
                                  "all_active": False}
            meta["projection_policy"] = copy.deepcopy(POLICY)
            write_ledger(gov, d)
            first = plan(target)
            self.assertNotIn("M8-work-panel",
                             [m["id"] for m in first["migrations"]])
            apply(target, "张三")
            after = ledger_of(target)
            self.assertNotIn("test_results", after)
            self.assertEqual(after["governance_meta"]["projection_policy"]["test_results"],
                             "opt-out")
            second = plan(target)
            self.assertTrue(second["noop"], second["migrations"])

    def test_policy_change_preserves_fingerprint_and_history(self):
        with project_copy() as (tmp, target):
            gov = target / "governance"
            ledger_path = gov / "DECISION_LEDGER.json"
            original = ledger_of(target)
            fp, n_events = current_fingerprint(original), len(original["history"]["events"])

            def history_checks() -> dict:
                result = run_verify(tmp, ledger_path, gov / "registry.json",
                                    board_resolve(gov))
                payload = json.loads(result.stdout)
                return {c["id"]: c["status"] for c in payload["checks"]}

            before = history_checks()
            self.assertEqual(before["history_current_matches"], "pass")
            self.assertEqual(before["history_event_fingerprints"], "pass")
            for reason in ("首次宣告", "改写理由"):
                d = ledger_of(target)
                d.setdefault("governance_meta", {})["projection_policy"] = dict(
                    POLICY, reason=reason)
                write_ledger(gov, d)
                self.assertEqual(current_fingerprint(ledger_of(target)), fp)
                self.assertEqual(len(ledger_of(target)["history"]["events"]), n_events)
                after = history_checks()
                self.assertEqual(after["history_current_matches"], "pass")
                self.assertEqual(after["history_event_fingerprints"], "pass")


if __name__ == "__main__":
    unittest.main()
