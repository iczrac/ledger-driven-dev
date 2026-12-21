"""CI 工作流分层契约：单一版本产证 + 其余版本轻量分层 + 浅克隆双根因修复。

为什么
------
2026-11-27 起 ledger-driven-dev 的 GitHub CI 连续失败，本地门禁却全绿。两个根因：

1. **报告 env 指纹精确等值**：`check.sh` 的测试阶段要求 `governance/test_report.json`
   的 `env.python` / `env.os` 与当前运行时精确相等。报告是本地（macOS + 某个 Python）
   生成的，CI 是 Ubuntu + 3.10~3.13 矩阵，四个版本没有一个能等于同一份报告的环境。
2. **release_tag 判据依赖 git tag**：`spec_check` 要求 `v<METHOD_VERSION>` tag 存在，
   而 `actions/checkout@v4` 默认 `fetch-depth=1` 不带 tag，浅克隆下必然 missing_tag。

分层方案（B）
------------
- `evidence` job（单一 Python 3.13）：先在 CI 运行环境内 `rebuild_all --force` 重算
  权威报告，使报告 env 与当前运行时同源，再跑完整 `check.sh`。产证只有一个事实源。
- `matrix` job（3.10/3.11/3.12）：跑 `check.sh --fast`，跳过绑定报告 env 的测试阶段，
  其余全部分层照跑，作为跨版本兼容验证；它不产证，不能作为提交依据。
- 所有 checkout `fetch-depth: 0`，让 tag 判据可取到 tag。

本测试只读工作区的两份 workflow 文本做静态断言（零第三方依赖、不联网、不跑 CI），
把「为什么这样分层」固化成机器可验的等式。任何一次手滑（把 matrix 也改成全量、
删掉 fetch-depth、把权威版本改成矩阵变量、把完整门禁降级成快检）都会被抓住。
"""
from __future__ import annotations
MODULE_ID = "meta"

import re
import unittest
from pathlib import Path

from _base import ROOT

CI = ROOT / ".github" / "workflows" / "ci.yml"
RELEASE = ROOT / ".github" / "workflows" / "release.yml"


def _ci() -> str:
    return CI.read_text(encoding="utf-8")


def _release() -> str:
    return RELEASE.read_text(encoding="utf-8")


def _job_block(text: str, name: str) -> str:
    """取某个 job 的 YAML 块（从 `  <name>:` 到下一个同级 key 或文件末尾）。"""
    m = re.search(rf"^  {re.escape(name)}:\s*$", text, re.M)
    if not m:
        return ""
    rest = text[m.end():]
    nxt = re.search(r"^  \S", rest, re.M)
    return rest[:nxt.start()] if nxt else rest


def _has_full_gate(text: str) -> bool:
    """是否存在「完整门禁」步：run: bash scripts/check.sh 独立成行、无 --fast 后缀。"""
    return any(
        line.strip() == "run: bash scripts/check.sh"
        for line in text.splitlines()
    )


def _yaml_lines(text: str) -> list[str]:
    """只取真正的 YAML 行（去掉注释），防止注释里写的示例被当成配置。"""
    return [line for line in text.splitlines()
            if line.strip() and not line.lstrip().startswith("#")]


class CiLayerTest(unittest.TestCase):
    def test_two_jobs_exist(self):
        text = _ci()
        self.assertIn("  evidence:", text, "缺单一版本产证 job")
        self.assertIn("  matrix:", text, "缺跨版本分层 job")

    def test_even_single_authoritative_version(self):
        """产证 job 必须是单一固定版本，不能是 matrix 变量——否则又是四份报告。"""
        ev = _job_block(_ci(), "evidence")
        self.assertIn('python-version: "3.13"', ev,
                      "产证 job 应固定单一 Python 版本")
        self.assertNotIn("${{ matrix.python-version }}", ev,
                         "产证 job 不得用矩阵变量（会产出多份 env 不同的报告）")

    def test_evidence_job_regenerates_report_then_full_gate(self):
        """产证 job：先 rebuild_all --force 重算报告，再跑完整 check.sh（非快检）。"""
        ev = _job_block(_ci(), "evidence")
        self.assertIn("rebuild_all.py", ev, "产证 job 缺重算入口")
        self.assertIn("--force", ev, "不强制则 S3 因源码未变而跳过，报告 env 不会更新")
        self.assertTrue(_has_full_gate(ev), "产证 job 必须跑完整门禁")
        self.assertNotIn("check.sh --fast", ev,
                         "产证 job 不得降级成快检（快检跳过测试阶段，产证无依据）")

    def test_matrix_job_uses_fast_and_multiple_versions(self):
        """跨版本 job：至少两个版本，且只跑 --fast，不产证。"""
        mx = _job_block(_ci(), "matrix")
        arr = re.search(r"python-version:\s*\[([^\]]+)\]", mx)
        versions = set(re.findall(r'"([^"]+)"', arr.group(1))) if arr else set()
        self.assertGreaterEqual(len(versions), 2,
                                "跨版本 job 的 python-version 矩阵至少要两个版本")
        self.assertIn("check.sh --fast", mx, "跨版本 job 应跑 --fast 跳过 env 指纹关")
        self.assertNotIn("rebuild_all.py", mx,
                         "跨版本 job 不得重算报告（产证只允许一个事实源）")
        self.assertNotIn("run: bash scripts/check.sh\n", mx,
                         "跨版本 job 不得跑完整门禁（env 指纹必然失败）")

    def test_every_checkout_fetches_full_history(self):
        """两个 job 的每个 checkout 都要 fetch-depth: 0，否则 release_tag 判据红。"""
        lines = _yaml_lines(_ci())
        checkouts = sum(1 for line in lines if "uses: actions/checkout@" in line)
        deep = sum(1 for line in lines if re.search(r"fetch-depth:\s*0", line))
        self.assertGreaterEqual(checkouts, 2, "应有至少两个 checkout")
        self.assertEqual(deep, checkouts,
                         f"每个 checkout 都要 fetch-depth: 0（checkout={checkouts} deep={deep}）")

    def test_only_the_evidence_job_skips_the_rerun(self):
        """产证步刚实跑过全部用例，同一 job 的门禁不再跑第二遍；发布与本机不跳。"""
        ev = _job_block(_ci(), "evidence")
        self.assertIn('LEDGER_GATE_SKIP_RERUN: "1"', ev)
        self.assertLess(ev.index("rebuild_all.py --target . --approved-by ci --force"),
                        ev.index("LEDGER_GATE_SKIP_RERUN"))
        self.assertEqual(_ci().count("LEDGER_GATE_SKIP_RERUN"), 1)
        self.assertNotIn("LEDGER_GATE_SKIP_RERUN", _release())

    def test_matrix_keeps_board_and_health_checks(self):
        """--fast 不是「少做契约」：看板 JS 与健康度等价两步仍要在矩阵里跑。"""
        mx = _job_block(_ci(), "matrix")
        self.assertIn("node --check", mx, "矩阵 job 缺看板 JS 语法检查")
        self.assertIn("compare_health_equivalence.py", mx, "矩阵 job 缺健康度等价检查")


class EquivalenceWorkflowTest(unittest.TestCase):
    """门禁用平行执行器；依序 discover 只在执行器或测试基础设施改动时守等价性。"""

    PATHS = ["scripts/run_tests*.py", "governance/run_tests.py",
             "tests/meta/test_suite_runner.py", "tests/_*.py", "tests/**/__init__.py",
             "scripts/check.sh", ".github/workflows/**"]

    def setUp(self):
        self.text = (CI.parent / "equivalence.yml").read_text(encoding="utf-8")
        self.lines = "\n".join(_yaml_lines(self.text))

    def _trigger(self, name: str) -> str:
        return _job_block(self.lines, name)

    def test_runs_sequential_discover_on_the_authoritative_version(self):
        job = _job_block(self.text, "sequential")
        self.assertIn('python-version: "3.13"', job)
        self.assertIn("fetch-depth: 0", job)
        self.assertIn("run: python -m unittest discover -s tests", job)

    def test_triggers(self):
        for name in ("push", "pull_request"):
            with self.subTest(trigger=name):
                found = re.findall(r'^      - "([^"]+)"$', self._trigger(name), re.M)
                self.assertEqual([x for x in found if x in self.PATHS], self.PATHS)
        push = self._trigger("push")
        self.assertIn('tags: ["v*"]', push)
        self.assertIn('branches: ["**"]', push, "只写 tags 会让分支推送完全不触发")
        self.assertIn("  workflow_dispatch:", self.lines)
        self.assertNotIn("schedule:", self.lines, "排程一律走 Orca")

    def test_main_ci_no_longer_runs_it(self):
        self.assertNotIn("unittest discover", "\n".join(_yaml_lines(_ci())))
        self.assertEqual(_job_block(_ci(), "sequential"), "")


class ReleaseWorkflowTest(unittest.TestCase):
    def test_release_fetches_tags_and_uses_full_evidence_path(self):
        text = _release()
        self.assertIn("fetch-depth: 0", text, "发布工作流缺完整历史（release_tag 判据）")
        self.assertIn("rebuild_all.py", text, "发布前应重算报告使 env 自洽")
        self.assertIn("--force", text, "发布前重算须强制刷新报告 env")
        self.assertTrue(_has_full_gate(text), "发布门禁必须是完整门禁")
        self.assertIn('python-version: "3.13"', text,
                      "发布版本应与 CI 产证版本一致")


if __name__ == "__main__":
    unittest.main()
