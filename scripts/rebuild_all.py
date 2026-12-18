#!/usr/bin/env python3
"""全链重算入口：把「改代码 → 手跑一串派生物 → 人工盯顺序」变成一条命令。

第一性原理
----------
昨晚一个小改动花了 5 小时：写代码 5 分钟，其余全在**手工重跑一串派生物**
（证据卡 → 账本 → 看板 → 本体投影 → 摘要重记），并踩了三个坑：

    A  混版本报告：产证**先跑用例、后从磁盘算摘要**，于是报告说「A 版」、
       用例却是「B 版」——摘要永远等于「跑完之后那一刻的源码」，永远不可能自证。
    B  撕裂账本：产证期间另一个进程重写 ``governance/``，被拷成半份，
       护栏全红，而「谁在写」不在产证的管控范围内。
    C  死循环：漂移未清就产证 → 产证红 → 记录派生被拒 → 记录更新不了 → 回到产证红。

这三个坑有同一个形状：**顺序与「能不能跳」只存在于人的脑子里**。
所以本入口只做三件事，把人的记忆换成机器可验的等式：

    1  把**顺序**固化成代码：S0→S1→S2→S3→S4→S5→S6→S7，跨脚本的先后不再靠人记；
    2  把「**能不能跳**」固化成数值等式：跳过只认**内容相等**（逐文件 sha256
       映射相等），不认 mtime；跳过时必须输出「跳过 + 理由 + 证据数值」，
       让人知道不是漏跑；
    3  把「**报告会不会撒谎**」固化成落盘前的证明：产证写临时档，
       跑前/跑后逐文件快照相等才允许原子落盘（``os.replace``）。

**「红」不等于「不能落盘」，「撒谎」才是不许落盘。**
产证红（``overall=fail``）照样如实落盘——那是对现状的忠实记录，生成器据此把
verified 如实回落 declared；若不落盘，线上报告永远停在旧版本，
「报告新鲜度」与「代码现状」永久脱节，下一轮的跳过判据也会永久失效。

本入口**不维护任何状态文件**：每次运行都**从事实源重算**每个阶段的完成判据，
已满足就跳过。于是「续跑」=「再跑一次同一条命令」，天然幂等、天然可续，
也消除了「入口在仓内留状态 → 自指漂移」的风险。

六条纪律
--------
1. **零第三方依赖**（只用标准库）；
2. **只编排，不重刻业务规则**：每条完成判据都调用既有脚本的只读接口，
   入口只补「跨脚本的一致性等式」（例如「记录的 source_digest == 报告摘要」）；
3. **不改任何既有脚本、不改任何报告 schema**：改 ``run_tests.py`` 会触发
   M3 工具同步，进而让每个下游项目重跑 15–25 分钟产证——代价与收益不成比例；
4. **完成判据必须是可独立验证的数值/等式**，不得用「命令退出码 0」代替；
5. **退出码严格区分「状态判红」(2) 与「工具报错」(3)**：
   前者说「世界不对，人要看」，后者说「流程坏了，程序要看」；
6. ``--approved-by`` 是**人工批准的转录**，不是身份认证。

用法
----
    python3 scripts/rebuild_all.py --target . --check
    python3 scripts/rebuild_all.py --target . --check --json
    python3 scripts/rebuild_all.py --target . --dry-run
    python3 scripts/rebuild_all.py --target . --approved-by 张三
    python3 scripts/rebuild_all.py --target . --stages S3,S4 --approved-by 张三
    python3 scripts/rebuild_all.py --target . --downstream ../julia-dev-squad --check

阶段（每阶段的完成判据都是等式，不是「跑过了」）
----------------------------------------------
    S0 预检      只读恒跑：target 是仓、账本/registry 可解析、tests/ 有用例、
                 三个必需脚本存在、所有子命令 cwd 强制 = target
    S1 本体投影  ``ontology.py check --json``（不带 --target）→ ok / generated_synced /
                 errors=[]，且 ``check.ontology_digest == 账本 governance_meta.ontology_digest``
    S2 治理骨架  ``upgrade.py plan --json`` → noop=true / blocks=[] / risk=none，
                 账本 method_assets 两个摘要 == 实算，8 个工具副本全 in-sync
    S3 产证      报告 inputs 的 (path→sha256) 映射 == 当前 ``tests/**/test_*.py``
                 实算映射（集合相等 + 逐个 sha256 相等）；聚合摘要一致；
                 overall=pass。跑则写临时档，跑前/跑后快照相等才原子落盘
    S4 证据投影  ``gen_test_records.py --check`` → 0；记录数 == 声明数；
                 每条记录 source_digest == 报告摘要；``ledger.test_results``
                 的 source_sha256 / summary.total == 报告实况
    S5 取证校验  ``build_capability_model --check`` → ``[OK] 账本 = f(registry,仓库,报告)``；
                 ``verify_ledger --strict`` → all_ok 且 fail==0；看板 EMBED == 账本
    S6 证据账本  证据账本是链的下游派生物（输入＝账本 + 报告），必须在 S5 之后算；
                 ``evidence cli check`` → 0；产物的 ``built_from.source_digest`` == 报告
                 source_digest；产物能力数 == registry 声明数。校验红 → **failed**
                 （fail-closed，不当 needs_run 放过）
    S8 图纸派生  6 张单文件 HTML 也是派生物（输入＝账本 + 证据账本 + 本体 + 源码）：
                 每张图的模型 digest 必须出现在对应 HTML 里（内容相等，不认 mtime）。
                 2026-11-30 实测：账本回正后 6 张图里 5 张过期、--check 却全绿，
                 用户看到旧数字——图不入链就是「看着自洽其实撒谎」。
    S7 跨仓升级  v1 语义：**只读体检**，不执行 apply（``--downstream``）

退出码
------
    0  成功：所有阶段完成判据成立（跳过也算成立）
    1  参数错误 / 前置不满足：CLI 用法错、缺 --approved-by、target 不存在或不是仓、缺必需文件
    2  校验失败：阶段执行完了但完成判据不成立；或产证结果作废（源码/账本在产证期间变动）；
       或护栏有 fail
    3  阶段执行失败：受管子命令非 0 退出或崩溃（工具自身报错）
    4  锁冲突：另一实例持有 ``<target>/.git/rebuild_all.lock`` 且在 --lock-timeout 内未释放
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
import hashlib
import importlib.util
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path

if sys.version_info < (3, 10):
    sys.exit("[python] FAIL: rebuild_all.py 需要 Python ≥ 3.10，当前 "
             f"{sys.version_info[0]}.{sys.version_info[1]}（{sys.executable}）")

try:  # pragma: no cover - 非 POSIX 平台降级为「只用事後比對」
    import fcntl
except ImportError:  # pragma: no cover
    fcntl = None


# --------------------------------------------------------------------------
# 常數
# --------------------------------------------------------------------------

SCHEMA = "rebuild-all/1"
ENTRY_ROOT = Path(__file__).resolve().parents[1]

REPORT_REL = "governance/test_report.json"
LEDGER_REL = "governance/DECISION_LEDGER.json"
REGISTRY_REL = "governance/registry.json"
GOV_REL = "governance"
TEST_DIR_REL = "tests"

REPORT_SCHEMA = "ledger-test-report/1"
DIGEST_ALGORITHM = "sha256-files-v1"
RECORD_SUFFIX = "_TEST_RECORD.md"

# 產證的臨時報告檔名前綴。它**刻意**落在 governance/ 裡（與線上報告同目錄 →
# os.replace 保證同文件系統、原子替換），所以「governance/ 快照」必須排除它：
# 否則入口會把自己的寫入誤判成「外部進程改寫了 governance/」。
#
# **前綴 + 每次運行獨佔檔名**（見 ``_report_tmp_path``）：固定檔名會讓
# 「被 kill 掉的入口留下的孤兒進程」與「新實例」寫同一個檔案 → 競態 →
# 孤兒的半份報告可能被 os.replace 換上線（2026-11-28 QA 實測）。
REPORT_TMP_PREFIX = ".rebuild_all_test_report."
SNAPSHOT_EXCLUDE_PREFIXES = (REPORT_TMP_PREFIX,)

STAGE_IDS = ("S0", "S1", "S2", "S3", "S4", "S5", "S6", "S8", "S7")

EXIT_OK = 0
EXIT_USAGE = 1
EXIT_DRIFT = 2
EXIT_TOOL = 3
EXIT_LOCK = 4

# 各階段預計耗時（秒）——用於 --dry-run 的計劃輸出與「省下多少分鐘」的估算。
STAGE_ESTIMATE_S = {
    "S0": 1.0, "S1": 2.0, "S2": 3.0, "S3": 1500.0, "S4": 5.0, "S5": 8.0,
    "S6": 3.0, "S8": 12.0, "S7": 3.0,
}

# 图纸派生：出图命令 + 对应 HTML + 模型所在 JSON 键。
# 判据是「模型 digest 出现在 HTML 里」——内容相等，不认 mtime。
# 这些图原先不在任何阶段里：事实源变了它们悄悄过期，而 --check 全绿，
# 正是「看着自洽其实撒谎」。2026-11-30 实测 6 张图里 5 张过期。
BLUEPRINT_OUTPUTS: tuple[tuple[str, str, str], ...] = (
    ("module-row", "verification/generated/MODULE_ROW.html", "digest"),
    ("goal-snapshot", "verification/generated/GOAL_SNAPSHOT.html", "digest"),
    ("evidence-map", "verification/generated/EVIDENCE_MAP.html", "digest"),
    ("data-flow", "verification/generated/DATA_FLOW.html", "digest"),
    ("ontology-map", "verification/generated/ONTOLOGY_MAP.html", "digest"),
    ("index", "verification/generated/BLUEPRINT_INDEX.html", "digest"),
)

# 工具在目標倉裡的相對路徑（優先用目標倉自己的；缺則該階段 n/a）。
TOOL_ONTOLOGY = "scripts/ontology.py"
TOOL_UPGRADE = "scripts/upgrade.py"
# 产证脚本的唯一宣告点：方法论仓在 scripts/，下游项目仓在 governance/。
# S0 前置与 S3 执行必须共用这份解析结果，不能各写一份路径——否则又回到
# 「检查说脚本存在、执行却用错路径」的假绿/假失败分叉（2026-12-01 实测）。
TOOL_RUN_TESTS_CANDIDATES: tuple[str, ...] = (
    "scripts/run_tests.py",
    "governance/run_tests.py",
)
TOOL_GEN_RECORDS = "scripts/gen_test_records.py"
TOOL_WORK_PANEL = "scripts/work_panel.py"
TOOL_BUILD_MODEL = "governance/build_capability_model.py"
TOOL_VERIFY_LEDGER = "governance/verify_ledger.py"
# 證據賬本是一個**包**（相對導入），不是單文件腳本 → 只能按模塊跑。
TOOL_EVIDENCE = "evidence/cli.py"
# 證據賬本快照的落盤位置。刻意**不**放 docs/ 或 templates/：
# templates/ 是 installable 資產組，放產物會放大下游變更面。
EVIDENCE_LEDGER_REL = "evidence/EVIDENCE_LEDGER.json"


# --------------------------------------------------------------------------
# 純函數：摘要、映射比對、快照
# --------------------------------------------------------------------------

def sha256_bytes(data: bytes) -> str:
    """sha256 十六进制摘要。"""
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    """文件內容摘要（讀二進制，不做文本歸一化）。"""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def test_files(root: Path, base: str = TEST_DIR_REL) -> list[Path]:
    """按 ``run_tests.py`` 同源口徑發現測試文件。

    排序鍵必須是 **parts 元組**（``PurePath.__lt__`` 比的是 ``_parts_normcase``，
    POSIX 上即 parts 元組），不是字符串：病態路徑（``tests/a-b/`` 對
    ``tests/a/b/``）上兩者會分歧，摘要因此對不上。
    """
    base_dir = Path(root) / base
    if not base_dir.is_dir():
        return []
    return sorted((p for p in base_dir.rglob("test_*.py") if p.is_file()),
                  key=lambda p: tuple(p.parts))


def compute_binding_map(root: Path, base: str = TEST_DIR_REL,
                        cwd: Path | None = None) -> list[dict]:
    """實算當前的 (path→sha256) 綁定映射。

    口徑與 ``scripts/run_tests.py`` 逐字同源：相對路徑基準是 ``Path.cwd()``
    （入口強制 cwd = target，因此這裡默認以 root 為基準），排序按 parts 元組，
    按 rel 去重。**主判據用這份映射做集合相等**，比聚合摘要更強——
    它同時覆蓋「內容」與「文件集合」，且與 run_tests 的實現細節解耦。
    """
    root = Path(root).resolve()
    base_cwd = Path(cwd).resolve() if cwd is not None else root
    rows: list[dict] = []
    seen: set[str] = set()
    for path in test_files(root, base):
        try:
            rel = path.resolve().relative_to(base_cwd).as_posix()
        except ValueError:
            rel = path.name
        if rel in seen:
            continue
        seen.add(rel)
        rows.append({"path": rel, "sha256": sha256_file(path)})
    return rows


def aggregate_digest(rows: list[dict]) -> str:
    """把 (path, sha256) 行聚合成 16 位摘要——與 run_tests.py 的公式一致。"""
    payload = "".join(f"{r['path']}:{r['sha256']}\n" for r in rows)
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def compute_binding_digest(root: Path, base: str = TEST_DIR_REL,
                            cwd: Path | None = None) -> str:
    """實算綁定摘要（16 位）——給人看的證據數值。"""
    return aggregate_digest(compute_binding_map(root, base, cwd))


def diff_file_maps(left: dict[str, str], right: dict[str, str]) -> dict:
    """比較兩份 (path→sha256) 映射，回傳新增 / 刪除 / 內容變更三類差異。"""
    return {
        "added": sorted(set(right) - set(left)),
        "removed": sorted(set(left) - set(right)),
        "changed": sorted(p for p in set(left) & set(right)
                          if left[p] != right[p]),
    }


def verify_report_binding(report: dict | None, root: Path,
                          base: str = TEST_DIR_REL) -> dict:
    """校驗報告的證據綁定是否仍對應當前源碼。

    返回的 ``checks`` 是逐條可獨立驗證的等式：

    * ``file_map_equal``          —— 報告 inputs 映射 == 實算映射（主判據）
    * ``source_digest_consistent`` —— 由報告自己的 inputs 重算的聚合 == 報告摘要
    * ``overall_pass`` / ``no_failures`` / ``no_errors`` / ``counts_add_up``
    """
    report = report or {}
    binding = report.get("evidence_binding") or {}
    inputs = binding.get("inputs") or []
    report_map = {str(i.get("path", "")): str(i.get("sha256", "")) for i in inputs}

    live_rows = compute_binding_map(root, base)
    live_map = {r["path"]: r["sha256"] for r in live_rows}
    diff = diff_file_maps(report_map, live_map)

    report_digest = binding.get("source_digest")
    recomputed = aggregate_digest(inputs)
    summary = report.get("summary") or {}

    def _int(key: str) -> int:
        try:
            return int(summary.get(key, 0) or 0)
        except (TypeError, ValueError):
            return 0

    checks = {
        "schema_ok": report.get("schema") == REPORT_SCHEMA,
        "algorithm_ok": binding.get("algorithm") == DIGEST_ALGORITHM,
        "file_map_equal": not (diff["added"] or diff["removed"] or diff["changed"]),
        "source_digest_consistent": bool(report_digest) and report_digest == recomputed,
        "overall_pass": report.get("overall") == "pass",
        "no_failures": _int("failed") == 0,
        "no_errors": _int("errors") == 0,
        "counts_add_up": (_int("passed") + _int("skipped")) == _int("total"),
    }
    return {
        "ok": all(checks.values()),
        "checks": checks,
        "live_digest": aggregate_digest(live_rows),
        "report_digest": report_digest,
        "recomputed_report_digest": recomputed,
        "live_files": len(live_map),
        "report_files": len(report_map),
        "added": diff["added"],
        "removed": diff["removed"],
        "changed": diff["changed"],
        "summary": summary,
        "overall": report.get("overall"),
    }


def snapshot_tree(root: Path, rel: str = GOV_REL,
                  exclude_prefixes: tuple[str, ...] = SNAPSHOT_EXCLUDE_PREFIXES
                  ) -> dict[str, str]:
    """目錄內容快照（排除 ``__pycache__`` 與入口自己的臨時檔）：``{相對路徑: sha256}``。

    這是坑 B 的**權威**保證：前後快照相等 ⟹ 產證期間沒有外部寫者動過
    ``governance/`` ⟹ 被拷貝的帳本不可能是撕裂的。鎖只能約束合作進程，
    「檢測」才是對不持鎖寫者有效的防線。

    ``exclude_prefixes`` 默認排除產證臨時報告：它由入口自己寫在 ``governance/`` 裡
    （為了 os.replace 原子性），不是「外部寫者改寫」的證據。按**前綴**排除是因為
    臨時檔名每次運行獨佔（孤兒進程的那一份也必須被排除，否則會被誤判成外部改寫）。
    """
    base = Path(root) / rel
    out: dict[str, str] = {}
    if not base.is_dir():
        return out
    for path in sorted(base.rglob("*"), key=lambda p: tuple(p.parts)):
        if not path.is_file():
            continue
        if "__pycache__" in path.parts or path.suffix == ".pyc":
            continue
        if any(path.name.startswith(prefix) for prefix in exclude_prefixes):
            continue
        out[path.relative_to(base).as_posix()] = sha256_file(path)
    return out


def load_json(path: Path) -> dict | None:
    """讀 JSON；不存在或不可解析時回傳 None（不拋，避免把判紅說成崩潰）。"""
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def short(value: object, n: int = 16) -> str:
    """縮短摘要用於人讀輸出（不截斷等式語義，只截顯示寬度）。"""
    text = str(value or "")
    return text if len(text) <= n else text[:n] + "…"


def human_duration(seconds: object) -> str:
    """把秒數寫成人讀的耗時。

    分鐘級的階段（產證動輒 40+ 分鐘）必須在輸出裡**看得出來** —— 否則人會
    以為「跳過產證省了 25 分鐘」，而實際上那 42 分鐘它跑掉了（D-3）。
    """
    try:
        value = float(seconds or 0.0)
    except (TypeError, ValueError):
        value = 0.0
    if value < 60:
        return f"{value:.1f}s"
    return f"{value:.1f}s（{value / 60:.1f} 分）"


def name_list(names: object, limit: int = 5) -> str:
    """人讀輸出的檔名清單（前 limit 個 + 「等 N 個」）。

    規格 A4：**必須點名是哪個檔案變了**（只給「變更 1」等於沒說）。
    """
    items = [str(n) for n in (names or [])]
    if not items:
        return "（无）"
    head = "、".join(items[:limit])
    if len(items) > limit:
        return f"{head} 等 {len(items)} 个"
    return head


def rel_to(path: Path, root: Path) -> str:
    """把絕對路徑轉成相對 root 的 POSIX 路徑；無法相對化時退回文件名。

    JSON 一律用相對路徑（零絕對路徑洩漏）。
    """
    try:
        return Path(path).resolve().relative_to(Path(root).resolve()).as_posix()
    except (ValueError, OSError):
        return Path(path).name


def _report_tmp_path(root: Path) -> Path:
    """本次運行**獨佔**的臨時報告路徑。

    落在 ``governance/`` 裡（與線上報告同目錄 → 同文件系統 → ``os.replace``
    原子替換），但**檔名每次運行獨佔**（pid + 隨機串）：

    2026-11-28 QA 實測 D-5：入口被 ``kill -TERM`` 後，孤兒的 run_tests.py
    子進程**繼續跑到結束**，而它與新實例共用同一個固定臨時路徑 → 競態 →
    孤兒寫的那份可能被 ``os.replace`` 換上線。

    附註（QA 順帶糾正的一處診斷，別再錯）：孤兒**不持有** flock —— ``Popen``
    默認 ``close_fds=True``，子進程不繼承鎖 fd → 父進程一死，新實例立刻能拿到
    鎖，**沒有陳舊鎖殘留**。所以問題不是「孤兒持鎖」，而是「孤兒繼續跑 +
    共用臨時檔」：前者靠信號處理器解決，後者靠本函數。
    """
    gov = Path(root) / GOV_REL
    gov.mkdir(parents=True, exist_ok=True)
    fd, path = tempfile.mkstemp(prefix=REPORT_TMP_PREFIX, suffix=".tmp",
                                dir=str(gov))
    os.close(fd)
    try:
        os.chmod(path, 0o644)  # mkstemp 給 0600；落盤後的報告權限要跟舊檔一致
    except OSError:
        pass
    return Path(path)


def _import_from(path: Path, name: str):
    """從目標倉動態導入一個只讀工具模組（不污染 sys.path 的常規導入）。"""
    try:
        spec = importlib.util.spec_from_file_location(name, Path(path))
        if spec is None or spec.loader is None:
            return None
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
        return module
    except Exception:  # noqa: BLE001 - 導入失敗等同「工具不可用」
        return None


# --------------------------------------------------------------------------
# 子命令執行器：cwd 強制 = target，逾時殺進程組
# --------------------------------------------------------------------------

class CommandResult:
    """一次子命令執行結果。"""

    __slots__ = ("argv", "rc", "stdout", "stderr", "duration_s", "timed_out")

    def __init__(self, argv: list[str], rc: int, stdout: str = "",
                 stderr: str = "", duration_s: float = 0.0,
                 timed_out: bool = False) -> None:
        self.argv = list(argv)
        self.rc = rc
        self.stdout = stdout
        self.stderr = stderr
        self.duration_s = duration_s
        self.timed_out = timed_out

    @property
    def ok(self) -> bool:
        return self.rc == 0 and not self.timed_out

    def tail(self, n: int = 6) -> str:
        """輸出末尾若干行（失敗時給人看工具的抱怨）。"""
        text = (self.stderr or "").strip() or (self.stdout or "").strip()
        lines = [ln for ln in text.splitlines() if ln.strip()]
        return "\n".join(lines[-n:])


class CommandRunner:
    """所有子命令的唯一出口。

    * ``cwd`` 強制等於 target —— 摘要路徑基準是 ``Path.cwd()``，
      跑偏會讓摘要與既有記錄不可比（症狀是護欄 24/32 全紅）；
    * 逾時殺**進程組**（``start_new_session=True`` + ``killpg``），
      否則子進程會洩漏；
    * 可被測試替換（注入假命令以記錄調用序列）。
    """

    def __init__(self, cwd: Path, stage_timeout: int = 0) -> None:
        self.cwd = Path(cwd)
        self.stage_timeout = int(stage_timeout or 0)
        self.calls: list[list[str]] = []
        # 當前正在跑的子進程（供信號處理器殺進程組用）。
        self._live: subprocess.Popen | None = None

    def run(self, argv: list[str], cwd: Path | None = None,
            timeout: int | None = None) -> CommandResult:
        argv = [str(a) for a in argv]
        work = Path(cwd) if cwd is not None else self.cwd
        limit = self.stage_timeout if timeout is None else int(timeout or 0)
        self.calls.append(list(argv))
        started = time.monotonic()
        try:
            proc = subprocess.Popen(
                argv, cwd=str(work), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, start_new_session=True)
        except OSError as exc:
            return CommandResult(argv, 127, "", str(exc), time.monotonic() - started)
        self._live = proc
        try:
            out, err = proc.communicate(timeout=limit or None)
        except subprocess.TimeoutExpired:
            self._kill_group(proc)
            try:
                out, err = proc.communicate(timeout=10)
            except Exception:  # noqa: BLE001 - 進程已死，取不到輸出就算了
                out, err = "", ""
            return CommandResult(argv, 124, out or "", err or "",
                                 time.monotonic() - started, timed_out=True)
        finally:
            self._live = None
        return CommandResult(argv, proc.returncode, out or "", err or "",
                             time.monotonic() - started)

    @staticmethod
    def _kill_group(proc: subprocess.Popen) -> None:
        """殺進程組（否則孫進程會洩漏，臨時目錄也刪不掉）。"""
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except (OSError, AttributeError):
            return
        try:
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except (OSError, AttributeError):
                pass

    # ---- 信號路徑：把「正在跑的子進程組」一起帶走 ----

    def kill_live(self, sig: int = signal.SIGTERM) -> int:
        """殺掉**當前正在跑**的子進程組（信號處理器用）。

        返回被信號到的進程組數（0 = 此刻沒有活著的子進程）。

        這裡**故意不 wait()**：調用方（信號處理器）隨後會自殺，等 reap 是子進程
        自己的事；在信號上下文裡搶著 reap 反而會與 ``communicate()`` 打架。
        只負責「把整組人一起帶走」——否則父進程一死，子進程就變成**孤兒**
        （2026-11-28 QA 實測：父進程 SIGTERM 後 run_tests.py 仍跑到結束）。
        """
        proc = self._live
        if proc is None:
            return 0
        try:
            os.killpg(os.getpgid(proc.pid), sig)
        except (OSError, AttributeError):
            return 0
        return 1

    def cleanup(self) -> int:
        """收尾清理：把還活著的子進程組一起帶走（防孤兒）。

        正常路徑下此刻沒有活著的子進程（``communicate`` 已返回）→ 返回 0。
        """
        return self.kill_live(signal.SIGTERM)


# --------------------------------------------------------------------------
# 產證窗口的獨佔閘（盡力而為，不作保證）
# --------------------------------------------------------------------------

class RepoLock:
    """``<target>/.git/rebuild_all.lock`` 上的 flock 排他鎖。

    * 用 ``fcntl.flock(LOCK_EX|LOCK_NB)``：默認不等待，拿不到即 exit 4；
    * POSIX 語義下進程退出即自動釋放 → **沒有陳舊鎖**（這是選 flock 不選
      ``O_EXCL`` 鎖文件的關鍵理由）；
    * 鎖檔放在 ``.git/`` 內 → 不進 git index，**不需要改 .gitignore**；
    * 非 POSIX 平台（無 ``fcntl``）降級為「只用事後比對」，並在輸出聲明。

    真正的保證來自**前後摘要比對**（檢測而非預防），不是鎖本身。
    """

    def __init__(self, target: Path, timeout: float = 0.0) -> None:
        self.target = Path(target)
        self.timeout = float(timeout or 0.0)
        self.path = self.target / ".git" / "rebuild_all.lock"
        self.fd: int | None = None
        self.acquired = False
        self.degraded = fcntl is None
        self.holder = ""

    def acquire(self) -> bool:
        if fcntl is None:
            self.degraded = True
            return True
        if not self.path.parent.is_dir():
            self.degraded = True
            return True
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                fd = os.open(str(self.path), os.O_CREAT | os.O_RDWR, 0o644)
            except OSError:
                self.degraded = True
                return True
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError:
                os.close(fd)
                if time.monotonic() >= deadline:
                    self.holder = self._read_holder()
                    return False
                time.sleep(0.2)
                continue
            self.fd = fd
            self.acquired = True
            try:
                os.ftruncate(fd, 0)
                os.write(fd, (
                    f"pid={os.getpid()} "
                    f"started={time.strftime('%Y-%m-%dT%H:%M:%S%z')} "
                    f"target={self.target.name}\n").encode("utf-8"))
                os.fsync(fd)
            except OSError:
                pass
            return True

    def _read_holder(self) -> str:
        try:
            return self.path.read_text(encoding="utf-8").strip()
        except OSError:
            return ""

    def release(self) -> None:
        if self.fd is None:
            return
        try:
            fcntl.flock(self.fd, fcntl.LOCK_UN)
        except (OSError, AttributeError):
            pass
        finally:
            try:
                os.close(self.fd)
            except OSError:
                pass
            self.fd = None
            self.acquired = False

    def __enter__(self) -> "RepoLock":
        return self

    def __exit__(self, *exc_info) -> None:
        self.release()


# --------------------------------------------------------------------------
# 上下文與階段基類
# --------------------------------------------------------------------------

class Context:
    """一次運行的共享上下文（目標、批准人、執行器、已載入的事實源）。"""

    def __init__(self, target: Path, approved_by: str, runner: CommandRunner,
                 options: argparse.Namespace) -> None:
        self.target = Path(target).resolve()
        self.approved_by = approved_by
        self.runner = runner
        self.options = options
        self._ledger: dict | None = None
        self._registry: dict | None = None
        self._report: dict | None = None
        self._report_loaded = False
        # 運行期備註（降級宣告、保留的臨時目錄等），最終進 JSON 與人讀輸出。
        self.notes: list[str] = []

    # ---- 事實源（只讀、帶緩存；缺失一律回 None 而不是拋） ----
    def invalidate(self) -> None:
        """丢弃事实源缓存，让下一次读取重新从磁盘加载。

        阶段 execute 之后必须调用它：execute 可能改写了账本（sync-tests 刷新
        test_results 投影）、registry（gen_test_records 外科式补 test_records
        声明）、报告（产证原子落盘）。若不失效，后续 evaluate 会读到**执行前**
        的旧值 → 阶段永远报「判据不成立」→ 每次跑都 exit 2，即使链其实一致。
        2026-11-28 实战踩到：S4 执行后投影已与报告一致，却仍报不匹配。
        """
        self._ledger = None
        self._registry = None
        self._report = None
        self._report_loaded = False

    @property
    def ledger(self) -> dict | None:
        if self._ledger is None:
            self._ledger = load_json(self.target / LEDGER_REL)
        return self._ledger

    @property
    def registry(self) -> dict | None:
        if self._registry is None:
            self._registry = load_json(self.target / REGISTRY_REL)
        return self._registry

    @property
    def report(self) -> dict | None:
        if not self._report_loaded:
            self._report = load_json(self.target / REPORT_REL)
            self._report_loaded = True
        return self._report

    def reload_report(self) -> dict | None:
        self._report_loaded = False
        return self.report

    def tool(self, rel: str) -> Path | None:
        """目標倉裡的工具路徑；不存在回 None（該階段轉 n/a）。"""
        path = self.target / rel
        return path if path.is_file() else None

    def py(self, rel: str) -> list[str]:
        """把工具路徑組成 ``[python3, 腳本]`` 命令前綴。"""
        tool = self.tool(rel)
        return [sys.executable, str(tool)] if tool else []

    def run_tests(self) -> tuple[str, Path] | None:
        """按目標倉布局解析产证脚本，返回 ``(相对路径, 绝对路径)``。

        候選順序即優先級：方法論倉的 ``scripts/run_tests.py`` 優先，下游倉的
        ``governance/run_tests.py`` 次之。两处都存在时取前者，保证主仓行为不变。
        """
        for rel in TOOL_RUN_TESTS_CANDIDATES:
            path = self.target / rel
            if path.is_file():
                return rel, path
        return None

    def py_run_tests(self) -> list[str]:
        """产证脚本的 ``[python3, 脚本]`` 前缀；缺脚本回空列表（S0 会拦）。"""
        found = self.run_tests()
        return [sys.executable, str(found[1])] if found else []


def _result(status: str, reason: str, evidence: dict | None = None,
            criteria_ok: bool | None = None, writes: list[str] | None = None,
            commands: list[list[str]] | None = None) -> dict:
    """階段結果的統一形狀。"""
    return {
        "status": status,
        "reason": reason,
        "evidence": evidence or {},
        "criteria_ok": criteria_ok,
        "writes": list(writes or []),
        "commands": list(commands or []),
    }


class Stage:
    """階段基類：``evaluate`` 只讀判定，``execute`` 才會動手。"""

    id = ""
    name = ""
    estimate_s = 0.0

    def evaluate(self, ctx: Context) -> dict:  # pragma: no cover - 抽象
        raise NotImplementedError

    def execute(self, ctx: Context) -> dict:  # pragma: no cover - 抽象
        raise NotImplementedError

    def reassess(self, ctx: Context) -> dict:
        """執行後重新評估完成判據。

        **必須先 invalidate 事實源緩存**：execute 可能改寫了事實源（S4 的
        sync-tests 刷新帳本投影、S3 原子落盤報告、S1/S2 重寫派生文件），
        不失效緩存的話 evaluate 讀到的還是**執行前**的舊值 → 階段永遠報
        「判據成立」→ **入口在自己的輸出裡撒謊**。

        2026-11-28 QA 復驗 D-2 實測：把 work_panel.py 注入「投影算錯摘要」的
        bug 後跑 S4，入口判綠（exit 0）且聲稱「記錄與聲明一致」，而磁盤實況是
        帳本 source_sha256=0000…、報告摘要=09fc… —— 工具在鏈已壞時判綠。
        """
        ctx.invalidate()
        return self.evaluate(ctx)

    def planned_commands(self, ctx: Context) -> list[list[str]]:
        return []

    def planned_writes(self, ctx: Context) -> list[str]:
        return []


# --------------------------------------------------------------------------
# S0 預檢（只讀，恆跑）
# --------------------------------------------------------------------------

class S0Precheck(Stage):
    id = "S0"
    name = "预检"
    estimate_s = STAGE_ESTIMATE_S["S0"]

    def evaluate(self, ctx: Context) -> dict:
        target = ctx.target
        problems: list[str] = []
        evidence: dict = {"target": str(target.name)}

        if not target.is_dir():
            problems.append(f"目标目录不存在：{target}")
        else:
            git = ctx.runner.run(["git", "-C", str(target), "ls-files"], cwd=target)
            if git.rc != 0:
                problems.append("目标不是可读的 git 仓（git ls-files 失败）")
            else:
                evidence["tracked_files"] = len(
                    [ln for ln in git.stdout.splitlines() if ln.strip()])

        for rel in (REGISTRY_REL, LEDGER_REL):
            path = target / rel
            if not path.is_file():
                problems.append(f"缺少必需文件：{rel}")
            elif load_json(path) is None:
                problems.append(f"必需文件不可解析：{rel}")

        tests = test_files(target)
        if not (target / TEST_DIR_REL).is_dir():
            problems.append(f"缺少测试目录：{TEST_DIR_REL}/")
        elif not tests:
            problems.append(f"{TEST_DIR_REL}/ 下没有 test_*.py")
        else:
            evidence["test_files"] = len(tests)

        found = ctx.run_tests()
        if found is None:
            problems.append("缺少必需脚本：" + " 或 ".join(TOOL_RUN_TESTS_CANDIDATES))
        else:
            evidence["run_tests"] = found[0]
        for rel in (TOOL_VERIFY_LEDGER, TOOL_BUILD_MODEL):
            if not (target / rel).is_file():
                problems.append(f"缺少必需脚本：{rel}")

        # cwd 硬斷言：所有子命令的 cwd 必須是 target（摘要路徑基準）。
        evidence["cwd"] = Path(ctx.runner.cwd).name
        if Path(ctx.runner.cwd).resolve() != target:
            problems.append("子命令 cwd 未强制等于 target（摘要基准会错位）")

        if problems:
            return _result("precondition", "前置不满足：" + "；".join(problems),
                            evidence, criteria_ok=False)
        return _result("ran", "前置齐备：仓可读、账本可解析、用例可发现、脚本齐备",
                        evidence, criteria_ok=True)

    def execute(self, ctx: Context) -> dict:
        return self.evaluate(ctx)


# --------------------------------------------------------------------------
# S1 本體投影
# --------------------------------------------------------------------------

class S1Ontology(Stage):
    id = "S1"
    name = "本体投影"
    estimate_s = STAGE_ESTIMATE_S["S1"]

    def planned_commands(self, ctx: Context) -> list[list[str]]:
        return [ctx.py(TOOL_ONTOLOGY) + ["build", "--apply", "--approved-by", "<人>"]]

    def planned_writes(self, ctx: Context) -> list[str]:
        return ["verification/generated/ONTOLOGY.json", "verification/generated/ONTOLOGY.md"]

    def evaluate(self, ctx: Context) -> dict:
        if not ctx.tool(TOOL_ONTOLOGY):
            return _result("n/a", "目标仓无 scripts/ontology.py（本体投影只对方法论仓有效）",
                           {"tool": TOOL_ONTOLOGY}, criteria_ok=True)
        res = ctx.runner.run(ctx.py(TOOL_ONTOLOGY) + ["check", "--json"], cwd=ctx.target)
        if res.timed_out:
            return _result("failed", "ontology check 超时", {"tail": res.tail()},
                            criteria_ok=False)
        payload = load_json_text(res.stdout)
        if payload is None:
            return _result("failed", "ontology check 未产出可解析 JSON（工具报错）",
                           {"rc": res.rc, "tail": res.tail()}, criteria_ok=False)
        errors = payload.get("errors") or []
        digest = payload.get("ontology_digest")
        ok = bool(payload.get("ok"))
        synced = bool(payload.get("generated_synced"))
        # 賬本裡的 ontology_digest（由 upgrade.py M5 寫入）。
        ledger_digest = ((ctx.ledger or {}).get("governance_meta") or {}).get(
            "ontology_digest")
        ledger_match = bool(digest) and digest == ledger_digest

        checks = {
            "ok": ok,
            "generated_synced": synced,
            "errors_empty": not errors,
            "ledger_digest_match": ledger_match,
        }
        evidence = {
            "ontology_digest": digest,
            "ledger_ontology_digest": ledger_digest,
            "errors": errors,
            "error_count": len(errors),
            "checks": checks,
        }
        if all(checks.values()):
            return _result("skipped",
                            "派生文件已同步（本体投影与账本一致）",
                            evidence, criteria_ok=True)
        failed = [k for k, v in checks.items() if not v]
        return _result("needs_run", f"完成判据不成立：{', '.join(failed)}",
                        evidence, criteria_ok=False)

    def execute(self, ctx: Context) -> dict:
        cmd = ctx.py(TOOL_ONTOLOGY) + ["build", "--apply", "--approved-by",
                                        ctx.approved_by]
        res = ctx.runner.run(cmd, cwd=ctx.target)
        if res.rc != 0 or res.timed_out:
            return _result("failed", f"ontology build 失败（rc={res.rc}）",
                           {"rc": res.rc, "tail": res.tail()},
                           criteria_ok=False, commands=[cmd])
        after = self.reassess(ctx)
        after["commands"] = [cmd]
        after["writes"] = self.planned_writes(ctx)
        after["status"] = "ran"
        return after


# --------------------------------------------------------------------------
# S2 治理骨架自舉
# --------------------------------------------------------------------------

class S2Upgrade(Stage):
    id = "S2"
    name = "治理骨架自举"
    estimate_s = STAGE_ESTIMATE_S["S2"]

    def planned_commands(self, ctx: Context) -> list[list[str]]:
        return [ctx.py(TOOL_UPGRADE) + ["--target", str(ctx.target), "apply",
                                        "--approved-by", "<人>"]]

    def planned_writes(self, ctx: Context) -> list[str]:
        return ["governance/DECISION_LEDGER.json", "governance/<工具副本>.py"]

    def evaluate(self, ctx: Context) -> dict:
        if not ctx.tool(TOOL_UPGRADE):
            return _result("n/a", "目标仓无 scripts/upgrade.py（治理骨架自举不适用）",
                           {"tool": TOOL_UPGRADE}, criteria_ok=True)
        cmd = ctx.py(TOOL_UPGRADE) + ["--target", str(ctx.target), "plan", "--json"]
        res = ctx.runner.run(cmd, cwd=ctx.target)
        if res.timed_out:
            return _result("failed", "upgrade plan 超时", {"tail": res.tail()},
                            criteria_ok=False)
        plan = load_json_text(res.stdout)
        if plan is None:
            return _result("failed", "upgrade plan 未产出可解析 JSON（工具报错）",
                           {"rc": res.rc, "tail": res.tail()}, criteria_ok=False)

        tools = plan.get("tools") or []
        in_sync = [t for t in tools if t.get("state") == "in-sync"]
        tools_all_sync = bool(tools) and len(in_sync) == len(tools)

        gov_meta = (ctx.ledger or {}).get("governance_meta") or {}
        assets = gov_meta.get("method_assets") or {}
        ledger_installable = assets.get("installable_digest")
        ledger_digest = assets.get("digest")
        ledger_version = gov_meta.get("method_version")
        to_version = plan.get("to_method")

        manifest = _import_from(ctx.tool(TOOL_UPGRADE).parent / "method_assets.py",
                                "_rebuild_all_method_assets")
        live = manifest.manifest(ctx.target) if manifest else {}
        live_installable = live.get("installable_digest")
        live_digest = live.get("digest")

        eff_noop, eff_risk_none = effective_plan_state(plan)
        checks = {
            # noop 不等于「什么都不用做」：plan.noop=true 时 apply 仍可能只碰
            # governance_meta.ontology_digest 一个字段（本体摘要重绑定）。
            # 只看 noop 就跳过 apply → 重绑定永远不发生 → S1 的 ledger_digest_match
            # 永久判红（2026-12-01 实测踩到）。
            "noop": eff_noop and not plan.get("ontology_rebind_needed"),
            "no_blocks": not (plan.get("blocks") or []),
            "risk_none": eff_risk_none,
            "installable_digest_match": bool(live_installable)
                                       and ledger_installable == live_installable,
            "method_version_match": bool(to_version) and ledger_version == to_version,
            "tools_in_sync": tools_all_sync,
        }
        # 全量 digest 與可安裝 digest 必須**分開說**（設計 R10）：
        #   · 可安裝摘要（skills/templates/standard）漂移 → 下游要重批 → 硬判據；
        #   · 全量摘要漂移（多為 scripts/ 或 method_docs 組）→ 只是「記錄級」觀察，
        #     **不作為硬判據**。理由有兩條，都指向同一個事實：
        #     (a) 倉庫自己的權威口徑就是 `upgrade.py` 的 assets_need_m5()，它只比
        #         可安裝摘要（其 verify 註釋原文：「改 scripts/ 或 docs/ 不算下游需重批
        #         的資產漂移，避免 plan 說無需升級、verify 卻 warn 的矛盾」）；
        #     (b) `upgrade.py apply` 在 plan.noop=true 時**仍可能寫盤**——只碰
        #         `governance_meta.ontology_digest` 一個欄位（本体摘要重绑定，
        #         見 apply 的「noop 重绑定」分支）。所以「全量摘要 == 賬本記錄值」
        #         在只改 scripts/ 時依然**結構上無法被滿足**——把它設成硬判據會讓
        #         本階段永久判紅（假漂移）。本體摘要那條則由 plan 的
        #         `ontology_rebind_needed` 單獨表達，不混進全量摘要。
        # 因此這裡把全量摘要的差異如實輸出，但不拿它否決 S2。
        full_digest_equal = bool(live_digest) and ledger_digest == live_digest
        evidence = {
            "plan_noop": plan.get("noop"),
            "blocks": plan.get("blocks") or [],
            "risk": plan.get("risk"),
            "installable_digest": ledger_installable,
            "live_installable_digest": live_installable,
            "digest": ledger_digest,
            "live_digest": live_digest,
            "full_digest_equal": full_digest_equal,
            "full_digest_scope": (
                "一致" if full_digest_equal else
                "记录级漂移（scripts/method_docs 组）→ 按 assets_need_m5 口径不触发下游重批"),
            "method_version": ledger_version,
            "expected_method_version": to_version,
            "tools_total": len(tools),
            "tools_in_sync": len(in_sync),
            "checks": checks,
        }
        if all(checks.values()):
            return _result("skipped",
                            f"治理骨架已自举（plan.noop=true，{len(in_sync)} 个工具副本全 in-sync）",
                            evidence, criteria_ok=True)
        failed = [k for k, v in checks.items() if not v]
        return _result("needs_run", f"完成判据不成立：{', '.join(failed)}",
                        evidence, criteria_ok=False)

    def execute(self, ctx: Context) -> dict:
        cmd = ctx.py(TOOL_UPGRADE) + ["--target", str(ctx.target), "apply",
                                      "--approved-by", ctx.approved_by]
        res = ctx.runner.run(cmd, cwd=ctx.target)
        if res.rc != 0 or res.timed_out:
            return _result("failed", f"upgrade apply 失败（rc={res.rc}）",
                           {"rc": res.rc, "tail": res.tail()}, criteria_ok=False,
                           commands=[cmd])
        after = self.reassess(ctx)
        after["commands"] = [cmd]
        after["writes"] = self.planned_writes(ctx)
        return after


# --------------------------------------------------------------------------
# S3 產證（本入口的核心）
# --------------------------------------------------------------------------

class S3Evidence(Stage):
    id = "S3"
    name = "产证"
    estimate_s = STAGE_ESTIMATE_S["S3"]

    def planned_commands(self, ctx: Context) -> list[list[str]]:
        return [ctx.py_run_tests() + ["--dir", TEST_DIR_REL, "--top", ".",
                                      "--out", "<TMP>/test_report.json",
                                      "--label", "project"]]

    def planned_writes(self, ctx: Context) -> list[str]:
        return [REPORT_REL, ".ledger-upgrade/backups/rebuild_all-*/test_report.json"]

    @staticmethod
    def _untracked_test_files(ctx: Context) -> list[str]:
        """工作区里存在、但不在 git index 里的测试文件（按相对路径排）。

        判据用 ``git ls-files --others --exclude-standard``（只列未跟踪、
        尊重 .gitignore），再筛出测试文件。拿不到 git（非仓环境）就返回
        空列表——不因缺 git 而拦住流程。
        """
        res = ctx.runner.run(
            ["git", "-C", str(ctx.target), "ls-files", "--others",
             "--exclude-standard"], cwd=ctx.target)
        if res.rc != 0:
            return []
        out = []
        for line in (res.stdout or "").splitlines():
            rel = line.strip()
            if not rel:
                continue
            if rel.startswith(TEST_DIR_REL + "/") and rel.endswith(".py"):
                out.append(rel)
        return sorted(out)

    # ---- 只讀判定 ----
    def evaluate(self, ctx: Context) -> dict:
        # **未入庫的測試文件必須先入庫**：產證會把它綁進報告 inputs，但生成器
        # 用 ``git ls-files`` 判定路徑全集——不在 index 裡的文件「看不見」，
        # 於是報告被判「不可復現」→ **全部 tier 保守降級為 declared**。
        #
        # 2026-12-01 實測踩到：新寫的 ``tests/tooling/test_board_embed.py``
        # 產證後 39 秒才提交 → 全鏈跑完 tier 全是 declared，賬本與「重算」
        # 看著一致（因為重算同樣降級）→ 入口判綠，而證據分層已經悄悄變差。
        #
        # 這不是缺陷（報告綁定了別人拿不到的文件，本就不該采信），但必須
        # **提前說清**，否則人只會看到「跑完 tier 全降了」而不知���怎麼辦。
        untracked = self._untracked_test_files(ctx)
        if untracked:
            return _result(
                "needs_run",
                f"{len(untracked)} 个测试文件尚未入库（如 {name_list(untracked[:3])}）："
                "产证会把它们绑进报告，但生成器按 git index 判定路径全集——"
                "不在 index 里的文件不可复现，证据分层会全部降级为 declared。"
                "**先提交这些文件再跑本入口。**",
                {"untracked_test_files": untracked,
                 "fix": "git add <这些文件> && git commit"},
                criteria_ok=False)

        report = ctx.report
        if report is None:
            return _result("needs_run", f"报告缺失或不可解析：{REPORT_REL}",
                           {"report": REPORT_REL}, criteria_ok=False)
        binding = verify_report_binding(report, ctx.target)
        evidence = {
            "live_digest": binding["live_digest"],
            "report_digest": binding["report_digest"],
            "recomputed_report_digest": binding["recomputed_report_digest"],
            "live_files": binding["live_files"],
            "report_files": binding["report_files"],
            "added": binding["added"],
            "removed": binding["removed"],
            "changed": binding["changed"],
            "file_map_equal": binding["checks"]["file_map_equal"],
            "cases": (report.get("summary") or {}).get("total"),
            "passed": (report.get("summary") or {}).get("passed"),
            "failed": (report.get("summary") or {}).get("failed"),
            "errors": (report.get("summary") or {}).get("errors"),
            "skipped": (report.get("summary") or {}).get("skipped"),
            "overall": report.get("overall"),
            "checks": binding["checks"],
        }
        if binding["ok"]:
            return _result(
                "skipped",
                f"tests/ 摘要未变（实算 {binding['live_digest']} == 报告 "
                f"{binding['report_digest']}，{binding['live_files']} 文件逐个 "
                f"sha256 全等）· 用例 {evidence['cases']}",
                evidence, criteria_ok=True)
        failed = [k for k, v in binding["checks"].items() if not v]
        detail = ""
        if binding["added"] or binding["removed"] or binding["changed"]:
            # 規格 A4：必須點名是哪個檔案變了（只給「變更 1」等於沒說）。
            detail = (f"（新增 {len(binding['added'])} / 删除 {len(binding['removed'])}"
                      f" / 变更 {len(binding['changed'])}：{name_list(binding['changed'])}）")
        return _result("needs_run",
                        f"完成判据不成立：{', '.join(failed)}{detail}",
                        evidence, criteria_ok=False)

    # ---- 實際執行：臨時檔 → 自證 → 原子落盤 ----
    def execute(self, ctx: Context) -> dict:
        max_attempts = 1 + max(0, int(ctx.options.max_retries))
        result = _result("invalid", "产证未执行", {}, criteria_ok=False)
        for attempt in range(1, max_attempts + 1):
            result = self._attempt(ctx, attempt)
            if result["status"] != "invalid":
                break
        return result

    def _attempt(self, ctx: Context, attempt: int) -> dict:
        root = ctx.target
        tmpdir = Path(tempfile.mkdtemp(prefix="rebuild_all_"))
        report_tmp = _report_tmp_path(root)
        cmd = ctx.py_run_tests() + ["--dir", TEST_DIR_REL, "--top", ".",
                                    "--out", str(report_tmp), "--label", "project"]
        writes: list[str] = []
        try:
            before_map = {r["path"]: r["sha256"] for r in compute_binding_map(root)}
            gov_before = snapshot_tree(root, GOV_REL)

            res = ctx.runner.run(cmd, cwd=root)
            try:
                (tmpdir / "run_tests.log").write_text(
                    f"$ {' '.join(cmd)}\nrc={res.rc}\n--- stdout ---\n{res.stdout}\n"
                    f"--- stderr ---\n{res.stderr}\n", encoding="utf-8")
            except OSError:
                pass
            if res.timed_out:
                return _result("failed",
                               f"产证超时（超过 --stage-timeout={ctx.options.stage_timeout}s）",
                               {"rc": res.rc, "tail": res.tail(), "attempt": attempt},
                               criteria_ok=False, commands=[cmd])
            if res.rc != 0:
                return _result("failed", f"run_tests.py 非 0 退出（rc={res.rc}）",
                               {"rc": res.rc, "tail": res.tail(), "attempt": attempt},
                               criteria_ok=False, commands=[cmd])
            report = load_json(report_tmp)
            if report is None:
                return _result("failed", "产证未产出可解析的临时报告",
                               {"tail": res.tail(), "attempt": attempt},
                               criteria_ok=False, commands=[cmd])

            after_map = {r["path"]: r["sha256"] for r in compute_binding_map(root)}
            gov_after = snapshot_tree(root, GOV_REL)

            # 自證 1：產證期間 tests/ 源碼零變動。
            if before_map != after_map:
                diff = diff_file_maps(before_map, after_map)
                return _result("invalid",
                               "报告与源码不同版本，请勿采用（产证期间 tests/ 发生变动）",
                               {"attempt": attempt, "diff": diff,
                                "added": diff["added"], "removed": diff["removed"],
                                "changed": diff["changed"]},
                               criteria_ok=False, commands=[cmd])
            # 自證 2：報告的證據綁定就是被跑的那份代碼。
            report_map = {str(i.get("path", "")): str(i.get("sha256", ""))
                          for i in ((report.get("evidence_binding") or {}).get("inputs") or [])}
            if report_map != after_map:
                diff = diff_file_maps(report_map, after_map)
                return _result("invalid",
                               "报告与源码不同版本，请勿采用（报告绑定与当前源码不一致）",
                               {"attempt": attempt, "diff": diff,
                                "added": diff["added"], "removed": diff["removed"],
                                "changed": diff["changed"]},
                               criteria_ok=False, commands=[cmd])
            # 自證 3：報告摘要確實由它自己的 inputs 算出。
            recomputed = aggregate_digest(
                (report.get("evidence_binding") or {}).get("inputs") or [])
            declared = (report.get("evidence_binding") or {}).get("source_digest")
            if not declared or declared != recomputed:
                return _result("invalid",
                               "报告摘要与其自身 inputs 不自洽，请勿采用",
                               {"attempt": attempt, "declared": declared,
                                "recomputed": recomputed},
                               criteria_ok=False, commands=[cmd])
            # 自證 4：產證期間 governance/ 未被外部改寫（坑 B 的權威檢測）。
            if gov_before != gov_after:
                diff = diff_file_maps(gov_before, gov_after)
                return _result("invalid",
                               "产证期间 governance/ 被改写，报告不可信（可能读到撕裂副本）",
                               {"attempt": attempt, "diff": diff,
                                "added": diff["added"], "removed": diff["removed"],
                                "changed": diff["changed"]},
                               criteria_ok=False, commands=[cmd])

            # 落盤：舊檔留一份備份（放在 .ledger-upgrade/ 備份區，**不進 governance/**，
            # 避免被 file_layout 判成「清單外文件 = 第二事實源」）。
            dest = root / REPORT_REL
            backup = self._backup_path(ctx)
            writes = [REPORT_REL]
            if dest.is_file():
                backup.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(dest, backup)
                writes.append(rel_to(backup, root))
            os.replace(report_tmp, dest)
            ctx.reload_report()
        except OSError as exc:
            return _result("failed", f"产证落盘失败：{exc}",
                           {"attempt": attempt}, criteria_ok=False, commands=[cmd])
        finally:
            try:
                if report_tmp.exists():
                    report_tmp.unlink()
            except OSError:
                pass
            if ctx.options.keep_temp:
                ctx.notes.append(f"临时目录已保留：{tmpdir}")
            else:
                shutil.rmtree(tmpdir, ignore_errors=True)

        after = self.reassess(ctx)
        after["commands"] = [cmd]
        after["writes"] = sorted(set(writes))
        after["status"] = "ran"
        summary = (ctx.report or {}).get("summary") or {}
        if after.get("criteria_ok"):
            after["reason"] = (f"已产证并如实落盘（{summary.get('passed')}/"
                               f"{summary.get('total')} passed，摘要 "
                               f"{after['evidence'].get('report_digest')}）")
        else:
            red = describe_red_cases(ctx.report or {})
            after["reason"] = (f"产证红但已如实落盘（fail={summary.get('failed')} "
                               f"error={summary.get('errors')}）——红是现状，撒谎才是事故")
            if red:
                after["reason"] += "；红用例：" + "；".join(
                    ln.split("\n")[0] for ln in red[:8])
                print("[S3 红用例]\n" + "\n".join(red), file=sys.stderr, flush=True)
        return after

    @staticmethod
    def _backup_path(ctx: Context) -> Path:
        stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
        return (ctx.target / ".ledger-upgrade" / "backups"
                / f"rebuild_all-{stamp}" / "test_report.json")


# --------------------------------------------------------------------------
# S4 證據投影（gen_test_records → work_panel sync-tests）
# --------------------------------------------------------------------------

class S4Projection(Stage):
    id = "S4"
    name = "证据投影"
    estimate_s = STAGE_ESTIMATE_S["S4"]

    def planned_commands(self, ctx: Context) -> list[list[str]]:
        return [
            ctx.py(TOOL_GEN_RECORDS) + ["--update-registry"],
            ctx.py(TOOL_WORK_PANEL) + ["--target", str(ctx.target), "sync-tests",
                                       "--apply", "--approved-by", "<人>"],
        ]

    def planned_writes(self, ctx: Context) -> list[str]:
        return ["docs/test_records/*.md", REGISTRY_REL, LEDGER_REL,
                "governance/<看板>.html"]

    def evaluate(self, ctx: Context) -> dict:
        if not ctx.tool(TOOL_GEN_RECORDS) or not ctx.tool(TOOL_WORK_PANEL):
            return _result("n/a", "目标仓缺少 gen_test_records.py / work_panel.py",
                           {}, criteria_ok=True)

        report = ctx.report
        report_digest = ((report or {}).get("evidence_binding") or {}).get(
            "source_digest")
        report_total = ((report or {}).get("summary") or {}).get("total")

        # ① gen_test_records --check
        check_cmd = ctx.py(TOOL_GEN_RECORDS) + ["--check"]
        res = ctx.runner.run(check_cmd, cwd=ctx.target)
        if res.timed_out:
            return _result("failed", "gen_test_records --check 超时",
                           {"tail": res.tail()}, criteria_ok=False)
        records_ok = res.rc == 0

        # ② 記錄數 == 聲明數
        declared_paths, declared_caps = self._declared(ctx.registry)
        record_dir = ctx.target / "docs" / "test_records"
        files = sorted(p.name for p in record_dir.glob("*" + RECORD_SUFFIX)) \
            if record_dir.is_dir() else []
        count_ok = len(files) == len(declared_paths) == declared_caps

        # ③ 每條記錄的 source_digest == 報告摘要
        stale_records = []
        digest_mismatched = []
        for name in files:
            path = record_dir / name
            try:
                text = path.read_text(encoding="utf-8")
            except OSError:
                stale_records.append(name)
                continue
            match = re.search(r"^-\s*source_digest:\s*([0-9a-f]+)\s*$", text, re.M)
            if not match:
                stale_records.append(name)
            elif match.group(1) != report_digest:
                digest_mismatched.append(name)
        digests_ok = not stale_records and not digest_mismatched

        # ④⑤ 賬本投影與報告實況
        test_results = (ctx.ledger or {}).get("test_results") or {}
        ledger_sha = test_results.get("source_sha256")
        report_sha = sha256_file(ctx.target / REPORT_REL) \
            if (ctx.target / REPORT_REL).is_file() else None
        sha_ok = bool(ledger_sha) and ledger_sha == report_sha
        ledger_total = ((test_results.get("summary") or {}).get("total"))
        total_ok = ledger_total is not None and ledger_total == report_total

        checks = {
            "records_check_exit_0": records_ok,
            "record_count_matches": count_ok,
            "record_digests_match": digests_ok,
            "projection_sha256_match": sha_ok,
            "projection_total_match": total_ok,
        }
        evidence = {
            "records": len(files),
            "declared_paths": len(declared_paths),
            "declared_caps": declared_caps,
            "report_digest": report_digest,
            "stale_records": stale_records,
            "digest_mismatched": digest_mismatched,
            "ledger_source_sha256": ledger_sha,
            "report_source_sha256": report_sha,
            "ledger_total": ledger_total,
            "report_total": report_total,
            "checks": checks,
        }
        if all(checks.values()):
            return _result("skipped",
                            f"记录与声明一致（{len(files)}/{len(declared_paths)} 条 "
                            f"source_digest == {report_digest}）",
                            evidence, criteria_ok=True)
        failed = [k for k, v in checks.items() if not v]
        return _result("needs_run", f"完成判据不成立：{', '.join(failed)}",
                        evidence, criteria_ok=False)

    @staticmethod
    def _declared(registry: dict | None) -> tuple[list[str], int]:
        """從 registry 取聲明的 test_records 路徑集合與「聲明了記錄的能力點數」。

        注意：registry 的 cap 裡沒有 ``code`` 欄位（能力碼由
        ``PROJ.MODULE.DOMAIN.NN`` 派生），所以這裡只數數量，不猜能力碼。
        """
        paths: list[str] = []
        cap_count = 0
        for module in ((registry or {}).get("modules") or []):
            for cap in (module.get("caps") or []):
                declared = cap.get("test_records") or []
                if not declared:
                    continue
                cap_count += 1
                paths.extend(str(p) for p in declared)
        return sorted(set(paths)), cap_count

    def execute(self, ctx: Context) -> dict:
        cmds = [
            ctx.py(TOOL_GEN_RECORDS) + ["--update-registry"],
            ctx.py(TOOL_WORK_PANEL) + ["--target", str(ctx.target), "sync-tests",
                                       "--apply", "--approved-by", ctx.approved_by],
        ]
        for cmd in cmds:
            res = ctx.runner.run(cmd, cwd=ctx.target)
            if res.timed_out:
                return _result("failed", f"子命令超时：{cmd[1]}",
                               {"rc": res.rc, "tail": res.tail()},
                               criteria_ok=False, commands=cmds)
            if res.rc != 0:
                return _result("failed", f"子命令失败（rc={res.rc}）：{cmd[1]}",
                               {"rc": res.rc, "tail": res.tail()},
                               criteria_ok=False, commands=cmds)
        after = self.reassess(ctx)
        after["commands"] = cmds
        after["writes"] = self.planned_writes(ctx)
        after["status"] = "ran"
        return after


# --------------------------------------------------------------------------
# S5 生成器取證 + 主帳本校驗
# --------------------------------------------------------------------------

class S5Verify(Stage):
    id = "S5"
    name = "生成器取证与主账本校验"
    estimate_s = STAGE_ESTIMATE_S["S5"]

    def planned_commands(self, ctx: Context) -> list[list[str]]:
        return [
            ctx.py(TOOL_BUILD_MODEL) + ["--root", ".", "--test-report", REPORT_REL,
                                        "--strict-evidence"],
            ctx.py(TOOL_VERIFY_LEDGER) + ["--root", ".", "--strict", "--json"],
        ]

    def planned_writes(self, ctx: Context) -> list[str]:
        return [LEDGER_REL, "governance/<看板>.html"]

    def evaluate(self, ctx: Context) -> dict:
        if not ctx.tool(TOOL_BUILD_MODEL) or not ctx.tool(TOOL_VERIFY_LEDGER):
            return _result("n/a", "目标仓缺少 build_capability_model.py / verify_ledger.py",
                           {}, criteria_ok=True)

        # ① 帳本 = f(registry, 倉庫, 報告)
        check_cmd = ctx.py(TOOL_BUILD_MODEL) + ["--root", ".", "--test-report",
                                                REPORT_REL, "--strict-evidence",
                                                "--check"]
        res = ctx.runner.run(check_cmd, cwd=ctx.target)
        if res.timed_out:
            return _result("failed", "build_capability_model --check 超时",
                           {"tail": res.tail()}, criteria_ok=False)
        model_ok = res.rc == 0 and "[OK]" in res.stdout
        model_text = (res.stdout or "") + (res.stderr or "")

        # ② 護欄
        guard_cmd = ctx.py(TOOL_VERIFY_LEDGER) + ["--root", ".", "--strict", "--json"]
        gres = ctx.runner.run(guard_cmd, cwd=ctx.target)
        if gres.timed_out:
            return _result("failed", "verify_ledger 超时", {"tail": gres.tail()},
                            criteria_ok=False)
        guard = load_json_text(gres.stdout)
        if guard is None:
            return _result("failed", "verify_ledger 未产出可解析 JSON（工具报错）",
                           {"rc": gres.rc, "tail": gres.tail()}, criteria_ok=False)
        guard_ok = bool(guard.get("all_ok")) and int(guard.get("failed", 1) or 0) == 0

        # ③ 看板 EMBED == 帳本
        board_state = self._board_matches(ctx)
        board_ok = board_state["ok"]

        # ④ 能力數與 registry 聲明一致
        ledger_caps = (((ctx.ledger or {}).get("capability_model") or {})
                       .get("summary") or {}).get("capabilities")
        registry_caps = self._registry_cap_count(ctx.registry)
        caps_ok = (ledger_caps is not None and registry_caps is not None
                   and ledger_caps == registry_caps)

        checks = {
            "ledger_recomputable": model_ok,
            "guardrails_all_ok": guard_ok,
            "board_embed_matches": board_ok,
            "capability_count_matches": caps_ok,
        }
        evidence = {
            "model_check_ok": model_ok,
            "model_check_output": model_text.strip().splitlines()[-1:] or [],
            "guardrail_passed": guard.get("passed"),
            "guardrail_na": guard.get("na"),
            "guardrail_failed": guard.get("failed"),
            "guardrail_total": len(guard.get("checks") or []),
            "board": board_state,
            "ledger_capabilities": ledger_caps,
            "registry_capabilities": registry_caps,
            "checks": checks,
        }
        if all(checks.values()):
            return _result("skipped",
                            f"账本 = f(registry, 仓库, 报告)（护栏 {evidence['guardrail_total']} 条："
                            f"{evidence['guardrail_passed']} pass + {evidence['guardrail_na']} na + "
                            f"{evidence['guardrail_failed']} fail）",
                            evidence, criteria_ok=True)
        failed = [k for k, v in checks.items() if not v]
        return _result("needs_run", f"完成判据不成立：{', '.join(failed)}",
                        evidence, criteria_ok=False)

    def execute(self, ctx: Context) -> dict:
        cmd = ctx.py(TOOL_BUILD_MODEL) + ["--root", ".", "--test-report", REPORT_REL,
                                          "--strict-evidence"]
        res = ctx.runner.run(cmd, cwd=ctx.target)
        if res.timed_out:
            return _result("failed", "build_capability_model 超时",
                           {"rc": res.rc, "tail": res.tail()}, criteria_ok=False,
                           commands=[cmd])
        if res.rc != 0:
            return _result("failed", f"build_capability_model 失败（rc={res.rc}）",
                           {"rc": res.rc, "tail": res.tail()}, criteria_ok=False,
                           commands=[cmd])
        after = self.reassess(ctx)
        after["commands"] = [cmd]
        after["writes"] = self.planned_writes(ctx)
        after["status"] = "ran"
        return after

    @staticmethod
    def _registry_cap_count(registry: dict | None) -> int | None:
        modules = (registry or {}).get("modules") or []
        if not modules:
            return None
        return sum(len(m.get("caps") or []) for m in modules)

    @staticmethod
    def _board_matches(ctx: Context) -> dict:
        """看板 EMBED == 帳本（同 check.sh stage_sync 的斷言口徑）。"""
        gov = ctx.target / GOV_REL
        ledger = ctx.ledger
        boards = sorted(gov.glob("*.html")) if gov.is_dir() else []
        compared = 0
        mismatched: list[str] = []
        pattern = re.compile(r"const EMBED = (\{.*?\});\nlet DATA", re.S)
        for path in boards:
            try:
                html = path.read_text(encoding="utf-8")
            except OSError:
                continue
            match = pattern.search(html)
            if not match:
                continue
            compared += 1
            try:
                embed = json.loads(match.group(1))
            except json.JSONDecodeError:
                mismatched.append(path.name)
                continue
            if embed != ledger:
                mismatched.append(path.name)
        return {"ok": compared > 0 and not mismatched,
                "boards": [p.name for p in boards],
                "compared": compared,
                "mismatched": mismatched}


# --------------------------------------------------------------------------
# S6 證據賬本（鏈的下游派生物：帳本 + 報告 → 證據賬本快照）
# --------------------------------------------------------------------------

class S6EvidenceLedger(Stage):
    """把證據賬本納入全鏈：它是鏈的產物，卻從沒人重算。

    為什麼必須在 S5 之後：證據賬本的兩個輸入（帳本 + 測試報告）都是鏈的
    產物——帳本在 S5 重算、報告在 S3 產證。排在它們之前算，記錄的是上一代
    事實（實測：鏈裡的證據賬本快照比報告摘要舊了一整個產證週期）。

    跳過判據是**內容相等**，不認 mtime：
      ① 產物的 ``built_from.source_digest`` == 當前報告的 source_digest；
      ② 產物的能力數 == registry 聲明的能力數；
      ③ ``evidence cli check`` 退出 0。
    三條同時成立才算「已同代」→ 跳過；否則重算。

    **失敗 fail-closed**：``evidence cli check`` 紅 → 階段判 **failed**，
    不是 needs_run。磁盤上的產物與事實不符是硬事實，必須報出來讓人處理，
    不能被「重算一次就會好」悄悄蓋過去。
    """

    id = "S6"
    name = "证据账本"
    estimate_s = STAGE_ESTIMATE_S["S6"]

    @staticmethod
    def _cmd(*args: str) -> list[str]:
        """證據賬本是**包**（``from .ledger import ...`` 相對導入），
        按腳本跑會直接報 "attempted relative import" → 必須按模塊跑。
        """
        return [sys.executable, "-m", "evidence.cli", *args]

    def planned_commands(self, ctx: Context) -> list[list[str]]:
        return [
            self._cmd("build", "--ledger", LEDGER_REL, "--report", REPORT_REL,
                      "--root", ".", "--out", EVIDENCE_LEDGER_REL),
            self._cmd("check", "--graph", EVIDENCE_LEDGER_REL),
        ]

    def planned_writes(self, ctx: Context) -> list[str]:
        return [EVIDENCE_LEDGER_REL]

    def evaluate(self, ctx: Context) -> dict:
        if not ctx.tool(TOOL_EVIDENCE):
            return _result("n/a",
                           "目标仓无 evidence/ 包（证据账本只对方法论仓有效）",
                           {"tool": TOOL_EVIDENCE}, criteria_ok=True)

        report_digest = ((ctx.report or {}).get("evidence_binding") or {}).get(
            "source_digest")
        ledger_path = ctx.target / EVIDENCE_LEDGER_REL
        evidence: dict = {
            "artifact": EVIDENCE_LEDGER_REL,
            "report_digest": report_digest,
            "artifact_exists": ledger_path.is_file(),
        }

        # ① 產物還沒生成 → 需要重算（不是 failed：沒有東西可壞）。
        if not ledger_path.is_file():
            evidence["checks"] = {"artifact_exists": False}
            return _result("needs_run", "证据账本尚未生成", evidence,
                           criteria_ok=False)

        # ② 校驗必須過——不過就是磁盤上的產物與事實不符（fail-closed）。
        check_cmd = self._cmd("check", "--graph", EVIDENCE_LEDGER_REL)
        res = ctx.runner.run(check_cmd, cwd=ctx.target)
        if res.timed_out:
            return _result("failed", "evidence cli check 超时",
                           {"tail": res.tail()}, criteria_ok=False)
        check_ok = res.rc == 0
        evidence["check_rc"] = res.rc
        evidence["check_output"] = (res.stdout or res.stderr or "").strip()[:400]
        if not check_ok:
            evidence["checks"] = {"evidence_check_exit_0": False}
            return _result("failed",
                           "证据账本校验不通过（磁盘上的产物与事实不符，需人工处理）",
                           evidence, criteria_ok=False)

        # ③ 摘要同代（內容相等，不認 mtime）
        built = load_json(ledger_path) or {}
        built_digest = ((built.get("built_from") or {}).get("source_digest"))
        digest_ok = bool(built_digest) and built_digest == report_digest

        # ④ 能力數 == registry 聲明數
        ledger_caps = (built.get("summary") or {}).get("capabilities")
        registry_caps = S5Verify._registry_cap_count(ctx.registry)
        caps_ok = (ledger_caps is not None and registry_caps is not None
                   and ledger_caps == registry_caps)

        checks = {
            "source_digest_match": digest_ok,
            "capability_count_matches": caps_ok,
            "evidence_check_exit_0": check_ok,
        }
        evidence.update({
            "artifact_digest": built_digest,
            "artifact_capabilities": ledger_caps,
            "registry_capabilities": registry_caps,
            "checks": checks,
        })
        if all(checks.values()):
            return _result("skipped",
                            f"证据账本与报告同代（{ledger_caps} 个能力 · "
                            f"摘要 {report_digest}）",
                            evidence, criteria_ok=True)
        failed = [k for k, v in checks.items() if not v]
        return _result("needs_run", f"完成判据不成立：{', '.join(failed)}",
                        evidence, criteria_ok=False)

    def execute(self, ctx: Context) -> dict:
        cmd = self._cmd("build", "--ledger", LEDGER_REL, "--report", REPORT_REL,
                        "--root", ".", "--out", EVIDENCE_LEDGER_REL)
        res = ctx.runner.run(cmd, cwd=ctx.target)
        if res.timed_out:
            return _result("failed", "evidence cli build 超时",
                           {"rc": res.rc, "tail": res.tail()},
                           criteria_ok=False, commands=[cmd])
        if res.rc != 0:
            return _result("failed", f"evidence cli build 失败（rc={res.rc}）",
                           {"rc": res.rc, "tail": res.tail()},
                           criteria_ok=False, commands=[cmd])
        after = self.reassess(ctx)
        after["commands"] = [cmd]
        after["writes"] = self.planned_writes(ctx)
        after["status"] = "ran"
        return after


# --------------------------------------------------------------------------
# S8 图纸派生（账本/证据账本的下游：出图命令 → 单文件 HTML）
# --------------------------------------------------------------------------

class S8Blueprints(Stage):
    """把图纸纳入全链：事实源变了，图必须跟着重生成。

    为什么需要独立阶段：这 6 张图原先**不在任何阶段里**。实测 2026-11-30
    账本 tier 回正后，6 张图里 5 张的页脚 digest 与当前模型不符——用户打开
    看到的是旧数字，而 ``--check`` 全绿。这正是「看着自洽其实撒谎」。

    跳过判据是**内容相等**：对每个出图命令取 ``--json`` 模型，读它的 digest，
    再看对应 HTML 是否含这个 digest。相等才算同代（不认 mtime）。
    """

    id = "S8"
    name = "图纸派生"
    estimate_s = STAGE_ESTIMATE_S["S8"]

    @staticmethod
    def _bp(*args: str) -> list[str]:
        return [sys.executable, "-m", "blueprint.cli", *args]

    @staticmethod
    def _argv(cmd: str) -> list[str]:
        """出图命令的完整参数——evaluate 与 execute 必须共用，否则
        check 用的命令跟真跑的不一样，判据就成了另一套口径。"""
        argv = S8Blueprints._bp(cmd)
        if cmd in ("module-row", "data-flow", "ontology-map"):
            argv += ["--graph", "verification/generated/BLUEPRINT_GRAPH.json"]
        if cmd == "module-row":
            argv += ["--ledger", LEDGER_REL, "--registry", REGISTRY_REL,
                     "--evidence", EVIDENCE_LEDGER_REL]
        if cmd == "data-flow":
            argv += ["--ledger", LEDGER_REL, "--registry", REGISTRY_REL,
                     "--evidence", EVIDENCE_LEDGER_REL]
        if cmd == "ontology-map":
            argv += ["--onto", "verification/generated/ONTOLOGY.json"]
        if cmd in ("goal-snapshot", "evidence-map", "index"):
            argv += ["--ledger", LEDGER_REL]
        if cmd == "goal-snapshot":
            argv += ["--intent-file", "intent.json"]
        if cmd in ("evidence-map", "index"):
            argv += ["--root", "."]
        return argv

    @staticmethod
    def _has_domain(ctx: object) -> bool:
        target = getattr(ctx, "target", None)
        return bool(target) and (Path(target) / "domain" / "DOMAIN_MODEL.json").is_file()

    def _views_argv(self, check: bool) -> list[str]:
        argv = self._bp("views", "--root", ".", "--registry", REGISTRY_REL,
                        "--out-dir", "blueprints/views")
        if check:
            argv.append("--check")
        return argv

    def planned_commands(self, ctx: Context) -> list[list[str]]:
        cmds = [self._argv(cmd) for cmd, _, _ in BLUEPRINT_OUTPUTS]
        if self._has_domain(ctx):
            cmds.append(self._views_argv(False))
        if self._has_behavior_sources(ctx):
            cmds.append(self._rows_argv(False))
        return cmds

    @staticmethod
    def _has_behavior_sources(ctx: object) -> bool:
        target = getattr(ctx, "target", None)
        if not target:
            return False
        root = Path(target)
        return (root / "contracts").is_dir() and (root / "behavior").is_dir()

    def _rows_argv(self, check: bool) -> list[str]:
        argv = self._bp("rows", "--root", ".", "--out-dir", "blueprints/rows")
        if check:
            argv.append("--check")
        return argv

    def planned_writes(self, ctx: Context) -> list[str]:
        rels = [rel for _, rel, _ in BLUEPRINT_OUTPUTS]
        if self._has_domain(ctx):
            rels += [f"blueprints/views/{name}" for name in (
                "context.json", "container.json", "component.json")]
        if self._has_behavior_sources(ctx):
            rels += ["blueprints/rows/interface.json", "blueprints/rows/behavior.json"]
        return rels

    def evaluate(self, ctx: Context) -> dict:
        if not ctx.tool("blueprint/cli.py"):
            return _result("n/a", "目标仓无 blueprint/ 包（图纸只对方法论仓有效）",
                           {}, criteria_ok=True)

        stale: list[dict] = []
        evidence: dict = {"checked": [], "stale": stale}
        for cmd, rel, digest_key in BLUEPRINT_OUTPUTS:
            graph = ctx.target / "verification" / "generated" / "BLUEPRINT_GRAPH.json"
            if not graph.is_file():
                # 图纸扫描产物缺失：本阶段必须跑一次，不能用「命令报错」当判据。
                entry = {"command": cmd, "artifact": rel, "fresh": False,
                         "reason": "图纸扫描产物缺失"}
                stale.append(entry)
                evidence["checked"].append(entry)
                continue
            proc = ctx.runner.run(self._argv(cmd) + ["--json"], cwd=ctx.target, timeout=60)
            entry: dict = {"command": cmd, "artifact": rel}
            if proc.rc != 0:
                entry["reason"] = f"出图命令失败（rc={proc.rc}）"
                stale.append(entry)
                evidence["checked"].append(entry)
                continue
            try:
                model = json.loads(proc.stdout)
                digest = str(model.get(digest_key) or "")
            except (ValueError, AttributeError):
                entry["reason"] = "模型不可解析或缺 digest"
                stale.append(entry)
                evidence["checked"].append(entry)
                continue
            html_path = ctx.target / rel
            text = html_path.read_text(encoding="utf-8") if html_path.is_file() else ""
            entry["digest"] = digest[:12]
            entry["artifact_exists"] = html_path.is_file()
            entry["fresh"] = bool(digest) and digest in text
            evidence["checked"].append(entry)
            if not entry["fresh"]:
                stale.append(entry)

        if self._has_domain(ctx):
            proc = ctx.runner.run(self._views_argv(True) + ["--json"],
                                  cwd=ctx.target, timeout=60)
            entry = {"command": "views", "artifact": "blueprints/views/"}
            entry["fresh"] = proc.rc == 0
            if proc.rc != 0:
                entry["reason"] = f"领域视图漂移或缺失（rc={proc.rc}）"
                stale.append(entry)
            evidence["checked"].append(entry)

        if self._has_behavior_sources(ctx):
            proc = ctx.runner.run(self._rows_argv(True) + ["--json"],
                                  cwd=ctx.target, timeout=60)
            entry = {"command": "rows", "artifact": "blueprints/rows/"}
            entry["fresh"] = proc.rc == 0
            if proc.rc != 0:
                entry["reason"] = f"契约或行为行缺失、漂移或事实源不合法（rc={proc.rc}）"
                stale.append(entry)
            evidence["checked"].append(entry)

        checks = {"all_blueprints_fresh": not stale}
        evidence["checks"] = checks
        checked = len(evidence["checked"])
        if not stale:
            return _result("skipped",
                           f"图纸全部同代（{checked} 张，摘要逐张核对）",
                           evidence, criteria_ok=True)
        return _result("needs_run",
                       f"{len(stale)}/{checked} 张图纸过期："
                       + ", ".join(x["command"] for x in stale),
                       evidence, criteria_ok=False)

    def execute(self, ctx: Context) -> dict:
        cmds: list[list[str]] = []
        # 先 scan 出图纸——出图命令的输入，必须是本链当前版本的源码事实。
        graph_rel = "verification/generated/BLUEPRINT_GRAPH.json"
        graph_path = ctx.target / graph_rel
        graph_path.parent.mkdir(parents=True, exist_ok=True)
        scan = self._bp("scan", "--root", ".", "--registry", REGISTRY_REL,
                        "--out", graph_rel)
        res = ctx.runner.run(scan, cwd=ctx.target)
        cmds.append(scan)
        if res.rc != 0:
            return _result("failed", f"图纸扫描失败（rc={res.rc}）",
                           {"tail": res.tail()}, criteria_ok=False, commands=cmds)

        for cmd, rel, _ in BLUEPRINT_OUTPUTS:
            argv = self._argv(cmd)
            argv += ["--out", rel]
            cmds.append(argv)
            out = ctx.runner.run(argv, cwd=ctx.target)
            if out.rc != 0:
                return _result("failed", f"出图失败（{cmd}, rc={out.rc}）",
                               {"command": cmd, "tail": out.tail()},
                               criteria_ok=False, commands=cmds)

        if self._has_domain(ctx):
            argv = self._views_argv(False)
            cmds.append(argv)
            out = ctx.runner.run(argv, cwd=ctx.target)
            if out.rc != 0:
                return _result("failed", f"领域视图写入失败（rc={out.rc}）",
                               {"command": "views", "tail": out.tail()},
                               criteria_ok=False, commands=cmds)

        if self._has_behavior_sources(ctx):
            argv = self._rows_argv(False)
            cmds.append(argv)
            out = ctx.runner.run(argv, cwd=ctx.target)
            if out.rc != 0:
                return _result("failed", f"契约或行为行写入失败（rc={out.rc}）",
                               {"command": "rows", "tail": out.tail()},
                               criteria_ok=False, commands=cmds)

        after = self.reassess(ctx)
        after["commands"] = cmds
        after["writes"] = self.planned_writes(ctx) + [graph_rel]
        after["status"] = "ran"
        return after


# --------------------------------------------------------------------------
# S7 跨倉升級（v1：只讀體檢，不執行 apply）
# --------------------------------------------------------------------------

class S7Downstream(Stage):
    id = "S7"
    name = "跨仓升级"
    estimate_s = STAGE_ESTIMATE_S["S7"]

    def planned_commands(self, ctx: Context) -> list[list[str]]:
        return [ctx.py(TOOL_UPGRADE) + ["--target", "<downstream>", "plan", "--json"]]

    def planned_writes(self, ctx: Context) -> list[str]:
        return []

    def evaluate(self, ctx: Context) -> dict:
        targets = _downstream_targets(ctx.options)
        if not targets:
            return _result("n/a", "默认不纳入（v1 语义：跨仓只读体检，需 --downstream 指定）",
                           {"downstream": []}, criteria_ok=True)
        rows = []
        ok = True
        for path in targets:
            row: dict = {"target": path.name}
            if not path.is_dir():
                row.update({"status": "missing", "noop": None})
                ok = False
                rows.append(row)
                continue
            cmd = ctx.py(TOOL_UPGRADE) + ["--target", str(path), "plan", "--json"]
            res = ctx.runner.run(cmd, cwd=ctx.target)
            plan = load_json_text(res.stdout)
            if plan is None:
                row.update({"status": "error", "rc": res.rc, "tail": res.tail()})
                ok = False
                rows.append(row)
                continue
            assets = plan.get("assets") or {}
            row.update({
                "status": "ok",
                "noop": plan.get("noop"),
                "blocks": plan.get("blocks") or [],
                "risk": plan.get("risk"),
                "installable_digest": assets.get("digest"),
                "recorded_digest": assets.get("recorded_digest"),
                "to_method": plan.get("to_method"),
            })
            if plan.get("noop") is not True:
                ok = False
            rows.append(row)
        evidence = {"downstream": rows,
                    "note": "v1 只读体检，不执行 apply；下游产证必须在其自身仓跑"}
        if ok:
            return _result("skipped",
                            f"下游 {len(rows)} 个仓均 noop（无需重批）",
                            evidence, criteria_ok=True)
        return _result("needs_run", "下游存在非 noop 项，需人工决定是否升级",
                        evidence, criteria_ok=False)

    def execute(self, ctx: Context) -> dict:
        # v1 語義：只讀體檢，不寫下游。
        return self.evaluate(ctx)


# --------------------------------------------------------------------------
# 輔助
# --------------------------------------------------------------------------

def load_json_text(text: str) -> dict | None:
    """從 stdout 解析 JSON；失敗回 None。"""
    if not text:
        return None
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return None


def _downstream_targets(options: argparse.Namespace) -> list[Path]:
    raw = getattr(options, "downstream", "") or ""
    out = []
    for part in str(raw).split(","):
        part = part.strip()
        if not part:
            continue
        out.append(Path(part).expanduser().resolve())
    return out


def build_stages() -> list[Stage]:
    return [S0Precheck(), S1Ontology(), S2Upgrade(), S3Evidence(),
            S4Projection(), S5Verify(), S6EvidenceLedger(),
            S8Blueprints(), S7Downstream()]


# --------------------------------------------------------------------------
# 編排
# --------------------------------------------------------------------------

class RebuildAll:
    """一次全鏈重算的編排者。"""

    def __init__(self, options: argparse.Namespace,
                 runner: "CommandRunner | None" = None) -> None:
        self.options = options
        self.target = Path(options.target).expanduser().resolve()
        self.approved_by = options.approved_by or ""
        self.runner = runner or CommandRunner(self.target, options.stage_timeout)
        self.ctx = Context(self.target, self.approved_by, self.runner, options)
        self.stages = build_stages()
        self.results: list[dict] = []
        self.writes: list[str] = []
        self.payload: dict = {}
        self._prev_signal_handlers: dict[int, object] = {}

    # ---- 選階段 ----
    def selected(self) -> list[Stage]:
        raw = (self.options.stages or "").strip()
        if not raw:
            return list(self.stages)
        wanted = {p.strip().upper() for p in raw.split(",") if p.strip()}
        unknown = wanted - set(STAGE_IDS)
        if unknown:
            raise ValueError(f"未知阶段：{', '.join(sorted(unknown))}（可用：{', '.join(STAGE_IDS)}）")
        return [s for s in self.stages if s.id in wanted]

    # ---- 計劃（--dry-run） ----
    def plan(self) -> dict:
        rows = []
        for stage in self.selected():
            rows.append({
                "id": stage.id,
                "name": stage.name,
                "commands": stage.planned_commands(self.ctx),
                "writes": stage.planned_writes(self.ctx),
                "estimate_s": stage.estimate_s,
            })
        return rows

    # ---- 主流程 ----
    def run(self) -> int:
        # 信號處理：父進程被殺時把子進程組一起帶走（否則留下繼續跑的孤兒）。
        self._install_signal_handlers()
        try:
            return self._execute()
        finally:
            self._restore_signal_handlers()

    # ---- 信號處理（D-5） ----

    def _install_signal_handlers(self) -> None:
        """註冊 SIGTERM / SIGINT 處理器：父進程被殺時把子進程組一起帶走。

        沒有這一層，被 ``kill -TERM`` 的入口會留下**繼續跑到結束的孤兒**
        （2026-11-28 QA 實測：父進程 SIGTERM 後 ``run_tests.py`` 子進程仍在跑），
        而孤兒寫的臨時報告又與新實例搶同一個檔案 → 競態。

        診斷要點（QA 糾正過，別再錯）：孤兒**不持有** flock —— ``Popen`` 默認
        ``close_fds=True``，子進程不繼承鎖 fd → 父進程一死，新實例立刻能拿到
        鎖，**沒有陳舊鎖殘留**。所以這裡解決的是「孤兒繼續跑」，「共用臨時檔」
        由每次運行獨佔的臨時路徑解決。
        """
        def _handler(signum, frame):  # pragma: no cover - 需真實信號觸發
            self._handle_signal(signum)
            # 恢復默認處置並自殺：讓父進程以「被信號終止」的姿態退出，
            # 而不是假裝正常結束（假裝正常 = 撒謊）。
            try:
                signal.signal(signum, signal.SIG_DFL)
                os.kill(os.getpid(), signum)
            except (OSError, ValueError):
                os._exit(128 + signum)

        for sig in (signal.SIGTERM, signal.SIGINT):
            try:
                self._prev_signal_handlers[sig] = signal.getsignal(sig)
                signal.signal(sig, _handler)
            except (ValueError, OSError):  # 非主線程 / 不支持該信號
                self._prev_signal_handlers.pop(sig, None)

    def _restore_signal_handlers(self) -> None:
        for sig, previous in list(self._prev_signal_handlers.items()):
            try:
                signal.signal(sig, previous)
            except (ValueError, OSError, TypeError):
                pass
        self._prev_signal_handlers.clear()

    def _handle_signal(self, signum: int) -> int:
        """信號處理器的動作部分：終止子進程組（可單測，不自殺）。

        返回被信號到的進程組數（0 = 此刻沒有活著的子進程）。
        """
        killed = 0
        cleanup = getattr(self.runner, "cleanup", None)
        if callable(cleanup):
            try:
                killed = int(cleanup())
            except Exception:  # noqa: BLE001 - 信號上下文裡不能拋
                killed = 0
        self.ctx.notes.append(f"收到信号 {signum}：已终止子进程组 {killed} 个")
        return killed

    def _execute(self) -> int:
        try:
            stages = self.selected()
        except ValueError as exc:
            print(f"[FAIL] {exc}", file=sys.stderr)
            return EXIT_USAGE

        # 不可逆動作需要人工批准：缺 --approved-by 即拒絕（只讀模式不需要）。
        read_only = self.options.check or self.options.dry_run
        needs_writes = any(s.id in ("S1", "S2", "S3", "S4", "S5", "S6")
                           for s in stages)
        if not read_only and needs_writes and not self.approved_by:
            print("[FAIL] 本次需要执行不可逆动作，缺 --approved-by <人>（不擅自代批）",
                  file=sys.stderr)
            return EXIT_USAGE

        if self.options.dry_run:
            return self._dry_run(stages)

        # 只读模式（--check / --dry-run）**不拿锁**：它不写任何东西，
        # 而「产证期间想看一眼链的状态」是极常见的操作——若只读也拿锁，
        # 它会直接 exit 4，把一个纯查询挡在门外（实测踩过：门禁的单元测试
        # 在产证持锁期间真跑入口 --check，直接失败）。
        # 锁只保护**会写盘**的执行。
        lock: RepoLock | None = None
        if not read_only:
            lock = RepoLock(self.target, self.options.lock_timeout)
            if not lock.acquire():
                holder = lock.holder or "（未知持有者）"
                print(f"[FAIL] 锁冲突：另一实例持有 {lock.path} · 持有者信息：{holder}",
                      file=sys.stderr)
                return EXIT_LOCK
            if lock.degraded:
                self.ctx.notes.append("本平台未启用独占（无 fcntl 或无 .git/）："
                                  "改用「产证前后摘要比对」作为唯一保证。")
        try:
            for stage in stages:
                self.results.append(self._run_stage(stage))
        finally:
            # 收尾：無論正常結束還是中途出錯，都不留下孤兒進程（否則孤兒會
            # 繼續跑到結束，並與下一次運行的臨時報告搶同一個檔案 —— D-5）。
            try:
                killed = self.runner.cleanup()
            except Exception:  # noqa: BLE001 - 收尾不許拋
                killed = 0
            if killed:
                self.ctx.notes.append(f"收尾清理：终止了 {killed} 个残留子进程组")
            if lock is not None:
                lock.release()
        return self._finalize()

    def _run_stage(self, stage: Stage) -> dict:
        started = time.monotonic()
        probe = stage.evaluate(self.ctx)
        status = probe["status"]

        if status in ("n/a", "failed", "precondition"):
            result = dict(probe)
        elif self.options.check:
            # --check 永远只读：只判定「会跑 / 会跳过 + 理由 + 证据数值」。
            result = dict(probe)
        elif status == "skipped" and not self.options.force:
            result = dict(probe)
        elif stage.id == "S0":
            result = dict(probe)
        else:
            if not self.approved_by:
                result = _result("failed",
                                 "需要 --approved-by（人工批准）才能执行写盘动作",
                                 {}, criteria_ok=False)
            else:
                result = self._execute_stage(stage)

        result["id"] = stage.id
        result["name"] = stage.name
        result["duration_s"] = round(time.monotonic() - started, 3)
        result.setdefault("writes", [])
        result.setdefault("commands", [])
        result.setdefault("criteria_ok", None)
        result.setdefault("executed", False)
        result.setdefault("reassessed", False)
        for path in result.get("writes", []):
            if path not in self.writes:
                self.writes.append(path)
        return result

    def _execute_stage(self, stage: Stage) -> dict:
        """执行阶段，并把**执行后**的复评结果双向落地。

        D-2（严重）的两个根因都在这里：

        1. execute 内部复评读的是**执行前**的缓存旧值 → 阶段报「判据成立」，
           而链其实已经被 execute 弄歪了。QA 复验：注入「投影算错摘要」的 bug
           后跑 S4，入口 exit 0 且声称「记录与声明一致」，而磁盘实况是
           账本 source_sha256=0000…、报告摘要=09fc… —— 工具在链已坏时判绿。
           修法：复评前 **invalidate** 事实源缓存（见 ``Stage.reassess``）。

        2. 复评结果**只升不降**（旧实现只在 recheck.status == "skipped" 时覆盖）
           → 复评判 needs_run / failed 时结果不落地，入口照样判绿。
           修法：复评结果**双向**落地 —— 判据不成立必须如实反映。

        「跑过」与「跳过」是两件事：跑过的阶段（哪怕复评后一致）保留 ``ran``
        状态并标 ``reassessed``，否则 42 分钟的产证会被记成「跳过、省了 25 分钟」
        （D-3）。
        """
        result = stage.execute(self.ctx)
        result["executed"] = True
        result["executed_reason"] = result.get("reason")
        if result.get("status") in ("failed", "invalid"):
            # 执行本身就失败 / 作废（工具报错 / 报告不可信）：复评不覆盖它 ——
            # 这两种状态比「判据不成立」更强（exit 3 vs exit 2），不能被降级。
            result["reassessed"] = False
            return result
        recheck = stage.reassess(self.ctx)
        result["reassessed"] = True
        result["recheck_status"] = recheck.get("status")
        if recheck.get("status") == "skipped":
            # 跑过 + 复评一致：**动作状态保留 ran**（它真的跑了），只把判据与
            # 证据换成复评（执行后）的事实。
            result["status"] = "ran"
            result["criteria_ok"] = True
            result["reason"] = "跑过（复评后一致）· " + (recheck.get("reason") or "")
            result["evidence"] = recheck.get("evidence") or result.get("evidence")
        else:
            # 复评判不成立 → 如实落地（只升不降 = 撒谎）。
            result["status"] = recheck.get("status") or result.get("status")
            result["criteria_ok"] = recheck.get("criteria_ok")
            reason = recheck.get("reason") or result.get("reason") or ""
            # 說清楚「它跑過了，只是複評不通過」——只說「判據不成立」會讓人
            # 誤以為沒跑。
            result["reason"] = "已执行但复评不通过 · " + reason
            result["evidence"] = recheck.get("evidence") or result.get("evidence")
        return result

    def _dry_run(self, stages: list[Stage]) -> int:
        payload = {
            "schema": SCHEMA,
            "mode": "dry-run",
            "target": self._target_label(),
            "approved_by": self.approved_by or None,
            "stages": [{
                "id": s.id, "name": s.name,
                "commands": [self._rel_argv(c) for c in s.planned_commands(self.ctx)],
                "writes": s.planned_writes(self.ctx),
                "estimate_s": s.estimate_s,
            } for s in stages],
            "summary": {
                "stages": len(stages),
                "estimated_total_s": sum(s.estimate_s for s in stages),
                "writes": sorted({w for s in stages
                                  for w in s.planned_writes(self.ctx)}),
                "note": "dry-run 不执行、不校验、零写盘",
            },
        }
        if self.options.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"计划：{self._target_label()} · {len(stages)} 个阶段 · "
                  f"预计 {payload['summary']['estimated_total_s']:.0f}s")
            for row in payload["stages"]:
                print(f"  [{row['id']}] {row['name']} · 预计 {row['estimate_s']:.0f}s")
                for cmd in row["commands"]:
                    print(f"      $ {' '.join(str(c) for c in cmd)}")
                if row["writes"]:
                    print(f"      将写：{', '.join(row['writes'])}")
            print("dry-run：未执行任何命令，未写任何文件。")
        return EXIT_OK

    # ---- 收尾：退出碼與失敗狀態表 ----
    def _finalize(self) -> int:
        bad = [r for r in self.results
               if r["status"] in ("failed", "invalid", "precondition")
               or r.get("criteria_ok") is False]
        precondition = [r for r in self.results if r["status"] == "precondition"]
        tool_error = [r for r in self.results if r["status"] == "failed"]
        invalid = [r for r in self.results if r["status"] == "invalid"]
        drift = [r for r in self.results
                 if r["status"] == "needs_run" or r.get("criteria_ok") is False]

        if precondition:
            code = EXIT_USAGE
        elif tool_error:
            code = EXIT_TOOL
        elif invalid or drift:
            code = EXIT_DRIFT
        else:
            code = EXIT_OK

        state = self._failure_state(bad) if bad else None
        payload = self._payload(code, state)
        self.payload = payload

        if self.options.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            self._render(payload, state)
        return code

    def _target_label(self) -> str:
        try:
            return self.target.relative_to(Path.cwd().resolve()).as_posix() or "."
        except ValueError:
            return self.target.name

    def _rel_argv(self, argv: list[str]) -> list[str]:
        """把命令裡的絕對路徑收成相對路徑（JSON 零絕對路徑洩漏）。

        解釋器統一寫成 ``python3``；目標倉內的路徑寫成相對目標倉根的路徑。
        """
        out: list[str] = []
        for item in argv:
            text = str(item)
            if text == sys.executable:
                text = "python3"
            else:
                try:
                    candidate = Path(text)
                    if candidate.is_absolute():
                        text = candidate.resolve().relative_to(self.target).as_posix()
                except (ValueError, OSError):
                    pass
            out.append(text)
        return out

    def _payload(self, code: int, state: dict | None) -> dict:
        ran = sum(1 for r in self.results if r["status"] == "ran")
        skipped = sum(1 for r in self.results if r["status"] == "skipped")
        failed = sum(1 for r in self.results if r["status"] == "failed")
        needs = sum(1 for r in self.results if r["status"] == "needs_run")
        invalid = sum(1 for r in self.results if r["status"] == "invalid")
        na = sum(1 for r in self.results if r["status"] == "n/a")
        executed = sum(1 for r in self.results if r.get("executed"))
        elapsed = sum(float(r.get("duration_s") or 0.0) for r in self.results)
        # 「省了多少」只算**真的沒跑**的階段。跑過（複評後一致）的階段不算節省：
        # 它花了 42 分鐘產證、寫了 24 個檔案，說成「跳過產證、省 25 分鐘」= 撒謊（D-3）。
        saved = sum(STAGE_ESTIMATE_S.get(r["id"], 0.0)
                    for r in self.results
                    if r["status"] == "skipped" and not r.get("executed"))
        return {
            "schema": SCHEMA,
            "mode": "check" if self.options.check else "run",
            "target": self._target_label(),
            "approved_by": self.approved_by or None,
            "stages": [{
                "id": r["id"], "name": r["name"], "status": r["status"],
                "reason": r["reason"], "evidence": r["evidence"],
                "criteria_ok": r.get("criteria_ok"),
                "duration_s": r.get("duration_s", 0.0),
                "executed": bool(r.get("executed")),
                "reassessed": bool(r.get("reassessed")),
                "executed_reason": r.get("executed_reason"),
                "writes": r.get("writes", []),
                "commands": [self._rel_argv(c) for c in r.get("commands", [])],
            } for r in self.results],
            "summary": {
                "ran": ran, "skipped": skipped, "failed": failed,
                "needs_run": needs, "invalid": invalid, "n/a": na,
                "executed": executed,
                "actual_duration_s": round(elapsed, 3),
                "estimated_saved_minutes": round(saved / 60.0, 1),
                "writes": sorted(set(self.writes)),
            },
            "idempotence": {"second_run_expected_writes": 0},
            "exit_code": code,
            "notes": self.ctx.notes,
            "failure_state": state,
        }

    # ---- 失敗狀態表（§3.4） ----
    def _failure_state(self, bad: list[dict]) -> dict:
        stage = bad[0]
        sid = stage["id"]
        evidence = stage.get("evidence") or {}
        failed_checks = [k for k, v in (evidence.get("checks") or {}).items() if not v]
        stage_state = (f"判据 {', '.join(failed_checks)} 不成立"
                       if failed_checks else stage.get("reason", ""))

        repo_state = self._probe_repo_state()
        stale = self._stale_artifacts()
        human_next = {
            "S0": "先补齐前置文件（账本 / registry / 测试目录 / 必需脚本）",
            "S1": "先重算本体投影：python3 scripts/ontology.py build --apply --approved-by <人>",
            "S2": "先看清治理漂移：python3 scripts/upgrade.py --target . plan --json",
            "S3": "先修红用例，再重跑：python3 scripts/rebuild_all.py --target . --approved-by <人>",
            "S4": "先刷新证据投影：python3 scripts/gen_test_records.py --update-registry",
            "S5": "先重算账本：python3 governance/build_capability_model.py --root . "
                  "--test-report governance/test_report.json --strict-evidence",
            "S6": "先重算证据账本：python3 -m evidence.cli build --ledger "
                  "governance/DECISION_LEDGER.json --report governance/test_report.json "
                  "--root . --out evidence/EVIDENCE_LEDGER.json",
            "S8": "先重算图纸：python3 scripts/rebuild_all.py --target . "
                  "--stages S8 --approved-by <人>（图不在派生链里时会悄悄过期）",
            "S7": "先人工确认下游是否需要升级（本入口 v1 不代跑 apply）",
        }.get(sid, "先看上面的失败原因")
        return {
            "stage": sid,
            "stage_state": stage_state,
            "repo_state": repo_state,
            "stale_artifacts": stale,
            "resume_from": sid,
            "human_next": human_next,
        }

    def _probe_repo_state(self) -> dict:
        """此刻倉庫的真實狀態（只讀探測）。"""
        state: dict = {"ledger_matches": None, "guardrail_failed": None,
                       "report_fresh": None, "notes": []}
        if self.ctx.tool(TOOL_BUILD_MODEL):
            cmd = self.ctx.py(TOOL_BUILD_MODEL) + ["--root", ".", "--test-report",
                                                   REPORT_REL, "--strict-evidence",
                                                   "--check"]
            res = self.runner.run(cmd, cwd=self.target)
            state["ledger_matches"] = res.rc == 0
        if self.ctx.tool(TOOL_VERIFY_LEDGER):
            cmd = self.ctx.py(TOOL_VERIFY_LEDGER) + ["--root", ".", "--strict", "--json"]
            res = self.runner.run(cmd, cwd=self.target)
            payload = load_json_text(res.stdout)
            if payload is not None:
                state["guardrail_failed"] = payload.get("failed")
                state["guardrail_passed"] = payload.get("passed")
                state["guardrail_na"] = payload.get("na")
        binding = verify_report_binding(self.ctx.report, self.target)
        state["report_fresh"] = binding["checks"]["file_map_equal"]
        state["report_digest"] = binding["report_digest"]
        state["live_digest"] = binding["live_digest"]
        return state

    def _stale_artifacts(self) -> list[str]:
        """已過期的派生物清單（相對路徑）。"""
        stale: list[str] = []
        report_digest = ((self.ctx.report or {}).get("evidence_binding") or {}).get(
            "source_digest")
        record_dir = self.target / "docs" / "test_records"
        if record_dir.is_dir() and report_digest:
            for path in sorted(record_dir.glob("*" + RECORD_SUFFIX)):
                try:
                    text = path.read_text(encoding="utf-8")
                except OSError:
                    continue
                match = re.search(r"^-\s*source_digest:\s*([0-9a-f]+)\s*$", text, re.M)
                if not match or match.group(1) != report_digest:
                    stale.append(rel_to(path, self.target))
        return stale

    # ---- 人讀輸出 ----
    def _render(self, payload: dict, state: dict | None) -> None:
        labels = {"skipped": "SKIP", "ran": "RUN ", "needs_run": "DRIFT",
                  "failed": "FAIL", "invalid": "VOID", "n/a": "N/A ",
                  "precondition": "PRE "}
        for row in payload["stages"]:
            print(f"[{labels.get(row['status'], row['status'])}] {row['id']} "
                  f"{row['name']} · 耗时 {human_duration(row.get('duration_s'))}"
                  f" · 理由：{row['reason']}")
            if row.get("executed_reason"):
                print(f"         · 已执行：{row['executed_reason']}")
            if row["evidence"]:
                extra = self._evidence_line(row)
                if extra:
                    print(f"         · 证据：{extra}")
        print("─" * 72)
        summary = payload["summary"]
        print(f"小结：ran {summary['ran']} / skipped {summary['skipped']} / "
              f"needs_run {summary['needs_run']} / failed {summary['failed']} / "
              f"invalid {summary['invalid']} / n/a {summary['n/a']}")
        print(f"      · 实际执行 {summary.get('executed', 0)} 个阶段"
              f"（ran 计数含恒跑的预检） · "
              f"实际耗时 {human_duration(summary.get('actual_duration_s'))} · "
              f"跳过节省约 {summary['estimated_saved_minutes']:.0f} 分钟")
        for note in payload.get("notes", []):
            print(f"注：{note}")
        if state:
            print("失败状态表：")
            for key in ("stage", "stage_state", "repo_state", "stale_artifacts",
                        "resume_from", "human_next"):
                if key == "repo_state":
                    repo = state.get("repo_state") or {}
                    value = (f"账本可复算={repo.get('ledger_matches')} · "
                             f"护栏 fail={repo.get('guardrail_failed')} · "
                             f"报告新鲜={repo.get('report_fresh')}")
                elif key == "stale_artifacts":
                    value = ", ".join(state.get("stale_artifacts") or []) or "（无）"
                else:
                    value = state.get(key)
                # 鍵名與 JSON 的 failure_state 一致（曾是人讀「stale」/JSON
                # 「stale_artifacts」兩個名字 → 兩邊對不上，D-4）。
                print(f"  {key:<15}: {value}")
        if payload["exit_code"] == EXIT_OK:
            print("结论：全链一致。")
        elif payload["exit_code"] == EXIT_DRIFT:
            print("结论：发现漂移（状态判红，退出码 2）。"
                  "续跑：python3 scripts/rebuild_all.py --target . --approved-by <人>")
        elif payload["exit_code"] == EXIT_TOOL:
            print("结论：阶段执行失败（工具报错，退出码 3）——看上面各阶段的命令输出。")
        else:
            print(f"结论：退出码 {payload['exit_code']}。")

    @staticmethod
    def _evidence_line(row: dict) -> str:
        ev = row["evidence"]
        sid = row["id"]
        if sid == "S3":
            parts = [f"实算 {ev.get('live_digest')} vs 报告 {ev.get('report_digest')}"]
            if ev.get("live_files") is not None:
                parts.append(f"{ev.get('live_files')} 文件")
            if ev.get("cases") is not None:
                parts.append(f"用例 {ev.get('cases')}")
            # 規格 A4：**必須點名是哪個檔案變了**（只給「變更 1」等於沒說）。
            diff_parts = []
            for label, key in (("新增", "added"), ("删除", "removed"),
                               ("变更", "changed")):
                names = ev.get(key) or []
                if names:
                    diff_parts.append(f"{label} {len(names)}：{name_list(names)}")
            if diff_parts:
                parts.append(" · ".join(diff_parts))
            return " · ".join(parts)
        if sid == "S1":
            return (f"ontology_digest {short(ev.get('ontology_digest'))} vs 账本 "
                    f"{short(ev.get('ledger_ontology_digest'))} · 错误 {ev.get('error_count')}")
        if sid == "S2":
            return (f"plan.noop={ev.get('plan_noop')} · installable_digest "
                    f"{short(ev.get('installable_digest'))} vs 实算 "
                    f"{short(ev.get('live_installable_digest'))} · 副本 "
                    f"{ev.get('tools_in_sync')}/{ev.get('tools_total')} in-sync · "
                    f"全量摘要：{ev.get('full_digest_scope')}")
        if sid == "S4":
            line = (f"{ev.get('records')} 条记录 / 声明 {ev.get('declared_paths')} · "
                    f"摘要 {ev.get('report_digest')} · 投影 sha "
                    f"{short(ev.get('ledger_source_sha256'))} vs 实况 "
                    f"{short(ev.get('report_source_sha256'))}")
            stale = ev.get("stale_records") or []
            mismatched = ev.get("digest_mismatched") or []
            if stale or mismatched:
                line += (f" · 记录异常：缺摘要 {name_list(stale)} · "
                         f"摘要不符 {name_list(mismatched)}")
            return line
        if sid == "S5":
            return (f"护栏 {ev.get('guardrail_total')} 条：{ev.get('guardrail_passed')} pass + "
                    f"{ev.get('guardrail_na')} na + {ev.get('guardrail_failed')} fail · "
                    f"看板 EMBED {'一致' if (ev.get('board') or {}).get('ok') else '不一致'} · "
                    f"能力数 {ev.get('ledger_capabilities')}")
        if sid == "S6":
            return (f"能力 {ev.get('artifact_capabilities')} · 摘要 "
                    f"{short(ev.get('artifact_digest'))} vs 报告 "
                    f"{short(ev.get('report_digest'))} · 校验 rc="
                    f"{ev.get('check_rc')}")
        if sid == "S7":
            rows = ev.get("downstream") or []
            if not rows:
                return "v1 默认不纳入"
            return "；".join(f"{r.get('target')}: noop={r.get('noop')}" for r in rows)
        if sid == "S0":
            return (f"git 跟踪 {ev.get('tracked_files')} 文件 · 用例文件 "
                    f"{ev.get('test_files')} · cwd={Path(str(ev.get('cwd'))).name}")
        return ""


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--target", default=str(ENTRY_ROOT),
                        help="被重算的仓库根（默认：脚本所在仓库根）")
    parser.add_argument("--approved-by", default="",
                        help="人工批准人（凡不可逆动作必填；缺则 exit 1）")
    parser.add_argument("--check", action="store_true",
                        help="只读体检：输出每阶段「会跑/会跳过 + 理由 + 证据数值」")
    parser.add_argument("--dry-run", action="store_true",
                        help="只打印计划（命令 + 将写的文件 + 预计耗时）")
    parser.add_argument("--json", action="store_true",
                        help="机器可读汇总（schema: rebuild-all/1）")
    parser.add_argument("--stages", "--only", dest="stages", default="",
                        help="只跑指定阶段（默认全链）；别名 --only")
    parser.add_argument("--force", action="store_true",
                        help="即使判定可跳过也强制重跑（仍受完成判据约束）")
    parser.add_argument("--max-retries", type=int, default=2,
                        help="产证源码漂移时的重跑上限（默认 2 → 最多 3 次尝试）")
    parser.add_argument("--lock-timeout", type=float, default=0.0,
                        help="等锁时限（默认 0 = 立即失败）")
    parser.add_argument("--stage-timeout", type=int, default=0,
                        help="单阶段超时（默认 0 = 不限）；超则杀进程组并清理")
    parser.add_argument("--keep-temp", action="store_true",
                        help="保留临时目录供事后取证")
    parser.add_argument("--downstream", default="",
                        help="跨仓目标：只读体检，不执行 apply（v1 语义）")
    parser.add_argument("--no-downstream", action="store_true",
                        help="显式跳过跨仓体检（默认即跳过）")
    return parser


def describe_red_cases(report: dict, limit: int = 20) -> list[str]:
    """S3 判红时列出失败/出错用例的完整名称、文件与摘要信息（报告里 message 字段）。"""
    lines: list[str] = []
    for case in report.get("cases") or []:
        if case.get("status") not in ("fail", "error"):
            continue
        head = f"{case.get('status').upper()} {case.get('id')}"
        if case.get("file"):
            head += f"（{case['file']}）"
        msg = str(case.get("message") or "").strip()
        tail = "\n".join("    " + ln for ln in msg.splitlines()[-12:])
        lines.append(head + ("\n" + tail if tail else ""))
        if len(lines) >= limit:
            break
    return lines


def effective_plan_state(plan: dict) -> tuple[bool, bool]:
    """S2 的 (noop, risk_none) 判定，忽略「本机根本没装技能副本」这一项。

    ``.workbuddy/`` 与 ``governance/ASSET_MANIFEST.json`` 是被 .gitignore 的本机运行时副本，
    不属于提交状态：干净 clone 里 upgrade plan 必然多出一条 M7-asset-install（全部缺失）。
    只有「唯一待办就是 M7、且一个副本都没装（无漂移、全缺失）」才视为已同代；
    装了一半、被改过、或还有别的迁移，仍如实判不同代。
    """
    noop = plan.get("noop") is True
    risk_none = plan.get("risk") == "none"
    if noop and risk_none:
        return True, True
    migrations = [m.get("id") for m in plan.get("migrations") or []]
    inst = plan.get("installed") or {}
    nothing_installed = (
        migrations == ["M7-asset-install"]
        and not inst.get("drifted")
        and bool(inst.get("file_count"))
        and len(inst.get("missing") or []) == inst.get("file_count")
        and not (plan.get("blocks") or []))
    if nothing_installed:
        return True, True
    return noop, risk_none


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.no_downstream:
        args.downstream = ""
    target = Path(args.target).expanduser()
    if not target.is_dir():
        print(f"[FAIL] 目标目录不存在：{target}", file=sys.stderr)
        return EXIT_USAGE
    if not (target / ".git").exists():
        print(f"[FAIL] 目标不是 git 仓：{target}", file=sys.stderr)
        return EXIT_USAGE
    # 全链重算依赖方法仓自己的脚本与测试体系；下游项目没有这些，逐阶段跑只会刷一屏 N/A。
    if (target / "governance" / "build_capability_model.py").is_file() \
            and not (target / "scripts" / "run_tests.py").is_file() \
            and not (target / "scripts" / "rebuild_all.py").is_file():
        # 入口被单独拷走、或用 `python3 -I`／PYTHONSAFEPATH 运行时，脚本目录不在 sys.path 里：先补上；
        # 仍导入不了 _cmdline 就退回到不带命令行的说明——无论如何都要印出 [FAIL]，不抛 traceback。
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        try:
            from _cmdline import method_cmd
            how = "         " + method_cmd("ledger_finish", "--root", target, "--approved-by", "<人>")
        except ImportError:
            how = ("         方法仓的 scripts/ledger_finish.py（参数 --root <项目> --approved-by <人>；"
                   "本入口旁边找不到 _cmdline.py，无法印出完整路径）")
        print(f"[FAIL] rebuild_all 只适用方法仓（目标 {target} 没有方法仓的 scripts/）。\n"
              "       下游项目请用一键收口：\n" + how, file=sys.stderr)
        return EXIT_USAGE
    args.target = str(target.resolve())
    # 并行开关只属于本入口所在的仓；别的目标的测试集未声明可并行。
    if target.resolve() != Path(__file__).resolve().parents[1]:
        os.environ.pop("LEDGER_TEST_JOBS", None)
    if args.check and args.dry_run:
        print("[FAIL] --check 与 --dry-run 互斥", file=sys.stderr)
        return EXIT_USAGE
    if args.max_retries < 0:
        print("[FAIL] --max-retries 不可为负", file=sys.stderr)
        return EXIT_USAGE

    runner = RebuildAll(args)
    return runner.run()


if __name__ == "__main__":
    sys.exit(main())
