"""质量门禁的快检档（--fast）：阶段表单一来源 + 快检覆盖 + 契约检查不漏。

为什么
----
全量门禁 `bash scripts/check.sh` 2026-12-02 实测约 35s。测试阶段不再执行用例：
复用 `rebuild_all` S3 产出的 `governance/test_report.json`（label=project），
实时重算 tests/ 的 path→sha256 与聚合摘要（报告陈旧即红），
`TestLoader().discover` 只建 suite 做枚举核对（文件集合相等 + 用例数相等）。
历史：曾把套件按「双口径」跑两遍（`unittest discover` + `run_tests.py`），
后改为单跑一遍，最后改为复用 S3 报告；每轮降本后都重新实测回填成本常量。
「快检」（`--fast`）现与全量同价，保留的是语义边界（非提交依据），不是速度差。

（这个数字是 QA 实测值，随仓库规模变化；成本估算以实测为准。）

纪律
----
1. **单一阶段表**：`--fast` 必须由同一份阶段表过滤得出，禁止手写第二份清单——
   两份清单必然漂移，而这正是门禁要防的病；
2. **快检不是提交依据**：输出必须明示「中途快检，非提交依據」，避免被读成
   「可以提交了」；
3. **快检不漏契约检查**：模板/示例同步、看板 EMBED、文档内链等阶段都在快检内。
   上次看板改名引入的门禁回归正是被「同步」阶段抓到的，快检不能把它省掉。

本文件测 check.sh 自身（脚本属元层）。为守住门禁时长，本文件不跑真实全量
用例：用「从 check.sh 抽出真代码 + 桩化阶段函数」的夹具执行真实分支逻辑，
并对同步 / 卫生两个阶段做真实执行；全量门禁与快检的实测耗时由发版前一次性
取证（`time bash scripts/check.sh --fast` / `time bash scripts/check.sh`）。
"""
from __future__ import annotations
MODULE_ID = "meta"

import os
import re
import shlex
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from _base import ROOT

CHECK_SH = ROOT / "scripts" / "check.sh"

# 「快检不是提交依据」的明示文案：必须出现在快检输出里。
NOT_BASIS_MARK = "中途快检，非提交依據"

# 阶段表区段的边界标记（check.sh 内唯一）。
_TABLE_MARK = "# ---------------------------------------------------------------- 阶段表"


def _read() -> str:
    return CHECK_SH.read_text(encoding="utf-8")


def _slice(text: str, start: str, end: str | None = None) -> str:
    i = text.index(start)
    j = text.index(end, i) if end else len(text)
    return text[i:j]


# 既有阶段的汇总短名（历史事实，v2.29.0 时的 18 个阶段，顺序不得被改动）。
# 新增阶段只允许**追加在末尾**——增量改动不得插队或改写既有输出。
# v2.30.0 起短名本身引用 check.sh 的派生变量；测试不抄数字，只锁住
# 「短名必须走派生点」这条结构事实（另有测试断言该变量确实来自校验器）。
INV_SUMMARY = "${INVARIANTS} 条三态不变量"
LEGACY_STAGE_SUMMARY = [
    "测试", "测试架构", "证据分层", INV_SUMMARY, "主账本自校验",
    "场景矩阵", "文件布局", "文档生命周期（shadow）", "升级与接入",
    "资产与工作台契约", "幂等", "同步", "反向回流", "本体层",
    "卫生（脱敏+文档链接）", "规范自查", "验收契约", "前置条件",
]


def _fast_stage_count(text: str) -> int:
    """快检应跑的阶段数：从阶段表派生，不硬编码（加阶段不必改测试）。"""
    return sum(1 for r in _parse_table(text) if r[2] == "1")


def _parse_table(text: str) -> list[tuple[str, str, str, str]]:
    """解析 STAGE_TABLE；每行 4 字段：显示名|阶段函数|快检是否包含|汇总短名。"""
    m = re.search(r"STAGE_TABLE=\(\n(.*?)\n\)", text, re.S | re.M)
    if not m:
        raise AssertionError("check.sh 缺少 STAGE_TABLE 阶段表")
    rows: list[tuple[str, str, str, str]] = []
    for raw in m.group(1).splitlines():
        raw = raw.strip()
        if not raw:
            continue
        if not (raw.startswith('"') and raw.endswith('"')):
            raise AssertionError(f"阶段表行必须写成带引号的一行：{raw}")
        fields = raw[1:-1].split("|")
        if len(fields) != 4:
            raise AssertionError(
                f"阶段表行必须 4 字段（显示名|函数|快检标志|汇总名）：{raw}")
        rows.append((fields[0], fields[1], fields[2], fields[3]))
    return rows


def _function_def(text: str, name: str) -> str:
    m = re.search(rf"^{name}\(\)\{{\n.*?\n\}}", text, re.S | re.M)
    if not m:
        raise AssertionError(f"check.sh 缺少函数 {name}")
    return m.group(0)


def _build_harness(tmp: Path, text: str, rows) -> Path:
    """造一个执行真分支逻辑的夹具：真代码 + 桩化阶段函数。

    抽的是 check.sh 自己的旗标解析、阶段表、过滤驱动与 dispatch；只有
    18 个阶段函数体被桩化。这样「--fast 是否真的按表过滤」「输出是否真的
    明示非提交依据」都由真实代码回答，而不是由本文件的断言回答。
    """
    flags = _slice(text, "FAILURES=0\n", _TABLE_MARK)
    table = _slice(text, "STAGE_TABLE=(", "\n)\n") + "\n)\n"
    helpers = "\n\n".join(
        _function_def(text, n)
        for n in ("select_stages", "skipped_summary", "stage_summary"))
    notes = "\n".join(re.findall(r"^(?:note|pass|fail)\(\)\{.*?\}$", text, re.M))
    tail = _slice(text, "run(){ name=")
    stubs = "\n".join(f"{fn}(){{ return 0; }}" for _label, fn, _f, _s in rows)
    script = tmp / "check_fast_harness.sh"
    script.write_text(
        "#!/usr/bin/env bash\n"
        "set -uo pipefail\n"
        'MODE="${1:-all}"\n'
        f"{flags}\n{table}\nSELECTED=()\n\n{helpers}\n\n{notes}\n\n{stubs}\n\n{tail}",
        encoding="utf-8")
    return script


def _run_harness(script: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["bash", str(script), *args],
                          capture_output=True, text=True)


class StageTableTest(unittest.TestCase):
    """阶段表：唯一事实源 + 字段完整 + 引用的阶段函数真实存在。"""

    def test_table_rows_are_wellformed(self):
        rows = _parse_table(_read())
        # 顶层阶段数：新增阶段会增长，所以断言下界而不是等值；
        # 真正的保护在下面——既有阶段一个都不能少，且新增只能追加在末尾。
        self.assertGreaterEqual(len(rows), len(LEGACY_STAGE_SUMMARY),
                                "顶层阶段数不得少于既有阶段数")
        summary_names = [r[3] for r in rows]
        for name in LEGACY_STAGE_SUMMARY:
            self.assertIn(name, summary_names, f"既有阶段「{name}」不得从阶段表消失")
        labels = [r[0] for r in rows]
        self.assertEqual(len(labels), len(set(labels)), "阶段显示名不得重复")
        fns = [r[1] for r in rows]
        self.assertEqual(len(fns), len(set(fns)), "阶段函数不得重复")
        for label, fn, fast, sname in rows:
            self.assertTrue(label, "显示名不得为空")
            self.assertRegex(fn, r"^stage_[a-z_]+$", f"{label} 的函数名不合规")
            self.assertIn(fast, ("0", "1"), f"{label} 的快检标志只能是 0/1")
            self.assertTrue(sname, f"{label} 缺汇总短名")

    def test_every_stage_function_is_defined(self):
        text = _read()
        for label, fn, _fast, _sname in _parse_table(text):
            self.assertIn(f"{fn}(){{", text, f"阶段「{label}」的函数 {fn} 未定义")

    def test_summary_is_derived_from_table(self):
        """末行文案必须由阶段表渲染：有人再手写一份清单时本断言必须失效。"""
        text = _read()
        self.assertIn("""printf '质量门禁全绿：%s\\n' "$(stage_summary)\"""", text)
        self.assertNotIn("质量门禁全绿：测试 /", text,
                         "全绿文案被改回手写清单：会变成第二份阶段表")

    def test_full_mode_summary_shape_unchanged(self):
        """全量模式的末行内容与改造前保持一致（增量改动不得改既有输出）。"""
        rows = _parse_table(_read())
        summary = " / ".join(r[3] for r in rows)
        self.assertTrue(summary.startswith("测试 / 测试架构 / 证据分层 /"))
        # 既有阶段的短名与相对顺序必须逐字不变；新增阶段只允许追加在末尾。
        self.assertEqual([r[3] for r in rows][:len(LEGACY_STAGE_SUMMARY)],
                         LEGACY_STAGE_SUMMARY,
                         "既有阶段的汇总短名与顺序不得被增量改动打乱")
        self.assertIn(INV_SUMMARY, summary)
        self.assertIn("卫生（脱敏+文档链接）", summary)


class FastModeTest(unittest.TestCase):
    """快检：只跳全量用例那一关，且不漏契约检查。"""

    def test_fast_skips_only_the_full_test_stage(self):
        rows = _parse_table(_read())
        skipped = [r[1] for r in rows if r[2] != "1"]
        self.assertEqual(skipped, ["stage_tests"],
                         "快检只能跳「测试」这一关，其余阶段一律要跑")
        self.assertEqual(len(rows) - len(skipped),
                         _fast_stage_count(_read()),
                         "快检应跑的阶段数须与阶段表里 fast=1 的行数一致")

    def test_fast_keeps_sync_and_hygiene(self):
        """快检不得漏掉抓过真实回归的两个阶段（看板改名回归＝「同步」抓到的）。"""
        text = _read()
        fast = {r[1] for r in _parse_table(text) if r[2] == "1"}
        self.assertIn("stage_sync", fast, "快检漏了「同步」阶段")
        self.assertIn("stage_hygiene", fast, "快检漏了「卫生」阶段")
        # 负向证明：把同步阶段挪出快检后，上面的断言必须失效。
        broken = text.replace('"同步|stage_sync|1|同步"', '"同步|stage_sync|0|同步"')
        self.assertNotEqual(broken, text, "负向样本没能改写阶段表")
        fast_broken = {r[1] for r in _parse_table(broken) if r[2] == "1"}
        self.assertNotIn("stage_sync", fast_broken)

    def test_fast_skips_exactly_the_expensive_stage(self):
        """快检与全量同价后，本断言守的是结构边界而非速度：跳过有且只有 stage_tests。

        历史上它是全量用例那一关；现在它只读 S3 报告 + 实时摘要复算 + 枚举核对，
        识别特征仍是 `TestLoader().discover` 只建 suite 不跑。阶段表若把别的阶段
        也标成 fast=0，或把 stage_tests 标成 fast=1，都会在这里判红。
        """
        text = _read()
        rows = _parse_table(text)
        costly = []
        for label, fn, _fast, _sname in rows:
            body = _function_def(text, fn)
            if any(token in body for token in
                   ("--dir tests", "TestLoader().discover", "-m unittest")):
                costly.append(fn)
        self.assertEqual(costly, ["stage_tests"],
                         "只有「测试」阶段该跑全量用例；若别的阶段也跑，它也必须被跳过")
        skipped = [r[1] for r in rows if r[2] != "1"]
        self.assertEqual(skipped, costly,
                         "快检跳过的必须正好是最贵的那一关，否则「快」没有意义")

    def test_fast_output_declares_not_submission_basis(self):
        """输出必须明示「中途快检，非提交依據」，且开头与末行各出现一次。"""
        text = _read()
        self.assertGreaterEqual(text.count(NOT_BASIS_MARK), 2,
                                "快检的开头横幅与末行都必须明示非提交依据")
        self.assertIn("快检结果不可作为提交依据", text)
        self.assertIn("快检通过不等于可以提交", text)

    def test_fast_help_mentions_flag(self):
        text = _read()
        self.assertIn("--fast", _slice(text, "echo \"用法:", "else"))
        self.assertIn(NOT_BASIS_MARK, text)


class FastDispatchTest(unittest.TestCase):
    """行为证明：真跑一遍 check.sh 的分支逻辑（阶段函数桩化）。"""

    def setUp(self):
        self.text = _read()
        self.rows = _parse_table(self.text)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.script = _build_harness(Path(self._tmp.name), self.text, self.rows)

    @staticmethod
    def _passed(out: str) -> list[str]:
        return [m.group(1) for m in re.finditer(r"^\[PASS\] (.+)$", out, re.M)]

    def test_full_mode_runs_all_stages(self):
        r = _run_harness(self.script)
        self.assertEqual(r.returncode, 0, r.stdout[-600:] + r.stderr[-400:])
        self.assertEqual(len(self._passed(r.stdout)), len(self.rows),
                         "全量应跑阶段表里的每一个阶段")

    def test_fast_mode_runs_17_stages_and_skips_tests(self):
        r = _run_harness(self.script, "--fast")
        self.assertEqual(r.returncode, 0, r.stdout[-600:] + r.stderr[-400:])
        passed = self._passed(r.stdout)
        expected = _fast_stage_count(_read())
        self.assertEqual(len(passed), expected, f"快检应跑 {expected} 个阶段，实得 {passed}")
        self.assertNotIn("测试", passed, "快检不得跑全量用例那一关")
        self.assertIn("同步", passed, "快检漏了「同步」")
        self.assertIn("卫生", passed, "快检漏了「卫生」")

    def test_fast_output_states_not_submission_basis(self):
        r = _run_harness(self.script, "--fast")
        self.assertIn(NOT_BASIS_MARK, r.stdout)
        self.assertIn("快检结果不可作为提交依据", r.stdout)
        self.assertIn("快检通过不等于可以提交", r.stdout)
        self.assertIn("质量门禁快检通过", r.stdout)

    def test_only_modes_stay_exclusive_single_stage(self):
        """--only-* 仍是互斥的 MODE 分支：只跑一个阶段，且不被 --fast 影响。"""
        for mode, label in (("--only-idempotence", "幂等"),
                            ("--only-doc-lifecycle", "文档生命周期（shadow）")):
            with self.subTest(mode=mode):
                r = _run_harness(self.script, mode)
                self.assertEqual(r.returncode, 0, r.stdout[-400:])
                self.assertEqual(self._passed(r.stdout), [label])

    def test_only_mode_ignores_fast_flag(self):
        """--fast 只作用于全量阶段表；与 --only-* 同用时明确告知已忽略。"""
        r = _run_harness(self.script, "--only-idempotence", "--fast")
        self.assertEqual(r.returncode, 0, r.stdout[-400:])
        self.assertEqual(self._passed(r.stdout), ["幂等"])
        self.assertIn("已忽略快检旗标", r.stdout)

    def test_strict_flag_stays_independent(self):
        """--strict 是扫全部 args 的独立旗标：全量跑全部阶段；--fast 时跑快检子集。"""
        fast_expected = _fast_stage_count(self.text)
        r = _run_harness(self.script, "--strict")
        self.assertEqual(len(self._passed(r.stdout)), len(self.rows))
        r = _run_harness(self.script, "--fast", "--strict")
        self.assertEqual(len(self._passed(r.stdout)), fast_expected)
        r = _run_harness(self.script, "--strict", "--fast")
        self.assertEqual(len(self._passed(r.stdout)), fast_expected)

    def test_fast_runs_real_sync_and_hygiene_stages(self):
        """真跑「同步」「卫生」两个阶段：证明快检里它们不是摆设，真跑会红。"""
        text = self.text
        parts = []
        parts.append("#!/usr/bin/env bash")
        parts.append("set -uo pipefail")
        parts.append(f'cd "{ROOT}"')
        parts.append('BOARD="$(python3 scripts/board_path.py --target . --resolved)"')
        parts.append('BOARD_NAME="$(python3 scripts/board_path.py --target . --filename)"')
        parts.append("FAILURES=0")
        parts.append("\n".join(re.findall(r"^(?:note|pass|fail)\(\)\{.*?\}$", text, re.M)))
        parts.append(_function_def(text, "stage_sync"))
        parts.append(_function_def(text, "stage_hygiene"))
        parts.append("stage_sync; rc_sync=$?")
        parts.append("stage_hygiene; rc_hygiene=$?")
        parts.append('echo "rc_sync=$rc_sync rc_hygiene=$rc_hygiene"')
        parts.append('[ "$rc_sync" -eq 0 ] && [ "$rc_hygiene" -eq 0 ]')
        script = Path(self._tmp.name) / "real_stages.sh"
        script.write_text("\n".join(parts) + "\n", encoding="utf-8")
        r = subprocess.run(["bash", str(script)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stdout[-800:] + r.stderr[-400:])
        self.assertIn("看板 EMBED 与账本一致", r.stdout)
        self.assertIn("脱敏无残留；文档内链全部有效", r.stdout)


class SampleRunJobsTest(unittest.TestCase):
    """样本项目产证不继承本仓的并行开关。"""

    def test_evidence_stage_runs_sample_serially(self):
        with tempfile.TemporaryDirectory() as td:
            script = Path(td) / "evidence_stage.sh"
            script.write_text("\n".join([
                "set -uo pipefail",
                "note(){ :; }",
                'build_sample(){ echo "$1/proj"; }',
                'python3(){ echo "jobs=${LEDGER_TEST_JOBS:-unset}"; return 1; }',
                _function_def(_read(), "stage_evidence"),
                "stage_evidence",
            ]) + "\n", encoding="utf-8")
            r = subprocess.run(["bash", str(script)], capture_output=True, text=True,
                               env=dict(os.environ, LEDGER_TEST_JOBS="auto"))
        self.assertIn("jobs=1", r.stdout, r.stdout + r.stderr)


class RebuildAllStageTest(unittest.TestCase):
    """「全链一致性」阶段必须真跑得起来 —— 新增门禁阶段最容易被漏掉的一类 bug：

    阶段体里把 JSON 用 `printf ... | python3 - <<'PY'` 传给解析器时，
    **heredoc 会抢走 stdin**（python 读到的是脚本文本而非 JSON），
    于是阶段永远读不到 JSON、永远判「工具报错」→ 门禁恒红。
    这条测试真跑阶段函数，防止这类问题复发。

    另外覆盖 D-1：阶段必须分清**三态**——待办（needs_run）判绿、
    坏掉（failed / invalid / 复评后仍不一致）与无法评估（入口 exit 1 /
    前置不满足 / JSON 不可解析 / 入口不存在）判红。
    只看 failed/invalid 计数的旧实现会在链真的坏了的时候报绿（阶段级假绿）。
    """

    def setUp(self):
        self.text = _read()
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def _harness(self, workdir: Path) -> Path:
        parts = [
            "#!/usr/bin/env bash",
            "set -uo pipefail",
            f'cd "{workdir}"',
            # 与门禁的 select_python 同义：不靠 PATH 上的 python3（可能低于 3.10）。
            f'python3(){{ {shlex.quote(sys.executable)} "$@"; }}',
            "FAILURES=0",
            "\n".join(re.findall(r"^(?:note|pass|fail)\(\)\{.*?\}$", self.text, re.M)),
            _function_def(self.text, "stage_rebuild_all"),
            "stage_rebuild_all",
        ]
        script = Path(self._tmp.name) / "rebuild_stage.sh"
        script.write_text("\n".join(parts) + "\n", encoding="utf-8")
        return script

    def _work(self, name: str) -> Path:
        work = Path(self._tmp.name) / name
        work.mkdir(parents=True, exist_ok=True)
        return work

    def _fake_entry(self, work: Path, source: str) -> None:
        """在 work 里放一个假的重算入口（可控其输出与退出码）。"""
        (work / "scripts").mkdir(parents=True, exist_ok=True)
        (work / "scripts" / "rebuild_all.py").write_text(source, encoding="utf-8")

    def _run(self, work: Path) -> subprocess.CompletedProcess:
        return subprocess.run(["bash", str(self._harness(work))],
                              capture_output=True, text=True)

    # ---- 接线与三态判定 ----

    def test_stage_is_wired_into_gate(self):
        """入口必须接进阶段表、且门禁真的会调它（接线证据）。

        **为什么不能在真仓上真跑入口来证明「它是绿的」**：
        产证期间真仓正处于「半更新」过渡态（账本正在被重算、护栏暂时红）。
        入口 --check 读到的是一个**过渡态**的仓 → 判「链有漂移」→ 阶段判红 →
        「真仓此刻是绿的」这个断言被打破。更糟的是它会**自我维持**：这条用例失败
        → 产证报告 overall=fail → 链更红 → 下一轮产证它继续失败。

        所以分工是：**真仓上只验接线（静态 + dispatch）**，链健康/链坏的行为
        用临时目录里的假入口验（见下面两条）。这样证据强度不减反增：
        多了一条「链坏必须红」的真实路径。
        """
        rows = _parse_table(self.text)
        self.assertIn("stage_rebuild_all", [r[1] for r in rows],
                      "入口未接进门禁阶段表 —— 它会变成第二事实源")
        self.assertIn("stage_rebuild_all(){", self.text,
                      "阶段函数 stage_rebuild_all 未定义")
        # 阶段体必须真的调入口：路径写错 = 阶段对着空气评估链
        body = _function_def(self.text, "stage_rebuild_all")
        self.assertIn("scripts/rebuild_all.py", body,
                      "阶段体没有调用重算入口 —— 它在对着空气评估链")
        # dispatch 证据：桩化阶段函数后跑一遍 --fast，「全链一致性」必须被调到
        with tempfile.TemporaryDirectory() as td:
            script = _build_harness(Path(td), self.text, rows)
            r = _run_harness(script, "--fast")
        self.assertEqual(r.returncode, 0, r.stdout[-600:] + r.stderr[-400:])
        self.assertIn("全链一致性", r.stdout,
                      "门禁 dispatch 没有调用「全链一致性」阶段")

    def test_stage_passes_when_chain_is_healthy(self):
        """链健康时阶段必须判绿（真实阶段体 + 临时目录里的假入口）。

        假入口输出「全链一致」的 JSON：failed/invalid/needs_run 全 0、exit 0、
        护栏全过。这才是「链健康」在入口输出里的样子。
        """
        work = self._work("healthy")
        self._fake_entry(
            work,
            "import json\n"
            "print(json.dumps({'exit_code': 0,\n"
            "                  'summary': {'ran': 1, 'skipped': 6, 'failed': 0,\n"
            "                               'needs_run': 0, 'invalid': 0, 'n/a': 1},\n"
            "                  'stages': [{'status': 'ran', 'id': 'S0',\n"
            "                              'name': '预检', 'reason': '前置齐备'}]}))\n")
        r = self._run(work)
        self.assertEqual(r.returncode, 0,
                         "链健康却判红：" + r.stdout[-600:] + r.stderr[-400:])
        self.assertIn("全链状态", r.stdout)

    def test_stage_runs_against_real_repo_without_depending_on_its_state(self):
        """真仓上真跑入口，但**只断言它给出了可解析的判定**，不断言绿。

        这条保留「入口在真仓上跑得起来」这个证据（路径对、输出是合法 JSON、
        判定逻辑没崩、判红时会说清为什么），但不断言「真仓此刻是绿的」——
        那是自指：产证期间真仓本来就不是绿的。
        """
        r = subprocess.run(["bash", str(self._harness(ROOT))],
                           capture_output=True, text=True)
        self.assertIn("全链状态", r.stdout,
                      "阶段在真仓上没有给出判定：" + r.stdout[-400:])
        self.assertIn(r.returncode, (0, 1),
                      f"阶段退出码只能是 0/1，实得 {r.returncode}")
        if r.returncode != 0:
            self.assertRegex(r.stdout, r"(?m)^\s+- ",
                             "判红时必须逐条说明理由，不能沉默地红")

    def test_stage_fails_when_chain_is_broken(self):
        """负向：链真的坏了（failed>0）时阶段必须红 —— 证明它看计数不看退出码。"""
        work = self._work("broken")
        self._fake_entry(
            work,
            "import json\n"
            "print(json.dumps({'summary': {'failed': 1, 'invalid': 0, 'needs_run': 0},\n"
            "                  'stages': [{'status': 'failed', 'id': 'S3',\n"
            "                              'name': '产证', 'reason': '假的失败'}]}))\n")
        r = self._run(work)
        self.assertNotEqual(r.returncode, 0,
                            "链坏了却判通过 —— 门禁会变成假绿")
        self.assertIn("S3", r.stdout)

    def test_stage_fails_when_entry_cannot_evaluate(self):
        """负向一（D-1 复现 1）：入口 exit 1（S0 前置不满足）必须判红。

        这是 QA 实测的阶段级假绿：入口说「链无法评估」，旧阶段却只数
        failed/invalid，于是报「待跑 N 阶段 · 失败 0」并判绿。
        """
        work = self._work("cannot_evaluate")
        self._fake_entry(
            work,
            "import json\n"
            "print(json.dumps({'exit_code': 1,\n"
            "                  'summary': {'failed': 0, 'invalid': 0, 'needs_run': 3},\n"
            "                  'stages': [{'status': 'precondition', 'id': 'S0',\n"
            "                              'name': '预检',\n"
            "                              'reason': '前置不满足：缺少测试目录：tests/'}]}))\n"
            "raise SystemExit(1)\n")
        r = self._run(work)
        self.assertNotEqual(r.returncode, 0,
                            "入口 exit 1（前置不满足）却判通过 —— 工具坏了属于流程坏了")
        self.assertIn("无法评估", r.stdout)

    def test_stage_fails_when_precondition_counted(self):
        """summary.precondition 计数非零 → 判红（不依赖退出码也能看出前置不满足）。"""
        work = self._work("precondition_count")
        self._fake_entry(
            work,
            "import json\n"
            "print(json.dumps({'exit_code': 0,\n"
            "                  'summary': {'failed': 0, 'invalid': 0, 'needs_run': 0,\n"
            "                               'precondition': 1},\n"
            "                  'stages': [{'status': 'precondition', 'id': 'S0',\n"
            "                              'name': '预检', 'reason': '前置不满足'}]}))\n")
        r = self._run(work)
        self.assertNotEqual(r.returncode, 0,
                            "前置不满足却判通过 —— 链根本没被评估过")

    def test_stage_fails_when_guardrails_broken(self):
        """负向二（D-1 复现 2）：投影摘要算错 → 账本 32 条不变量破 → 判红。

        这类损坏「重算也修不好」（事实源没变，是派生物本身算错了），
        与「改了代码还没重算」的待办不同，必须判红。
        """
        work = self._work("guardrails_broken")
        self._fake_entry(
            work,
            "import json\n"
            "print(json.dumps({'exit_code': 2,\n"
            "                  'summary': {'failed': 0, 'invalid': 0, 'needs_run': 1},\n"
            "                  'stages': [{'status': 'needs_run', 'id': 'S5',\n"
            "                              'name': '账本校验',\n"
            "                              'reason': '完成判据不成立：guardrails_all_ok',\n"
            "                              'evidence': {'checks': {\n"
            "                                  'ledger_recomputable': True,\n"
            "                                  'guardrails_all_ok': False}}}]}))\n"
            "raise SystemExit(2)\n")
        r = self._run(work)
        self.assertNotEqual(r.returncode, 0,
                            "账本不变量破了却判通过 —— 复评后仍不一致就是坏掉")

    def test_stage_passes_when_only_pending(self):
        """待办不是坏掉：needs_run>0 且没别的毛病 → 判绿。

        负向证明：把「坏掉」的判据去掉（needs_run>0 就红），本断言必须失效。
        """
        work = self._work("pending_only")
        self._fake_entry(
            work,
            "import json\n"
            "print(json.dumps({'exit_code': 2,\n"
            "                  'summary': {'failed': 0, 'invalid': 0, 'needs_run': 1},\n"
            "                  'stages': [{'status': 'needs_run', 'id': 'S3',\n"
            "                              'name': '产证',\n"
            "                              'reason': '完成判据不成立：file_map_equal',\n"
            "                              'evidence': {'checks': {\n"
            "                                  'file_map_equal': False,\n"
            "                                  'overall_pass': True}}}]}))\n"
            "raise SystemExit(2)\n")
        r = self._run(work)
        self.assertEqual(r.returncode, 0,
                         "只是待办（改了代码还没重算）却判红 —— 门禁会变成噪音")
        self.assertIn("待办", r.stdout)

    def test_stage_fails_when_json_unparsable(self):
        """负向三：入口输出非法 JSON（工具报错）→ 判红，不能静默跳过。"""
        work = self._work("garbage")
        self._fake_entry(work, "print('boom: 工具炸了')\nraise SystemExit(1)\n")
        r = self._run(work)
        self.assertNotEqual(r.returncode, 0,
                            "入口输出不可解析却判通过 —— 工具坏了不能当没事")

    def test_stage_fails_when_entry_missing(self):
        """负向四：入口不存在 → 判红（没有工具就没人盯派生物是否同代）。"""
        work = self._work("no_entry")
        r = self._run(work)
        self.assertNotEqual(r.returncode, 0,
                            "入口不存在却判通过 —— 这一关等于没设")

    def test_stage_fails_when_tool_error_exit_code(self):
        """负向五：入口 exit 3（工具报错）→ 判红。"""
        work = self._work("tool_error")
        self._fake_entry(
            work,
            "import json\n"
            "print(json.dumps({'exit_code': 3,\n"
            "                  'summary': {'failed': 1, 'invalid': 0, 'needs_run': 0},\n"
            "                  'stages': [{'status': 'failed', 'id': 'S5',\n"
            "                              'name': '账本校验',\n"
            "                              'reason': 'verify_ledger 未产出可解析 JSON'}]}))\n"
            "raise SystemExit(3)\n")
        r = self._run(work)
        self.assertNotEqual(r.returncode, 0,
                            "入口 exit 3（工具报错）却判通过 —— 工具坏了不算没事")

    def test_stage_keeps_entry_exit_code(self):
        """入口退出码必须留住：兜底 true 会把它吞掉（D-1 的成因）。

        查的是**代码形状**（捕获输出的那行不得带 `|| true` 兜底），
        不是注释里的字样——否则这条断言会被自己的说明文字绊倒。
        """
        body = _function_def(self.text, "stage_rebuild_all")
        self.assertNotRegex(
            body, r'out="[^"]*"\s*\|\|\s*true',
            "捕获入口输出的那行不得用兜底 true：它会吞掉入口退出码，"
            "于是「前置不满足」与「链有漂移」分不开")
        self.assertIn("rc=$?", body, "阶段必须取回入口退出码")

    def test_stage_output_shows_which_state(self):
        """输出必须让人看出是哪一种：待办 N / 失败 N / 作废 N / 无法评估 N。"""
        work = self._work("states")
        self._fake_entry(
            work,
            "import json\n"
            "print(json.dumps({'exit_code': 1,\n"
            "                  'summary': {'failed': 2, 'invalid': 1, 'needs_run': 3,\n"
            "                               'precondition': 1},\n"
            "                  'stages': [{'status': 'failed', 'id': 'S3',\n"
            "                              'name': '产证', 'reason': '炸了'}]}))\n"
            "raise SystemExit(1)\n")
        r = self._run(work)
        for token in ("待办", "失败", "作废", "无法评估"):
            self.assertIn(token, r.stdout, f"输出没说出「{token}」这一态")


class StageTestsBodyTest(unittest.TestCase):
    """stage_tests 的降本语义：复用 S3 报告 + 实时摘要复算 + 枚举核对。"""

    def setUp(self):
        self.text = _read()
        self.body = _function_def(self.text, "stage_tests")

    def test_reuses_s3_report_and_recomputes_binding(self):
        self.assertIn("governance/test_report.json", self.body,
                      "必须复用 rebuild_all S3 的权威报告")
        self.assertIn("label') == 'project'", self.body,
                      "必须确认报告来自 S3，不是别的执行口径")
        self.assertNotIn("scripts/run_tests.py", self.body,
                         "测试阶段不得再执行 run_tests.py（那是 S3 的职责）")
        self.assertIn("compute_binding_map", self.body,
                      "必须实时复算测试文件绑定，否则陈旧报告会假绿")
        self.assertIn("aggregate_digest", self.body,
                      "必须复算聚合摘要并与报告比对")
        self.assertIn("assert r['overall'] == 'pass'", self.body,
                      "复用报告仍必须判 pass")
        self.assertIn("TestLoader().discover", self.body,
                      "第二口径仍要做枚举核对")
        self.assertNotIn("-m unittest discover", self.body,
                         "不得再跑第二遍完整用例")
        self.assertNotIn("runner.run", self.body,
                         "枚举阶段不得执行测试")

    def test_runs_the_whole_suite_in_parallel_not_a_sample(self):
        """抽样重跑挡不住没抽到的红用例：本机绿灯要代表全部用例都跑过。"""
        self.assertIn("\n  run_all_tests\n", self.body)
        self.assertIn("python3 scripts/run_tests_parallel.py",
                      _function_def(self.text, "run_all_tests"))
        for gone in ("LEDGER_SAMPLE_TESTS", "random.Random", ".sample("):
            self.assertNotIn(gone, self.body, f"抽样残留：{gone}")

    def test_rerun_is_skipped_only_in_ci_and_only_when_asked(self):
        """CI 同一 job 刚实跑过全量时才不重跑；本机设了变数也照跑。"""
        script = (_function_def(self.text, "run_all_tests")
                  + '\npython3(){ echo RAN; }\nrun_all_tests\n')
        for extra, ran in (({}, True), ({"LEDGER_GATE_SKIP_RERUN": "1"}, True),
                           ({"GITHUB_ACTIONS": "true"}, True),
                           ({"GITHUB_ACTIONS": "true", "LEDGER_GATE_SKIP_RERUN": "1"}, False)):
            with self.subTest(env=extra):
                env = {k: v for k, v in os.environ.items()
                       if k not in ("GITHUB_ACTIONS", "LEDGER_GATE_SKIP_RERUN")}
                r = subprocess.run(["bash", "-c", script], capture_output=True, text=True,
                                   env={**env, **extra})
                self.assertEqual(r.returncode, 0, r.stderr)
                self.assertEqual("RAN" in r.stdout, ran, r.stdout)

    def test_enumeration_guards_set_and_count_not_subset(self):
        self.assertIn("assert enumerated == inputs", self.body,
                      "必须断言文件集合相等（不是子集、也不只是数量相等）")
        self.assertIn("assert len(cases) == r['summary']['total']", self.body,
                      "必须断言枚举用例数等于报告总数")
        self.assertIn("assert len(inputs) == declared", self.body,
                      "原有的 MODULES.json 文件数不变量必须保留")
        for weak in ("issubset", "only_discover <= inputs", "only_report <= inputs"):
            self.assertNotIn(weak, self.body, f"保护强度被放宽为：{weak}")

    def test_display_name_says_reuse_not_dual_green(self):
        note_line = next(line for line in self.body.splitlines()
                         if line.strip().startswith("note '"))
        for token in ("复用", "实时摘要复算", "枚举核对"):
            self.assertIn(token, note_line, f"阶段显示名没说清现在守的是：{token}")
        for stale in ("双口径", "都绿", "两个装载器", "单次执行"):
            self.assertNotIn(stale, note_line, f"阶段显示名仍在宣称旧语义：{stale}")

    def test_shadow_stage_never_changes_exit_code(self):
        body = _function_def(self.text, "stage_evidence_strength")
        self.assertIn("scripts/evidence_strength.py", body)
        self.assertIn("[EVID-STRENGTH]", body)
        self.assertIn("return 0", body)
        self.assertNotIn("FAILURES=$((FAILURES+1))", body,
                         "shadow 阶段不得计入门禁失败")
        rows = _parse_table(self.text)
        self.assertIn("stage_evidence_strength", {r[1] for r in rows})
        self.assertEqual([r[1] for r in rows[-3:]],
                         ["stage_evidence_strength", "stage_live_docs", "stage_append_only"],
                         "新增阶段只能追加在阶段表末尾，避免打乱既有汇总顺序")


class CostFactsTest(unittest.TestCase):
    """门禁耗时的成本事实：单一来源 + 不得留过期数字。

    过期的耗时不只是「不准」——它会让下一个人的成本估算建立在错误前提上
    （以为全量 7 分钟而实际 71 分钟），比没有数字更糟。
    """

    def _costs(self) -> dict:
        text = _read()
        out = {}
        for name in ("FULL_GATE_COST", "FAST_GATE_COST"):
            m = re.search(rf'^{name}="([^"]*)"$', text, re.M)
            self.assertIsNotNone(m, f"check.sh 缺少耗时常量 {name}")
            out[name] = m.group(1)
        return out

    def test_help_shows_measured_cost(self):
        costs = self._costs()
        r = subprocess.run(["bash", str(CHECK_SH), "--help"],
                           capture_output=True, text=True, cwd=str(ROOT))
        self.assertEqual(r.returncode, 0, r.stdout[-400:] + r.stderr[-400:])
        self.assertIn(costs["FULL_GATE_COST"], r.stdout)
        self.assertIn(costs["FAST_GATE_COST"], r.stdout)
        self.assertIn("实测", r.stdout,
                      "耗时必须标明是实测值，不能让人把它当承诺")

    def test_fast_banner_uses_same_cost_constant(self):
        """快检横幅与 --help 必须用同一个常量：两处各写一个数字，迟早只改一处。"""
        costs = self._costs()
        text = _read()
        rows = _parse_table(text)
        with tempfile.TemporaryDirectory() as td:
            script = _build_harness(Path(td), text, rows)
            r = _run_harness(script, "--fast")
        self.assertEqual(r.returncode, 0, r.stdout[-600:] + r.stderr[-400:])
        self.assertIn(costs["FULL_GATE_COST"], r.stdout,
                      "快检横幅里的全量耗时与 --help 不是同一个来源")

    def test_no_stale_cost_numbers(self):
        """旧的实测值不得留在 check.sh 里（它们是过期事实，不是保守估计）。"""
        text = _read()
        for stale in ("445s", "约 45s", "400s", "50s 级"):
            self.assertNotIn(stale, text,
                             f"过期的耗时数字「{stale}」还在 check.sh 里")
        self.assertIn("以实测为准", text,
                      "耗时要说明以实测为准，避免被当成固定承诺")


if __name__ == "__main__":
    unittest.main()
