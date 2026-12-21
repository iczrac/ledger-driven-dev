#!/usr/bin/env python3
"""从真实文件系统证据生成能力模型（编码 + 完成度 + 嵌套组件树 + 文档索引）。

这是 ledger-driven-dev 方法的核心生成器。它把「项目做了什么、做到什么程度、
对应哪些文档、下一步该干什么」从散落的报告里收敛成一份可机读的账本，
再由看板渲染成可视化，供人查阅、供 AI 规划与编码。

设计原则
--------
1. 完成度不手填：由证据（契约/源码/单测/测试记录/治理门禁）自动判定 L0-L5。
2. 编码稳定：四段式 {项目}.{模块}.{能力域}.{序号}，不随名称变化。
3. 可复算：重跑即刷新；证据消失则等级自动回落。
4. 单一事实源：结果写入 DECISION_LEDGER.json 的 capability_model + architecture。
5. 索引可见：能力/规划都能点开对应文档，组件以真实嵌套树呈现。
6. 路径全集取自仓库：只引用 git 已跟踪的路径（见 RepoScope）。账本描述的是
   「仓库里有什么」，不是「这台机器上有什么」——否则干净检出必红、本机常绿。

用法
----
    python3 build_capability_model.py --root .
    python3 build_capability_model.py --root . --dry-run
    python3 build_capability_model.py --root . --registry custom.json --ledger out.json --no-board
    python3 build_capability_model.py --root . --expect-fingerprint <fp> --strict-evidence

配置
----
项目定义放在 <root>/governance/registry.json（可用 --registry 覆盖），格式见
templates/registry.example.json。

依赖：仅标准库。
"""
from __future__ import annotations

import sys as _sys  # ldd-pycheck：入口版本检查（tests/adoption 逐脚本核对）
if _sys.version_info < (3, 10):
    import os as _os
    _found = {}
    for _d in _os.environ.get("PATH", "").split(_os.pathsep):
        try:
            _names = _os.listdir(_d)
        except OSError:
            continue
        for _f in _names:
            _v = _f[8:]
            if (_f.startswith("python3.") and _v.isdigit() and int(_v) >= 10
                    and _os.access(_os.path.join(_d, _f), _os.X_OK)):
                _found.setdefault(int(_v), _os.path.join(_d, _f))
    _alts = [_found[_k] for _k in sorted(_found, reverse=True)]
    _sys.stderr.write(
        "[python] FAIL: 需要 Python ≥ 3.10，当前 %d.%d（%s）。%s用环境变量指定解释器："
        "PYTHON=<解释器路径>，并用它运行本脚本（例如 $PYTHON %s ...）。\n"
        % (_sys.version_info[0], _sys.version_info[1], _sys.executable,
           ("本机找得到：" + "、".join(_alts) + "。") if _alts else "", __file__))
    raise SystemExit(2)

import argparse
import ast
import hashlib
import json
import math
import os
import re
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

# v2.0.1：唯一 registry codec。脚本被复制到目标项目时，sys.path[0] 是脚本目录；
# 被测试以 spec 方式加载时，显式补同目录，避免第二套编码实现。
try:
    from registry_codec import cap_code as codec_cap_code
    from registry_codec import code_namespace as _codec_code_namespace
    from registry_codec import normalize_projects
    from registry_codec import projection_opted_out
    from registry_codec import (drift_message, is_default_registry,
                                managed_by_blueprint, registry_drift)
    from registry_codec import (NOTE_STALE_DAYS, card_note_scopes, confirmed_notes, lesson_notes,
                                lesson_view, stale_notes)
except ModuleNotFoundError:  # pragma: no cover - 仅在 spec 加载路径触发
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from registry_codec import cap_code as codec_cap_code
    from registry_codec import code_namespace as _codec_code_namespace
    from registry_codec import normalize_projects
    from registry_codec import projection_opted_out
    from registry_codec import (drift_message, is_default_registry,
                                managed_by_blueprint, registry_drift)
    from registry_codec import (NOTE_STALE_DAYS, card_note_scopes, confirmed_notes, lesson_notes,
                                lesson_view, stale_notes)

# v2.32.0：目标对齐窗口投影器。治理副本与 method 侧共用同一实现。
try:
    from goal_window import GOAL_WINDOW_RE, build_goal_window, inject as inject_goal_window
except ModuleNotFoundError:  # pragma: no cover - spec 加载路径
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from goal_window import GOAL_WINDOW_RE, build_goal_window, inject as inject_goal_window

# 符号级证据绑定（v2.1.2 advisory → v2.2.0 硬门禁）。独立模块：生成器主体
# 必须保持在模块大小硬限之下。硬门禁在 build() 内基于实际证据执行；
# binding_advisory() 仍是旁路观察（读 registry 声明，供人审报告）。
try:
    from binding_advisory import binding_advisory as _binding_advisory
    from binding_advisory import print_binding_advisory as _print_binding_advisory
    from binding_advisory import SymbolIndex as _SymbolIndex
    from binding_advisory import binding_status_of_tests as _binding_status_of_tests
except ModuleNotFoundError:  # pragma: no cover - 仅在 spec 加载路径触发
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from binding_advisory import binding_advisory as _binding_advisory
    from binding_advisory import print_binding_advisory as _print_binding_advisory
    from binding_advisory import SymbolIndex as _SymbolIndex
    from binding_advisory import binding_status_of_tests as _binding_status_of_tests
# 派生 issue（v2.3.0）：issue_set = h(binding_status)，非手工第二事实源。
try:
    from derived_issues import sync_derived_issues as _sync_derived_issues
    from derived_issues import caps_of_model as _caps_of_model
    from derived_issues import check_issues as _check_issues
except ModuleNotFoundError:  # pragma: no cover
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from derived_issues import sync_derived_issues as _sync_derived_issues
    from derived_issues import caps_of_model as _caps_of_model
    from derived_issues import check_issues as _check_issues

# 看板路径唯一解析层：与校验器共用，避免生成器/校验器各写一份 index.html。
try:
    from board_path import filename_for as board_filename_for
    from board_path import resolve as board_resolve
except ModuleNotFoundError:  # pragma: no cover
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from board_path import filename_for as board_filename_for
    from board_path import resolve as board_resolve

# 场景预检契约：与 scenario_guard.py 保持一致；跨版本直写会破坏历史语义。
SUPPORTED_LEDGER_VERSIONS = {"1.0"}

# ---- 成熟度定义（可机判定的证据规则）----
LEVELS = {
    0: {"code": "L0", "name": "规划中", "rule": "仅出现在规划文档，无契约/源码"},
    1: {"code": "L1", "name": "契约已定", "rule": "contracts/ 目录有契约文件"},
    2: {"code": "L2", "name": "代码已落地", "rule": "src/ 有对应实现模块"},
    3: {"code": "L3", "name": "单测覆盖", "rule": "tests/unit/ 有对应测试"},
    4: {"code": "L4", "name": "运行验证", "rule": "docs/test_records/ 有测试记录"},
    5: {"code": "L5", "name": "生产闭环",
        "rule": "governance_gate 开启 + 与当前实现版本绑定的独立运行证据（ledger_runtime.py record）"},
}
LEVELS_CAVEAT = ("L5 只授予配置了 governance_gate=true、且已有与当前实现版本绑定的"
                 "独立运行证据（非测试运行）的能力；其他一律最高 L4。")

# ---- 分析层（v2.11.0）----
# 健康度不是新事实，而是把已有账本字段按固定权重投影成一个可读分数。
# 权重固定、可复算；前端 What-if 必须用同一组权重，否则预览会变成第二套判定。
HEALTH_DIMENSION_WEIGHTS = {
    "evidence_freshness": 0.20,
    "test_pass_rate": 0.25,
    "decision_backlog": 0.15,
    "verified_coverage": 0.20,
    "work_health": 0.20,
}
HEALTH_METHOD = (
    "加权投影：证据新鲜度20% + 测试通过率25% + 决策积压15% + "
    "verified 覆盖20% + 工作健康20%；各项 0-100，全部来自账本现有字段；"
    "n/a 维度不计入，其余按有效权重重正规律，并同时显示覆盖维数。"
)


def round_half_up(value: float, digits: int = 1) -> float:
    """四舍五入（half-up），与前端 Math.round(n*10)/10 同口径。"""
    factor = 10 ** digits
    return math.floor(float(value) * factor + 0.5) / factor


ANALYTICS_SCHEMA = "maturity-analytics/1"
# v2.12.0：D3 消费的追溯树投影。保持 ANALYTICS_SCHEMA 不变（老看板仍能读
# maturity/health），新字段带自己的子 schema；缺失即为旧账本，由前端降级。
LINEAGE_SCHEMA = "trace-lineage/1"
LINEAGE_GROUP_LIMIT = 6
FRESHNESS_SCORE = {"fresh": 100.0, "stale": 50.0, "unbound": 20.0}

# ---- 证据分层（evidence tier）----
# 与成熟度正交：level 回答"做到哪一级"，tier 回答"这一级的证据是声明还是实测"。
# declared = 证据文件存在（生成器扫描可见）；verified = 有通过的测试报告证明其真跑过。
EVIDENCE_TIER_SPEC = {
    "purpose": "区分『写了测试文件』『测试真实通过』『测试测的就是本能力』，消除假绿灯。",
    "tiers": {
        "declared": "证据文件存在，但缺通过报告、或符号绑定非 bound（默认，向后兼容）。",
        "verified": "双条件：测试报告有 pass 记录，且符号级绑定证明该测试测的是本能力实现（binding_status=bound）。",
    },
    "source": "测试报告由 scripts/run_tests.py 生成（标准库 unittest），经 --test-report 传入。",
    "matching": "报告 cases[].file 与能力 unit_test 证据路径的 basename 匹配，且 status=pass、overall=pass。",
    "binding": "v2.2.0 硬门禁：测试 import 沿 __init__ 再导出链解析到 impl 文件即 bound；via1/unbound/no_impl/no_tests 一律不升级。绑定是必要条件非充分条件。",
    "rule": "tier 只升不假：无报告、缺 pass 记录、或绑定非 bound 一律 declared；报告 fail/error 不得升级任何能力。",
    "invariant": "verified 必须同时有真实通过用例与 bound 绑定；任一消失则回落 declared。",
}

# ---- 历史层 / 经验层规范（写入账本，供人、AI、校验器共同消费）----
HISTORY_SPEC = {
    "purpose": "append-only 状态演进：只记录由证据/等级/文档真实变化驱动的事件，重跑不产生噪音。",
    "append_only": True,
    "fingerprint": "对派生状态（等级/完成度/证据路径/文档索引路径/决策引用）规范化排序后取 sha256 前 16 位；仅当与末事件不同才追加。",
    "replay": "每个事件携带 state_digest（当时完整能力状态），可重建任意时点快照。",
    "event_types": ["genesis", "change", "manual"],
    "invariant": "events[i].fingerprint_before == events[i-1].fingerprint_after；seq 从 1 连续递增。",
}
LESSONS_SPEC = {
    "purpose": "从历史沉淀可复用经验：机器识别候选信号，人/AI 确认后补充洞察与行动，任务卡自动携带相关经验。",
    "workflow": [
        "生成器从历史产生 candidates（降级 / 长期停滞 / 决策被取代），不替人下结论；",
        "同一根因只出一条候选：停滞信号按（缺失证据层级, 目标等级）聚成族候选，"
        "受影响能力点列在 affected_capabilities；",
        "候选 reason 只陈述事实（谁、缺哪一级证据、持续几个事件、当前等级与完成度），"
        "因果由人赋予意义；每条候选附可执行 next_action，指不出下一步的候选不产出；",
        "人将候选确认成 agent_notes 的 lesson 笔记（insight＋action），这是经验的唯一存放处；",
        "next_queue 按 scope 匹配 confirmed 经验并附到任务卡，让下一轮站在前人结论上开工。",
    ],
    "candidate_rules": ["downgrade", "stagnation", "superseded_decision"],
    "status": ["proposed", "confirmed", "archived"],
}

CODE_EXT = {".py", ".ts", ".tsx", ".js", ".jsx", ".go", ".rs", ".java",
            ".md", ".json", ".yaml", ".yml", ".toml", ".sql", ".html"}
KEY_RE = re.compile(
    r"(engine|core|runner|pipeline|registry|gateway|gate|contract|router|adapter|"
    r"service|store|repository|handler|validator|client|manager|controller)",
    re.I,
)
PLAN_RE = re.compile(r"(plan|roadmap|方案|规划|guide|workflow|spec|设计|治理)", re.I)


# ------------------------------ 路径工具 ------------------------------

def rel_path(repo_root: Path, p: Path) -> str:
    """统一成仓库根相对路径；无法相对时退回绝对路径。"""
    try:
        return str(p.relative_to(repo_root))
    except ValueError:
        return str(p)


class RepoScope:
    """路径全集：账本只允许引用「仓库里有的东西」。

    为什么需要它
    ------------
    生成器原先直接遍历文件系统，于是本机被 .gitignore 的运行产物（``data/``、
    ``logs/``、``*.egg-info``）和还没入库的临时测试也会被写进账本。结果是账本
    记录「这台机器上有什么」而不是「仓库里有什么」：本机永远绿，干净检出必红。
    这是最坏的一类绿灯——它只在作者机器上成立，别人一 clone 就是假的。

    做法
    ----
    文件全集取自 git index（``git ls-files``）。不在 index 里的路径一律看不见，
    因此本机与干净检出产出同一份结果，差异不再有藏身之处。

    降级
    ----
    非 git 环境（导出的 tarball、示例的临时副本）无法读 index，退回文件系统
    全集，并由 ``verified`` 标为 False——此时调用方必须打印警告，绝不假装
    「已核对过仓库」。
    """

    def __init__(self, root: Path):
        self.root = Path(root)
        self.files: set[str] | None = None
        self.dirs: set[str] = set()
        self.why = ""
        self._load()

    def _load(self) -> None:
        try:
            proc = subprocess.run(
                ["git", "-C", str(self.root), "ls-files", "-z"],
                capture_output=True, check=True,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            self.why = f"读不到 git index（{type(exc).__name__}），退回文件系统全集"
            return
        names = [n for n in proc.stdout.decode("utf-8", "replace").split("\0") if n]
        if not names:
            self.why = "git index 为空，退回文件系统全集"
            return
        self.files = set(names)
        for name in names:
            parent = name
            while "/" in parent:
                parent = parent.rsplit("/", 1)[0]
                self.dirs.add(parent)

    @property
    def verified(self) -> bool:
        """是否真的按仓库 index 收窄过（False 表示降级为文件系统全集）。"""
        return self.files is not None

    def has_file(self, rel: str) -> bool:
        return True if self.files is None else rel in self.files

    def has_dir(self, rel: str) -> bool:
        """目录里有已跟踪文件才算存在；空目录/纯产物目录不算。"""
        return True if self.files is None else rel.strip("/") in self.dirs

    def allows(self, p: Path) -> bool:
        """p 是文件或目录时，分别按 file/dir 判定。"""
        rel = rel_path(self.root, p).replace("\\", "/")
        return self.has_dir(rel) if p.is_dir() else self.has_file(rel)


def norm_existing_path(repo_root: Path, value: str, proj_rel: str,
                       scope: "RepoScope | None" = None) -> str:
    """证据路径可能是仓库根相对或项目根相对；归一到仓库根相对，并校验存在。

    scope 存在时，「存在但未入库」视同不存在：返回原值，让校验阶段把
    「registry 指向仓库外文件」这件事暴露出来，而不是悄悄写进账本。
    """
    def ok(p: Path) -> bool:
        return p.exists() and (scope is None or scope.allows(p))

    if ok(repo_root / value):
        return value
    cand = repo_root / proj_rel / value
    if ok(cand):
        return rel_path(repo_root, cand)
    return value  # 保留原值，让缺失在校验阶段暴露


# ------------------------------ 证据分层 ------------------------------

def check_freshness(report: dict, repo_root: Path, proj_rel: str = "",
                    scope: "RepoScope | None" = None) -> tuple[bool, str]:
    """校验报告的源码绑定摘要是否仍对应当前文件。

    防止「测试跑过之后又改了源码，却继续挂着 verified」的过期证据假绿灯。
    内容摘要而非时间戳：跨时区、同分钟重跑都不会误判。

    scope 存在时额外要求被绑定文件已入库：一份报告若绑定了仓库里没有的测试，
    它在别人机器上永远无法复现——那不是证据，只是一句本地断言。
    """
    binding = report.get("evidence_binding") or {}
    inputs = binding.get("inputs") or []
    if binding.get("algorithm") != "sha256-files-v1" or not inputs:
        return True, "unbound"
    for item in inputs:
        rel = str(item.get("path", ""))
        want = str(item.get("sha256", ""))
        if not rel or not want:
            return False, "invalid-input"
        cands = [repo_root / rel]
        if proj_rel:
            cands.append(repo_root / proj_rel / rel)
        hit = next((p for p in cands if p.is_file()), None)
        if hit is None:
            same_name = [p for p in repo_root.rglob(Path(rel).name)
                         if p.is_file() and (scope is None or scope.allows(p))]
            if len(same_name) == 1:
                hit = same_name[0]
        if hit is None:
            return False, "missing:" + Path(rel).name
        if scope is not None and not scope.allows(hit):
            # B6（反向回流）：未入库文件让 source_digest 不可复现，旧提示只说
            # untracked，使用者不知道下一步做什么。这里把关闭路径写进 detail。
            return False, (f"untracked:{Path(rel).name}"
                           f"（closure=git add {rel} 后重跑测试与生成器）")
        if hashlib.sha256(hit.read_bytes()).hexdigest() != want:
            return False, "changed:" + Path(rel).name
    return True, "fresh"


DEFAULT_TEST_REPORT_REL = "governance/test_report.json"


def resolve_test_report(cli_path: str | None, repo_root: Path) -> Path | None:
    """测试报告路径的唯一解析入口：显式参数 > 项目默认路径 > 无报告。

    B5（反向回流）：漏传 ``--test-report`` 时旧实现直接当「无报告」，证据全
    回落 declared；而 ``--check`` 与正常构建若一个传了参数一个没传，就会把
    同一份账本重算成两种等级、误报漂移。这里给默认路径一个显式契约：
    项目根下存在 ``governance/test_report.json`` 时自动采用；显式传参但文件
    不存在则 fail-closed，绝不再静默降级成 declared。
    """
    if cli_path:
        p = Path(cli_path).expanduser()
        if not p.is_absolute():
            p = repo_root / p
        if not p.is_file():
            raise SystemExit(
                f"[BLOCK] --test-report 指向的报告不存在：{p}；"
                "请修正路径或去掉该参数（不静默降级为 declared）")
        return p.resolve()
    default = repo_root / DEFAULT_TEST_REPORT_REL
    return default.resolve() if default.is_file() else None


def load_test_report(path: str | Path | None, repo_root: Path) -> dict | None:
    """加载测试报告；路径相对仓库根。报告无效/整体失败时返回 None（不升级任何证据）。"""
    if not path:
        return None
    p = Path(path)
    if not p.is_absolute():
        p = repo_root / p
    if not p.is_file():
        return None
    try:
        report = json.loads(p.read_text())
    except (OSError, json.JSONDecodeError):
        return None
    if report.get("schema") != "ledger-test-report/1":
        return None
    if report.get("overall") != "pass":
        return None
    if not isinstance(report.get("cases"), list):
        return None
    return report


def judge_tier(unit_tests: list[str], report: dict | None,
               binding_status: str | None = None) -> tuple[str, dict]:
    """判定能力点的证据分层，返回 (tier, 明细)。

    v2.2.0 硬门禁：verified 是**双条件**——测试报告有 pass 记录，且该测试
    经符号级绑定证明测的就是本能力的实现（binding_status == "bound"）。
    v2.1.x 只看报告 pass，导致「声明权 = 伪造权」：往 registry 塞一条 pass
    的测试路径即可刷 verified。绑定是必要条件：via1（隔一跳编排层）/
    unbound / no_impl 一律不升级，即使报告全绿。

    binding_status=None 是向后兼容的旧调用口径（v2.1.x 纯函数测试）；生成
    器 build() 总是传入从实际 unit_test 证据算出的真实状态。
    """
    if report is None or not unit_tests:
        return "declared", {"basis": "no_report" if report is None else "no_unit_test"}

    passed_files = {
        Path(c.get("file", "")).name
        for c in report["cases"]
        if c.get("status") == "pass" and c.get("file")
    }
    matched = [Path(u).name for u in unit_tests if Path(u).name in passed_files]
    if not matched:
        return "declared", {"basis": "no_matching_pass", "passed_files": sorted(passed_files)[:10]}
    # v2.2.0：绑定硬门禁。只有显式传了绑定状态且为 bound 才允许升级。
    if binding_status is not None and binding_status != "bound":
        return "declared", {
            "basis": "binding_not_bound",
            "binding_status": binding_status,
            "matched_tests": sorted(matched),
            "report_at": report.get("generated_at", ""),
            "report_label": report.get("label", ""),
        }
    return "verified", {
        "basis": "test_report_pass",
        "binding_status": binding_status or "unbound",
        "matched_tests": sorted(matched),
        "report_at": report.get("generated_at", ""),
        "report_label": report.get("label", ""),
    }


# ------------------------------ 证据扫描 ------------------------------

def glob_files(root: Path, patterns: list[str],
               scope: "RepoScope | None" = None) -> list[Path]:
    """按 glob 收集源码文件；scope 存在时只保留已入库路径。"""
    found: set[Path] = set()
    for pat in patterns:
        p = root / pat
        if p.is_file():
            found.add(p)
        if p.is_dir():
            found.update(x for x in p.glob("*") if x.is_file() and x.suffix in CODE_EXT)
        found.update(x for x in root.glob(pat) if x.is_file())
    if scope is not None:
        found = {x for x in found if scope.allows(x)}
    return sorted(found)


def resolve_declared(
    repo_root: Path, values: list, scope: "RepoScope | None", proj_rel: str = "",
) -> tuple[list[str], list[str]]:
    """把 registry 声明的路径解析为「存在且已入库」的仓库相对路径。

    返回 (命中, 缺失)。缺失项不静默丢弃——调用方必须打印告警，因为一条
    声明失效意味着该能力的证据链断了，等级应当如实回落。
    """
    hit: list[str] = []
    missing: list[str] = []
    for raw in values or []:
        s = str(raw).strip()
        if not s:
            continue
        cands = [repo_root / s]
        if proj_rel:
            cands.append(repo_root / proj_rel / s)
        p = next((c for c in cands if c.is_file()), None)
        if p is None or (scope is not None and not scope.allows(p)):
            missing.append(s)
            continue
        r = rel_path(repo_root, p)
        if r not in hit:
            hit.append(r)
    return hit, missing


def _project_trees(repo_root: Path, impl_globs: list[str] | None) -> list[Path]:
    """从 impl 声明前缀推导项目子树（``projects/<x>`` 或 ``examples/<x>``）。

    v2.1.0：项目根写 "." 时（多项目共仓），测试扫描必须限制在能力自己
    所属的项目里；否则 A 项目的关键词会匹配到 B 项目的同名测试。
    """
    trees: list[Path] = []
    for g in impl_globs or []:
        parts = Path(str(g)).parts
        if len(parts) >= 3 and parts[0] in {"projects", "examples"}:
            t = repo_root / parts[0] / parts[1]
            if t.is_dir() and t not in trees:
                trees.append(t)
    return trees


def _monorepo_dirs(repo_root: Path, configured: str,
                   scope: "RepoScope | None" = None,
                   impl_globs: list[str] | None = None) -> list[Path]:
    """把配置的单一目录展开为实际存在的扫描根。

    顺序：仓库根 → 项目子树（由 impl 声明推导）→ 旧的 monorepo 兜底。
    兜底仍保留，但只在无法从声明推导项目时使用；调用方会打印告警，
    避免「跨项目证据」在无声中发生。
    """
    primary = repo_root / configured
    if primary.is_dir() and (scope is None or scope.allows(primary)):
        return [primary]
    found: list[Path] = []
    for tree in _project_trees(repo_root, impl_globs):
        candidate = tree / configured
        if candidate.is_dir() and candidate not in found:
            if scope is not None and not scope.allows(candidate):
                continue
            found.append(candidate)
    if found:
        return found
    for container in ("projects", "examples"):
        base = repo_root / container
        if not base.is_dir():
            continue
        for child in sorted(base.iterdir()):
            if child.is_dir():
                candidate = child / configured
                if candidate.exists() and candidate not in found:
                    if scope is not None and not scope.allows(candidate):
                        continue
                    found.append(candidate)
    return found


def diff_projects(old_projects: list, new_projects: list) -> list[str]:
    """比较「已写账本」与「重新派生」的能力字段，返回差异描述。

    v2.1.0 的 --check 用它回答一个问题：账本还是不是 registry+仓库的函数？
    如果是，重算必须完全一致；如果不然，说明有人手改过账本，或者声明/证据
    在账本写完之后变了——两种都必须当场暴露。
    """
    def index(projects: list) -> dict[str, tuple]:
        out: dict[str, tuple] = {}
        for p in projects or []:
            for m in p.get("modules") or []:
                out["|module|" + str(m.get("code"))] = (
                    json.dumps(m.get("component_tree"), sort_keys=True, ensure_ascii=False),
                    json.dumps(m.get("doc_index"), sort_keys=True, ensure_ascii=False),
                )
                for c in m.get("caps") or []:
                    ev = c.get("evidence") or {}
                    out[str(c.get("code"))] = (
                        c.get("level"),
                        c.get("evidence_tier"),
                        tuple(ev.get("impl") or []),
                        tuple(ev.get("unit_test") or []),
                        tuple(ev.get("test_record") or []),
                    )
        return out

    a, b = index(old_projects), index(new_projects)
    drift: list[str] = []
    for code in sorted(set(a) - set(b)):
        drift.append(f"{code}: 账本有、重算无（声明已删除？）")
    for code in sorted(set(b) - set(a)):
        drift.append(f"{code}: 重算有、账本无（未提交生成结果）")
    for code in sorted(set(a) & set(b)):
        if a[code] != b[code]:
            drift.append(f"{code}: 账本 {a[code]} ≠ 重算 {b[code]}")
    return drift


def diff_queue_risk(ledger: dict, model: dict) -> list[str]:
    """队列成员与风险注解都必须可复算（含暂停范围：成员缺失也算漂移）。"""
    def index(cm: dict) -> dict[str, tuple]:
        return {
            str(t.get("code")): (t.get("risk_score"), t.get("risk_signal"),
                                 t.get("risk_evidence"))
            for t in (cm.get("next_queue") or []) if isinstance(t, dict)
        }

    a = index(ledger.get("capability_model") or {})
    b = index(model)
    return [f"next_queue[{code}]: 账本 {a[code]} ≠ 重算 {b[code]}"
            for code in sorted(set(a) | set(b)) if a.get(code) != b.get(code)]


def no_regress(old_ledger: dict, new_model: dict) -> list[str]:
    """重算不得降级任何能力的 level（v1.8.0 不降级硬门禁）。

    返回降级描述列表；非空即拒绝写盘。只比较 code→level_code，
    不改任何事实，纯判定。
    """
    old = {}
    for p in (old_ledger.get("capability_model") or {}).get("projects") or []:
        for m in p.get("modules") or []:
            for c in m.get("caps") or []:
                if c.get("code"):
                    old[c["code"]] = LEVELS_CODE(c.get("level"))
    errors = []
    for p in new_model.get("projects") or []:
        for m in p.get("modules") or []:
            for c in m.get("caps") or []:
                code = c.get("code")
                if code in old and LEVELS_CODE(c.get("level")) < old[code]:
                    errors.append(f"{code}: L{old[code]} → L{LEVELS_CODE(c.get('level'))}")
    return errors


def LEVELS_CODE(level) -> int:
    """level 可能是 int 或 'L5' 字符串，统一成整数。"""
    if isinstance(level, int):
        return level
    m = re.match(r"L(\d+)", str(level))
    return int(m.group(1)) if m else 0


def code_namespace(project_code: str, module_code: str) -> str:
    """v2.0.0 registry/2：返回 4 段编码的前两段命名空间。

    第一性原理：能力编码规范是 ``{项目}.{模块}.{域}.{序号}`` 恰好 4 段
    （见 verify_ledger.CODE_RE）。registry 有两种合法写法：
      - 单项目模板：``project.code=DEMO`` + ``module.code=DATA``（模块码不含项目段）
        → 命名空间 ``DEMO.DATA``；
      - 多项目 monorepo：``project.code=<ROOT>`` + ``module.code=<PROJ>.DATA``
        （模块码已含项目段）→ 命名空间直接用 ``<PROJ>.DATA``。

    判据：module_code 含 ``.`` 且首段为大写项目码时，视为已含项目段，直接用；
    否则补 ``project_code`` 前缀。绝不产生 5 段码或 ``<ROOT>.<ROOT>`` 前缀泄漏。
    """
    return _codec_code_namespace(project_code, module_code)


def impl_source_digest(repo_root: Path, proj_root: Path, impl_globs: list[str],
                       scope: "RepoScope | None" = None) -> str:
    """能力实现文件的版本摘要（L5 运行证据与之绑定）；生成器与 ledger_runtime.py 共用。"""
    from registry_codec import runtime_source_digest
    files = glob_files(proj_root, impl_globs, scope)
    return runtime_source_digest([
        (rel_path(repo_root, f), hashlib.sha256(Path(f).read_bytes()).hexdigest())
        for f in files if Path(f).is_file()])


def judge_runtime_evidence(repo_root: Path, proj_root: Path, gov_dir: str, code: str,
                           impl_globs: list[str], unit_tests: list[str],
                           scope: "RepoScope | None") -> tuple[dict | None, str]:
    """L5 运行证据：返回 (命中的证据摘要或 None, 没命中的原因)。"""
    from registry_codec import (current_runtime_run, runtime_record_rel,
                                validate_runtime_record)
    rel = runtime_record_rel(gov_dir, code)
    path = proj_root / rel
    if not path.is_file():
        return None, f"没有运行证据记录 {rel}"
    if scope is not None and not scope.allows(path):
        return None, f"运行证据记录 {rel} 未入库（git add 后再重算）"
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        return None, f"运行证据记录不可读：{exc}"
    problems = validate_runtime_record(record, code, list(unit_tests))
    if problems:
        return None, "运行证据记录不合格：" + "；".join(problems[:3])
    digest = impl_source_digest(repo_root, proj_root, impl_globs, scope)
    run = current_runtime_run(record, digest)
    if run is None:
        return None, "运行证据已过期：实现版本变了或最近一次运行未通过，需要重新记录"
    return {"record": rel_path(repo_root, path), "source_digest": digest,
            "command": run["command"], "finished_at": run["finished_at"]}, ""


def judge_level(
    repo_root: Path, proj_root: Path, proj_rel: str, cfg: dict,
    impl_globs: list[str], hints: list[str],
    scope: "RepoScope | None" = None,
    declared_tests: list[str] | None = None,
    declared_records: list[str] | None = None,
    code: str | None = None,
) -> tuple[int, dict]:
    """按证据判定 L0-L5，返回 (level, 证据明细)。各级各看各的证据、取最高；L5 需要 ≥L4。

    v2.1.0：``declared_tests`` / ``declared_records`` 非 None 时即权威名单
    （已在调用方校验过「存在且已入库」），不再做关键词扫描。这一条把证据
    来源从「账本自证」改成「registry 声明」，是账本可复算的前提。
    """
    cfg = cfg.get("project", cfg)  # 兼容传整个配置或仅 project 段
    ev: dict = {"impl": [], "contract": [], "unit_test": [], "test_record": [], "governance": []}

    impl_files = glob_files(proj_root, impl_globs, scope)
    ev["impl"] = [rel_path(repo_root, x) for x in impl_files[:6]]

    # L1 契约：impl 命中契约目录，或 impl_globs 直接指向契约文件
    contract_dir = cfg.get("contracts_dir", "src/contracts")
    contracts = [x for x in impl_files if contract_dir.strip("/") in str(x)]
    ev["contract"] = [rel_path(repo_root, x) for x in contracts[:4]]
    for g in impl_globs:
        if contract_dir.strip("/") in g and (proj_root / g).exists():
            if scope is not None and not scope.allows(proj_root / g):
                continue
            v = norm_existing_path(repo_root, g, proj_rel, scope)
            if v not in ev["contract"]:
                ev["contract"].append(v)

    # L3 单测：声明优先；未声明才按 hint 匹配（限制在项目自身测试树内）
    if declared_tests is not None:
        ev["unit_test"] = list(declared_tests)
    else:
        test_roots = _monorepo_dirs(
            repo_root, cfg.get("unit_test_dir", "tests/unit"), scope, impl_globs)
        ut_hits: list[Path] = []
        for test_root in test_roots:
            ut_hits.extend(f for f in test_root.rglob("*")
                           if f.is_file() and f.suffix in CODE_EXT
                           and any(h.lower() in f.stem.lower() for h in hints)
                           and (scope is None or scope.allows(f)))
        ev["unit_test"] = [rel_path(repo_root, x) for x in ut_hits[:4]]

    # L4 测试记录：同样声明优先
    if declared_records is not None:
        ev["test_record"] = list(declared_records)
    else:
        tr_roots = _monorepo_dirs(
            repo_root, cfg.get("test_record_dir", "docs/test_records"), scope, impl_globs)
        tr_hits: list[Path] = []
        for tr in tr_roots:
            tr_hits.extend(f for f in tr.glob("*.md")
                           if f.is_file()
                           and any(h.lower() in f.stem.lower() for h in hints)
                           and (scope is None or scope.allows(f)))
        ev["test_record"] = [rel_path(repo_root, x) for x in tr_hits[:4]]

    # L5 治理门禁
    gov_dir = cfg.get("governance_dir", "governance")
    gov_hit = (proj_root / gov_dir).exists() and bool(cfg.get("governance_gate", False))

    level = 0
    if ev["contract"]:
        level = 1
    if ev["impl"]:
        level = max(level, 2)
    if ev["unit_test"]:
        level = max(level, 3)
    if ev["test_record"]:
        level = max(level, 4)
    # L5：开关只是资格；还要有独立的运行证据（与当前实现版本绑定，且不是测试运行）。
    if level >= 4 and gov_hit:
        hit, gap = (judge_runtime_evidence(repo_root, proj_root, gov_dir, code,
                                           impl_globs, ev["unit_test"], scope)
                    if code else (None, "未提供能力码，无法定位运行证据"))
        if hit is not None:
            ev["governance"] = [
                f"{proj_rel}/{gov_dir}/DECISION_LEDGER.json",
                f"{proj_rel}/{gov_dir}/{board_filename_for(proj_root / gov_dir)}",
                hit["record"],
            ]
            ev["runtime"] = hit
            level = 5
        else:
            ev["runtime_gap"] = gap
    return level, ev


# ------------------------------ 嵌套组件树 ------------------------------

def build_component_tree(
    repo_root: Path, root: Path, src_globs: list[str],
    cfg: dict, max_depth: int = 3, max_entries: int = 12,
    scope: "RepoScope | None" = None,
) -> list[dict]:
    """从真实目录生成嵌套组件树：目录 → 子目录 → 文件。

    每层最多 max_entries 项，深度最多 max_depth；关键模块名优先展示。
    这是一份「活」的结构——源码变了，重跑即更新，无需手工维护架构图。

    scope 存在时只收已入库路径：``data/``、``logs/``、``*.egg-info`` 这类被
    .gitignore 的产物目录不会出现在架构树里（它们不是仓库的结构）。
    """
    seen: set[Path] = set()
    nodes: list[dict] = []

    def keep(p: Path) -> bool:
        return scope is None or scope.allows(p)

    def make_node(p: Path, depth: int) -> dict | None:
        rel = rel_path(repo_root, p)
        if p.is_dir():
            subs = sorted(
                (x for x in p.iterdir()
                 if x.is_dir() and not x.name.startswith((".", "__"))
                 and x.name not in {"node_modules", ".git", "__pycache__", "venv", ".venv"}
                 and keep(x)),
                key=lambda x: x.name,
            )
            files = sorted(
                (x for x in p.iterdir()
                 if x.is_file() and x.suffix in CODE_EXT and keep(x)),
                key=lambda x: x.name,
            )
            key = [f for f in files if KEY_RE.search(f.stem)]
            other = [f for f in files if f not in key]
            children: list[dict] = []
            for s in subs:
                if depth < max_depth:
                    child = make_node(s, depth + 1)
                    if child:
                        children.append(child)
            for f in (key + other)[:max_entries]:
                children.append({
                    "name": f.name,
                    "path": str(Path(rel) / f.name),
                    "type": "file",
                })
            if not children:
                children.append({"name": "（空目录）", "type": "note", "path": ""})
            return {
                "name": p.name, "path": rel, "type": "dir",
                "count": len(children), "children": children,
            }
        return {"name": p.name, "path": rel, "type": "file"}

    for g in src_globs:
        p = root / g
        targets = [p] if p.is_dir() else list(root.glob(g))[:3]
        for t in targets:
            if t in seen or not keep(t):
                continue
            seen.add(t)
            node = make_node(t, 0)
            if node:
                nodes.append(node)
    return nodes


# ------------------------------ 文档索引 ------------------------------

def doc_hits(repo_root: Path, proj_root: Path, proj_rel: str,
             hints: list[str], domain: str, cfg: dict,
             scope: "RepoScope | None" = None) -> list[dict]:
    """按能力域/关键字匹配项目文档，区分规划类与说明类。"""
    docs = proj_root / cfg.get("docs_dir", "docs")
    if not docs.exists():
        return []
    keys = [domain.lower()] + [h.lower() for h in hints if len(h) > 2]
    out: list[dict] = []
    for f in docs.rglob("*"):
        if not f.is_file() or f.suffix not in CODE_EXT:
            continue
        if scope is not None and not scope.allows(f):
            continue
        stem = f.stem.lower()
        if any(k in stem for k in keys):
            out.append({
                "path": rel_path(repo_root, f),
                "title": f.stem,
                "kind": "plan" if PLAN_RE.search(stem) else "doc",
            })
    uniq = {x["path"]: x for x in out}
    return sorted(uniq.values(), key=lambda x: (x["kind"] != "plan", x["path"]))[:8]


def related_decisions(entries: list[dict], project_code: str,
                      domain: str, name: str, module_decisions: list[str]) -> list[dict]:
    """双向引用：能力点 → 关联决策（含状态）；模块级决策自动继承。"""
    ids = set(module_decisions or [])
    for e in entries:
        if e.get("scope") not in (project_code, "ALL"):
            continue
        blob = " ".join([
            e.get("title", ""), e.get("decision", ""), e.get("rationale", ""),
            " ".join(e.get("evidence", [])),
        ]).lower()
        if domain.lower() in blob or name.lower() in blob:
            ids.add(e["id"])
    idx = {e["id"]: e for e in entries}
    return [
        {"id": i, "title": idx[i].get("title", i), "status": idx[i].get("status", "")}
        for i in sorted(ids) if i in idx
    ][:8]


def build_doc_index(
    repo_root: Path, proj_root: Path, proj_rel: str, cfg: dict,
    domain: str, name: str, hints: list[str], ev: dict,
    module_map_mod: dict | None, entries: list[dict], project_code: str,
    scope: "RepoScope | None" = None,
) -> dict:
    """能力点 → 文档索引：规划/相关/模块文档/契约/实现/单测/测试记录/决策/控制入口。"""
    cfg = cfg.get("project", cfg)
    def paths(key: str, kind: str) -> list[dict]:
        return [
            {"path": norm_existing_path(repo_root, p, proj_rel, scope),
             "title": Path(p).name, "kind": kind}
            for p in ev.get(key, [])
        ]

    module_docs = [
        {"path": norm_existing_path(repo_root, d, proj_rel, scope),
         "title": Path(d).name, "kind": "module_doc"}
        for d in (module_map_mod or {}).get("docs", [])
    ]
    decisions = related_decisions(
        entries, project_code, domain, name,
        (module_map_mod or {}).get("decisions", []),
    )
    all_docs = doc_hits(repo_root, proj_root, proj_rel, hints, domain, cfg, scope)
    plans = [d for d in all_docs if d["kind"] == "plan"]
    # 模块级规划文档天然覆盖其下所有能力点
    for d in module_docs:
        if PLAN_RE.search(d["title"]) and d["path"] not in {x["path"] for x in plans}:
            plans.append({**d, "kind": "plan"})
    related = [
        d for d in all_docs
        if d["kind"] != "plan" and d["path"] not in {x["path"] for x in plans}
    ]
    return {
        "plans": plans,
        "related_docs": related,
        "module_docs": module_docs,
        "contracts": paths("contract", "contract"),
        "impl": paths("impl", "impl"),
        "unit_tests": paths("unit_test", "unit_test"),
        "test_records": paths("test_record", "test_record"),
        "decisions": decisions,
        "control_center": {
            "page": (module_map_mod or {}).get("page", ""),
            "sections": (module_map_mod or {}).get("sections", []),
        },
    }


# ------------------------------ 模型构建 ------------------------------

def build(repo_root: Path, cfg_all: dict, ledger: dict, test_report: dict | None = None,
          scope: "RepoScope | None" = None,
          runtime_signals: list[dict] | None = None) -> dict:
    """构建 capability_model 与 architecture.component_tree。

    scope 为 None 时按文件系统全集工作（仅供测试/非 git 场景）；正常入口
    main() 会传入按 git index 收窄的 RepoScope，保证账本只描述仓库内路径。
    """
    projects_cfg = normalize_projects(cfg_all)
    if not projects_cfg:
        raise SystemExit("registry 未提供 project 或 projects[]，无法生成能力模型")
    first_cfg = projects_cfg[0]
    code = first_cfg["code"]
    # v2.2.0：符号级绑定硬门禁。索引构建一次，all caps 复用；只在有测试报告
    # 时才需要（无报告时 tier 全 declared，绑定不影响结果，省去全树扫描）。
    sym_idx = _SymbolIndex(repo_root, scope) if test_report is not None else None

    model = {
        "version": "1.0",
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M HKT"),
        "generator": "templates/build_capability_model.py",
        "purpose": "统一能力编码 + 可复算完成度 + 嵌套组件树 + 文档索引，供规划与编码代理消费。",
        "coding_spec": {
            "format": "{项目}.{模块}.{能力域}.{序号}",
            "example": f"{code}.DATA.READY.01",
            "segments": {
                "项目": "项目代码，来自 registry.json 的 project.code 或 projects[].code",
                "模块": "项目内一级能力域代码（DATA/CORE/...）",
                "能力域": "能力点域代码（READY/CORE/...）",
                "序号": "两位序号，01 起；废弃标 retired 不复用",
            },
            "stability": "编码一经分配不随名称变化；废弃标记 retired 而非复用序号。",
            "graph_edges": [
                "belongs_to（模块→项目）", "implements（能力→模块）",
                "supersedes（决策取代链）", "depends_on（规划依赖）",
            ],
        },
        "levels": LEVELS,
        "scoring": {
            "method": "逐级证据判定，取最高达成级；完成度 = level/5",
            "recompute": "重跑本生成器；证据消失则等级自动回落，不依赖人工填报。",
            "caveat": LEVELS_CAVEAT,
        },
        "evidence_tier_spec": EVIDENCE_TIER_SPEC,
        "doc_index_spec": {
            "purpose": "让每个能力点/规划都能索引到对应文档，且索引可见、可点开。",
            "path_base": "仓库根相对路径；看板点击时拼接 ../../ + path",
            "component_tree": "模块内真实嵌套组件：dir → child dirs → files",
            "capability_fields": {
                "plans": "规划/方案/指南类文档",
                "related_docs": "其他相关文档",
                "module_docs": "模块级文档",
                "contracts": "契约文件", "impl": "实现文件",
                "unit_tests": "单测", "test_records": "测试记录",
                "decisions": "关联决策条目（含状态）",
                "control_center": "对应页面与 section",
            },
        },
        "projects": [],
    }

    entries = ledger.get("entries", [])
    mm_by_name = {m.get("name"): m for m in ledger.get("module_map", {}).get("modules", [])}
    arch_projects = ledger.get("architecture", {}).get("projects", [])

    total_caps = 0
    total_modules = 0
    completion_sum = 0.0
    level_dist: dict[str, int] = {}
    tier_dist: dict[str, int] = {}

    # v2.0.1：同一生成器同时消费旧单项目形状与新 projects[] 形状。
    for project_cfg in projects_cfg:
        code = project_cfg["code"]
        proj_rel = project_cfg["root"]
        proj_root = repo_root / proj_rel
        arch_mod_by_id = {}
        for ap in arch_projects:
            if ap.get("id") == code:
                arch_mod_by_id = {m.get("id"): m for m in ap.get("modules", [])}

        pnode = {
            "code": code, "name": project_cfg.get("name", code),
            "root": proj_rel, "modules": [],
        }

        for midx, mod in enumerate(project_cfg["modules"], 1):
            mcode = str(mod.get("code", "CORE") or "CORE").strip().upper()
            # v2.0.0 registry/2：module/code 编码统一走唯一 codec，杜绝 5 段码。
            cap_ns = code_namespace(code, mcode)
            mnode = {
                "code": cap_ns, "name": mod["name"],
                "index": midx, "caps": [],
            }
            mm_mod = mm_by_name.get(mod["name"])
            arch_mod = arch_mod_by_id.get(f"M-{mcode}")
            src_globs = mod.get("src") or (arch_mod or {}).get("src") or [
                s for c in mod["caps"] for s in c.get("impl", []) if s.endswith("/")
            ]
            mnode["component_tree"] = build_component_tree(
                repo_root, proj_root, src_globs, project_cfg, scope=scope)
            mnode["doc_index"] = {
                "docs": [
                    {"path": norm_existing_path(repo_root, d, proj_rel, scope),
                     "title": Path(d).name, "kind": "module_doc"}
                    for d in (mm_mod or {}).get("docs", [])
                ],
                "page": (mm_mod or {}).get("page") or (arch_mod or {}).get("page", ""),
                "sections": (mm_mod or {}).get("sections") or (arch_mod or {}).get("sections", []),
            }

            for cidx, cap in enumerate(mod.get("caps") or [], 1):
                cap_name = cap["name"]
                domain = str(cap["domain"]).strip().upper()
                impl_globs = cap.get("impl", [])
                cap_code_src = cap.get("code", "")
                # v2.1.0：证据只来自 registry 声明，绝不回读账本。
                # 回读会让账本变成自身的函数——抹掉证据就再也算不回来。
                hints = [str(h) for h in (cap.get("hints") or [])]
                declared_tests = declared_records = None
                if isinstance(cap.get("tests"), list):
                    declared_tests, miss_t = resolve_declared(
                        repo_root, cap["tests"], scope, proj_rel)
                    if miss_t:
                        print(f"[WARN] {cap_code_src}: 声明的测试不存在或未入库 "
                              f"{miss_t}（该能力证据按缺失处理）")
                if isinstance(cap.get("test_records"), list):
                    declared_records, miss_r = resolve_declared(
                        repo_root, cap["test_records"], scope, proj_rel)
                    if miss_r:
                        print(f"[WARN] {cap_code_src}: 声明的测试记录不存在或未入库 "
                              f"{miss_r}（该能力证据按缺失处理）")
                if declared_tests is None and not hints:
                    print(f"[WARN] {cap_code_src}: 既未声明 tests 也无 hints，"
                          "单测证据无法派生（等级不会超过 L2）")
                level, ev = judge_level(
                    repo_root, proj_root, proj_rel, project_cfg, impl_globs, hints,
                    scope=scope, declared_tests=declared_tests,
                    declared_records=declared_records,
                    code=codec_cap_code(code, mcode, domain, cidx, cap_code_src))
                # 运行证据信息不放进 evidence（那里只放路径列表，多处按路径消费）。
                runtime_hit = ev.pop("runtime", None)
                runtime_gap = ev.pop("runtime_gap", "")
                # v2.2.0 硬门禁：绑定判定基于**实际证据**（ev 中的 unit_test /
                # impl），不是 registry 原始声明。无报告时不算（tier 必 declared）。
                binding_status = None
                if sym_idx is not None:
                    b = _binding_status_of_tests(
                        sym_idx, ev.get("unit_test", []), set(ev.get("impl", [])))
                    binding_status = b["status"]
                tier, tier_detail = judge_tier(
                    ev.get("unit_test", []), test_report, binding_status=binding_status)
                # v2.0.1 stable_code：显式 code 合法时优先，迁移前后身份不变。
                cap_code = codec_cap_code(code, mcode, domain, cidx, cap_code_src)
                cnode = {
                    "code": cap_code,
                    "name": cap_name,
                    "domain": domain,
                    "level": level,
                    "level_code": LEVELS[level]["code"],
                    "completion": round(level / 5, 2),
                    "evidence": ev,
                    "evidence_tier": tier,
                    "tier_detail": tier_detail,
                    "binding_status": binding_status,
                    "next_level": min(level + 1, 5),
                    "next_action": (
                        LEVELS[min(level + 1, 5)]["rule"]
                        + (f"（当前缺口：{runtime_gap}）" if runtime_gap else "")
                        if level < 5 else "保持生产闭环，持续监控"
                    ),
                    "status": (
                        "operational" if level == 5
                        else "active" if level >= 2
                        else "planned" if level <= 1 else "in_progress"
                    ),
                    "doc_index": build_doc_index(
                        repo_root, proj_root, proj_rel, project_cfg, domain, cap_name,
                        hints, ev, mm_mod, entries, code, scope,
                    ),
                }
                if runtime_hit:
                    cnode["runtime_evidence"] = runtime_hit
                mnode["caps"].append(cnode)
                total_caps += 1
                lc = LEVELS[level]["code"]
                level_dist[lc] = level_dist.get(lc, 0) + 1
                tier_dist[tier] = tier_dist.get(tier, 0) + 1

            mnode["completion"] = round(
                sum(c["completion"] for c in mnode["caps"]) / len(mnode["caps"]), 2
            ) if mnode["caps"] else 0.0
            pnode["modules"].append(mnode)

        pnode["completion"] = round(
            sum(m["completion"] for m in pnode["modules"]) / len(pnode["modules"]), 2
        ) if pnode["modules"] else 0.0
        model["projects"].append(pnode)
        total_modules += len(pnode["modules"])
        completion_sum += pnode["completion"]

    model["loop_protocol"] = {
        "purpose": "驱动 规划→实现→验证→决策 的自动循环。",
        "steps": [
            {"n": 1, "id": "SCAN", "action": "重跑生成器，按证据重算每个能力的 level/completion"},
            {"n": 2, "id": "SELECT", "action": "筛选 next_level>level 且 completion 最低的能力点"},
            {"n": 3, "id": "PLAN", "action": "为目标能力新增 proposed 决策，编码引用能力 code"},
            {"n": 4, "id": "EXECUTE", "action": "按决策实现代码+契约+单测+测试记录，补齐 L1→L4 证据"},
            {"n": 5, "id": "VERIFY", "action": "重跑生成器；达标则 proposed→done，否则记录阻塞"},
            {"n": 6, "id": "VISUALIZE", "action": "看板自动反映新等级/完成度，无需手改图"},
        ],
        "invariants": [
            "编码稳定不复用；废弃标 retired 不删",
            "完成度只由证据判定，禁止手填",
            "每个能力点 next_action 对应一个具体的等级证据要求",
            "决策与能力双向引用：决策 evidence 含能力 code，能力可回溯决策",
        ],
    }
    model["summary"] = {
        "projects": len(projects_cfg),
        "modules": total_modules,
        "capabilities": total_caps,
        "level_distribution": level_dist,
        "overall_completion": round(completion_sum / len(projects_cfg), 2) if projects_cfg else 0.0,
        "evidence_tier_distribution": tier_dist,
        "verified_coverage": round(tier_dist.get("verified", 0) / total_caps, 2) if total_caps else 0.0,
    }
    # SELECT 步骤的机器可读产出 + 分析层：每次重跑自动刷新，
    # 供规划/编码代理与离线看板直接消费。
    apply_analytics(model, ledger, runtime_signals=runtime_signals)
    return model


# ------------------------------ 历史层 ------------------------------

EVIDENCE_KEYS = ("impl", "contract", "unit_test", "test_record")
DOC_PATH_KEYS = ("plans", "related_docs", "module_docs",
                 "contracts", "impl", "unit_tests", "test_records")


def _path_list(values) -> list[str]:
    """证据/索引中的路径可能是字符串或 {path:...} 对象，统一取路径。"""
    out: list[str] = []
    for v in values or []:
        if isinstance(v, dict):
            v = v.get("path")
        if v:
            out.append(str(v))
    return out


def snapshot_state(model: dict) -> dict[str, dict]:
    """提取紧凑且稳定的派生状态：指纹与回放都基于它，而非可变元数据。"""
    snap: dict[str, dict] = {}
    for p in model.get("projects", []):
        for m in p.get("modules", []):
            for c in m.get("caps", []):
                ev, di = c.get("evidence", {}), c.get("doc_index", {})
                snap[c["code"]] = {
                    "l": c.get("level", 0),
                    "c": c.get("completion", 0),
                    "t": c.get("evidence_tier", "declared"),
                    "e": sorted({x for k in EVIDENCE_KEYS for x in _path_list(ev.get(k))}),
                    "d": sorted({x for k in DOC_PATH_KEYS for x in _path_list(di.get(k))}),
                    "dec": sorted({x.get("id") for x in di.get("decisions", [])
                                   if isinstance(x, dict) and x.get("id")}),
                }
    return snap


def fingerprint_state(snap: dict) -> str:
    """稳定指纹：与生成时间、注释、字段顺序无关，只反映派生状态。"""
    payload = json.dumps(snap, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def diff_state(before: dict, after: dict) -> dict:
    """对比两次状态快照，产出可机读的变更摘要。"""
    bkeys, akeys = set(before), set(after)
    transitions, deltas, ev_changes = [], [], []
    for code in sorted(bkeys & akeys):
        b, a = before[code], after[code]
        if b.get("l") != a.get("l"):
            transitions.append({"code": code, "from": f"L{b.get('l', 0)}", "to": f"L{a.get('l', 0)}"})
        if abs(float(b.get("c", 0)) - float(a.get("c", 0))) > 1e-9:
            deltas.append({"code": code, "from": b.get("c", 0), "to": a.get("c", 0)})
        be, ae = set(b.get("e", [])), set(a.get("e", []))
        if be != ae:
            ev_changes.append({"code": code, "added": sorted(ae - be), "removed": sorted(be - ae)})
    return {
        "level_transitions": transitions,
        "added": sorted(akeys - bkeys),
        "removed": sorted(bkeys - akeys),
        "completion_delta": deltas,
        "evidence_changes": ev_changes,
    }


def diff_has_changes(diff: dict) -> bool:
    return any(diff.get(k) for k in ("level_transitions", "added", "removed",
                                     "completion_delta", "evidence_changes"))


# ------------------------------ 经验候选：根因签名与族候选 ------------------------------
# 判定链（judge_level，本文件内）：contract→L1 · impl→L2 · unit_test→L3 ·
# test_record→L4 ·（level>=4 且 governance_gate）→L5。level 取「已达成阶梯」的最大值，
# 所以「停在哪一级」唯一决定「下一级缺哪一类证据」——缺的证据层级可由 state_digest.l
# 严格反推，签名里不含任何账本推不出的东西。
#
# 粒度：同一个根因只出一条候选（族候选）。逐能力点各出一条，会把「一个原因」复制成
# N 份症状——人要写 N 遍 insight+action，根因却只有一个。族签名 =
# (kind, 缺失证据层级, 目标等级)；成员集合怎么变签名都不变，故同族 id 恒定。
NEXT_EVIDENCE_RUNG = {1: "impl", 2: "unit_test", 3: "test_record", 4: "governance"}
RUNG_LABEL = {
    "no_evidence": "无任何证据（contract / impl / unit_test / test_record 均为空）",
    "impl": "L2 impl（实现文件）",
    "unit_test": "L3 unit_test（单元测试）",
    "test_record": "L4 test_record（测试记录）",
    "governance": "L5 governance（治理门禁）",
}


def root_cause_signature(state: dict) -> tuple[str, int]:
    """由 state_digest 反推根因签名：(缺失证据层级, 目标等级)。

    只读 state_digest.l——等级是证据阶梯的最大值，因此 l=3 等价于「test_record 缺失」，
    l=0 等价于「四类证据全空」。不引入账本推不出的字段。
    """
    try:
        level = int(state.get("l", 0))
    except (TypeError, ValueError):
        level = 0
    if level <= 0:
        # 等级 0 ⇒ 四类证据全空（等级取阶梯最大值），证据列表 e 必为空。
        return "no_evidence", 1
    rung = NEXT_EVIDENCE_RUNG.get(level)
    if rung is None:
        return "", 5
    return rung, min(level + 1, 5)


def project_gov_dirs(codes: list[str], projects: list[dict]) -> list[str]:
    """能力点所属项目的治理目录（相对仓库根）：<项目根>/governance。"""
    dirs: list[str] = []
    for code in codes:
        for p in projects or []:
            pcode = str(p.get("code") or "")
            if pcode and code.startswith(pcode + "."):
                root = str(p.get("root") or ".").strip("/")
                d = f"{root}/governance" if root not in ("", ".") else "governance"
                if d not in dirs:
                    dirs.append(d)
                break
    return dirs or ["governance"]


def stagnation_next_action(rung: str, target: int, count: int, gov_dirs: list[str]) -> str:
    """族候选的可执行下一步：指向真实存在的文件与命令。

    纪律：给不出可执行下一步的候选不产出——否则候选退化成症状清单，
    人拿到一堆症状也做不出任何一件事。
    """
    rule = LEVELS.get(target, {}).get("rule", "")
    code = LEVELS.get(target, {}).get("code", f"L{target}")
    gov = gov_dirs[0] if gov_dirs else "governance"
    registry = f"{gov}/registry.json"
    steps = {
        "no_evidence": [
            f"在 {registry} 对应 cap 上补 impl 声明并落地真实实现文件；",
            "同一 cap 补 tests 声明与真实单测文件"
            "（等级随证据逐级上升：contract→L1、impl→L2、unit_test→L3）；",
            "若该能力点本轮不排期，先从 registry 摘除或标 committed=false，别让它以 L0 占位。",
        ],
        "impl": [
            f"在 {registry} 对应 cap 上补 impl 声明并落地真实实现文件；",
            "同一 cap 补 tests 声明与真实单测文件。",
        ],
        "unit_test": [
            f"在 {registry} 对应 cap 上补 tests 声明与真实单测文件；",
            "或在 registry 的 unit_test_dir 下放文件名命中该 cap hints 的测试文件。",
        ],
        "test_record": [
            f"在 {registry} 对应 cap 上补 test_records 声明；",
            "或在 registry 的 test_record_dir 下放文件名命中该 cap hints 的 .md 记录"
            "（文件名不命中 hints 时证据不被识别，等级不会动）。",
        ],
        "governance": [
            f"确认 {gov}/ 目录存在，且 {registry} 的 project.governance_gate=true（默认关闭）；",
            "在真实环境实际运行该能力并留下运行证据："
            "`python3 <方法仓>/scripts/ledger_runtime.py record --root . --code <能力码> "
            "--run \"<运行命令，不能是测试>\" --approved-by <人> --reason \"<依据>\"`（证据与实现版本绑定，实现一变即过期）。",
        ],
    }
    body_steps = steps.get(rung)
    if not body_steps:
        return ""
    numbered: list[str] = []
    for i, s in enumerate(body_steps, start=1):
        numbered.append(f"{'①②③④⑤⑥⑦⑧'[i - 1]} {s}")
    multi = ""
    if len(gov_dirs) > 1:
        multi = (f"涉及多个项目治理目录（{'、'.join(gov_dirs)}），"
                 f"以下以 {gov} 为例，其余同理。")
    nxt = len(numbered) + 1
    marks = "①②③④⑤⑥⑦⑧"
    tail = (f"{marks[nxt - 1]} 重算：`python3 {gov}/build_capability_model.py --root . "
            f"--registry {registry} --ledger {gov}/DECISION_LEDGER.json "
            f"--test-report {gov}/test_report.json --strict-evidence`"
            f"（无实测报告时去掉 --test-report，但 tier 只会是 declared）；"
            f"{marks[nxt]} 复验：`python3 {gov}/verify_ledger.py --root . --strict`"
            f"（确认等级跃迁且无新增不变量失败）。")
    return (f"{multi}把这 {count} 个能力点从当前等级推到 {code}"
            f"（{RUNG_LABEL.get(rung, rung)}；判定规则：{rule}）。"
            f"{''.join(numbered)}{tail}")


def build_lesson_candidates(ledger: dict, events: list[dict],
                             model: dict | None = None) -> list[dict]:
    """从历史识别可沉淀信号——机器只标记候选，洞察与行动由人/AI 补。

    粒度：同一个根因只出一条候选（族候选）。逐能力点各出一条，会把「一个原因」
    复制成 N 份症状；人要写 N 遍 insight+action，根因却只有一个。
    族签名 = (kind, 缺失证据层级, 目标等级)，只由 state_digest 可复算的字段构成。
    """
    prior = list(ledger.get("lessons", {}).get("candidates", []))
    legacy = ledger.get("lessons", {}).get("items") or []  # 未迁移的旧账本
    dismissed = [c for c in prior if c.get("status") == "dismissed"]
    # 只有「已驳回」或「已转成经验条目」的候选才不再提示；
    # open 候选按规则稳定重算（id 由信号确定），否则会交替消失/重现，破坏幂等。
    known = {c.get("id") for c in dismissed} | {
        x.get("from_candidate") for x in [*lesson_notes(ledger), *legacy]
        if x.get("from_candidate")
    }
    out: list[dict] = []
    projects = (model or {}).get("projects", [])

    def add(kind: str, sig: str, reason: str, source: list[int], scope: dict,
            **extra) -> None:
        """按信号签名生成稳定 id：同族恒定，与成员数量无关。

        纪律闸门：产不出的候选一律不产出——给不出可执行下一步的信号对人是噪音，
        只会把人的注意力摊薄到症状上。故 next_action 缺失即丢弃（本函数静默跳过，
        不报错：那说明这条信号还没想清楚怎么落地，不该占人的确认队列）。
        """
        cid = "LC-" + hashlib.sha1((kind + ":" + sig).encode("utf-8")).hexdigest()[:6].upper()
        if cid in known:  # 稳定 id 去重：已确认或已驳回的候选不重复出现
            return
        if not str(extra.get("next_action") or "").strip():
            return
        known.add(cid)
        cand = {"id": cid, "kind": kind, "reason": reason,
                "source_events": source, "suggested_scope": scope,
                "status": "open", "origin": "derive"}
        cand.update(extra)
        out.append(cand)

    # 规则 1：能力降级——证据消失是最值得复盘的事件
    for ev in events:
        for t in (ev.get("changes") or {}).get("level_transitions", []):
            try:
                frm = int(str(t.get("from", "L0"))[1:])
                to = int(str(t.get("to", "L0"))[1:])
            except ValueError:
                continue
            if to < frm:
                add("downgrade", t.get("code", ""),
                    f"能力 {t.get('code')} 从 {t.get('from')} 回落到 {t.get('to')}；"
                    f"需查清是证据文件删除、路径变更还是判定规则变化，并记录防范措施。",
                    [ev.get("seq")], {"capabilities": [t.get("code")]},
                    affected_capabilities=[t.get("code", "")],
                    # 同一事件里多个能力一起降级（如判定规则变了）是不同的候选：
                    # 带能力码作根因签名，lesson_candidates_distinct 才不会把它们当重复。
                    root_cause={"signature": f"downgrade:{t.get('code', '')}"},
                    next_action=(
                        f"查清 {t.get('code')} 掉级的原因：对照 {t.get('from')} 所需的证据清单，"
                        f"逐项核对证据文件是否被删除、路径是否变更、判定规则是否改动；"
                        f"补回缺失证据后重跑生成器确认等级回升。"
                        f"若确认是有意降级，在 decisions 中记明理由并把能力点移出待办范围。"))

    # 规则 2：长期停滞——最近若干事件完成度不变且未达 L5
    # 同源合并：窗口内完成度不变的能力点按「根因签名」聚成一条族候选。
    # 签名 = (kind, 缺失证据层级, 目标等级)，成员是全部受影响能力点。
    recent = [e for e in events if e.get("state_digest")][-3:]
    if len(recent) >= 2:
        window = len(recent)
        seqs = [e.get("seq") for e in recent]
        families: dict[tuple[str, int], dict] = {}
        for code, s in (recent[-1].get("state_digest") or {}).items():
            digests = [(e.get("state_digest") or {}).get(code) for e in recent]
            if any(d is None for d in digests):
                continue
            # 窗口内每一个事件的完成度都与首事件相等，才算「持续未变」
            if not all(d.get("c") == digests[0].get("c") for d in digests):
                continue
            try:
                level = int(s.get("l", 5))
            except (TypeError, ValueError):
                continue
            if level >= 5:
                continue
            rung, target = root_cause_signature(s)
            if not rung:
                continue
            fam = families.setdefault((target, rung), {
                "codes": [], "completions": {}, "events": set()})
            fam["codes"].append(code)
            comp = s.get("c")
            fam["completions"][comp] = fam["completions"].get(comp, 0) + 1
            fam["events"].update(seqs)
        for (target, rung), fam in sorted(families.items()):
            codes = sorted(fam["codes"])
            # 事实句：谁、缺哪一级证据、持续几个事件、当前等级与完成度。
            # 不写因果结论——「为什么停住」由人赋予意义（ledger 纪律）。
            comp_txt = "、".join(
                f"{float(c):.0%}（{n}/{len(codes)}）"
                for c, n in sorted(fam["completions"].items(), key=lambda kv: float(kv[0]))
            )
            reason = (
                f"停滞信号：{len(codes)} 个能力点在连续 {window} 个事件"
                f"（{'、'.join('#' + str(x) for x in seqs)}）中完成度未变；"
                f"当前等级 {LEVELS.get(target - 1, {}).get('code', 'L0')}、完成度 {comp_txt}；"
                f"缺失证据层级：{RUNG_LABEL.get(rung, rung)}。"
                f"受影响能力点（{len(codes)}）：{'、'.join(codes)}。"
            )
            gov_dirs = project_gov_dirs(codes, projects)
            action = stagnation_next_action(rung, target, len(codes), gov_dirs)
            if not action:
                continue  # 给不出可执行下一步的候选不产出
            add("stagnation", f"{rung}:L{target}", reason,
                sorted(fam["events"]), {"capabilities": codes},
                affected_capabilities=codes,
                next_action=action,
                root_cause={
                    "signature": f"stagnation:{rung}:L{target}",
                    "missing_evidence": rung,
                    "current_level": target - 1,
                    "target_level": target,
                    "event_window": list(seqs),
                })

    # 规则 3：决策被取代——原判断为何失效值得沉淀。
    # source_events 从历史 state_digest 反查：取取代者首次进入任一能力点
    # dec 引用的事件 seq。指纹本就含 dec，故该事件必然真实存在；查不到才
    # 留空，由 L-6 按「无可判定字段」判 na——不编造事件、不改 L-6 判据。
    # 注意 cid 只由 (kind, sig) 决定，补 source_events 不动稳定 id 与去重。
    def _source_events_for_decision(decision_id: str) -> list[int]:
        seen = False
        for ev in events:
            digest = ev.get("state_digest") or {}
            present = any(
                decision_id in (row.get("dec") or [])
                for row in digest.values() if isinstance(row, dict)
            )
            if present and not seen:
                seq = ev.get("seq")
                if isinstance(seq, int) and not isinstance(seq, bool):
                    return [seq]
            seen = present
        return []

    for e in ledger.get("entries", []):
        if e.get("supersedes"):
            add("superseded_decision", e.get("id", ""),
                f"决策 {e.get('id')} 取代了 {e.get('supersedes')}；"
                f"应沉淀原判断失效的原因，避免同类误判再次发生。",
                _source_events_for_decision(e.get("id", "")),
                {"decisions": [e.get("id"), e.get("supersedes")]},
                affected_capabilities=[e.get("id", "")],
                next_action=(
                    f"对比决策 {e.get('supersedes')} 与取代它的 {e.get('id')}："
                    f"逐条比对其成立前提与当前事实，写明原判断为何失效、"
                    f"以及这次取代能防止哪一类误判；"
                    f"若原判断的前提仍然成立，说明这次取代的理由不足，应回退。"))

    # 已驳回的候选保留（避免反复提示），其余按规则稳定重算
    return dismissed + out


def evolve(ledger: dict, model: dict, ts: str) -> dict | None:
    """把历史层与经验层附加到 model 并写回 ledger。仅状态真变化时追加事件（幂等）。"""
    snap = snapshot_state(model)
    fp = fingerprint_state(snap)

    hist = ledger.setdefault("history", {"spec": HISTORY_SPEC, "events": []})
    hist["spec"] = HISTORY_SPEC
    events = hist.setdefault("events", [])
    new_event = None
    if not events:
        new_event = {
            "seq": 1, "ts": ts, "type": "genesis",
            "fingerprint_before": None, "fingerprint_after": fp,
            "changes": {"level_transitions": [], "added": sorted(snap), "removed": [],
                        "completion_delta": [], "evidence_changes": []},
            "state_digest": snap, "trigger": "derive",
            "note": "账本初始化：记录当前全部能力点快照作为演进基线。",
        }
        events.append(new_event)
    else:
        last = events[-1]
        if last.get("fingerprint_after") != fp:
            changes = diff_state(last.get("state_digest", {}), snap)
            new_event = {
                "seq": len(events) + 1, "ts": ts, "type": "change",
                "fingerprint_before": last.get("fingerprint_after"),
                "fingerprint_after": fp, "changes": changes,
                "state_digest": snap, "trigger": "derive",
                "note": "证据 / 等级 / 文档索引变化，由生成器自动侦测。",
            }
            events.append(new_event)

    lessons = ledger.setdefault("lessons", {"spec": LESSONS_SPEC, "candidates": []})
    lessons["spec"] = LESSONS_SPEC
    lessons["candidates"] = build_lesson_candidates(ledger, events, model)

    model["history"] = {
        "spec": HISTORY_SPEC, "event_count": len(events),
        "latest": events[-1] if events else None,
        "current_fingerprint": fp,
    }
    model["lessons"] = {
        "spec": LESSONS_SPEC,
        "candidates": lessons["candidates"],
    }
    return new_event


def _runtime_risk_index(entries: list[dict] | None) -> dict[str, tuple]:
    """把外部传入的运行时信号投影索引成 code → (score, id, evidence)。

    只接受显式数据，不读事件目录、不推断：坏条目跳过；同名能力取最高分。
    这不是第二事实源——信号由 scripts/runtime_signals.project_signals 从事件
    原文可复算地产出，生成器只是把它作为 f(...) 的一个只读输入。
    """
    idx: dict[str, tuple] = {}
    for e in entries or []:
        if not isinstance(e, dict):
            continue
        try:
            score = round(min(max(float(e.get("risk_score", 0)), 0.0), 1.0), 2)
        except (TypeError, ValueError):
            continue
        if score <= 0:
            continue
        sid = str(e.get("id", ""))
        src = str(e.get("source_file", ""))
        evidence = f"{src}#{sid}" if src or sid else None
        caps = e.get("capabilities") or []
        if isinstance(caps, str):
            caps = [caps]
        for code in caps:
            if not isinstance(code, str):
                continue
            prev = idx.get(code)
            if prev is None or score > prev[0]:
                idx[code] = (score, sid, evidence)
    return idx


def paused_project_codes(ledger: dict) -> set[str]:
    """从生效裁决的结构化字段抽取暂停范围；不从散文猜，避免假绿灯/假红灯。

    只有 ``status=done`` 且未被 ``superseded_by`` 取代的条目生效。
    字段缺失（历史账本）返回空集：旧账本保持原顺序，逐步迁移而不是静默改口径。
    """
    out: set[str] = set()
    for entry in (ledger.get("entries") or []):
        if not isinstance(entry, dict):
            continue
        if entry.get("status") != "done" or entry.get("superseded_by"):
            continue
        for scope in (entry.get("paused_scopes") or []):
            if isinstance(scope, str) and scope.strip():
                out.add(scope.strip().upper())
    return out


def build_next_queue(model: dict, limit: int = 10,
                     health_gain: dict[str, float] | None = None,
                     runtime_signals: list[dict] | None = None,
                     paused_projects: set[str] | None = None,
                     note_ledger: dict | None = None) -> list[dict]:
    """把循环协议的 SELECT 步骤机器化：输出可直接消费的任务队列。

    排序规则（可机读、可复算，免除每次重新解释）：
      1. 只收录未达 L5 的能力点；
      2. 显式提供 runtime_signals 时，命中的精确能力点按 risk 降序优先；
      3. 其余按 completion 升序（最低完成度优先）；
      4. 同级按 code 排序，保证稳定可复现。
      5. 已由生效裁决结构化暂停的 project 整段排除，不给暂停范围派活。
    风险只改排序与任务卡注解，不写 level/completion，不替代证据判定。
    """
    risk_idx = _runtime_risk_index(runtime_signals)
    paused = {str(x).upper() for x in (paused_projects or set())}
    evidence_order = ("contracts", "impl", "unit_tests", "test_records")
    evidence_label = {
        "contracts": "契约(L1)", "impl": "实现(L2)",
        "unit_tests": "单测(L3)", "test_records": "测试记录(L4)",
    }
    tasks: list[dict] = []
    for p in model["projects"]:
        if str(p.get("code", "")).upper() in paused:
            continue
        for m in p["modules"]:
            for c in m["caps"]:
                if c.get("level", 0) >= 5:
                    continue
                di = c.get("doc_index", {})
                missing = [
                    evidence_label[k] for k in evidence_order
                    if not di.get(k) and not c.get("evidence", {}).get(
                        {"contracts": "contract", "impl": "impl",
                         "unit_tests": "unit_test", "test_records": "test_record"}[k]
                    )
                ]
                parts = c["code"].split(".")
                domain = parts[2] if len(parts) >= 3 else ""
                task = {
                    "code": c["code"],
                    "name": c["name"],
                    "project": p["code"],
                    "module": m["code"],
                    "domain": domain,
                    "level": c["level_code"],
                    "completion": c["completion"],
                    "target_level": f"L{c['next_level']}",
                    "action": c["next_action"],
                    "evidence_tier": c.get("evidence_tier", "declared"),
                    "needs_runtime_verification": (
                        c.get("level", 0) >= 3
                        and c.get("evidence_tier", "declared") != "verified"
                    ),
                    "missing_evidence": missing,
                    "docs": {
                        k: [d["path"] for d in di.get(k, [])]
                        for k in ("plans", "module_docs", "contracts",
                                  "impl", "unit_tests", "test_records")
                    },
                    "decisions": [d["id"] for d in di.get("decisions", [])],
                    # 健康增益由 apply_analytics 注入；旧账本缺字段时前端按 0 处理。
                    "health_impact": float((health_gain or {}).get(c["code"], 0.0)),
                }
                risk = risk_idx.get(c["code"])
                if risk:
                    # 只有命中才加字段：未提供信号时不改变既有账本形状。
                    task["risk_score"] = risk[0]
                    task["risk_signal"] = risk[1]
                    task["risk_evidence"] = risk[2]
                # 任务卡自带相关已确认笔记，执行者无需另行检索；笔记不参与
                # 排序、等级、指纹或健康度。lessons 是 kind=lesson 那部分的卡片形状。
                notes = confirmed_notes(
                    note_ledger or {},
                    card_note_scopes(note_ledger or {}, c["code"], m["code"]),
                    {"capabilities": {c["code"]}, "projects": {p["code"]},
                     "domains": {domain}, "levels": {c["level_code"]}})
                by_id = {n.get("id"): n for n in lesson_notes(note_ledger or {})}
                task["lessons"] = [lesson_view(by_id[n["id"]])
                                   for n in notes if n.get("id") in by_id]
                if notes:
                    task["agent_notes"] = notes
                tasks.append(task)
    tasks.sort(key=lambda t: (-t.get("risk_score", 0.0), t["completion"], t["code"]))
    for i, t in enumerate(tasks, 1):
        t["rank"] = i
    return tasks[:limit]


def _iter_caps(model: dict):
    for p in model.get("projects", []):
        for m in p.get("modules", []):
            for c in m.get("caps", []):
                yield p, m, c


def compute_health_dimensions(model: dict, ledger: dict | None = None,
                              overrides: dict[str, dict] | None = None) -> dict:
    """把账本现有字段投影成五个 0-100 子维度。

    overrides 只供推荐行动模拟：形如 {code: {"level": 3, "tier": "verified"}}，
    绝不写回 model/ledger，也不改变任何判定规则。
    """
    ledger = ledger or {}
    raw_caps = [c for _, _, c in _iter_caps(model)]
    caps = []
    for c in raw_caps:
        ov = (overrides or {}).get(c.get("code"), {}) or {}
        caps.append({
            "code": c.get("code"),
            "level": ov.get("level", c.get("level", 0)),
            "tier": ov.get("tier", c.get("evidence_tier", "declared")),
            "completion": ov.get(
                "completion",
                round(float(ov.get("level", c.get("level", 0))) / 5, 2)),
        })
    total = len(caps)

    fresh = ((model.get("summary") or {}).get("evidence_freshness")
             or "unbound")
    fresh_score = FRESHNESS_SCORE.get(str(fresh), FRESHNESS_SCORE["unbound"])

    cases_raw = (ledger.get("test_results") or {}).get("cases")
    # opt-out 宣告下即便账本残留投影也不计入健康分，test_pass_rate 保持 n/a。
    if projection_opted_out(ledger):
        cases_raw = []
    cases = cases_raw if isinstance(cases_raw, list) else []
    passed = sum(1 for x in cases if isinstance(x, dict) and x.get("status") == "pass")
    test_score = 100.0 * passed / len(cases) if cases else None

    entries = ledger.get("entries") or []
    backlog = sum(1 for e in entries
                  if isinstance(e, dict) and e.get("status") in ("proposed", "deferred"))
    backlog_score = max(0.0, 100.0 - min(100.0, backlog * 10.0))

    verified = sum(1 for c in caps if c["tier"] == "verified")
    verified_score = 100.0 * verified / total if total else None

    work_items = ledger.get("work_items") or []
    issues = [x for x in work_items
              if isinstance(x, dict) and x.get("kind") == "issue"
              and x.get("status") != "done"]
    blocked = sum(1 for x in issues if x.get("status") == "blocked")
    failed = sum(1 for x in cases
                 if isinstance(x, dict) and x.get("status") in ("fail", "error"))
    work_score = max(
        0.0,
        100.0 - min(100.0, blocked * 20.0 + (len(issues) - blocked) * 8.0
                    + failed * 15.0),
    )

    def _dim(name: str, score: float | None, detail: str) -> dict:
        weight = HEALTH_DIMENSION_WEIGHTS[name]
        if score is None:
            return {"score": None, "status": "na", "weight": weight,
                    "effective_weight": 0.0, "detail": detail}
        return {"score": round_half_up(score), "status": "ok", "weight": weight,
                "effective_weight": weight, "detail": detail}

    dims = {
        "evidence_freshness": _dim(
            "evidence_freshness", fresh_score, str(fresh)),
        "test_pass_rate": _dim(
            "test_pass_rate", test_score,
            f"{passed}/{len(cases)}" if cases else "n/a (未投影)"),
        "decision_backlog": _dim(
            "decision_backlog", backlog_score, f"open={backlog}"),
        "verified_coverage": _dim(
            "verified_coverage", verified_score,
            f"{verified}/{total}" if total else "n/a (无能力点)"),
        "work_health": _dim(
            "work_health", work_score,
            f"blocked={blocked} issues={len(issues)} failed={failed}"),
    }
    applied = [name for name, row in dims.items() if row["status"] == "ok"]
    na_dims = [name for name, row in dims.items() if row["status"] == "na"]
    weight_base = round_half_up(
        sum(dims[name]["weight"] for name in applied), 4)
    overall = (round_half_up(
        sum(dims[name]["score"] * dims[name]["effective_weight"]
            for name in applied) / weight_base, 1)
        if weight_base > 0 else None)
    coverage = {"applied": len(applied), "total": len(dims),
                "na_dims": na_dims, "weight_base": weight_base}
    health = {"dimensions": dims, "overall": overall,
              "method": HEALTH_METHOD, "coverage": coverage}
    if na_dims:
        health["recommendation_note"] = (
            "因測試未投影而抑制建議" if "test_pass_rate" in na_dims
            else "因部分維度 n/a 而抑制建議")
    return health


def _missing_evidence(c) -> list[str]:
    di = c.get("doc_index", {}) or {}
    ev = c.get("evidence", {}) or {}
    pairs = (
        ("契约(L1)", "contract", "contracts"),
        ("实现(L2)", "impl", "impl"),
        ("单测(L3)", "unit_test", "unit_tests"),
        ("测试记录(L4)", "test_record", "test_records"),
    )
    return [label for label, ekey, dkey in pairs
            if not ev.get(ekey) and not di.get(dkey)]


def recommended_actions(model: dict, ledger: dict, health: dict) -> list[dict]:
    """按健康度边际增益排序的推荐行动，增益由同一套公式模拟得出。

    部分维度 n/a 时基准不再可比：静默给 0 增益等于说谎，直接抑制并在
    health.recommendation_note 留下 schema-safe 的明确提示。
    """
    base = health.get("overall")
    coverage = health.get("coverage") or {}
    if base is None or coverage.get("applied") != coverage.get("total"):
        return []
    actions: list[dict] = []
    for _, _, c in _iter_caps(model):
        code = c.get("code")
        if c.get("level", 0) >= 5 and c.get("evidence_tier") == "verified":
            continue
        target_level = min(c.get("level", 0) + 1, 5)
        target_tier = "verified" if c.get("evidence_tier") != "verified" else "declared"
        if c.get("evidence_tier") == "verified":
            target_tier = "verified"
        sim = compute_health_dimensions(
            model, ledger, {code: {"level": target_level, "tier": target_tier}})
        sim_overall = sim.get("overall")
        if sim_overall is None or base is None:
            continue
        gain = round_half_up(sim_overall - base, 1)
        if gain <= 0:
            continue
        missing = _missing_evidence(c)
        actions.append({
            "code": code,
            "name": c.get("name", ""),
            "action": (
                f"补齐 {missing[0]} 并升到 L{target_level}"
                if missing else f"补齐实测证据，升到 L{target_level}"
            ),
            "health_gain": gain,
            "evidence": missing[0] if missing else "unit_tests",
        })
    actions.sort(key=lambda x: (-x["health_gain"], x["code"]))
    return actions


def _lineage_evidence_nodes(parent_id: str, values, category: str) -> list[dict]:
    """把文档索引/决策证据归一为 D3 hierarchy 可直接消费的叶节点。"""
    nodes: list[dict] = []
    seen: set[str] = set()
    for value in values or []:
        path = value.get("path") if isinstance(value, dict) else value
        if not path:
            continue
        path = str(path)
        if path in seen:
            continue
        seen.add(path)
        nodes.append({
            "id": f"{parent_id}/ev:{category}:{path}",
            "kind": "evidence",
            "label": Path(path).name or path,
            "category": category,
            "path": path,
            "children": [],
        })
        if len(nodes) >= LINEAGE_GROUP_LIMIT:
            break
    return nodes


def build_lineage_projection(model: dict, ledger: dict) -> dict:
    """能力 → 决策 → 证据 → 当前状态的只读树；不复制事实，只做导航索引。

    D3 的 d3.hierarchy() 可直接吃每个 tree；前端展开/收合只改 DOM，不改账本。
    """
    entries = {e.get("id"): e for e in ledger.get("entries", [])
               if isinstance(e, dict) and e.get("id")}
    trees: dict[str, dict] = {}
    for _, _, c in _iter_caps(model):
        code = c.get("code")
        if not code:
            continue
        root_id = f"cap:{code}"
        di = c.get("doc_index") or {}
        level = int(c.get("level", 0) or 0)
        children: list[dict] = []

        for ref in di.get("decisions") or []:
            did = ref.get("id") if isinstance(ref, dict) else None
            if not did:
                continue
            dec_id = f"{root_id}/dec:{did}"
            entry = entries.get(did) or {}
            children.append({
                "id": dec_id,
                "kind": "decision",
                "label": (ref.get("title") if isinstance(ref, dict) else None) or did,
                "decision_id": did,
                "status": (ref.get("status") if isinstance(ref, dict) else "")
                          or entry.get("status", ""),
                "children": _lineage_evidence_nodes(
                    dec_id, entry.get("evidence"), "decision"),
            })

        for key in ("plans", "contracts", "impl", "unit_tests", "test_records"):
            children.extend(_lineage_evidence_nodes(root_id, di.get(key), key))

        children.append({
            "id": f"{root_id}/state",
            "kind": "state",
            "label": (f"L{level} · {c.get('evidence_tier', 'declared')} · "
                      f"{c.get('completion', 0)}"),
            "level": level,
            "tier": c.get("evidence_tier", "declared"),
            "completion": c.get("completion", 0),
            "children": [],
        })
        trees[code] = {
            "id": root_id,
            "kind": "capability",
            "code": code,
            "label": c.get("name") or code,
            "status": {
                "level": level,
                "tier": c.get("evidence_tier", "declared"),
                "completion": c.get("completion", 0),
            },
            "children": children,
        }
    return {
        "schema": LINEAGE_SCHEMA,
        "purpose": "规划→决策→证据→当前状态的导航树；与账本同源，前端只读不写回。",
        "node_kinds": ["capability", "decision", "evidence", "state"],
        "group_limit": LINEAGE_GROUP_LIMIT,
        "trees": trees,
    }


def build_event_timeline(events: list[dict]) -> list[dict]:
    """把 append-only 事件压成趋势图横轴摘要，不复制 state_digest。"""
    out: list[dict] = []
    for ev in events or []:
        change = ev.get("changes") or {}
        codes = sorted({
            *(t.get("code") for t in change.get("level_transitions") or []
              if isinstance(t, dict) and t.get("code")),
            *(change.get("added") or []),
            *(change.get("removed") or []),
            *(d.get("code") for d in change.get("completion_delta") or []
              if isinstance(d, dict) and d.get("code")),
            *(d.get("code") for d in change.get("evidence_changes") or []
              if isinstance(d, dict) and d.get("code")),
        })
        count = sum(len(change.get(k) or []) for k in
                    ("level_transitions", "added", "removed",
                     "completion_delta", "evidence_changes"))
        out.append({
            "seq": ev.get("seq"),
            "ts": ev.get("ts", ""),
            "type": ev.get("type", ""),
            "note": ev.get("note", ""),
            "fingerprint": ev.get("fingerprint_after"),
            "change_count": count,
            "codes": codes[:LINEAGE_GROUP_LIMIT],
        })
    return out


def build_analytics(model: dict, ledger: dict, health: dict) -> dict:
    """从历史快照派生时间序列与差异摘要；不新增事实，只做只读投影。"""
    caps = {c["code"]: c for _, _, c in _iter_caps(model)}
    events = (ledger.get("history") or {}).get("events") or []

    maturity: dict[str, dict] = {}
    for ev in events:
        sd = ev.get("state_digest") or {}
        for code in sorted(sd):
            st = sd[code] or {}
            level = int(st.get("l", 0) or 0)
            point = {
                "seq": ev.get("seq"),
                "ts": ev.get("ts", ""),
                "level": level,
                "level_code": LEVELS.get(level, {}).get("code", f"L{level}"),
                "completion": round(float(st.get("c", 0) or 0), 2),
                "tier": st.get("t", "declared"),
            }
            row = maturity.setdefault(code, {"series": []})
            last = row["series"][-1] if row["series"] else None
            if last is None or (last["level"], last["tier"], last["completion"]) != (
                    point["level"], point["tier"], point["completion"]):
                row["series"].append(point)

    # 分析层是「当前能力」的投影：已从 registry 移除（退役）的编码只留在
    # append-only 历史里，不进成熟度序列（否则 verify 判「未知能力」）。
    maturity = {code: row for code, row in maturity.items() if code in caps}

    # 当前状态必须在序列末尾；旧账本缺快照时也能画出单点。
    for code, c in caps.items():
        row = maturity.setdefault(code, {"series": []})
        level = int(c.get("level", 0) or 0)
        point = {
            "seq": len(events),
            "ts": (events[-1].get("ts", "") if events else ""),
            "level": level,
            "level_code": c.get("level_code", LEVELS.get(level, {}).get("code", f"L{level}")),
            "completion": round(float(c.get("completion", 0) or 0), 2),
            "tier": c.get("evidence_tier", "declared"),
        }
        last = row["series"][-1] if row["series"] else None
        if last is None:
            row["series"].append(point)
        elif (last["level"], last["tier"], last["completion"]) != (
                point["level"], point["tier"], point["completion"]):
            row["series"].append(point)
        row["current_level"] = level
        row["current_tier"] = point["tier"]

    if events:
        last_event = events[-1]
        prev_sd = events[-2].get("state_digest") if len(events) >= 2 else {}
        change = diff_state(prev_sd or {}, last_event.get("state_digest") or {})
        change.update({
            "event_seq": last_event.get("seq"),
            "ts": last_event.get("ts", ""),
            "from_fingerprint": last_event.get("fingerprint_before"),
            "to_fingerprint": last_event.get("fingerprint_after"),
        })
    else:
        change = {
            "event_seq": 0, "ts": "", "from_fingerprint": None,
            "to_fingerprint": None, "level_transitions": [], "added": [],
            "removed": [], "completion_delta": [], "evidence_changes": [],
        }

    return {
        "schema": ANALYTICS_SCHEMA,
        "purpose": "能力成熟度与健康度的只读投影；前端不得写回账本。",
        "levels": [LEVELS[i]["code"] for i in range(6)],
        "maturity": maturity,
        "change_summary": change,
        "health": health,
        "recommended_actions": recommended_actions(model, ledger, health),
        "recommendation_note": health.get("recommendation_note"),
        "timeline": build_event_timeline(events),
        "lineage": build_lineage_projection(model, ledger),
    }


def apply_analytics(model: dict, ledger: dict,
                    runtime_signals: list[dict] | None = None) -> dict:
    """统一重算分析摘要、队列健康增益与看板摘要字段。"""
    health = compute_health_dimensions(model, ledger)
    model["summary"]["health_dimensions"] = {
        k: v["score"] for k, v in health["dimensions"].items()}
    model["summary"]["health_overall"] = health["overall"]
    model["summary"]["health_method"] = HEALTH_METHOD
    model["summary"]["health_coverage"] = health["coverage"]
    if health.get("recommendation_note"):
        model["summary"]["health_recommendation_note"] = health["recommendation_note"]
    else:
        model["summary"].pop("health_recommendation_note", None)
    analytics = build_analytics(model, ledger, health)
    model["analytics"] = analytics
    gain = {a["code"]: a["health_gain"]
            for a in analytics["recommended_actions"]}
    model["next_queue"] = build_next_queue(
        model, health_gain=gain, note_ledger=ledger,
        runtime_signals=runtime_signals,
        paused_projects=paused_project_codes(ledger))
    return health


def sync_architecture(ledger: dict, model: dict, repo_root: Path, proj_rel: str) -> None:
    """把嵌套组件树与文档索引写回 architecture，供架构钻取视图使用。

    v2.0.1：遍历 capability_model.projects；旧单项目形状仍只有一次循环。
    """
    projects = ledger.setdefault("architecture", {}).setdefault("projects", [])
    for pm in model.get("projects", []):
        ap = next((p for p in projects if p.get("id") == pm["code"]), None)
        if ap is None:
            ap = {
                "id": pm["code"],
                "name": pm["name"],
                "path": pm.get("root", proj_rel),
                "modules": [],
                "data_flow": [],
                "controls": [],
            }
            projects.append(ap)
        cm_by_code = {m["code"]: m for m in pm["modules"]}
        for am in ap["modules"]:
            bare = am["id"].replace("M-", "")
            cm = cm_by_code.get(bare) or cm_by_code.get(f"{pm['code']}.{bare}")
            if cm:
                am["component_tree"] = cm["component_tree"]
                am["doc_index"] = cm["doc_index"]
                am["capability_codes"] = [c["code"] for c in cm["caps"]]


# ------------------------------ 主流程 ------------------------------

def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".", help="项目根目录（默认当前目录）")
    ap.add_argument("--registry", help="registry.json 路径（默认 <root>/governance/registry.json）")
    ap.add_argument("--ledger", help="账本路径（默认 <root>/governance/DECISION_LEDGER.json）")
    ap.add_argument("--board", help="看板 HTML 路径（默认由 board_path.resolve 解析）")
    ap.add_argument("--no-board", action="store_true", help="不同步看板内嵌数据")
    ap.add_argument("--test-report",
                    help="测试报告 JSON（由 scripts/run_tests.py 生成）；"
                         f"缺省自动采用 <root>/{DEFAULT_TEST_REPORT_REL}，显式指定但文件不存在则 fail-closed")
    ap.add_argument("--dry-run", action="store_true", help="只打印摘要，不写文件")
    ap.add_argument("--expect-fingerprint", help="读取账本时的 current_fingerprint；不符则拒绝写入（CAS）")
    ap.add_argument("--allow-regress", action="store_true",
                    help="人批准的数据迁移专用：允许能力 level 下降（默认拒绝，v1.8.0 门禁）")
    ap.add_argument("--strict-evidence", action="store_true",
                    help="拒绝未绑定源码摘要的测试报告（CI / 发布门禁建议开启）")
    ap.add_argument("--check", action="store_true",
                    help="漂移门禁：重算结果与已写账本不一致即 exit 1（不写盘）")
    ap.add_argument("--binding-report",
                    help="把符号级证据绑定 advisory 写成 JSON 报告（供映射修正人审消费）")
    ap.add_argument("--runtime-signals",
                    help="运行时信号投影 JSON（由 scripts/runtime_signals.project_signals 产出）；"
                         "提供时按精确能力点重排 next_queue，不改 level/completion")
    args = ap.parse_args()

    runtime_signals = None
    if args.runtime_signals:
        try:
            raw = json.loads(Path(args.runtime_signals).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise SystemExit(f"[BLOCK] 运行时信号投影不可读：{exc}")
        if isinstance(raw, dict):
            raw = raw.get("signals") or raw.get("items") or []
        if not isinstance(raw, list):
            raise SystemExit("[BLOCK] 运行时信号投影必须是数组或含 signals/items 的对象")
        runtime_signals = raw

    repo_root = Path(args.root).resolve()
    reg_path = Path(args.registry) if args.registry else repo_root / "governance" / "registry.json"
    ledger_path = Path(args.ledger) if args.ledger else repo_root / "governance" / "DECISION_LEDGER.json"
    board_path = Path(args.board) if args.board else board_resolve(repo_root)

    # registry 由图纸产生时：只认默认档，手改过就不重算、什么都不写。
    if managed_by_blueprint(repo_root):
        why = ("--registry 指向别的档" if not is_default_registry(repo_root, reg_path)
               else registry_drift(repo_root))
        if why:
            print(f"[BLOCK] {drift_message(why)}", file=sys.stderr)
            sys.exit(2)

    cfg_all = json.loads(Path(reg_path).read_text())
    projects_cfg = normalize_projects(cfg_all)
    if not projects_cfg:
        raise SystemExit("registry 未提供 project 或 projects[]，无法生成能力模型")
    first_cfg = projects_cfg[0]
    ledger = json.loads(Path(ledger_path).read_text()) if Path(ledger_path).exists() else {
        "ledger_version": "1.0",
        "title": f"{first_cfg.get('name', first_cfg['code'])} 决策与能力账本",
        "purpose": "单一事实源：决策、裁决、待办及能力索引的唯一写入点。",
        "last_updated": "",
        "owner": "待定",
        "workflow": [
            "所有重大决策/裁决/待办只写入本文件 entries，不再新建独立报告。",
            "新增条目分配稳定 id，状态初始 proposed/decided，填齐字段。",
            "旧决策被取代时设 superseded/supersedes，用取代链表达演进。",
            "能力等级与完成度由 build_capability_model.py 从证据重算，禁止手填。",
        ],
        "fields": {
            "id": "稳定标识，永不复用",
            "status": "proposed | decided | done | superseded | deferred",
            "evidence": "证据/文档路径，可追溯到原始取证",
            "confidence": "high | medium | low",
        },
        "entries": [],
        "module_map": {"modules": []},
        "architecture": {"projects": []},
    }

    # 场景预检：版本契约 + 并发 CAS（fail-closed，任何一项不过都不写盘）
    lv = str(ledger.get("ledger_version", "1.0"))
    if lv not in SUPPORTED_LEDGER_VERSIONS:
        print(f"[BLOCK] 账本版本 {lv} 不受本生成器支持（支持 {sorted(SUPPORTED_LEDGER_VERSIONS)}）；"
              "请先导出快照并人工确认迁移，不要跨版本直写。", file=sys.stderr)
        sys.exit(2)
    for n in stale_notes(ledger, datetime.now(timezone.utc).date()):
        print(f"[WARN] 笔记 {n.get('id')} proposed 超过 {NOTE_STALE_DAYS} 天未确认"
              f"（{n.get('date')}）：请人 note-confirm，或 note-archive", file=sys.stderr)
    if args.expect_fingerprint:
        cur_fp = (ledger.get("capability_model", {}).get("history", {})
                  .get("current_fingerprint"))
        if cur_fp != args.expect_fingerprint:
            print(f"[BLOCK] 并发写入：读取时指纹 {args.expect_fingerprint}，当前 {cur_fp}。"
                  "期间有人改过账本，请重新读取并合并变更后再试。", file=sys.stderr)
            sys.exit(2)

    # v2.1.0：路径全集取自 git index。仓库里没有的文件一律不进账本，
    # 这样「本机绿、干净检出红」的差异在生成阶段就不存在了。
    scope = RepoScope(repo_root)
    if scope.verified:
        print(f"[SCOPE] 路径全集取自 git index：{len(scope.files)} 个已跟踪文件")
    else:
        print(f"[WARN] {scope.why}：账本可能引用仓库外路径，"
              "干净检出会暴露差异（建议在 git 仓库内重跑）")

    # B5：构建与 --check 必须共用同一个路径解析；否则漏传参数会把同一账本
    # 重算成两种证据等级，--check 误报漂移。
    report_path = resolve_test_report(args.test_report, repo_root)
    test_report = load_test_report(report_path, repo_root)
    if report_path is not None and test_report is None:
        print(f"[WARN] 测试报告不可用或整体未通过（{report_path}）；所有证据保持 declared")
    bound, fresh = False, True
    if test_report is not None:
        binding = test_report.get("evidence_binding") or {}
        bound = bool(binding.get("inputs"))
        if bound:
            for pcfg in projects_cfg:
                fresh, detail = check_freshness(test_report, repo_root, pcfg["root"], scope)
                if not fresh:
                    break
            if not fresh:
                print(f"[WARN] 报告源码摘要不可复现（{detail}）：报告生成后源码/测试已变化，"
                      "或报告引用了未入库的文件；本次不予采信，verified 全部回落 declared")
                test_report = None
        elif args.strict_evidence:
            print("[WARN] 报告未绑定源码摘要，--strict-evidence 下不予采信")
            test_report = None
        else:
            print("[WARN] 报告未绑定源码摘要；建议用 v0.8.0+ 的 run_tests.py 重跑")
    model = build(repo_root, cfg_all, ledger, test_report=test_report, scope=scope,
                  runtime_signals=runtime_signals)
    # 符号级绑定旁路报告：读 registry 声明做独立观察，供 --binding-report 人审。
    # 真正改 tier 的硬门禁在 build() 内，基于实际证据（ev）计算 binding_status。
    # 两条路径数据源不同：主仓 registry 声明了 tests 故一致；demo 用 hints，
    # 故 advisory 仍报 no_tests 而硬门禁按实际 unit_test 判 bound。
    advisory = _binding_advisory(repo_root, cfg_all, scope,
                                  resolve_declared=resolve_declared,
                                  glob_files=glob_files)
    _print_binding_advisory(advisory)
    if args.binding_report:
        Path(args.binding_report).parent.mkdir(parents=True, exist_ok=True)
        Path(args.binding_report).write_text(
            json.dumps({"generated_at": datetime.now().strftime("%Y-%m-%d %H:%M HKT"),
                        "advisory": advisory}, ensure_ascii=False, indent=2),
            encoding="utf-8")
        print(f"绑定报告已写入 {args.binding_report}")
    if args.check:
        drift = diff_projects(
            (ledger.get("capability_model") or {}).get("projects") or [],
            model.get("projects") or [],
        )
        # v2.3.0：issue 也是账本投影，手删/篡改派生 issue 必须被发现
        drift = drift + _check_issues(ledger, model)
        if runtime_signals:
            drift = drift + diff_queue_risk(ledger, model)
        if drift:
            print("[DRIFT] 账本与「registry + 仓库」重算结果不一致：", file=sys.stderr)
            for line in drift[:20]:
                print("  - " + line, file=sys.stderr)
            print(f"[DRIFT] 共 {len(drift)} 处；重跑生成器并提交账本是唯一修法。",
                  file=sys.stderr)
            sys.exit(1)
        print("[OK] 账本 = f(registry, 仓库, 报告)：可复算（含派生 issue）")
        return
    model["summary"]["evidence_bound"] = bool(bound and fresh and test_report is not None)
    model["summary"]["evidence_freshness"] = (
        "fresh" if bound and fresh else "stale" if bound else "unbound")
    ts = datetime.now().strftime("%Y-%m-%d %H:%M HKT")
    # 历史/经验只依赖派生状态与既有事件；dry-run 也计算，以便预览将产生的事件（不落盘）
    new_event = evolve(ledger, model, ts)
    # evolve 之后重算分析层与队列：趋势必须包含本次新事件，
    # 任务卡则携带最新已确认经验与健康增益（build 内那次只是未接入经验的快照）。
    # v2.x：本轮**先收敛派生 issue，再算分析层**——顺序反了会写出自相矛盾的账本。
    # apply_analytics 按当时的 work_items 算 work_health（issue 条数计分），
    # 而落盘的 work_items 是收敛后的集合；护栏 28 analytics_maturity_valid 按
    # 最终状态复算 → 分数与重算不符 → 判红。只要本轮关单/重开任何一条派生
    # issue 就会触发（2026-11-28 实测复现：单次跑出 all_ok=False）。
    synced_items = _sync_derived_issues(
        ledger.get("work_items") or [], _caps_of_model(model))
    ledger["work_items"] = synced_items
    apply_analytics(model, ledger, runtime_signals=runtime_signals)
    sync_architecture(ledger, model, repo_root, first_cfg["root"])

    print(json.dumps(model["summary"], ensure_ascii=False, indent=2))
    if args.dry_run:
        for pnode in model["projects"]:
            print(f"[{pnode['code']}] {pnode['name']}")
            for m in pnode["modules"]:
                caps = " ".join(c["level_code"] for c in m["caps"])
                print(f"  {m['code']:<24} {m['completion']:.2f}  {caps}")
        print(f"\n证据分层：{model['summary']['evidence_tier_distribution']} "
              f"· verified 覆盖 {model['summary']['verified_coverage']:.0%}")
        print(f"历史：{model['history']['event_count']} 事件 · 指纹 {model['history']['current_fingerprint']}"
              + (f" · 将追加 #{new_event['seq']} {new_event['type']}" if new_event else " · 无变化（幂等）"))
        ls = ledger.get("lessons", {})
        print(f"经验：{sum(1 for n in lesson_notes(ledger) if n.get('status') == 'confirmed')} 条已确认 · {len(ls.get('candidates', []))} 个候选")
        print("\n下一轮任务队列（SELECT 产出，按完成度升序）：")
        for t in model["next_queue"]:
            gap = "/".join(t["missing_evidence"]) or "无显式缺口"
            lesson = f" · 经验 {','.join(x['id'] for x in t['lessons'])}" if t["lessons"] else ""
            risk = (f" · 风险 {t['risk_score']}({t['risk_signal']})"
                    if t.get("risk_signal") else "")
            print(f"  #{t['rank']} {t['code']:<24} {t['level']}→{t['target_level']} "
                  f"缺[{gap}] · {t['action']}{lesson}{risk}")
        return

    # v1.8.0 不降级硬门禁：重算不得把任何能力 level 调低。
    # 默认开启；--allow-regress 仅供人批准的数据迁移显式绕过。
    if not getattr(args, "allow_regress", False):
        down = no_regress(ledger, model)
        if down:
            print("[BLOCK] 重算会降级以下能力，拒绝写盘：" + "; ".join(down[:10]),
                  file=sys.stderr)
            sys.exit(2)

    lc = ledger.get("lifecycle", {})
    if isinstance(lc, dict) and lc.get("state", "active") != "active":
        print(f"[BLOCK] 项目生命周期为 {lc.get('state')}：冻结/归档期间不得写入账本。"
              "用 lifecycle.py unfreeze --approved-by <人> 解冻（归档为终态）。",
              file=sys.stderr)
        sys.exit(2)

    ledger["capability_model"] = model
    # v2.3.0：把非 bound 能力投影成派生 issue（幂等；保留人工 owner/detail；
    # 转 bound 自动关单）。issue 是账本视图，不靠手工 add 维护。
    # v2.x：复用上面已收敛的同一份集合（_sync_derived_issues 幂等，两次调用
    # 结果相同），保证「分析层取数的 work_items」与「落盘的 work_items」同版本。
    ledger["work_items"] = synced_items
    ledger["last_updated"] = ts
    Path(ledger_path).parent.mkdir(parents=True, exist_ok=True)
    Path(ledger_path).write_text(json.dumps(ledger, ensure_ascii=False, indent=2))

    if not args.no_board and Path(board_path).exists():
        compact = json.dumps(ledger, ensure_ascii=False, separators=(",", ":"))
        html = Path(board_path).read_text()
        pattern = r"const EMBED = \{.*?\};\nlet DATA"
        if not re.search(pattern, html, re.S):
            raise SystemExit("看板 EMBED 同步失败：未找到 const EMBED / let DATA 标记")
        # 用 lambda 作为替换值：避免账本中的反斜杠被 re.sub 解释为转义；
        # 不再用 html2 != html 判断成功——状态未变时内容本就相同，那是正常幂等。
        html2 = re.sub(
            pattern,
            lambda _m: "const EMBED = " + compact + ";\nlet DATA",
            html, count=1, flags=re.S,
        )
        # v2.32.0：GOAL_WINDOW 的来源摘要包含账本 sha256，必须与 EMBED 同代。
        # 老看板尚无该数据段时跳过（等 upgrade 重建骨架），新看板必须刷新。
        if GOAL_WINDOW_RE.search(html2):
            root = Path(ledger_path).resolve().parent.parent
            html2 = inject_goal_window(html2, build_goal_window(root, ledger))
        Path(board_path).write_text(html2)
        print("已同步账本与看板内嵌数据")
    else:
        print("已写入账本（看板未同步）")


if __name__ == "__main__":
    main()
