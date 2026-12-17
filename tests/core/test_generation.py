"""生成契约：编码、等级、文档索引、任务队列、账本自洽。"""
MODULE_ID = "core"
import json
import re
import subprocess
import sys
import unittest
from pathlib import Path

from _base import GENERATOR, ROOT, sample_copy, load_ledger, run_verify, sample_project


class GenerationTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ledger = load_ledger()
        cls.cm = cls.ledger["capability_model"]
        cls.caps = [c for p in cls.cm["projects"]
                    for m in p["modules"] for c in m["caps"]]

    def test_encoding_unique_and_well_formed(self):
        pattern = re.compile(r"^[A-Z][A-Z0-9]*\.[A-Z][A-Z0-9]*\.[A-Z][A-Z0-9]*\.\d{2}$")
        codes = [c["code"] for c in self.caps]
        self.assertEqual(len(codes), 4)
        self.assertEqual(len(codes), len(set(codes)))
        for code in codes:
            self.assertRegex(code, pattern)

    def test_completion_derived_from_level(self):
        for c in self.caps:
            self.assertAlmostEqual(c["completion"], round(c["level"] / 5, 2))

    def test_levels_match_real_evidence(self):
        levels = {c["code"]: c["level"] for c in self.caps}
        self.assertEqual(levels["DEMO.DATA.READY.01"], 5)
        self.assertEqual(levels["DEMO.CORE.ORDER.01"], 5)
        self.assertEqual(levels["DEMO.CORE.PRICE.02"], 5)
        self.assertEqual(levels["DEMO.API.QUERY.01"], 2)

    def test_all_indexed_doc_paths_exist(self):
        keys = ("plans", "related_docs", "module_docs", "contracts",
                "impl", "unit_tests", "test_records")
        missing = [
            item["path"] for c in self.caps
            for k in keys for item in c["doc_index"].get(k, [])
            if not (sample_project().parents[1] / item["path"]).exists()
        ]
        self.assertEqual(missing, [])

    def test_next_queue_carries_confirmed_lesson(self):
        queue = self.cm["next_queue"]
        self.assertEqual(len(queue), 1)
        task = queue[0]
        self.assertEqual(task["code"], "DEMO.API.QUERY.01")
        self.assertEqual(task["level"], "L2")
        self.assertEqual(task["target_level"], "L3")
        self.assertIn("单测(L3)", task["missing_evidence"])
        self.assertEqual([x["id"] for x in task["lessons"]], ["L-001"])
        self.assertEqual(task["rank"], 1)

    def test_registry_hint_matches_test_record_name(self):
        # 这条规则已沉淀为示例经验 L-001，测试确保示例本身不违反它
        import json
        reg = json.loads((sample_project() / "governance" / "registry.json").read_text())
        hints = [h for m in reg["modules"] for c in m["caps"]
                 if c["domain"] == "PRICE" for h in c["hints"]]
        self.assertTrue(any(h.lower() in "price_test_record.md" for h in hints))


class LedgerSelfConsistencyTest(unittest.TestCase):
    """生成器写出的账本必须**一次跑就**通过自己的护栏（v2.x 回归锁）。

    2026-11-28 实测复现的缺陷：``build_capability_model`` 先
    ``apply_analytics``（按**当时**的 work_items 算 work_health——issue 条数
    计分），后 ``_sync_derived_issues``（收敛派生 issue：关单/重开）。于是本轮
    只要关掉或重开任何一条派生 issue，落盘的 work_health 与最终 work_items 就
    对不上 → 护栏 28 ``analytics_maturity_valid`` 按最终状态复算 → 判红，
    **单次跑出来的账本通不过自己的校验**。

    这条用例是那个顺序的锁：改前红、改后绿。只调顺序不加测试 = 同一个坑留个
    口子在。

    两条用例**各自独立不可空跑**：都先断言「收敛路径确实发生过」（派生 issue
    被重新打开）。少了这个断言，报告一旦不新鲜 → 生成器把报告判 stale 丢掉 →
    binding_status 全 None → 收敛路径压根不触发 → 用例会「绿得没有意义」。
    """

    def _close_derived_issues(self, ledger_path) -> int:
        """把全部派生 issue 置 done——模拟「本轮关单」，生成器会重新打开它们。"""
        data = json.loads(ledger_path.read_text(encoding="utf-8"))
        derived = [w for w in data.get("work_items") or []
                   if isinstance(w, dict) and w.get("source") == "derived"]
        for w in derived:
            w["status"] = "done"
        ledger_path.write_text(json.dumps(data, ensure_ascii=False, indent=2),
                               encoding="utf-8")
        return len(derived)

    def _run_generator(self, root, ledger_path, registry, board):
        """跑一次生成器，**带实测报告**——没有报告就没有 binding 状态，
        派生 issue 的收敛路径压根不会触发（测不到就等于没测）。"""
        cmd = [sys.executable, str(GENERATOR), "--root", str(root),
               "--registry", str(registry), "--ledger", str(ledger_path),
               "--board", str(board), "--allow-regress",
               "--test-report", str(Path(ledger_path).parent / "test_report.json")]
        return subprocess.run(cmd, capture_output=True, text=True)

    def _failed_checks(self, payload: dict) -> list:
        return [f"{c['id']}: {c.get('detail')}" for c in payload.get("checks", [])
                if c.get("status") == "fail"]

    def _reopened_derived(self, ledger_path) -> list:
        """读回账本里被重新打开的派生 issue——收敛路径确实发生过的凭据。"""
        data = json.loads(ledger_path.read_text(encoding="utf-8"))
        return [w for w in data.get("work_items") or []
                if isinstance(w, dict) and w.get("source") == "derived"
                and w.get("status") == "open"]

    def test_one_run_yields_self_consistent_ledger(self):
        """跑一次生成器 → 紧接着 verify_ledger --strict 必须 all_ok=True。"""
        with sample_copy() as (root, ledger_path, registry, board):
            closed = self._close_derived_issues(ledger_path)
            self.assertGreater(closed, 0,
                               "fixture 里没有派生 issue，测不到收敛路径")
            gen = self._run_generator(root, ledger_path, registry, board)
            self.assertEqual(gen.returncode, 0,
                             gen.stdout[-800:] + gen.stderr[-400:])
            # 防空跑：收敛路径必须真的发生过，否则下面的 all_ok 是空断言
            self.assertTrue(self._reopened_derived(ledger_path),
                            "派生 issue 没有被重新打开，收敛路径没跑到")
            ver = run_verify(root, ledger_path, registry, board)
            payload = json.loads(ver.stdout)
            self.assertTrue(payload.get("all_ok"),
                            "单次跑出的账本通不过自己的护栏："
                            + "; ".join(self._failed_checks(payload)))

    def test_work_health_counts_issues_after_convergence(self):
        """work_health 记的 issue 条数必须是**收敛后**的条数。"""
        with sample_copy() as (root, ledger_path, registry, board):
            self._close_derived_issues(ledger_path)
            gen = self._run_generator(root, ledger_path, registry, board)
            self.assertEqual(gen.returncode, 0,
                             gen.stdout[-800:] + gen.stderr[-400:])
            # 防空跑：收敛路径必须真的发生过
            self.assertTrue(self._reopened_derived(ledger_path),
                            "派生 issue 没有被重新打开，收敛路径没跑到")
            data = json.loads(ledger_path.read_text(encoding="utf-8"))
            live = [w for w in data.get("work_items") or []
                    if isinstance(w, dict) and w.get("kind") == "issue"
                    and w.get("status") != "done"]
            analytics = (data.get("capability_model") or {}).get("analytics") or {}
            dims = (analytics.get("health") or {}).get("dimensions") or {}
            self.assertIn("work_health", dims)
            # 用 \b 收尾，避免 "issues=3" 是 "issues=30" 子串而假通过
            self.assertRegex(dims["work_health"]["detail"],
                             rf"issues={len(live)}\b",
                             "work_health 记的 issue 条数与实际 issue 数不符")


if __name__ == "__main__":
    unittest.main()
