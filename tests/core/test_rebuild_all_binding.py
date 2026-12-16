"""全链重算入口的**契约测试**：摘要口径与 ``scripts/run_tests.py`` 逐字同源。

为什么这是关键装置
------------------
``scripts/rebuild_all.py`` 的跳过判据要回答一句话：「当前 ``tests/`` 是不是
报告绑定的那一版源码？」它自己重算一份 ``(path→sha256)`` 映射，只要**算法口径**
与 ``scripts/run_tests.py`` 分叉（排序键、相对路径基准、去重规则、聚合公式
任一处不同），入口就会安静地判错「摘要未变」→ 报告又开始撒谎，而**没有任何
门禁会发现**——这正是坑 A 的机理。

所以这里不测「入口算得对不对」（那是自证），而是**直接拿权威源产出的报告当答案**：

    临时目录放 1 个极简测试文件 → chdir 过去 → 调 ``run_tests.run()``
    → 断言 ``report["evidence_binding"]["source_digest"]
              == rebuild_all.compute_binding_digest(tmp)``

一旦 ``run_tests.py`` 改了摘要口径，这条立刻红 → 副本与权威源自动保持同源，
**零契约变更、零 M3 重绑定、零下游重取证**。

顺带钉死的两个口径细节（都是「分叉了就会出事」的地方）：

1. **排序键是 parts 元组**（``PurePath.__lt__`` 比 ``_parts_normcase``），
   不是字符串。病态路径 ``tests/a-b/`` 对 ``tests/a/b/`` 上两者会分歧；
2. **相对路径基准是 ``Path.cwd()``**，不是 ``tests/``——所以入口必须强制
   ``cwd = <target>``，否则摘要与既有记录不可比（症状是护栏 24/32 全红）。
"""
from __future__ import annotations
MODULE_ID = "core"

import os
import sys
import tempfile
import unittest
from pathlib import Path

# tests/ 自身进 sys.path：本文件要能被 `python3 -m unittest tests.core.…` 直接调用
# （权威跑法 scripts/run_tests.py 也会把 tests/ 插进 sys.path，两边都成立）。
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from _base import ROOT  # noqa: E402,F401  确保 sys.path 指向 templates/

sys.path.insert(0, str(ROOT / "scripts"))
import rebuild_all  # noqa: E402
import run_tests  # noqa: E402


SAMPLE = '''"""极简样例：一个必然通过的用例。"""
import unittest


class SampleTest(unittest.TestCase):
    def test_ok(self):
        self.assertTrue(True)
'''


class BindingContractTest(unittest.TestCase):
    """入口的摘要算法 ≡ 权威源的摘要算法。"""

    def _run_authoritative(self, tmp: Path) -> dict:
        """在 tmp 里跑一次权威源产证（cwd 必须是 tmp）。"""
        cwd = os.getcwd()
        saved_path = list(sys.path)
        try:
            os.chdir(tmp)
            return run_tests.run(Path("tests"), "test_*.py", top_dir=Path("."))
        finally:
            os.chdir(cwd)
            sys.path[:] = saved_path

    def test_single_file_digest_matches_authoritative_source(self):
        """1 个极简测试文件：入口摘要 == run_tests.py 产出的摘要。"""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td).resolve()
            (tmp / "tests").mkdir()
            (tmp / "tests" / "test_sample_one.py").write_text(SAMPLE, encoding="utf-8")

            report = self._run_authoritative(tmp)
            live = rebuild_all.compute_binding_digest(tmp)
            entries = rebuild_all.compute_binding_map(tmp)

            self.assertEqual(report["evidence_binding"]["source_digest"], live)
            self.assertEqual(len(entries), 1)
            # 相对路径基准是 cwd（不是 tests/），所以路径以 "tests/" 开头。
            self.assertEqual(entries[0]["path"], "tests/test_sample_one.py")
            self.assertEqual(report["overall"], "pass")

    def test_case_ids_do_not_depend_on_checkout_location(self):
        """同一份测试搬到不同深度的目录，case id 必须逐字相同。

        case id 进入已提交的测试记录与账本；若随绝对路径变（本机 /Volumes/... 与
        CI /home/runner/...），别的机器重算报告后记录必然对不上（2026-12-16 根因）。
        """
        ids = []
        with tempfile.TemporaryDirectory() as td:
            for rel in ("a", "much/deeper/checkout-location"):
                tmp = (Path(td) / rel).resolve()
                (tmp / "tests").mkdir(parents=True)
                (tmp / "tests" / "test_sample_one.py").write_text(SAMPLE, encoding="utf-8")
                report = self._run_authoritative(tmp)
                self.assertEqual(report["overall"], "pass")
                ids.append(sorted(c["id"] for c in report["cases"]))
        self.assertEqual(len(ids[0]), 1)
        self.assertEqual(ids[0], ids[1])

    def test_nested_paths_use_parts_tuple_order(self):
        """排序键是 parts 元组：``tests/a/`` 排在 ``tests/a-b/`` 之前。

        字符串排序会给出相反顺序（``-`` < ``/``），两者摘要不同——所以这条
        用例同时钉死「不是字符串排序」。
        """
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td).resolve()
            (tmp / "tests" / "a").mkdir(parents=True)
            (tmp / "tests" / "a-b").mkdir(parents=True)
            (tmp / "tests" / "a" / "test_y.py").write_text(SAMPLE, encoding="utf-8")
            (tmp / "tests" / "a-b" / "test_x.py").write_text(SAMPLE, encoding="utf-8")

            report = self._run_authoritative(tmp)
            live = rebuild_all.compute_binding_digest(tmp)
            entries = rebuild_all.compute_binding_map(tmp)

            self.assertEqual(report["evidence_binding"]["source_digest"], live)
            self.assertEqual([e["path"] for e in entries],
                             ["tests/a/test_y.py", "tests/a-b/test_x.py"])
            # 权威源记录的顺序也必须是 parts 元组序。
            self.assertEqual([i["path"] for i in report["evidence_binding"]["inputs"]],
                             ["tests/a/test_y.py", "tests/a-b/test_x.py"])
            # 字符串排序会得到相反顺序 → 摘要不同（证明这条用例有鉴别力）。
            string_order = sorted(e["path"] for e in entries)
            self.assertNotEqual(string_order,
                                [e["path"] for e in entries])

    def test_report_digest_is_recomputable_from_its_own_inputs(self):
        """内部一致性：报告摘要必须能由它自己的 inputs 重算出来。"""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td).resolve()
            (tmp / "tests").mkdir()
            (tmp / "tests" / "test_sample_one.py").write_text(SAMPLE, encoding="utf-8")

            report = self._run_authoritative(tmp)
            inputs = report["evidence_binding"]["inputs"]
            self.assertEqual(rebuild_all.aggregate_digest(inputs),
                             report["evidence_binding"]["source_digest"])
            self.assertEqual(rebuild_all.compute_binding_digest(tmp),
                             report["evidence_binding"]["source_digest"])

    def test_verify_report_binding_accepts_fresh_and_rejects_tampered(self):
        """判据方向：新鲜的报告 → 成立；篡改任一 sha256 → 不成立且点名该文件。"""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td).resolve()
            (tmp / "tests").mkdir()
            (tmp / "tests" / "test_sample_one.py").write_text(SAMPLE, encoding="utf-8")
            report = self._run_authoritative(tmp)

            ok = rebuild_all.verify_report_binding(report, tmp)
            self.assertTrue(ok["ok"])
            self.assertTrue(ok["checks"]["file_map_equal"])
            self.assertTrue(ok["checks"]["source_digest_consistent"])
            self.assertEqual(ok["added"], [])
            self.assertEqual(ok["changed"], [])

            tampered = dict(report)
            binding = dict(report["evidence_binding"])
            inputs = [dict(i) for i in binding["inputs"]]
            inputs[0]["sha256"] = "0" * 64
            binding["inputs"] = inputs
            tampered["evidence_binding"] = binding

            bad = rebuild_all.verify_report_binding(tampered, tmp)
            self.assertFalse(bad["ok"])
            self.assertFalse(bad["checks"]["file_map_equal"])
            self.assertEqual(bad["changed"], ["tests/test_sample_one.py"])

    def test_empty_and_missing_inputs_do_not_crash(self):
        """边界：空目录 / 缺文件 / 空 inputs → 返回可判定的结果，不抛异常。"""
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td).resolve()
            (tmp / "tests").mkdir()
            self.assertEqual(rebuild_all.compute_binding_map(tmp), [])
            self.assertEqual(rebuild_all.compute_binding_digest(tmp),
                             rebuild_all.aggregate_digest([]))
            empty = rebuild_all.verify_report_binding({}, tmp)
            self.assertFalse(empty["ok"])
            # 两个空集合在集合意义上确实相等，但报告本身不可用（schema /
            # algorithm / 摘要 / overall 四条判据都不成立）→ 整体判红。
            self.assertTrue(empty["checks"]["file_map_equal"])
            self.assertFalse(empty["checks"]["schema_ok"])
            self.assertFalse(empty["checks"]["algorithm_ok"])
            self.assertFalse(empty["checks"]["source_digest_consistent"])
            self.assertEqual(empty["live_files"], 0)
            missing = rebuild_all.verify_report_binding(None, tmp)
            self.assertFalse(missing["ok"])
            self.assertEqual(missing["report_files"], 0)


if __name__ == "__main__":
    unittest.main()
