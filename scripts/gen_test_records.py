#!/usr/bin/env python3
"""L4 测试记录生成器：从真实测试报告派生 docs/test_records/<CAP>_TEST_RECORD.md。

第一性原理
----------
L4 的判定规则是「docs/test_records/ 有测试记录」。这条规则**不检查记录是不是真的**——
手写一份三行 Markdown 就能永久撑住一个 L4，等级于是空壳，还会随时间越来越空。

本脚本把 L4 证据换成机器生成、可复算、不形式主义的东西：

1. 记录内容只来自 ``governance/test_report.json``（真实运行结果：逐例状态 +
   源码摘要绑定）。**不手写任何用例名**——用例名一律从报告里取。
2. 每个 cap 的 ``cases`` 只取该 cap 声明的 ``tests`` 文件里**状态为 pass** 的真实用例；
   声明了但报告里没有通过用例的文件，显式列进「声明未覆盖」，不假装覆盖。
3. 记录带 ``source_digest``（报告 ``evidence_binding.source_digest``，源码内容的摘要），
   这是**主绑定锚点**：它证明「这些用例在当前源码上跑过」。报告带新时间戳重跑但
   源码未变时，摘要不变，记录继续有效；``source_sha256``（报告文件字节摘要）保留
   为兼容字段与字节留痕，不再是主锚点。
4. ``generated_at`` 取**证据报告的生成时刻**（``time_basis: evidence_report``）：
   派生记录不自带墙钟时间，因此同一份报告重跑生成器得到逐字节相同的结果（幂等）；
   报告一旦更新，记录随证据一起刷新，不会出现「时间戳漂移但内容没变」的假 diff。
   这不是谎报时间——它声明的是「本记录对应哪一刻的证据」，而不是「谁在几点写的」。

用法
----
    python3 scripts/gen_test_records.py                    # 生成/刷新 docs/test_records/*.md
    python3 scripts/gen_test_records.py --check            # 只核对漂移，不写盘（有漂移 exit 1）
    python3 scripts/gen_test_records.py --update-registry  # 同步 registry 的 test_records 声明
    python3 scripts/gen_test_records.py --json             # 机器可读汇总

``--registry`` / ``--report`` 接受相对项目根或绝对路径两种形态（绝对路径会先
resolve，与 ``--root`` 的 symlink 口径对齐）。

**正确的使用顺序：生成 → ``--update-registry`` → ``--check``**。
``--check`` 同时核对「记录内容」与「registry 声明」，而 ``--check`` 分支**不写
registry**（只读核对），所以声明要单独用 ``--update-registry`` 同步；否则
``--check`` 会报「声明应为 [...]，实为（未声明）」——这不是缺陷，声明缺失本身
就该被点名。

纪律
----
1. 零第三方依赖（只用标准库）；
2. **不放宽 L4 判定规则**：本脚本只补真实证据 + 补声明，判定逻辑一字不改；
3. 不臆造证据：该能力声明的测试在报告里没有全部通过 → 该能力不出记录
   （并明确报出来）；
4. 生成与核对是同一个纯函数（报告字节 + registry 声明 → 记录正文），
   所以「重跑 diff 为空」是可复算的幂等证明，而不是口头承诺。

派生闸门：全局 overall → 能力粒度（v2.x 死锁修复）
--------------------------------------------------
**旧闸门（错）**：``load_report()`` 看到 ``overall != "pass"`` 就整体拒绝派生。
**新闸门（对）**：全局 ``overall`` 只作留痕，派生闸门下沉到**能力粒度**——
某个 cap 声明的 ``tests`` 在报告里**全部存在且 status=pass** 才派生它的记录。

为什么旧闸门是死锁（2026-11-28 实测）
    源码变了（新增测试文件） → 旧 L4 记录的 ``source_digest`` 与新报告失配
    → 第 32 条护栏 ``test_record_evidence_valid`` FAIL
    → 该护栏被 ``tests/meta/test_spec_gate.py`` 间接调用（真的跑 verify_ledger
      做行为负向证明） → 报告 ``overall='fail'``
    → ``gen_test_records.py`` 守卫拒绝派生 → **记录永远更新不了**
    → 回到第一步。整体永远 fail，证据永远刷新不了。

新闸门是**更严格**而不是放宽：
    - 别的能力/别的模块红 → 不再阻塞本能力的证据派生；
    - 但本能力自己的测试红 → 该能力**一个记录都不出**（fail-closed），
      且被跳过的能力会在汇总里点名「跳过 X：其声明的测试 N 个未通过」；
    - 报告里完全没有该能力声明的测试文件 → 同样跳过（fail-closed）。

被跳过的能力**不删旧记录、不撤 registry 声明**：跳过只表示「这次不刷新」，
删掉会让证据凭空消失（旧记录还在盘上却没人认领）。旧记录摘要失配会被
第 32 条护栏判 fail —— 那正是应该被看见的失败，不是被藏起来的失败。

文件命名与「声明优先」
----------------------
记录文件名是 ``<CAP_CODE>_TEST_RECORD.md``（含点号），与能力码一一对应。
**这不是 hints 风格**：生成器走的是 registry ``caps[].test_records`` **声明优先**
路径——生成器从 registry 读声明，从不靠文件名关键词去猜某份记录属于哪个能力点。

主仓 17 个 cap 的 ``hints`` 计数为 0（hints 只在 demo 等小仓里用于演示关键词回退），
所以主仓根本没有 hints 可匹配；文件名带能力码是为了让「记录 ↔ 能力」一一对应、
让审阅者一眼看出归属，**不要**改回 ``<HINT>_TEST_RECORD.md``：那会误导后来者
以为主仓靠 hints 匹配，而实际走的是显式声明。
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
import contextlib
import hashlib
import json
import re
import sys
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "templates"))
# 编码契约只有一份：registry_codec 是唯一 codec（见 governance/registry_codec.py 头注）。
from registry_codec import cap_code as codec_cap_code  # noqa: E402
from registry_codec import normalize_projects  # noqa: E402
from registry_codec import (drift_message, is_default_registry,  # noqa: E402
                            managed_by_blueprint, registry_drift, registry_guarded)
# 用例归属判据只实现一次（evidence_strength），本脚本复用而不另写第二套。
# 共享测试档（多个能力声明同一测试文件）时按归属拆分 cases，避免每份记录
# 都列全部用例 → 证据集合逐字相同 → 证据强度 S1/S3 全红。
from evidence_strength import assign_owner, impl_tags_of  # noqa: E402
from evidence_strength import short_name  # noqa: E402

class UserError(Exception):
    """使用者会碰到的错误：给可读信息与下一步，不丢 traceback。"""


RECORD_SCHEMA = "ledger-test-record/1"
REPORT_SCHEMA = "ledger-test-report/1"
RECORD_SUFFIX = "_TEST_RECORD.md"
HKT = timezone(timedelta(hours=8), "HKT")
# 报告时间戳格式（见 scripts/run_tests.py）："YYYY-MM-DD HH:MM HKT"
REPORT_TIME_FORMATS = ("%Y-%m-%d %H:%M HKT", "%Y-%m-%d %H:%M:%S HKT")


# --------------------------------------------------------------- 证据读取

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def parse_report_time(raw: str) -> datetime:
    """把报告的 generated_at 解析成带时区的 datetime；无法解析即 fail-closed。"""
    text = str(raw or "").strip()
    if not text:
        raise ValueError("报告缺 generated_at，无法给记录打时间戳")
    for fmt in REPORT_TIME_FORMATS:
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=HKT)
        except ValueError:
            continue
    try:  # 已经是 ISO 8601（含偏移）就直接用
        parsed = datetime.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"无法解析报告 generated_at：{text!r}") from exc
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=HKT)


def load_report(path: Path) -> tuple[dict, str]:
    """读测试报告与其文件摘要。返回 (报告, 报告文件 sha256)。

    **不再**用全局 ``overall`` 做硬闸门：``overall`` 反映的是「整个仓的测试
    是否全绿」，而 L4 证据只依赖**该能力自己声明的那几个测试**。用全局闸门
    会形成死锁闭环（别的模块红 → 整体 fail → 记录派生不了 → 旧记录失配 →
    护栏红 → 更容易整体 fail → 永远 fail）。闸门下沉到能力粒度，见
    ``_cap_tests_pass``；本函数只负责「报告可读 + schema 合法」。
    """
    if not path.is_file():
        raise UserError(
            f"测试报告不存在：{path}；先在项目根跑 "
            "python3 governance/run_tests.py --dir tests --out governance/test_report.json"
            "（源码目录用 --source-dir 指定），再重跑本命令")
    raw = path.read_bytes()
    try:
        report = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise UserError(
            f"测试报告 {path.name} 不是合法 JSON（{exc}）；重跑 run_tests.py 重新生成") from exc
    if not isinstance(report, dict) or report.get("schema") != REPORT_SCHEMA:
        got = report.get("schema") if isinstance(report, dict) else type(report).__name__
        raise UserError(f"测试报告 schema 不是 {REPORT_SCHEMA}：{got!r}；重跑 run_tests.py")
    return report, sha256_bytes(raw)


def report_warnings(report: dict) -> list[str]:
    """报告级警告（只留痕，不阻断派生）。"""
    overall = str(report.get("overall") or "")
    if overall == "pass":
        return []
    return [f"测试报告整体未通过（overall={overall!r}）：全局 overall 只作留痕，"
            "派生闸门已下沉到能力粒度——只有该能力声明的测试全部通过的 cap "
            "才派生证据，失败的 cap 会被逐个点名跳过"]


def report_source_digest(report: dict) -> str | None:
    """从报告取源码内容摘要；旧报告没有 evidence_binding 时返回 None。

    摘要口径由 ``scripts/run_tests.py`` 定义：逐档 ``path:sha256\\n`` 拼接后取
    sha256（截 16 位），不含 generated_at 等输出元数据。这里是读取既有锚点，
    不另算一套摘要，避免产出端与测试运行器漂移。
    """
    binding = report.get("evidence_binding") if isinstance(report, dict) else None
    if not isinstance(binding, dict):
        return None
    value = str(binding.get("source_digest") or "").strip()
    return value or None


def group_cases_by_file(report: dict) -> dict[str, list[dict]]:
    """按测试文件归集报告里的**全部**用例（不分状态），按报告原序。"""
    out: dict[str, list[dict]] = {}
    for case in report.get("cases") or []:
        if not isinstance(case, dict):
            continue
        path = str(case.get("file") or "")
        if not path:
            continue
        out.setdefault(path, []).append(case)
    return out


def passed_cases_by_file(report: dict) -> dict[str, list[str]]:
    """按测试文件归集**状态为 pass** 的真实用例名（按报告原序，稳定可复算）。"""
    out: dict[str, list[str]] = {}
    for path, cases in group_cases_by_file(report).items():
        ids = [str(case.get("id") or "") for case in cases
               if str(case.get("status")) == "pass" and str(case.get("id") or "")]
        if ids:
            out[path] = ids
    return out


def case_counts_by_file(report: dict) -> dict[str, dict[str, int]]:
    """按测试文件统计各状态用例数（用于覆盖明细表）。"""
    out: dict[str, dict[str, int]] = {}
    for path, cases in group_cases_by_file(report).items():
        passed = sum(1 for case in cases if str(case.get("status")) == "pass")
        out[path] = {"total": len(cases), "pass": passed,
                     "not_pass": len(cases) - passed}
    return out


def _cap_tests_pass(cap: dict, report: dict) -> tuple[bool, list[str]]:
    """该能力声明的测试在报告里是否**全部存在且 status=pass**（fail-closed）。

    返回 ``(是否可派生, 原因列表)``。原因列表非空即**只跳过这一个能力**：
    别的能力/别的模块红不该阻塞本能力的证据派生；但本能力自己的测试红，
    就一个记录都不出。

    判定口径（逐条 fail-closed）：
      - 声明的测试文件在报告里**一个用例都没有** → 不可派生；
      - 声明的测试文件里有任何一个用例 status != pass → 不可派生；
      - 全部存在且 status == pass → 可派生。
    """
    cases_by_file = group_cases_by_file(report)
    details: list[str] = []
    not_pass = 0
    for path in cap["tests"]:
        cases = cases_by_file.get(path) or []
        if not cases:
            details.append(f"{path}：报告中无该文件的用例")
            continue
        bad = [case for case in cases if str(case.get("status")) != "pass"]
        if bad:
            not_pass += len(bad)
            ids = ", ".join(str(case.get("id") or "?") for case in bad[:5])
            more = "…" if len(bad) > 5 else ""
            details.append(f"{path}：{len(bad)} 个用例未通过（{ids}{more}）")
    if not details:
        return True, []
    if not_pass:
        head = f"其声明的测试有 {not_pass} 个未通过，不出记录"
    else:
        head = "声明的测试文件在报告里没有任何用例，不出记录（不臆造证据）"
    return False, [head] + details


# --------------------------------------------------------------- registry 展开

def iter_registry_caps(registry: dict) -> list[dict]:
    """按 registry 顺序展开能力点（含 code / tests / test_records 原始声明）。

    编码只用 registry_codec.cap_code——不写第二套 codec，避免迁移期身份漂移。
    """
    caps: list[dict] = []
    for project in normalize_projects(registry):
        for module in project.get("modules") or []:
            mcode = str(module.get("code", "CORE") or "CORE").strip().upper()
            for index, cap in enumerate(module.get("caps") or [], 1):
                if not isinstance(cap, dict):
                    continue
                domain = str(cap.get("domain", "ITEM") or "ITEM").strip().upper()
                code = codec_cap_code(project["code"], mcode, domain, index,
                                     cap.get("code"))
                caps.append({
                    "code": code,
                    "name": str(cap.get("name") or domain.title()),
                    "domain": domain,
                    "project_code": project["code"],
                    "project_root": project["root"],
                    "test_record_dir": project.get("test_record_dir", "docs/test_records"),
                    "tests": [str(t) for t in (cap.get("tests") or [])],
                    "declared_records": [str(t) for t in (cap.get("test_records") or [])],
                    # impl 供共享测试档归属用（doc_XX 专属标签）；与 code 同源于
                    # 同一条 registry cap，避免另起一套显式 code 映射导致错位。
                    "impl": [str(x) for x in (cap.get("impl") or [])],
                })
    return caps


def canonical_test_record_path(test_record_dir: str, code: str) -> str:
    """生成器唯一认可的记录路径：<test_record_dir>/<CAP_CODE>_TEST_RECORD.md。"""
    return f"{str(test_record_dir or 'docs/test_records').strip('/')}/{code}{RECORD_SUFFIX}"


def canonicalize_registry_records(root: Path, registry: dict) -> tuple[dict, list[dict]]:
    """B2：把旧手写 test_records 声明识别为生成器路径的别名。

    只收敛「新路径文件已存在」的声明——生成器已经产出了权威记录，旧声明
    只是没跟上；否则不动，避免把声明指向一个尚不存在的路径来掩盖缺口。
    返回 (归一后的 registry, 逐 cap 变更表)，变更表与 registry cap 顺序同宽，
    供 upgrade.py 做外科式文本迁移。
    """
    projects = normalize_projects(registry)
    changes: list[dict] = []
    for project in projects:
        for module in project.get("modules") or []:
            mcode = str(module.get("code", "CORE") or "CORE").strip().upper()
            for index, cap in enumerate(module.get("caps") or [], 1):
                if not isinstance(cap, dict):
                    changes.append({"cap_code": "", "changed": False,
                                    "from_paths": [], "to_paths": []})
                    continue
                domain = str(cap.get("domain", "ITEM") or "ITEM").strip().upper()
                code = codec_cap_code(project["code"], mcode, domain, index,
                                      cap.get("code"))
                canonical = canonical_test_record_path(
                    project.get("test_record_dir", "docs/test_records"), code)
                base = root / str(project.get("root") or ".")
                old = [str(x) for x in (cap.get("test_records") or [])]
                new: list[str] = []
                for raw in old:
                    if (raw != canonical and (base / canonical).is_file()
                            and (base / raw).is_file()):
                        new.append(canonical)
                    else:
                        new.append(raw)
                cap["test_records"] = new
                changes.append({"cap_code": code, "changed": old != new,
                                "from_paths": old, "to_paths": new})
    out = deepcopy(registry) if isinstance(registry, dict) else {}
    out["schema"] = "registry/2"
    out["projects"] = projects
    out.pop("project", None)
    out.pop("modules", None)
    return out, changes


# --------------------------------------------------------------- 记录渲染

def shared_file_case_owners(registry: dict, cases_by_file: dict[str, list[str]],
                            gen_caps: list[dict] | None = None,
                            ) -> dict[str, dict[str, list[str]]]:
    """共享测试档的用例归属表：{测试文件: {cap_code: [该 cap 的用例]}}。

    只对「被 2 个及以上能力声明」的测试文件生效；独占文件返回空表，调用方
    维持原来的「文件里全部 pass 用例」语义（ledger 22 个能力都是独占，零影响）。

    能力身份一律用 gen 的 ``iter_registry_caps`` 口径（``codec_cap_code``），
    不借 evidence_strength 的 cap 推导——两条 codec 在「显式 code」的能力上
    可能不同，混用会把独占文件误判成共享（已踩：UPGRADE/ANALYTICS/D3）。
    impl 专属标签仍从 registry 原始 cap 取，归属算法复用 assign_owner。
    """
    caps = gen_caps if gen_caps is not None else iter_registry_caps(registry)
    declared: dict[str, set[str]] = {}
    for c in caps:
        for path in c["tests"]:
            declared.setdefault(path, set()).add(c["code"])
    if not any(len(codes) >= 2 for codes in declared.values()):
        return {}                      # 无共享测试档：零开销、零语义变化
    # 只拆「整个项目都以共享测试档声明」的结构（如 julia：31 能力共享 1 档）。
    # 部分共享（ledger：22 能力中仅 3 档被 2 个能力共享，其余独占）保持原口径：
    # 其证据集合已由独占档保证独特，拆分反而改变已验证的记录内容。
    shared_codes = {code for codes in declared.values() if len(codes) >= 2
                    for code in codes}
    if shared_codes != {c["code"] for c in caps}:
        return {}
    # impl 与 code 同源于 iter_registry_caps 的每条 cap，按同一条记录取；
    # 不另建「显式 code → impl」映射（很多项目 cap 无显式 code，靠 codec 生成）。
    tags = impl_tags_of(caps)
    markers = {c["code"]: str(c.get("domain") or "").strip().lower() for c in caps}
    out: dict[str, dict[str, list[str]]] = {}
    for path, codes in declared.items():
        if len(codes) < 2:
            continue
        buckets: dict[str, list[str]] = {code: [] for code in codes}
        for cid in cases_by_file.get(path, []):
            owner = assign_owner(short_name(cid), markers, tags)
            if owner in buckets:
                buckets[owner].append(cid)
        out[path] = {code: ids for code, ids in buckets.items() if ids}
    return out


def render_record(cap: dict, cases_by_file: dict[str, list[str]],
                  counts_by_file: dict[str, dict[str, int]],
                  report_meta: dict, report_rel: str,
                  cases_override: list[str] | None = None) -> str:
    """把一个能力点的真实通过用例渲染成机器可解析的测试记录。

    字段口径（护栏按此解析）：
      source_digest   evidence_binding.source_digest —— 源码内容摘要，主绑定锚点；
                      旧报告无该字段时不写，护栏回退 source_sha256
      source_sha256   报告文件字节的 sha256 —— 兼容字段/字节留痕，不再是主锚点
      generated_at    ISO 8601；取自报告生成时刻（time_basis: evidence_report）
      cases           真实通过用例名（JSON 数组，逐字取自报告）
      覆盖             该 cap 声明的测试文件（JSON 数组）
      结果             真实通过用例数 + "passed"
    """
    covered = list(cap["tests"])
    cases: list[str] = list(cases_override) if cases_override is not None else []
    if cases_override is None:
        for path in covered:
            cases.extend(cases_by_file.get(path, []))
    uncovered = [p for p in covered if not cases_by_file.get(p)]

    lines: list[str] = []
    lines.append(f"# {cap['name']} 测试记录")
    lines.append("")
    lines.append(f"- schema: {RECORD_SCHEMA}")
    lines.append(f"- cap_code: {cap['code']}")
    lines.append(f"- cap_name: {cap['name']}")
    lines.append(f"- source_report: {report_rel}")
    if report_meta.get("source_digest"):
        lines.append(f"- source_digest: {report_meta['source_digest']}")
    lines.append(f"- source_sha256: {report_meta['sha256']}")
    lines.append(f"- report_generated_at: {report_meta['generated_at_raw']}")
    lines.append(f"- generated_at: {report_meta['generated_at']}")
    lines.append("- time_basis: evidence_report")
    lines.append(f"- 覆盖: {json.dumps(covered, ensure_ascii=False)}")
    lines.append(f"- 声明未覆盖: {json.dumps(uncovered, ensure_ascii=False)}")
    lines.append(f"- 结果: {len(cases)} passed")
    lines.append(f"- cases: {json.dumps(cases, ensure_ascii=False)}")
    lines.append("")
    lines.append("## 覆盖明细")
    lines.append("")
    lines.append("| 测试文件 | 用例数 | 通过 | 未通过 |")
    lines.append("| --- | --- | --- | --- |")
    for path in covered:
        stat = counts_by_file.get(path, {"total": 0, "pass": 0, "not_pass": 0})
        lines.append(f"| {path} | {stat['total']} | {stat['pass']} | {stat['not_pass']} |")
    lines.append("")
    lines.append("## 复算说明")
    lines.append("")
    lines.append("本文件由 `scripts/gen_test_records.py` 从 "
                 f"`{report_rel}` 派生，**不要手改**。")
    lines.append("")
    lines.append("- `source_digest` 取证据报告的 `evidence_binding.source_digest`（逐档源码"
                 "摘要再摘要），是**主绑定锚点**：它证明这些用例在当前源码上跑过。"
                 "报告重跑但源码不变时摘要不变，本记录仍然有效；源码变了则该对账失败，"
                 "证据必须重跑；")
    lines.append("- `source_sha256` 只是证据报告的字节摘要，作为兼容字段与字节留痕；"
                 "报告时间戳变化会让它变动，但它不再是记录有效性的判据；")
    lines.append("- `generated_at` / `report_generated_at` 取派生时的证据报告时刻"
                 "（`time_basis: evidence_report`）：派生记录不自带墙钟时间，"
                 "因此同一份报告重跑生成器得到逐字节相同的结果；")
    lines.append("- `cases` 只含该能力声明的测试文件里**状态为 pass** 的真实用例，"
                 "用例名逐字取自报告；")
    lines.append("- 源码变化后重跑测试与生成器即刷新本记录；`--check` 会在记录与证据"
                 "不一致时 exit 1。旧报告没有 `source_digest` 时本字段不写，"
                 "护栏回退到 `source_sha256` 对账。")
    lines.append("")
    lines.append("复核命令：")
    lines.append("")
    lines.append("    python3 scripts/gen_test_records.py --check")
    lines.append("")
    return "\n".join(lines)


# --------------------------------------------------------------- registry 声明同步

_KEY_RE = re.compile(r'^(\s*)"(tests|test_records)"\s*:\s*')


def _array_span(lines: list[str], key_line: int) -> tuple[int, int]:
    """返回数组值跨越的行区间 [start, end]（含）。"""
    start = key_line
    text = lines[key_line]
    depth = text.count("[") - text.count("]")
    end = key_line
    while depth > 0 and end + 1 < len(lines):
        end += 1
        depth += lines[end].count("[") - lines[end].count("]")
    return start, end


def _cap_line_span(lines: list[str], start: int) -> int:
    """从 start 行起找到该 cap 对象的结束行（"      }" 或 "      },"）。"""
    depth = 0
    for idx in range(start, len(lines)):
        depth += lines[idx].count("{") - lines[idx].count("}")
        if depth <= 0:
            return idx
    raise ValueError("registry 结构异常：找不到 cap 对象结尾")


def _find_cap_spans(text: str) -> list[tuple[int, int]]:
    """定位每个 cap 对象在文本中的行区间（按出现顺序）。"""
    lines = text.splitlines()
    spans: list[tuple[int, int]] = []
    for idx, line in enumerate(lines):
        if not re.match(r'^\s*"domain"\s*:', line):
            continue
        start = idx
        while start >= 0 and lines[start].strip() != "{":
            start -= 1
        if start < 0:
            raise ValueError("registry 结构异常：domain 行找不到所属对象")
        spans.append((start, _cap_line_span(lines, start)))
    return spans


def _raw_registry_caps(registry: dict) -> list[dict]:
    """按 registry 顺序取原始 cap 对象（与 iter_registry_caps 同序，可原地改）。"""
    if isinstance(registry.get("projects"), list):
        holders = [p for p in registry["projects"] if isinstance(p, dict)]
    else:
        holders = [registry]
    caps: list[dict] = []
    for holder in holders:
        for module in holder.get("modules") or []:
            if not isinstance(module, dict):
                continue
            caps.extend(c for c in module.get("caps") or [] if isinstance(c, dict))
    return caps


def _set_test_records(cap: dict, paths: list[str]) -> dict:
    """返回写入 test_records 后的新 cap（键序：紧跟在 tests 之后）。"""
    out: dict = {}
    placed = False
    for key, value in cap.items():
        if key == "test_records":
            continue
        out[key] = value
        if key == "tests" and paths:
            out["test_records"] = list(paths)
            placed = True
    if paths and not placed:
        out["test_records"] = list(paths)
    return out


def update_registry_text(text: str, wanted: dict[str, list[str]]) -> tuple[str, list[str]]:
    """把 test_records 声明写进 registry 文本。

    **以 JSON 解析为准**，不依赖排版：先解析出 cap 清单与数量，再改。
    原文是常见的展开排版时仍做外科式替换（diff 最小）；一旦外科式结果与 JSON
    期望不一致（压缩成一行、自定义缩进等），整体按 indent=2 重写——结果总是正确的。

    wanted: {cap_code: [声明路径, ...]}；顺序需与 registry 中 cap 的顺序一致。
    返回 (新文本, 变更说明列表)。失败抛 ValueError（信息可直接给用户看）。
    """
    try:
        registry = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(
            f"registry.json 不是合法 JSON（第 {exc.lineno} 行第 {exc.colno} 列：{exc.msg}）；"
            "请先修好文件，再重跑 --update-registry") from exc
    if not isinstance(registry, dict):
        raise ValueError("registry.json 顶层必须是 JSON 对象")
    caps = _raw_registry_caps(registry)
    if len(caps) != len(wanted):
        raise ValueError(
            f"registry 中 cap 数量（{len(caps)}）与待同步数量（{len(wanted)}）不一致；"
            "请确认 governance/registry.json 与测试报告属于同一个项目")

    notes: list[str] = []
    expected = json.loads(text)
    for cap, (code, paths) in zip(_raw_registry_caps(expected), wanted.items()):
        before = cap.get("test_records") or []
        new = _set_test_records(cap, paths)
        cap.clear()
        cap.update(new)
        if not paths:
            notes.append(f"{code}: " + ("撤销 test_records 声明" if before
                                        else "无 test_records 声明（保持原样）"))
        else:
            notes.append(f"{code}: 更新 test_records 声明")

    # 先试外科式（只在原文本是逐行展开排版时有意义），用 JSON 等价性自证。
    try:
        surgical = _surgical_update(text, wanted)
        if json.loads(surgical) == expected:
            return surgical, notes
    except (ValueError, json.JSONDecodeError):
        pass
    if registry == expected:
        return text, notes
    return json.dumps(expected, ensure_ascii=False, indent=2) + "\n", notes


def _surgical_update(text: str, wanted: dict[str, list[str]]) -> str:
    """旧的逐行外科式替换；仅在原文是展开排版时可用，调用方负责用 JSON 自证。"""
    lines = text.splitlines()
    spans = _find_cap_spans(text)
    if len(spans) != len(wanted):
        raise ValueError("排版不适合外科式替换")
    out: list[str] = []
    cursor = 0
    for (start, end), (code, paths) in zip(spans, wanted.items()):
        out.extend(lines[cursor:start])
        new_block, _note = _patch_cap_block(lines[start:end + 1], paths, code)
        out.extend(new_block)
        cursor = end + 1
    out.extend(lines[cursor:])
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def _patch_cap_block(block: list[str], paths: list[str], code: str) -> tuple[list[str], str]:
    """在单个 cap 块内写入/更新 test_records 声明。paths 为空 = 撤销声明。"""
    value = json.dumps(paths, ensure_ascii=False)
    existing = None
    for idx, line in enumerate(block):
        m = _KEY_RE.match(line)
        if m and m.group(2) == "test_records":
            existing = idx
            break
    if existing is not None:
        start, end = _array_span(block, existing)
        indent = _KEY_RE.match(block[existing]).group(1)
        if not paths:
            # 撤销声明：把该行整行删掉，并把上一行的尾逗号去掉
            head = block[:start]
            if head:
                last = head[-1].rstrip()
                if last.endswith(","):
                    head[-1] = last[:-1]
            new_block = head + block[end + 1:]
            return new_block, f"{code}: 撤销 test_records 声明"
        # v2.44.0 修復：原多行陣列的收尾行若帶逗號（後面還有其他鍵），
        # 改成單行時必須保留該逗號，否則會寫出
        #   "test_records": [...] "\n"code": ...  ← 缺逗號、JSON 失效。
        # v2.42.0／v2.43.0 各復現一次（type=registry-migration 的開關才會踩到）。
        comma = "," if block[end].rstrip().endswith(",") else ""
        new_block = (block[:start]
                     + [f'{indent}"test_records": {value}{comma}']
                     + block[end + 1:])
        return new_block, f"{code}: 更新 test_records 声明"
    if not paths:
        return block, f"{code}: 无 test_records 声明（保持原样）"
    # 没有则插在 tests 之后（tests 永远是已有声明里的最后一个键，插在它后面最贴近语义）
    tests_idx = None
    for idx, line in enumerate(block):
        m = _KEY_RE.match(line)
        if m and m.group(2) == "tests":
            tests_idx = idx
            break
    if tests_idx is None:
        raise ValueError(f"{code}: cap 块里没有 tests 键，无法定位插入点")
    _, t_end = _array_span(block, tests_idx)
    indent = _KEY_RE.match(block[tests_idx]).group(1)
    tail = block[t_end]
    if not tail.rstrip().endswith(","):
        block = block[:t_end] + [tail.rstrip() + ","] + block[t_end + 1:]
    insert_at = t_end + 1
    # 插入行後面若還有鍵（不是物件收尾的 "}"），插入行自己也要帶逗號。
    comma = "," if insert_at < len(block) - 1 else ""
    new_block = (block[:insert_at]
                 + [f'{indent}"test_records": {value}{comma}']
                 + block[insert_at:])
    return new_block, f"{code}: 新增 test_records 声明"


# --------------------------------------------------------------- 主流程

def build_plan(root: Path, registry_path: Path | dict, report_path: Path) -> dict:
    """算出「应该有哪些记录、每个记录长什么样」。纯函数，不写盘。

    ``registry_path`` 也可以直接给 registry 内容（export-registry 用）。
    """
    registry = (registry_path if isinstance(registry_path, dict)
                else json.loads(registry_path.read_text(encoding="utf-8")))
    # B2：旧手写声明与生成器路径是同一份记录的别名；先把声明归一，再做
    # 「wanted vs declared」对账，避免把已迁移的记录误报成漂移。
    registry, _alias_changes = canonicalize_registry_records(root, registry)
    report, report_sha = load_report(report_path)
    try:
        report_rel = report_path.relative_to(root).as_posix()
    except ValueError:  # 报告在项目根之外：只给文件名，绝不写机器绝对路径
        report_rel = report_path.name
    generated = parse_report_time(report.get("generated_at", ""))
    report_meta = {
        "sha256": report_sha,
        "source_digest": report_source_digest(report),
        "generated_at": generated.isoformat(),
        "generated_at_raw": str(report.get("generated_at")),
        "overall": str(report.get("overall") or ""),
    }
    cases_by_file = passed_cases_by_file(report)
    counts_by_file = case_counts_by_file(report)
    caps = iter_registry_caps(registry)
    shared = shared_file_case_owners(registry, cases_by_file, caps)

    plan: list[dict] = []
    skipped: list[dict] = []
    for cap in caps:
        proj_root = (root / cap["project_root"]).resolve()
        rel_path = Path(cap["test_record_dir"]) / f"{cap['code']}{RECORD_SUFFIX}"
        abs_path = proj_root / rel_path
        entry = {
            "code": cap["code"],
            "name": cap["name"],
            "path": abs_path,
            "rel_path": rel_path.as_posix(),
            "declared_records": cap["declared_records"],
        }
        if not cap["tests"]:
            entry["has_record"] = False
            entry["cases"] = []
            skipped.append({"code": cap["code"], "name": cap["name"],
                            "reason": "未声明 tests（缺的是 L1/L2 证据，不是测试记录）",
                            "details": ["未声明 tests"],
                            "keeps_old_record": bool(cap["declared_records"])})
            plan.append(entry)
            continue
        # 能力粒度闸门（fail-closed）：该能力声明的测试必须在报告里全部 pass。
        # 不通过 → 只跳过这**一个**能力，其他能力照常派生。
        ok, reasons = _cap_tests_pass(cap, report)
        if not ok:
            entry["has_record"] = False
            entry["cases"] = []
            entry["skip_reasons"] = reasons
            skipped.append({"code": cap["code"], "name": cap["name"],
                            "reason": "；".join(reasons),
                            "details": reasons,
                            "keeps_old_record": bool(cap["declared_records"])})
            plan.append(entry)
            continue
        cases = []
        shared_cases: list[str] = []
        has_shared = False
        for path in cap["tests"]:
            if path in shared:
                has_shared = True
                shared_cases.extend(shared[path].get(cap["code"], []))
            else:
                cases.extend(cases_by_file.get(path, []))
        # 共享测试档且本能力分不到任何用例 → 不臆造证据：不出记录、明确跳过。
        # 这是 fail-closed：宁可点名缺口，也不把别人的用例塞进本能力凑数。
        if has_shared and not shared_cases:
            entry["has_record"] = False
            entry["cases"] = []
            entry["skip_reasons"] = ["共享测试档中无归属到本能力的通过用例"]
            skipped.append({"code": cap["code"], "name": cap["name"],
                            "reason": entry["skip_reasons"][0],
                            "details": entry["skip_reasons"],
                            "keeps_old_record": bool(cap["declared_records"])})
            plan.append(entry)
            continue
        cases = cases + shared_cases
        entry["has_record"] = True
        entry["cases"] = cases
        entry["content"] = render_record(cap, cases_by_file, counts_by_file,
                                         report_meta, report_rel,
                                         cases_override=cases if has_shared else None)
        plan.append(entry)
    return {"plan": plan, "skipped": skipped,
            "report_meta": report_meta, "report_rel": report_rel,
            "warnings": report_warnings(report)}


def registry_declarations(plan: list[dict]) -> dict[str, list[str]]:
    """每个 cap 的 test_records 声明。

    派生出记录的 cap → 声明它自己的记录路径；
    被跳过的 cap → **保留既有声明**：跳过只表示「这次不刷新」，不是「证据作废」。
    撤声明会让证据凭空消失（旧记录还在盘上却没人认领），所以跳过只跳生成。
    """
    out: dict[str, list[str]] = {}
    for item in plan:
        if item["has_record"]:
            out[item["code"]] = [item["rel_path"]]
        else:
            out[item["code"]] = list(item["declared_records"])
    return out


def _resolve_under_root(root: Path, raw: str | None, default: str) -> Path:
    """把 --root 下的输入路径解析成**已 resolve** 的绝对路径。

    为什么必须 resolve：``root`` 走 ``.resolve()`` 会解 symlink（macOS 上
    ``/var`` → ``/private/var``），而用户给的绝对路径若不 resolve，两边
    ``relative_to`` 就对不上——CI 里传绝对路径会直接抛 ValueError，
    连带把机器绝对路径写进 ``source_report`` 字段（仓库禁止绝对路径泄露）。
    """
    path = Path(raw) if raw else root / default
    if not path.is_absolute():
        path = root / path
    return path.resolve()


def _rel_or_name(path: Path, root: Path) -> str:
    """相对项目根的路径；实在不在根内就只给文件名（绝不泄露绝对路径）。"""
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.name


def run(args: argparse.Namespace) -> int:
    try:
        return _run(args)
    except UserError as exc:
        print(f"[错误] {exc}", file=sys.stderr)
        return 2
    except (ValueError, OSError, KeyError, json.JSONDecodeError) as exc:
        print(f"[错误] {type(exc).__name__}: {exc}；检查 governance/registry.json 与 "
              "governance/test_report.json 后重试", file=sys.stderr)
        return 2


def _run(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    registry_path = _resolve_under_root(root, args.registry, "governance/registry.json")
    report_path = _resolve_under_root(root, args.report, "governance/test_report.json")

    # registry 由图纸产生时，读任何东西之前先过漂移闸，免得把手改内容吸收进纪录档。
    managed = managed_by_blueprint(root)
    if registry_guarded(root):
        if not is_default_registry(root, registry_path):
            print("[错误] 这个项目的 registry 由图纸产生，不接受 --registry 指向别的档",
                  file=sys.stderr)
            return 1
        why = registry_drift(root, ignore_derived_records=True)
        if why:
            print(f"[错误] {drift_message(why)}", file=sys.stderr)
            return 1

    if managed and not args.check and not getattr(args, "locked", False):
        # 写纪录档与重新产生 registry 在同一把写入锁里。
        from ledger_decide import _acquire
        with contextlib.closing(_acquire(root)):
            args.locked = True
            return _run(args)

    if not registry_path.is_file():
        raise UserError(f"找不到 registry：{registry_path}；用 --root 指向项目根"
                        "（需要 governance/registry.json），或先跑 init_project.py")
    try:
        built = build_plan(root, registry_path, report_path)
    except json.JSONDecodeError as exc:
        raise UserError(f"registry 不是合法 JSON：{exc}；先修好 {registry_path.name}") from exc
    plan = built["plan"]
    skipped = built["skipped"]

    problems: list[str] = []
    changed: list[str] = []
    registry_notes: list[str] = []

    if args.check:
        for item in plan:
            if not item["has_record"]:
                continue
            if not item["path"].is_file():
                problems.append(f"缺记录文件：{item['rel_path']}")
                continue
            actual = item["path"].read_text(encoding="utf-8")
            if actual != item["content"]:
                problems.append(f"记录与证据不一致（需重跑生成器）：{item['rel_path']}")
        out_dirs = {item["path"].parent for item in plan if item["has_record"]}
        out_dirs |= {item["path"].parent for item in plan
                     if not item["has_record"] and item["declared_records"]}
        for out_dir in out_dirs:
            if not out_dir.is_dir():
                continue
            expected = {item["path"].name for item in plan if item["has_record"]}
            # 被跳过的 cap 保留既有声明与既有记录文件：跳过只是「这次不刷新」，
            # 不是「记录作废」。把它算成「多余」等于凭空判死一份证据。
            for item in plan:
                if not item["has_record"]:
                    expected.update(Path(p).name for p in item["declared_records"])
            for extra in sorted(out_dir.glob("*" + RECORD_SUFFIX)):
                if extra.name not in expected:
                    problems.append(f"多余记录文件（没有任何能力点声明它）：{extra.name}")
        wanted = registry_declarations(plan)
        for item in plan:
            declared = item["declared_records"]
            if declared != wanted[item["code"]]:
                problems.append(
                    f"{item['code']} 的 test_records 声明应为 {wanted[item['code']]}，"
                    f"实为 {declared or '（未声明）'}")
    else:
        for item in plan:
            if not item["has_record"]:
                continue
            item["path"].parent.mkdir(parents=True, exist_ok=True)
            old = item["path"].read_text(encoding="utf-8") if item["path"].is_file() else None
            if old == item["content"]:
                continue
            item["path"].write_text(item["content"], encoding="utf-8")
            changed.append(item["rel_path"])

    if managed and not args.check:
        # 产物不做外科式改写：纪录档写完后整份由图纸重新产生。
        import _model_export
        try:
            wrote, notes = _model_export.export(root, build_plan, report_path)
        except _model_export.Refused as exc:
            problems += exc.lines
        else:
            registry_notes += notes
            if wrote:
                changed.append(_rel_or_name(registry_path, root))
    elif args.update_registry and not managed:
        wanted = registry_declarations(plan)
        text = registry_path.read_text(encoding="utf-8")
        new_text, registry_notes = update_registry_text(text, wanted)
        if new_text != text:
            registry_path.write_text(new_text, encoding="utf-8")
            changed.append(_rel_or_name(registry_path, root))
        else:
            changed.append(f"{_rel_or_name(registry_path, root)}（已是最新）")

    records = [item for item in plan if item["has_record"]]
    summary = {
        "schema": "ledger-test-records/1",
        "mode": "check" if args.check else "generate",
        "report": built["report_rel"],
        "report_overall": built["report_meta"].get("overall"),
        "source_sha256": built["report_meta"]["sha256"],
        "source_digest": built["report_meta"].get("source_digest"),
        "generated_at": built["report_meta"]["generated_at"],
        "records": len(records),
        "changed": changed,
        "registry_notes": registry_notes,
        "warnings": built["warnings"],
        "skipped": skipped,
        "problems": problems,
        "records_detail": [
            {"code": item["code"], "path": item["rel_path"],
             "cases": len(item["cases"])} for item in records
        ],
    }

    if args.json:
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        mode = "核对" if args.check else "生成"
        print(f"{mode} {len(records)} 份 L4 测试记录 · 证据 {built['report_rel']} "
              f"· sha256 {built['report_meta']['sha256'][:16]}")
        for warning in built["warnings"]:
            print(f"  [警告] {warning}")
        if changed:
            print("  变更：")
            for path in changed:
                print(f"    - {path}")
        else:
            print("  变更：无（幂等：重跑不产生 diff）")
        for item in skipped:
            print(f"  跳过 {item['code']}：{item['reason']}")
            if item.get("keeps_old_record"):
                print("    （既有记录保留不删、不撤声明；摘要失配由第 32 条护栏判 fail）")
        for problem in problems:
            print(f"  [不一致] {problem}")

    if problems:
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=str(ROOT), help="项目根（默认本仓库根）")
    ap.add_argument("--registry", help="registry.json 路径（默认 <root>/governance/registry.json）")
    ap.add_argument("--report", help="测试报告路径（默认 <root>/governance/test_report.json）")
    ap.add_argument("--check", action="store_true",
                    help="只核对记录/声明与证据是否一致，不写盘（有漂移 exit 1）")
    ap.add_argument("--update-registry", action="store_true",
                    help="把 test_records 声明同步进 registry（外科式改写，不重排版）")
    ap.add_argument("--json", action="store_true", help="机器可读汇总")
    args = ap.parse_args(argv)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
