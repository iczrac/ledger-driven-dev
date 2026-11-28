"""`scripts/upgrade.py` 的 POST_UPGRADE 步骤顺序契约测试（缺陷二 + 缺陷三）。

为什么护栏 31 要求 sync-tests 早于生成器
----------------------------------------
`templates/verify_ledger.py` 第 31 条护栏原文::

    31. analytics_test_results_detail_valid：健康投影的 test_pass_rate.detail 必须与
        test_results.cases 实算一致；禁止 sync-tests 后留下旧分子/分母（旧账本判 na）

因果链（三步，缺一不可）::

    产证 run_tests ──► governance/test_report.json
          │
          ├──► sync-tests ──► ledger.test_results（cases / source_sha256）
          │                        │
          │                        └──► 生成器 ──► analytics.test_pass_rate.detail
          │
          └──► gen_test_records ──► docs/test_records/* ＋ registry 的 test_records 声明

* **第 24 条** ``test_results_binding_valid``：
  ``ledger.test_results.source_sha256`` 必须 == ``sha256(governance/test_report.json)``
  → 投影必须是**当前**报告的投影。
* **第 31 条** ``analytics_test_results_detail_valid``：
  ``analytics.test_pass_rate.detail`` 必须与 ``ledger.test_results.cases`` 实算一致。
  生成器算 detail 时读的是**当时**账本里的 ``test_results``；如果 sync-tests
  在生成器**之后**才更新投影，analytics 就留下旧分子/分母 → 护栏 31 必红
  （「旧账本判 na」是历史兼容分支，不是本流程要的行为）。
* **第 32 条** ``test_record_evidence_valid``：
  L4 记录里的 ``source_digest`` 必须与当前报告对账 → ``gen_test_records``
  必须跑，而且要早于生成器（生成器会重算能力模型与 registry 声明，
  记录声明必须与它一致）。

所以唯一正确的序列是::

    产证 → gen_test_records → sync-tests → 生成器

``gen_test_records`` 与 ``sync-tests`` 两者**可换序**，但**都必须早于生成器**。
2026-11-28 实测：旧顺序是「产证 → 生成器 → … → sync-tests」，升级链里
护栏 31 必红，当时只能**手工绕开**（手工顺序比内置升级链更对）。
绕开不是修复，留着坏路将来谁走谁踩。

为什么用静态断言而不是真跑升级链
-------------------------------
真跑 ``post_upgrade`` 含产证要 15–25 分钟，会拖垮整个产证；而且它要写目标
项目。所以这里只**解析命令列表**并断言位置关系——顺序是纯文本事实，
不需要执行就能判定。
"""
MODULE_ID = "core"

import ast
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
UPGRADE = ROOT / "scripts" / "upgrade.py"
VERIFY_LEDGER = ROOT / "templates" / "verify_ledger.py"

# 三个关键步骤的命令标记（用它们在命令串里定位，不写死整条命令）。
MARK_EVIDENCE = "run_tests.py"          # 产证
MARK_GEN_RECORDS = "gen_test_records.py"  # 刷新 L4 测试记录
MARK_SYNC_TESTS = "sync-tests"          # 投影测试结果
MARK_GENERATOR = "build_capability_model.py"  # 生成器


def _post_upgrade() -> list[str]:
    """从源码 AST 抽模块级 POST_UPGRADE 命令列表（静态，不导入模块）。

    用 AST 而不是 import：命令列表是纯文本事实，不需要把 upgrade.py 的
    整条 import 链（board_path / ledger_io / asset_bundle …）拉起来。
    若将来 POST_UPGRADE 改成运行时拼接，这里会**明确报错**而不是静默放过。
    """
    tree = ast.parse(UPGRADE.read_text(encoding="utf-8"))
    for node in tree.body:
        target = None
        value = None
        if isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            target, value = node.target.id, node.value
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 \
                and isinstance(node.targets[0], ast.Name):
            target, value = node.targets[0].id, node.value
        if target != "POST_UPGRADE" or value is None:
            continue
        cmds = ast.literal_eval(value)
        if not isinstance(cmds, list) or not all(isinstance(c, str) for c in cmds):
            raise AssertionError("POST_UPGRADE 必须是 shell 命令字符串列表")
        return cmds
    raise AssertionError("scripts/upgrade.py 里找不到模块级 POST_UPGRADE 常量")


def _position(cmds: list[str], needle: str) -> tuple[int, int]:
    """命令在列表里的位置：先看第几步（0 基），再看该步命令串内的偏移。

    为什么用二级坐标而不是「把整张列表拼成一个字符串再 find」：

    * 拼串 find 会把「步骤顺序」和「命令内部顺序」混成一维，命令重复出现时
      还会串味（找不到真正先执行的那一次）；
    * 二级坐标把两件事分开：先比步号，步号相同再比步内偏移。

    取**第一次**出现：同一命令重复出现时，第一次才是流程真正会先执行的那个。
    """
    for index, cmd in enumerate(cmds):
        offset = cmd.find(needle)
        if offset >= 0:
            return (index, offset)
    raise AssertionError(f"POST_UPGRADE 里找不到命令标记：{needle}")


class UpgradePostOrderTest(unittest.TestCase):

    def setUp(self):
        self.cmds = _post_upgrade()

    # ------------------------------------------------------------ 顺序判据

    def test_evidence_is_the_first_step(self):
        """产证（run_tests）必须在最前：后面每一步消费的都是这份报告。"""
        index, _ = _position(self.cmds, MARK_EVIDENCE)
        self.assertEqual(index, 0)

    def test_gen_test_records_is_present(self):
        """缺陷三回归：升级链里**必须有** gen_test_records。

        缺了它，docs/test_records/* 在升级流程里从不刷新 → 第 32 条护栏
        （source_digest 对账）要的记录永远对不上账 → 漂移状态下产证的死循环。
        """
        self.assertIn(MARK_GEN_RECORDS, " ".join(self.cmds))

    def test_gen_test_records_before_sync_tests(self):
        """记录刷新必须早于投影写入（两者消费同一份报告，先证据后账本事实）。"""
        self.assertLess(_position(self.cmds, MARK_GEN_RECORDS),
                        _position(self.cmds, MARK_SYNC_TESTS))

    def test_sync_tests_before_generator(self):
        """护栏 31 的直接要求：投影必须早于生成器，否则 analytics 留旧分子/分母。"""
        self.assertLess(_position(self.cmds, MARK_SYNC_TESTS),
                        _position(self.cmds, MARK_GENERATOR))

    def test_gen_test_records_before_generator(self):
        """护栏 32 的直接要求：L4 记录必须在生成器之前刷新。"""
        self.assertLess(_position(self.cmds, MARK_GEN_RECORDS),
                        _position(self.cmds, MARK_GENERATOR))

    def test_whole_chain_order(self):
        """一次断言整条链：产证 → 记录 → 投影 → 生成器。"""
        evidence = _position(self.cmds, MARK_EVIDENCE)
        records = _position(self.cmds, MARK_GEN_RECORDS)
        sync = _position(self.cmds, MARK_SYNC_TESTS)
        generator = _position(self.cmds, MARK_GENERATOR)
        self.assertLess(evidence, records)
        self.assertLess(records, sync)
        self.assertLess(sync, generator)

    # ------------------------------------------------------------ 配套纪律

    def test_step_count_is_19(self):
        """步数保持 19。

        这不是凑数：19 步是被**全仓机器校验**的不变量——
        ``scripts/acceptance.py`` 的 literal drift 探测拿 AST 抽出的步数
        去比对 10 个文档里的「19 步」字面量。其中
        ``experts/platform-steward/EXPERT.md`` 与 ``skills/*/SKILL.md``
        属于**方法资产**：改它们会改 ``installable_digest`` → 触发 M5 整包
        重批 → 必须重装项目级副本并重绑账本。新增能力因此只能**并入既有
        步骤**，而不是新增一步。
        """
        self.assertEqual(len(self.cmds), 19)

    def test_referenced_scripts_exist(self):
        """升级链引用的 scripts/*.py 必须真实存在（防拼错路径）。"""
        for cmd in self.cmds:
            match = re.search(r"scripts/([\w_]+\.py)", cmd)
            if match:
                self.assertTrue((ROOT / "scripts" / match.group(1)).is_file(),
                                match.group(1))

    def test_guardrails_still_declared(self):
        """顺序依赖的三条护栏还在：它们被改名或删除时，这里会提醒复评顺序。"""
        text = VERIFY_LEDGER.read_text(encoding="utf-8")
        for guard in ("analytics_test_results_detail_valid",
                      "test_results_binding_valid",
                      "test_record_evidence_valid"):
            self.assertIn(guard, text)


if __name__ == "__main__":
    unittest.main()
