#!/usr/bin/env python3
"""校验账本自洽性：把「可信」从口号变成可执行的检查。

一套声称「证据驱动、单一事实源」的方法，自身必须可被验证。本脚本检查
账本的不变量（invariants）——任何一条失败都意味着账本已腐化，不能作为
决策或自动编程的依据。

检查项
------
1. entry_ids_unique：决策 id 唯一且不为空
2. encoding_format：能力编码格式正确
3. encoding_unique：能力编码唯一
4. completion_matches_level：完成度与等级一致（completion == level/5）
5. next_action_present：未达 L5 的能力都有下一步动作
6. evidence_tier_valid：证据分层取值合法（declared | verified）
7. verified_tier_traceable：verified 有 test_report_pass 依据、匹配真实单测且绑定为 bound（v2.2.0）
8. verified_tier_not_premature：低于 L3 或无单测的能力不得标 verified
9. doc_paths_exist：文档索引路径指向真实文件
10. component_paths_exist：组件树路径指向真实文件
11. decision_refs_valid：能力引用的决策 id 在账本中存在
12. supersede_chain_consistent：决策取代链双向一致
13. registry_impls_exist：registry 声明的实现路径真实存在
14. board_embed_synced：看板内嵌数据与账本一致；看板缺失时按三态判——
    显式指定却不存在 = fail（配置错误），没有可用看板 = na（合法未启用），
    两者都不得记成 pass（假绿）
15. history_chain_consistent：历史链连贯（seq 连续、指纹前后衔接）
16. history_event_fingerprints：事件指纹自证（防篡改）
17. history_state_encoding：状态快照编码合法
18. history_current_matches：末事件指纹 == 当前能力模型指纹
19. lessons_valid：经验笔记（agent_notes kind=lesson）合法，旧 lessons.items 已迁走
20. lesson_candidates_dedup：候选去重且不与已确认条目冲突
21. queue_lessons_confirmed：任务卡只引用已确认经验
22. work_items_valid：节点 TODO / issue 的 id、kind、status、severity、scope 合法；
    且 close_condition 一旦被证据满足，就不允许仍停留在 open/doing（账本不许说谎）
23. work_item_refs_valid：工作项引用的决策 / 能力 / 路径可解析
24. test_results_binding_valid：节点测试结果投影绑定当前测试报告且用例状态合法
25. work_items_owned：未完结（open/doing/blocked）的工作项必须写 owner（人或
    agent 名），写不出必须写 owner_note 说明缺口——负责人不能只当装饰
26. installed_assets_binding：.workbuddy 只读副本逐文件 sha256 与
    ASSET_MANIFEST 一致、整包摘要与账本 installed_assets.digest 一致
    （未安装资产时 na）
27. binding_issues_derived：每个非 bound 能力恰好一条 source=derived 的 open
    issue；已 bound 的派生 issue 不得仍 open（issue 是账本投影，非手工第二源）
28. analytics_maturity_valid：分析层时间序列末点与当前等级一致、健康度子维度
    在 0-100 且加权和自洽、推荐行动与任务卡增益可追溯（旧账本未启用判 na）
29. analytics_d3_projection_valid：D3 消费的追溯树与事件时间轴自证——节点 id
    唯一、决策引用真实、状态节点等于当前能力、时间轴 seq 连续（旧账本判 na）
30. goal_loop_valid：目标编排的方向锁、预算单调、判据机读与终态纪律
31. analytics_test_results_detail_valid：健康投影的 test_pass_rate.detail 必须与
    test_results.cases 实算一致；禁止 sync-tests 后留下旧分子/分母（旧账本判 na）
32. test_record_evidence_valid：L4 测试记录必须真实存在且与当前测试报告对得上——
    声明真实性 / source_digest 对账（旧记录回退 source_sha256）/ 用例真实性 /
    时间序，四路并重（详见下方「测试记录证据有效性」；旧格式记录判 na）
33. lesson_candidates_distinct：同源候选（相同 source_events + kind + 可选
    root_cause.signature）不得超过 1 条；无 signature 的旧候选维持旧口径。
    没有可判定的同源字段 = 未启用（na），同源重复 = fail（L-6）。
    缺 source_events 的候选不参与同源判定——那是 L-5 的生产端缺口，不由 L-6 代判
34. lesson_actionable：候选必含 next_action、confirmed 经验笔记必含 action；无候选且笔记无缺口 = 未启用（na）（L-6）

35. agent_notes_valid：agent 笔记区 schema 合法、id 唯一、scope 可解析、
    confirmed 必有 confirmed_by 且不等于 author（账本无 agent_notes 区判 na）

三态语义
--------
每条检查返回 status = pass | fail | na：
  - pass：能力已启用且校验通过；
  - fail：能力已启用但校验失败（--strict 因此返回 1）；
  - na：能力未启用（例如没有实测报告、没有节点测试结果投影）。
na 绝不计入 pass。旧版把「未启用」写成 pass，于是 24/24 全绿可以掩盖
「证据根本没接上」——这是 v1.3.0 修掉的假绿灯。需要「未启用也算失败」的
项目可加 --require-active，逐步收紧而不破坏既有项目。

用法
----
    python3 verify_ledger.py --root . --registry governance/registry.json \
        --ledger governance/DECISION_LEDGER.json --board <board_path 解析结果>
    python3 verify_ledger.py --root . --json        # 机器可读输出
    python3 verify_ledger.py --root . --strict      # 存在 fail 返回非零退出码
    python3 verify_ledger.py --root . --strict --require-active  # na 也算失败

退出码：0=无 fail（允许 na）；1=存在 fail，或 --require-active 下存在 na；2=无法读取输入。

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
import hashlib
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

# v2.0.1：校验器与生成器共用同一 registry codec，避免第二套 code 规则。
try:
    from registry_codec import cap_code as registry_cap_code
    from registry_codec import lesson_notes
    from registry_codec import note_errors
    from registry_codec import iter_caps as registry_iter_caps
    from registry_codec import normalize_projects
    from registry_codec import policy_error as projection_policy_error
    from registry_codec import projection_opted_out
    from registry_codec import (drift_message, is_default_registry,
                                managed_by_blueprint, registry_drift)
except ModuleNotFoundError:  # pragma: no cover - 仅在 spec 加载路径触发
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from registry_codec import cap_code as registry_cap_code
    from registry_codec import lesson_notes
    from registry_codec import note_errors
    from registry_codec import iter_caps as registry_iter_caps
    from registry_codec import normalize_projects
    from registry_codec import policy_error as projection_policy_error
    from registry_codec import projection_opted_out
    from registry_codec import (drift_message, is_default_registry,
                                managed_by_blueprint, registry_drift)

# 看板路径唯一解析层：随工具副本一起安装，避免各处硬编码 index.html。
try:
    from board_path import resolve as board_resolve
except ModuleNotFoundError:  # pragma: no cover - 仅在 spec 加载路径触发
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from board_path import resolve as board_resolve

# 四段式：项目.模块.域均以大写字母开头；序号段为两位数字
CODE_RE = re.compile(r"^[A-Z][A-Z0-9]*\.[A-Z][A-Z0-9]*\.[A-Z][A-Z0-9]*\.\d{2}$")
DOC_INDEX_PATH_KEYS = (
    "plans", "related_docs", "module_docs",
    "contracts", "impl", "unit_tests", "test_records",
)
EVIDENCE_KEYS = ("impl", "contract", "unit_test", "test_record")


# 以下两个函数是与生成器一致的独立实现：双实现交叉验证，能发现任一方的规范漂移。
def _ever_above_l0(ledger: dict, code: str) -> bool:
    for ev in (ledger.get("history") or {}).get("events") or []:
        row = (ev.get("state_digest") or {}).get(code) if isinstance(ev, dict) else None
        if isinstance(row, dict) and int(row.get("l", 0) or 0) > 0:
            return True
    return False


def _path_list(values) -> list[str]:
    out: list[str] = []
    for v in values or []:
        if isinstance(v, dict):
            v = v.get("path")
        if v:
            out.append(str(v))
    return out


def snapshot_state(cm: dict) -> dict[str, dict]:
    snap: dict[str, dict] = {}
    for p in cm.get("projects", []):
        for m in p.get("modules", []):
            for c in m.get("caps", []):
                ev, di = c.get("evidence", {}), c.get("doc_index", {})
                snap[c.get("code", "")] = {
                    "l": c.get("level", 0),
                    "c": c.get("completion", 0),
                    "t": c.get("evidence_tier", "declared"),
                    "e": sorted({x for k in EVIDENCE_KEYS for x in _path_list(ev.get(k))}),
                    "d": sorted({x for k in DOC_INDEX_PATH_KEYS for x in _path_list(di.get(k))}),
                    "dec": sorted({x.get("id") for x in di.get("decisions", [])
                                   if isinstance(x, dict) and x.get("id")}),
                }
    return snap


def fingerprint_state(snap: dict) -> str:
    payload = json.dumps(snap, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


CLOSE_KINDS = ("manual", "capability_verified", "file_exists")


def close_condition_met(cond: dict, caps_by_code: dict, repo_root: Path) -> tuple[bool, str]:
    """判定工作项的关闭条件是否已被证据满足，返回 (满足?, 说明)。

    第一性原理：结构不变量再全绿，也挡不住「事情做完了但工作项还挂着 open」。
    工作项会被看板与 next_queue 喂给下一个执行者，挂着未关等于指挥它去重做。
    因此每条工作项可以声明机器可判定的关闭条件：

      - capability_verified：指定能力已升为 verified；
      - file_exists：指定路径真实存在；
      - manual：只能人工判定（永远不自动满足）。

    无法判定的条件一律视为未满足——宁可漏关，不可误关。
    """
    if not isinstance(cond, dict):
        return False, "close_condition 必须是对象"
    kind = cond.get("kind")
    if kind == "manual":
        return False, "人工判定"
    if kind == "capability_verified":
        code = str(cond.get("capability", "")).strip()
        cap = caps_by_code.get(code)
        if cap is None:
            return False, f"能力不存在 {code}"
        tier = cap.get("evidence_tier", "declared")
        return tier == "verified", f"{code} tier={tier}"
    if kind == "file_exists":
        rel = str(cond.get("path", "")).strip().strip("/")
        exists = bool(rel) and (repo_root / rel).exists()
        return exists, f"{rel} 存在={exists}"
    return False, f"未知 close_condition.kind={kind}"


# ------------------------------------------------------------------ 第 32 条
# 测试记录证据有效性（v2.30.0）
#
# L4 的判定规则是「docs/test_records/ 有测试记录」。只看路径存在会漏掉三类假绿：
#   1. 记录正文从不被核对——用例名可以凭空编造，日期可以手写硬编码；
#   2. registry 声明了不存在的记录路径，生成器只打印 WARN，没有任何机器检查
#      把这种不一致揪出来（声明拿不到等级，但也没人被拦下）；
#   3. 旧记录可以冒充新证据——记录与当前测试报告之间没有任何绑定。
#
# 本判据四路并重（缺任一路即不得算通过）：
#   R1 声明真实性：声明的记录文件必须真实存在；能读到 git index 时还必须已入库
#      （「本机有、仓库没有」是最坏的一类绿灯：只在作者机器上成立）；
#   R2 报告对账：**优先**用 source_digest 对当前报告的 evidence_binding.source_digest
#      （源码内容摘要，不含 generated_at 等输出元数据）——报告重跑但源码不变时记录仍有效；
#      记录没有 source_digest 时（旧格式）回退到 source_sha256 对报告字节摘要，
#      存量记录不因为契约升级而一夜全红；
#   R3 用例真实性：cases 里的用例名必须是当前报告里真实存在且状态为 pass 的用例；
#   R4 时间序：generated_at 不得早于报告生成时间。新格式以源码摘要绑定后，
#      报告时间戳不再是绑定锚点，故 report_generated_at 精确相等与「记录早于报告」
#      只对回退到 source_sha256 的旧格式生效；新格式仍要求 generated_at 可解析。
#
# 三态：
#   fail：范围内有记录对不上（声明了却不存在 / 摘要不符 / 用例不存在 / 时间倒置）；
#   pass：范围内每份记录都完成四路对账；
#   na：范围内没有记录（未启用），或存在机器字段缺失的旧记录（格式旧 ≠ 伪造）。
#
# 记录字段口径与 scripts/gen_test_records.py 的渲染口径一致——同一份契约，
# 生成器负责产出，校验器负责验。旧记录（只有日期/覆盖/结果三行）缺机器字段，
# 判 na 而不是 fail：它不是伪造的证据，只是没到可机读的新格式。
RECORD_COMMON_FIELDS = ("generated_at", "cases")
# 新格式要求源码摘要，旧格式要求报告字节摘要；公共字段不变。
RECORD_SOURCE_FIELDS_NEW = ("source_digest",)
RECORD_SOURCE_FIELDS_LEGACY = ("source_sha256",)
# 兼容旧调用方的常量名；实际判定走 record_required_fields(fields)。
RECORD_REQUIRED_FIELDS = RECORD_SOURCE_FIELDS_LEGACY + RECORD_COMMON_FIELDS


def record_required_fields(fields: dict) -> tuple:
    """按记录实际格式选必需字段：有 source_digest 走新格式，否则走旧格式。

    这不是放宽：换锚点后仍必须提供**一个**源码/证据绑定字段；只把要求从
    source_sha256 换成 source_digest，存量旧记录继续被原逻辑检查。
    """
    source = (RECORD_SOURCE_FIELDS_NEW
              if str(fields.get("source_digest") or "").strip()
              else RECORD_SOURCE_FIELDS_LEGACY)
    return source + RECORD_COMMON_FIELDS
RECORD_FIELD_RE = re.compile(r"^\s*[-*+]\s*([A-Za-z_][A-Za-z0-9_]*)\s*:\s*(.*?)\s*$")
RECORD_TS_RE = re.compile(
    r"^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{1,2}):(\d{2})(?::(\d{2}))?)?"
    r"(?:\s*(Z|[+-]\d{2}:?\d{2}|HKT|CST|UTC))?$")
# 项目本地时区：报告时间戳形如 "2026-11-27 01:35 HKT"，无偏移标注按此解释。
LOCAL_TZ = timezone(timedelta(hours=8), "HKT")


def parse_record_fields(text: str) -> dict:
    """抽取测试记录里的机器字段（`- key: value` 形式）。

    只认 ASCII 字段名（source_digest / source_sha256 / generated_at / cases ...）；
    中文标签（覆盖 / 结果 / 声明未覆盖）是给人看的，不参与机器判定。
    """
    fields: dict[str, str] = {}
    for line in str(text or "").splitlines():
        m = RECORD_FIELD_RE.match(line)
        if m:
            fields.setdefault(m.group(1), m.group(2).strip())
    return fields


def parse_record_cases(value: str) -> list[str]:
    """解析 cases 字段：优先 JSON 数组（生成器的写法），否则退回逗号分隔。"""
    text = str(value or "").strip()
    if not text:
        return []
    if text.startswith("["):
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            data = None
        if isinstance(data, list):
            return [str(x).strip() for x in data if str(x).strip()]
    inner = text.strip("[]")
    out = []
    for part in inner.split(","):
        p = part.strip().strip("`\"'")
        if p:
            out.append(p)
    return out


def parse_record_time(value: str) -> datetime | None:
    """解析记录/报告里的时间戳。

    口径与 scripts/gen_test_records.py 的 parse_report_time 一致：报告时间戳
    形如 "2026-11-27 01:35 HKT"，记录时间戳是 ISO 8601（带 +08:00 偏移）；
    没有时区标注的时间按项目本地时区 HKT(+08:00) 解释。
    """
    text = str(value or "").strip()
    if not text:
        return None
    m = RECORD_TS_RE.match(text)
    if not m:
        return None
    year, month, day, hour, minute, second, tz = m.groups()
    tzinfo = LOCAL_TZ
    if tz:
        label = tz.upper()
        if label in ("Z", "UTC"):
            tzinfo = timezone.utc
        elif label in ("HKT", "CST"):
            tzinfo = LOCAL_TZ
        else:
            sign = 1 if tz[0] == "+" else -1
            body = tz[1:].replace(":", "")
            tzinfo = timezone(sign * timedelta(hours=int(body[:2]),
                                               minutes=int(body[2:4])))
    try:
        return datetime(int(year), int(month), int(day), int(hour or 0),
                        int(minute or 0), int(second or 0), tzinfo=tzinfo)
    except ValueError:
        return None


def _report_case_index(report: dict) -> tuple[dict, dict]:
    """索引报告里的用例：[(按完整 id), (按 Class.method 短名 → 状态集合)]。

    短名用于容忍记录里省略模块前缀的写法；但短名若对应多个状态，一律视为
    「对不上」——宁可判红，也不猜。
    """
    full: dict[str, str] = {}
    short: dict[str, set] = {}
    for case in report.get("cases") or []:
        if not isinstance(case, dict):
            continue
        cid = str(case.get("id") or "")
        status = str(case.get("status") or "")
        if not cid:
            continue
        full[cid] = status
        if "." in cid:
            short.setdefault(cid.split(".", 1)[1], set()).add(status)
    return full, short


def _case_status(case_id: str, full: dict, short: dict) -> str | None:
    """查用例状态；查不到返回 None（= 不存在，不能算通过）。"""
    if case_id in full:
        return full[case_id]
    statuses = short.get(case_id)
    if statuses and len(statuses) == 1:
        return next(iter(statuses))
    return None


def _load_test_report(gov_dir: Path) -> tuple[dict | None, str | None, str]:
    """读当前测试报告与其字节摘要。返回 (报告, sha256, 说明)。"""
    path = Path(gov_dir) / "test_report.json"
    if not path.is_file():
        return None, None, "无测试报告"
    try:
        raw = path.read_bytes()
        report = json.loads(raw.decode("utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return None, None, f"测试报告不可解析：{exc}"
    if not isinstance(report, dict):
        return None, None, "测试报告不是对象"
    return report, hashlib.sha256(raw).hexdigest(), ""


def _report_source_digest(report: dict) -> str | None:
    """读报告里的源码内容摘要（run_tests.py 写好的既有锚点，不另算一套）。

    没有 evidence_binding.source_digest 的旧报告返回 None：此时新格式记录
    不得假装通过（明确报「无法对账」），旧格式记录照 source_sha256 回退。
    """
    binding = report.get("evidence_binding") if isinstance(report, dict) else None
    if not isinstance(binding, dict):
        return None
    value = str(binding.get("source_digest") or "").strip()
    return value or None


def _git_index_files(repo_root: Path) -> set | None:
    """读 git index 的文件全集；读不到（非 git 环境 / 无 git）返回 None。

    None 表示「无法核对入库状态」，不是「不入库」——只有能读到 index 时才判未入库。
    index 读到了但是空的（新仓库没 add 过）也算「读到了」：此时任何文件都未入库。
    """
    try:
        proc = subprocess.run(
            ["git", "-C", str(repo_root), "ls-files", "-z"],
            capture_output=True, check=True, timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    names = [n for n in proc.stdout.decode("utf-8", "replace").split("\0") if n]
    return set(names)


def _declared_test_records(registry: dict | None) -> list:
    """registry 里显式声明的 test_records：[(能力码, 声明路径, 项目根相对目录)]。

    编码只走 registry_codec.cap_code——不写第二套 codec，避免迁移期身份漂移。
    """
    out: list = []
    if not isinstance(registry, dict):
        return out
    for project in normalize_projects(registry):
        pcode = project["code"]
        proj_rel = str(project.get("root") or ".")
        for module in project.get("modules") or []:
            mcode = str(module.get("code", "CORE") or "CORE").strip().upper()
            for index, raw in enumerate(module.get("caps") or [], 1):
                cap = raw if isinstance(raw, dict) else {}
                declared = cap.get("test_records")
                if not isinstance(declared, list):
                    continue
                domain = str(cap.get("domain", "ITEM") or "ITEM").strip().upper()
                code = registry_cap_code(pcode, mcode, domain, index,
                                         cap.get("code"))
                for item in declared:
                    path = str(item or "").strip()
                    if path:
                        out.append((code, path, proj_rel))
    return out


def _resolve_record_path(repo_root: Path, raw: str, proj_rel: str) -> Path | None:
    """把声明路径解析成真实文件（与生成器 resolve_declared 同口径）。

    先按仓库根找，再按项目根找——registry 里的声明通常是项目内相对路径。
    """
    candidates = [repo_root / raw]
    if proj_rel and proj_rel != ".":
        candidates.append(repo_root / proj_rel / raw)
    for c in candidates:
        if c.is_file():
            return c
    return None


def _relative_to(path: Path, root: Path) -> str | None:
    try:
        return path.resolve().relative_to(root.resolve()).as_posix()
    except (OSError, ValueError):
        return None


def _reconcile_record(fields: dict, report: dict, report_sha: str,
                      report_time: datetime | None) -> list:
    """四路并重里可判的部分：返回该记录的错误列表（空列表 = 对账通过）。"""
    errs: list[str] = []
    # R2 报告对账：新格式优先对源码摘要；旧格式回退报告字节摘要。
    rec_digest = str(fields.get("source_digest") or "").strip()
    new_format = bool(rec_digest)
    if new_format:
        want_digest = _report_source_digest(report)
        if not want_digest:
            errs.append("记录有 source_digest，但当前报告缺 evidence_binding.source_digest，"
                        "无法对账")
        elif rec_digest != want_digest:
            errs.append("source_digest 与当前源码摘要不一致（源码变了，证据要重跑？）")
    elif str(fields.get("source_sha256") or "").strip() != report_sha:
        errs.append("source_sha256 与当前测试报告不一致（拿旧记录冒充新证据？）")
    # 报告生成时刻是输出元数据：只有字节绑定的旧格式才要求精确相等。
    raw_gen = str(report.get("generated_at") or "")
    rec_raw_gen = str(fields.get("report_generated_at") or "").strip()
    if (not new_format and rec_raw_gen and raw_gen and rec_raw_gen != raw_gen):
        errs.append(f"report_generated_at={rec_raw_gen} ≠ 报告 {raw_gen}")
    # R3 用例真实性：声明的用例必须真实存在且通过
    full, short = _report_case_index(report)
    for case in parse_record_cases(fields.get("cases")):
        status = _case_status(case, full, short)
        if status is None:
            errs.append(f"用例 {case} 不在当前测试报告里")
        elif status != "pass":
            errs.append(f"用例 {case} 状态={status}（非 pass）")
    # R4 时间序：记录不得早于报告；新格式绑源码摘要，报告重跑时间靠后不算倒置，
    # 但仍要求记录自身时间戳可解析（不能靠删时间字段蒙混）。
    rec_time = parse_record_time(fields.get("generated_at"))
    if rec_time is None:
        errs.append(f"generated_at 无法解析：{fields.get('generated_at')!r}")
    elif report_time is not None and not new_format and rec_time < report_time:
        errs.append(f"generated_at 早于报告生成时间"
                    f"（{rec_time.isoformat()} < {report_time.isoformat()}）")
    return errs


def check_test_record_evidence(repo_root: Path, registry: dict | None,
                               caps: list, gov_dir: Path) -> tuple:
    """第 32 条：L4 测试记录证据有效性。返回 (status, detail)。

    三态：
      - fail：范围内有记录对不上（声明了却不存在 / 摘要不符 / 用例不存在 / 时间倒置 /
        0 用例报告——B1）；
      - pass：范围内每份记录都完成四路对账；
      - na：范围内没有记录（未启用），或存在机器字段缺失的旧记录（格式旧 ≠ 伪造），
        或声明了测试但报告未覆盖（B3，detail 给出 closure 与 triage_hint）。

    字段要求随记录格式切换：有 source_digest 要求 source_digest，否则要求
    source_sha256；公共字段（generated_at / cases）不变。旧记录判 na 的路径不动。
    """
    scope = _declared_test_records(registry)
    seen_raw: set = set()
    for c in caps:
        for item in (c.get("doc_index") or {}).get("test_records") or []:
            p = item.get("path") if isinstance(item, dict) else item
            path = str(p or "").strip()
            if not path:
                continue
            key = (str(c.get("code") or ""), path)
            if key in seen_raw:
                continue
            seen_raw.add(key)
            scope.append((key[0], path, ""))

    if not scope:
        return "na", ("未声明测试记录证据（范围内无记录；closure=none）")

    report, report_sha, report_err = _load_test_report(gov_dir)
    # B1（反向回流）：0 用例报告不得被当成有效证据。run_tests 已在产出端
    # fail-closed，这里再让第 32 条不变量在消费端拦一次，避免旧报告/外部
    # 导入报告把权威证据洗成空壳。
    if report and (report.get("summary") or {}).get("total") == 0:
        return "fail", ("测试报告 0 用例（closure=用正确 --dir 重跑 run_tests.py，"
                        "确认发现用例后再刷新记录与投影）")
    report_time = parse_record_time(report.get("generated_at")) if report else None
    index = _git_index_files(repo_root)

    errors: list[str] = []
    legacy: list[str] = []
    uncovered: list[str] = []
    verified = 0
    files = 0
    seen_files: set = set()
    for code, raw, proj_rel in scope:
        found = _resolve_record_path(repo_root, raw, proj_rel)
        if found is None:
            files += 1
            errors.append(f"{code}:声明的测试记录不存在 {raw}")
            continue
        rel = _relative_to(found, repo_root)
        if rel is not None and rel in seen_files:
            continue
        if rel is not None:
            seen_files.add(rel)
        files += 1
        # R1 声明真实性：存在 + 已入库（读不到 git index 时只核对存在）
        if index is not None and rel is not None and rel not in index:
            errors.append(f"{code}:测试记录未入库 {rel}"
                          f"（closure=git add {rel} 后重跑生成器与门禁）")
            continue
        fields = parse_record_fields(found.read_text(encoding="utf-8"))
        required = record_required_fields(fields)
        missing = [f for f in required
                   if not str(fields.get(f) or "").strip()]
        if missing:
            legacy.append(f"{code}:缺机器字段 {missing}")
            continue
        if report is None or report_sha is None:
            uncovered.append(f"{code}:{report_err}")
            continue
        errs = _reconcile_record(fields, report, report_sha, report_time)
        if errs:
            errors.append(f"{code}:{errs[0]}")
            continue
        if report_time is None:
            legacy.append(f"{code}:报告 generated_at 不可解析，时间序无法核对")
            continue
        verified += 1

    if errors:
        return "fail", f"记录 {files} 份 · 错误={errors[:5]}"
    if verified and not legacy and not uncovered:
        return "pass", f"记录 {files} 份 · 四路对账全通过"
    # B3（反向回流）：把「声明了测试但报告未覆盖」与「压根没有可机读记录」
    # 分开。两者都仍是 na（证据未启用，不是伪造），但前者给出明确关闭路径，
    # 可被 ledger_feedback export 作为可 triage 观察采集。
    closure = ("closure=刷新 governance/test_report.json → gen_test_records"
               " --update-registry → sync-tests → 生成器；triage_hint=test-record-not-covered")
    if verified and (legacy or uncovered):
        return "na", (f"记录 {files} 份 · 通过 {verified} 份，"
                      f"旧格式 {len(legacy)} 份：{legacy[:3]}，"
                      f"报告未覆盖 {len(uncovered)} 份：{uncovered[:3]}；{closure}")
    if uncovered and not legacy:
        return "na", (f"记录 {files} 份 · 声明了测试但报告未覆盖："
                      f"{uncovered[:3]}；{closure}")
    if uncovered:
        return "na", (f"记录 {files} 份 · 报告未覆盖 {len(uncovered)} 份："
                      f"{uncovered[:3]}，旧格式 {len(legacy)} 份：{legacy[:3]}；{closure}")
    return "na", f"记录 {files} 份 · 均为旧格式（缺机器字段）：{legacy[:3]}"


def verify(repo_root: Path, ledger: dict, registry: dict | None,
           board_path: Path | None, governance_dir: Path | None = None,
           board_specified: bool = False) -> list[dict]:
    """返回检查结果列表：[{id, ok, detail}, ...]。

    governance_dir 为账本所在目录，用于核对 test_results.source_sha256；
    省略时由 board_path 或 repo_root/governance 推导，保持旧调用方兼容。

    board_specified 表示调用方**显式指定**了看板路径（CLI 的 --board）。
    看板缺失的三态语义靠它区分，详见第 10 条：
      - 看板存在 → 照常校验 EMBED；
      - 显式指定却不存在 → fail（配置错误，绝不记 pass）；
      - 没有可用看板（未指定且默认解析不到）→ na（合法未启用）。
    """
    results: list[dict] = []

    def add(check_id: str, ok: bool, detail: str = "",
            status: str | None = None) -> None:
        st = status or ("pass" if ok else "fail")
        if st not in ("pass", "fail", "na"):
            raise ValueError(f"非法检查状态：{st}")
        results.append({"id": check_id, "ok": st == "pass",
                        "status": st, "detail": detail})

    # 投影宣告：读唯一 codec，不在校验器里复写规则。无宣告 → 旧行为完全不变。
    policy_err = projection_policy_error(ledger)
    opted_out = projection_opted_out(ledger)

    entries = ledger.get("entries", [])
    cm = ledger.get("capability_model", {})
    projects = cm.get("projects", [])
    caps = [c for p in projects for m in p.get("modules", []) for c in m.get("caps", [])]

    # 1. 决策 id 唯一
    eids = [e.get("id") for e in entries]
    dup_eids = sorted({x for x in eids if eids.count(x) > 1})
    bad_eids = [x for x in eids if not x]
    add("entry_ids_unique", not dup_eids and not bad_eids,
        f"重复={dup_eids} 空值={len(bad_eids)}")

    # 2. 编码格式与唯一性
    codes = [c.get("code", "") for c in caps]
    bad_codes = [c for c in codes if not CODE_RE.match(c)]
    dup_codes = sorted({c for c in codes if codes.count(c) > 1})
    add("encoding_format", not bad_codes, f"非法={bad_codes[:5]}")
    add("encoding_unique", not dup_codes, f"重复={dup_codes[:5]}")

    # 3. 完成度与等级一致
    mismatch = [
        c["code"] for c in caps
        if abs(c.get("completion", -1) - round(c.get("level", -1) / 5, 2)) > 1e-9
    ]
    add("completion_matches_level", not mismatch, f"不一致={mismatch[:5]}")

    # 4. 未达 L5 的能力都有下一步动作
    no_action = [c["code"] for c in caps if c.get("level", 5) < 5 and not c.get("next_action")]
    add("next_action_present", not no_action, f"缺失={no_action[:5]}")

    # 4b. 证据分层：tier 取值合法
    valid_tiers = {"declared", "verified"}
    bad_tiers = [c["code"] for c in caps if c.get("evidence_tier", "declared") not in valid_tiers]
    add("evidence_tier_valid", not bad_tiers, f"非法={bad_tiers[:5]}")

    # 4c. verified 必须有可追溯依据：tier_detail 标记来自测试报告，匹配的单测真实存在，
    #     且 v2.2.0 符号级绑定为 bound（声明权≠伪造权）。
    bad_verified: list[str] = []
    for c in caps:
        if c.get("evidence_tier") != "verified":
            continue
        td = c.get("tier_detail") or {}
        matched = td.get("matched_tests") or []
        if td.get("basis") != "test_report_pass" or not matched:
            bad_verified.append(f"{c['code']}:no_basis")
            continue
        # 匹配的单测文件必须在账本记录的 unit_test 证据中真实存在
        unit_names = {Path(x).name for x in _path_list(c.get("evidence", {}).get("unit_test"))}
        if not set(matched) & unit_names:
            bad_verified.append(f"{c['code']}:orphan_match")
            continue
        # v2.2.0：verified 必须带绑定依据且为 bound；缺字段或伪造均拦截
        if c.get("binding_status") != "bound":
            bad_verified.append(f"{c['code']}:unbound_verified")
    # 4c'. L5 必须带可核对的独立运行证据：记录文件存在、结构合法、不是测试运行，
    #      且命中的那次运行与模型里记录的实现版本摘要一致（同代）。实现版本是否「现在」
    #      还对得上，由生成器每次重算判定（变了就降回 L4）；本检查管记录本身与模型一致。
    from registry_codec import current_runtime_run, validate_runtime_record
    for c in caps:
        if c.get("level") != 5:
            continue
        rt = c.get("runtime_evidence")
        if not isinstance(rt, dict) or not rt.get("record"):
            bad_verified.append(f"{c['code']}:L5无运行证据")
            continue
        try:
            rec = json.loads((repo_root / rt["record"]).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            bad_verified.append(f"{c['code']}:运行证据记录缺失或不可读")
            continue
        probs = validate_runtime_record(
            rec, c["code"], _path_list((c.get("evidence") or {}).get("unit_test")))
        if probs:
            bad_verified.append(f"{c['code']}:运行证据不合格({probs[0]})")
        elif current_runtime_run(rec, str(rt.get("source_digest"))) is None:
            bad_verified.append(f"{c['code']}:运行证据与模型记录的实现版本不同代")
    add("verified_tier_traceable", not bad_verified, f"不可追溯={bad_verified[:5]}")

    # 4d. 低于 L3 的能力不得标 verified（没有单测却声称实测通过）
    premature = [c["code"] for c in caps
                 if c.get("evidence_tier") == "verified" and c.get("level", 0) < 3]
    add("verified_tier_not_premature", not premature, f"越级={premature[:5]}")

    # 5. 文档索引路径存在
    missing_docs: list[str] = []
    for c in caps:
        di = c.get("doc_index", {})
        for key in DOC_INDEX_PATH_KEYS:
            for item in di.get(key, []):
                p = item.get("path")
                if p and not (repo_root / p).exists():
                    missing_docs.append(f"{c['code']}:{p}")
    add("doc_paths_exist", not missing_docs,
        f"缺失 {len(missing_docs)} 条: {missing_docs[:3]}")

    # 6. 组件树路径存在（文件节点；目录节点同样校验）
    missing_components: list[str] = []
    for p in projects:
        for m in p.get("modules", []):
            def walk(nodes: list[dict]) -> None:
                for n in nodes:
                    path = n.get("path")
                    if path and not (repo_root / path).exists():
                        missing_components.append(path)
                    walk(n.get("children", []))
            walk(m.get("component_tree", []))
    add("component_paths_exist", not missing_components,
        f"缺失 {len(missing_components)}: {missing_components[:3]}")

    # 7. 能力引用的决策 id 存在
    entry_ids = set(eids)
    by_id_early = {e.get("id"): e for e in entries}
    bad_refs = [
        f"{c['code']}:{d.get('id')}"
        for c in caps for d in c.get("doc_index", {}).get("decisions", [])
        if d.get("id") not in entry_ids
    ]
    # 7b. 决策的账本内一致性 + 真实等级（判定逻辑在 registry_codec.decision_problems，
    #     与 ledger_append_only.py 共用一份）：
    #       · 结案（done）只看生成器算出的能力真实等级：能力模型里的等级低于目标就判红，
    #         账本里自填的字段（decision_close 的 level_reached 等）一概不采信；
    #         结案后能力经 --allow-regress 正式降级的，列为「已结案但目前退化」提示，不翻红；
    #       · 立项目标必须高于立项当时的真实等级（取自工具记录的模型快照）；
    #       · 有冻结名单（governance/LEGACY_DECISIONS.json）时，名单外、没有目标等级也没有
    #         任何写入事件的条目判红；
    #       · 状态白名单。
    #     边界：这是账本内的一致性检查。「事件不得改写、名单不得变动、新条目必须有来历」
    #     由 ledger_append_only.py 对照 git 历史检查；不在保护范围的只有两项：伪造证据本身
    #     （例如 CI 也会跑的假测试）与改写 git 历史（靠分支保护）。
    from registry_codec import LEGACY_FREEZE_REL, decision_problems, legacy_freeze_ids
    gov_for_freeze = Path(governance_dir) if governance_dir else (
        board_path.parent if board_path else repo_root / "governance")
    freeze_path = gov_for_freeze / LEGACY_FREEZE_REL
    freeze_ids = None
    freeze_err = ""
    if freeze_path.is_file():
        try:
            freeze_ids = legacy_freeze_ids(json.loads(freeze_path.read_text(encoding="utf-8")))
        except (OSError, ValueError) as exc:
            freeze_err = f"{LEGACY_FREEZE_REL} 不可用：{exc}"
    unaudited, decision_notes = decision_problems(ledger, freeze_ids)
    if freeze_err:
        unaudited.append(freeze_err)
    add("decision_refs_valid", not bad_refs and not unaudited,
        f"悬空={bad_refs[:5]} 结案一致性={unaudited[:5]}"
        + (f" 提示={decision_notes[:3]}" if decision_notes else ""))

    # 8. 取代链双向一致
    by_id = {e.get("id"): e for e in entries}
    chain_errors: list[str] = []
    for e in entries:
        other = e.get("superseded_by")
        if other:
            if other not in by_id:
                chain_errors.append(f"{e['id']}→不存在:{other}")
            elif by_id[other].get("supersedes") != e["id"]:
                chain_errors.append(f"{e['id']}→{other} 未回填 supersedes")
        prev = e.get("supersedes")
        if prev:
            if prev not in by_id:
                chain_errors.append(f"{e['id']}←不存在:{prev}")
            elif by_id[prev].get("superseded_by") != e["id"]:
                chain_errors.append(f"{e['id']}←{prev} 未回填 superseded_by")
    add("supersede_chain_consistent", not chain_errors, f"错误={chain_errors[:5]}")

    # 9. registry 声明的实现路径真实存在
    #    规划阶段：能力点已登记、但尚无任何证据（L0，实现/契约/单测/记录都没有）——
    #    实现路径不存在是预期状态，不是错误，判 na（与 docs/04「verify 失败立即停」一致）。
    #    只要它已有任何其它证据却缺实现（例如已有单测、实现被删），仍判 fail。
    why = registry_drift(repo_root)  # registry 由图纸产生时，手改或缺档都判 fail
    if why:
        add("registry_impls_exist", False, drift_message(why))
    elif registry:
        empty_impl: list[str] = []
        planned: list[str] = []
        model_caps = {c.get("code"): c for c in caps}
        for cap in registry_iter_caps(registry):
            proj_root = repo_root / cap["project_root"]
            globs = cap["impl"]
            hit = any(
                (proj_root / g).exists() or list(proj_root.glob(g))
                for g in globs
            )
            if globs and not hit:
                mc = model_caps.get(cap["code"])
                if mc is None:
                    empty_impl.append(f"{cap['code']}:模型里没有这个能力（先重跑生成器）")
                    continue
                ev = mc.get("evidence") or {}
                has_any = any(_path_list(ev.get(k)) for k in
                              ("impl", "contract", "unit_test", "test_record"))
                if (mc.get("level", 0) == 0 and not has_any
                        and not _ever_above_l0(ledger, cap["code"])):
                    planned.append(cap["code"])
                else:
                    empty_impl.append(f"{cap['code']}:{globs}")
        if empty_impl:
            add("registry_impls_exist", False, f"空实现={empty_impl[:5]}")
        elif planned:
            add("registry_impls_exist", True,
                f"规划中（尚无任何证据，实现待写）={planned[:5]}", status="na")
        else:
            add("registry_impls_exist", True, f"空实现={empty_impl[:5]}")
    else:
        add("registry_impls_exist", True, "未提供 registry，跳过")

    # 10. 看板内嵌数据与账本一致
    #     三态语义：看板「不存在」时绝不记 pass —— 那正是假绿的来源
    #     （旧实现把「未提供看板，跳过」记成 pass，check.sh 传错看板路径也报绿）。
    #     显式指定却找不到 = 配置错误 → fail；没有可用看板 = 合法未启用 → na。
    if board_path and board_path.exists():
        text = board_path.read_text()
        m = re.search(r"const EMBED = (\{.*?\});\nlet DATA", text, re.S)
        if not m:
            add("board_embed_synced", False, "未找到 EMBED 标记")
        else:
            try:
                embedded = json.loads(m.group(1))
                d1 = json.dumps(embedded, ensure_ascii=False, sort_keys=True)
                d2 = json.dumps(ledger, ensure_ascii=False, sort_keys=True)
                add("board_embed_synced", d1 == d2,
                    "一致" if d1 == d2 else "不一致，请重跑生成器")
            except json.JSONDecodeError as exc:
                add("board_embed_synced", False, f"EMBED 解析失败: {exc}")
    elif board_specified:
        add("board_embed_synced", False, f"看板文件不存在：{board_path}")
    else:
        add("board_embed_synced", True, "未提供看板，跳过", status="na")

    # 11. 历史链连贯：seq 连续 + 指纹前后衔接（可检出删改中间事件）
    hist = ledger.get("history") or {}
    events = hist.get("events")
    chain_errors: list[str] = []
    if not isinstance(events, list) or not events:
        chain_errors.append("history.events 缺失或为空，请先重跑生成器")
    else:
        for i, ev in enumerate(events):
            seq = ev.get("seq")
            if seq != i + 1:
                chain_errors.append(f"#{i + 1} seq={seq} 不连续")
            if i == 0:
                if ev.get("fingerprint_before") is not None:
                    chain_errors.append(f"#{seq} 首事件 before 应为 null")
            elif ev.get("fingerprint_before") != events[i - 1].get("fingerprint_after"):
                chain_errors.append(f"#{seq} 链断裂：before != 上一事件 after")
            if not ev.get("fingerprint_after"):
                chain_errors.append(f"#{seq} 缺 fingerprint_after")
            if not isinstance(ev.get("state_digest"), dict):
                chain_errors.append(f"#{seq} 缺 state_digest")
    add("history_chain_consistent", not chain_errors, f"错误={chain_errors[:5]}")

    # 12. 历史事件指纹自证：state_digest 重算必须等于记录的 after
    fp_errors: list[str] = []
    for ev in events or []:
        sd = ev.get("state_digest")
        if isinstance(sd, dict):
            calc = fingerprint_state(sd)
            if calc != ev.get("fingerprint_after"):
                fp_errors.append(f"#{ev.get('seq')}: 记录={ev.get('fingerprint_after')} 实算={calc}")
    add("history_event_fingerprints", not fp_errors, f"不一致={fp_errors[:5]}")

    # 13. 历史末事件 == 当前能力模型（账本状态就是历史最新状态）
    bad_sd_codes = sorted({
        code for ev in events or [] for code in (ev.get("state_digest") or {})
        if not CODE_RE.match(code)
    })
    add("history_state_encoding", not bad_sd_codes, f"非法={bad_sd_codes[:5]}")
    current_fp = fingerprint_state(snapshot_state(cm))
    latest_fp = events[-1].get("fingerprint_after") if events else None
    add("history_current_matches", current_fp == latest_fp,
        f"当前={current_fp} 末事件={latest_fp}（不一致请重跑生成器）")

    # 14/15. 经验层合法性与去重。经验只存放在 agent_notes（kind=lesson）。
    lessons = ledger.get("lessons") or {}
    candidates = lessons.get("candidates") or []
    notes_lessons = lesson_notes(ledger)
    lesson_errors: list[str] = []
    if not isinstance(lessons, dict) or not lessons:
        lesson_errors.append("lessons 缺失，请先重跑生成器")
    elif lessons.get("items"):
        lesson_errors.append("lessons.items 仍有数据：先跑 upgrade.py apply 迁入 agent_notes")
    lids = [x.get("id") for x in notes_lessons]
    dup_lids = sorted({x for x in lids if lids.count(x) > 1})
    if dup_lids:
        lesson_errors.append(f"重复 id={dup_lids}")
    seqs = {ev.get("seq") for ev in events or []}
    for x in notes_lessons:
        if x.get("status") == "confirmed" and not (
                str(x.get("text") or "").strip() and str(x.get("action") or "").strip()):
            lesson_errors.append(f"{x.get('id')}: confirmed 缺 insight/action")
        for s in x.get("source_events") or []:
            if s not in seqs:
                lesson_errors.append(f"{x.get('id')}: 事件 {s} 不存在")
    add("lessons_valid", not lesson_errors, f"错误={lesson_errors[:5]}")

    cand_errors: list[str] = []
    cids = [c.get("id") for c in candidates]
    dup_cids = sorted({x for x in cids if cids.count(x) > 1})
    if dup_cids:
        cand_errors.append(f"重复候选={dup_cids}")
    overlap = sorted(set(cids) & set(lids))
    if overlap:
        cand_errors.append(f"候选与条目冲突={overlap}")
    for c in candidates:
        for s in c.get("source_events") or []:
            if s not in seqs:
                cand_errors.append(f"{c.get('id')}: 事件 {s} 不存在")
    add("lesson_candidates_dedup", not cand_errors, f"错误={cand_errors[:5]}")

    # 33/34. L-6 机械判准：同源唯一性 + 可执行性。
    # 三态对齐 C6：没有候选 / 没有任何可判定的同源字段 = 未启用（na）；
    # 同源重复 = fail。缺 source_events 的候选不参与同源判定——L-5 生产端
    # 已从历史 state_digest 反查取代决策的事件 seq；查不到真实事件时仍留空，
    # 由本判据记 na，不编造、不代判 fail——每条不变量只管自己那件事，
    # 否则会把上游缺口误记成下游的红灯。
    # 经验笔记与候选同一条可执行性判准：都得说清下一步怎么做。笔记只追加
    # 失败项（confirmed 缺 action），不改变「无候选 = na」的口径。
    notes_no_action = [str(x.get("id")) for x in notes_lessons
                       if x.get("status") == "confirmed"
                       and not str(x.get("action") or "").strip()]
    no_action = [c.get("id") or "?" for c in candidates
                 if not str(c.get("next_action") or "").strip()]
    if not candidates and not notes_no_action:
        add("lesson_actionable", True, "未提供候选，跳过", status="na")
    else:
        add("lesson_actionable", not no_action and not notes_no_action,
            f"缺 next_action={no_action[:5]} 经验笔记缺 action={notes_no_action[:5]}")
    if not candidates:
        add("lesson_candidates_distinct", True, "未提供候选，跳过", status="na")
    else:
        groups: dict[tuple, int] = {}
        skipped: list[str] = []
        for c in candidates:
            cid = c.get("id") or "?"
            ev, kind = c.get("source_events"), c.get("kind")
            if not isinstance(ev, list) or not ev or not isinstance(kind, str) or not kind:
                skipped.append(cid)
                continue
            # A3（反向回流）：同源同 kind 但根因签名不同的候选不是重复。
            # 没有 signature 的旧候选维持原口径，避免把历史账本误判成新形状。
            root_cause = c.get("root_cause")
            signature = (str(root_cause.get("signature") or "").strip()
                         if isinstance(root_cause, dict) else "")
            key = ((tuple(sorted(str(x) for x in ev)), kind, signature)
                   if signature else (tuple(sorted(str(x) for x in ev)), kind))
            groups[key] = groups.get(key, 0) + 1
        repeats = [list(k[0]) for k, n in groups.items() if n > 1]
        if not groups:
            add("lesson_candidates_distinct", True,
                "无可判定同源字段，跳过", status="na")
        else:
            add("lesson_candidates_distinct", not repeats,
                f"跳过={skipped[:5]} 同源重复={repeats[:5]}")

    # 16. 任务卡引用的经验必须是已确认条目（否则 AI 会消费草稿结论）
    confirmed = {x.get("id") for x in notes_lessons if x.get("status") == "confirmed"}
    q_errors = [
        f"{t.get('code')}→{ref.get('id')}"
        for t in (cm.get("next_queue") or [])
        for ref in (t.get("lessons") or [])
        if ref.get("id") not in confirmed
    ]
    add("queue_lessons_confirmed", not q_errors, f"未确认引用={q_errors[:5]}")

    # 22. 节点工作项（TODO / issue）：写在工作台视图之前先保证数据自洽
    items = ledger.get("work_items") or []
    scopes = {"PROJECT"}
    for c in codes:
        parts = c.split(".")
        scopes.update({c, ".".join(parts[:2]), parts[0]})
    decisions = {e.get("id") for e in entries}
    w_errors: list[str] = []
    if not isinstance(items, list):
        w_errors.append("work_items 不是数组")
        items = []
    w_ids = [x.get("id") for x in items if isinstance(x, dict)]
    if len(w_ids) != len(set(w_ids)) or any(not x for x in w_ids):
        w_errors.append("id 重复或为空")
    for x in items:
        if not isinstance(x, dict):
            w_errors.append("含非对象元素")
            continue
        if x.get("kind") not in ("todo", "issue"):
            w_errors.append(f"{x.get('id')}: kind 非法")
        if x.get("status") not in ("open", "doing", "done", "blocked"):
            w_errors.append(f"{x.get('id')}: status 非法")
        if x.get("severity", "med") not in ("low", "med", "high"):
            w_errors.append(f"{x.get('id')}: severity 非法")
        if not x.get("title"):
            w_errors.append(f"{x.get('id')}: 缺 title")
        if x.get("scope") not in scopes:
            w_errors.append(f"{x.get('id')}: scope 无法解析")
        cond = x.get("close_condition")
        if cond is not None and x.get("status") in ("open", "doing"):
            met, why = close_condition_met(cond, {c.get("code"): c for c in caps}, repo_root)
            if met:
                w_errors.append(
                    f"{x.get('id')}: 关闭条件已满足（{why}）但仍 {x.get('status')}"
                    "——事件已完成，账本不许继续挂账")
    add("work_items_valid", not w_errors, f"工作项 {len(items)} 条 · 错误={w_errors[:5]}")

    # 23. 工作项引用：决策 id / 能力编码必须真实存在，否则看板会给出死链
    r_errors = []
    for x in items:
        if not isinstance(x, dict):
            continue
        for r in (x.get("refs") or []):
            if not isinstance(r, dict):
                r_errors.append(f"{x.get('id')}: refs 元素非对象")
                continue
            kind, value = r.get("kind"), str(r.get("value", ""))
            if kind == "decision" and value not in decisions:
                r_errors.append(f"{x.get('id')}: 决策 {value} 不存在")
            elif kind == "capability" and value not in set(codes):
                r_errors.append(f"{x.get('id')}: 能力 {value} 不存在")
            elif kind not in ("decision", "capability", "path"):
                r_errors.append(f"{x.get('id')}: 引用类型 {kind} 非法")
    add("work_item_refs_valid", not r_errors, f"错误={r_errors[:5]}")

    # 24. 测试结果投影：只认绑定了当前报告 hash 的只读投影，杜绝手填"全绿"
    #     三向：opt-out + tr 存在 → FAIL（不是 na）；opt-out + tr=None → na；
    #     无 opt-out → 原正常绑定语义（ledger 主账 616/617 不能坏）。
    tr = ledger.get("test_results")
    if policy_err:
        add("test_results_binding_valid", False, f"投影宣告非法：{policy_err}")
    elif opted_out and tr is not None:
        add("test_results_binding_valid", False,
            "已宣告 opt-out 却仍存在 test_results 投影")
    elif opted_out:
        add("test_results_binding_valid", False,
            "已宣告 opt-out：测试证据未投影", status="na")
    elif tr is None:
        add("test_results_binding_valid", False,
            "未启用节点测试结果投影（全部能力按 declared 显示）", status="na")
    elif not isinstance(tr, dict) or tr.get("schema") != "node-test-results/1":
        add("test_results_binding_valid", False, "test_results.schema 非法")
    else:
        t_errors = []
        tcases = tr.get("cases") or []
        if not isinstance(tcases, list):
            t_errors.append("cases 不是数组")
            tcases = []
        for c in tcases:
            if not isinstance(c, dict) or c.get("status") not in ("pass", "fail", "error", "skip"):
                t_errors.append("用例状态非法")
        if (tr.get("summary") or {}).get("total") != len(tcases):
            t_errors.append("summary.total 与 cases 数量不一致")
        gov = governance_dir or (board_path.parent if board_path else repo_root / "governance")
        report = Path(gov) / "test_report.json"
        if report.is_file():
            want = hashlib.sha256(report.read_bytes()).hexdigest()
            if tr.get("source_sha256") != want:
                t_errors.append("source_sha256 与当前测试报告不一致，需 sync-tests")
        add("test_results_binding_valid", not t_errors, f"错误={t_errors[:5]}")

    # 25. 工作项负责人（v2.1.2）：负责人不能只当装饰。
    # 账本纪律是「AI 不凭空指派 owner，需用户提供」——所以规矩不是让谁去填，
    # 而是让缺口可见：未完结的工作必须有 owner，或以 owner_note 说明为何空。
    # done 条目不追溯：给已完成的工作补负责人既不改变事实也不产生证据。
    if not items:
        add("work_items_owned", True, "未启用工作项", status="na")
    else:
        o_errors = []
        open_n = 0
        for x in items:
            if not isinstance(x, dict) or x.get("status") == "done":
                continue
            open_n += 1
            if (not str(x.get("owner") or "").strip()
                    and not str(x.get("owner_note") or "").strip()):
                o_errors.append(f"{x.get('id')}: 未完结但无 owner 也无 owner_note")
        add("work_items_owned", not o_errors,
            f"未完结 {open_n} 条 · 错误={o_errors[:5]}")

    # 26. 安装资产绑定（v2.1.2）：.workbuddy 的技能副本是仓库里
    # 「看起来最没有后果、最容易被随手改」的角落。清单存在时逐文件比对
    # sha256、整包摘要、账本 installed_assets.digest——任一不符即 fail。
    # 摘要算法与 asset_bundle.py 的 sha256-files-v1 同规范：每行
    # "{path}:{sha256}\n"（path 含 .workbuddy/ 前缀），按 path 排序后拼接。
    # 只查清单登记的路径；清单外的 .workbuddy 文件（用户自有技能）不在此列。
    gov_dir = governance_dir or (board_path.parent if board_path else repo_root / "governance")
    mf_path = Path(gov_dir) / "ASSET_MANIFEST.json"
    if not mf_path.is_file():
        add("installed_assets_binding", True, "未安装技能资产", status="na")
    else:
        # 清单里的 path 相对项目根（.workbuddy 所在目录），不是 --root；
        # demo 夹具的 root 是示例仓库上一层，用 --root 会把路径指错。
        proj_root = Path(gov_dir).parent
        a_errors: list[str] = []
        pairs: list[tuple[str, str]] = []
        mf = None
        try:
            mf = json.loads(mf_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            a_errors.append("ASSET_MANIFEST 不可解析")
        if isinstance(mf, dict):
            for r in mf.get("files") or []:
                if not isinstance(r, dict):
                    continue
                rel = str(r.get("path", ""))
                p = proj_root / rel
                if not p.is_file():
                    a_errors.append(f"{rel}: 副本缺失")
                    continue
                got = hashlib.sha256(p.read_bytes()).hexdigest()
                if got != str(r.get("sha256", "")):
                    a_errors.append(f"{rel}: sha256 与清单不符（副本被改或清单过期）")
                pairs.append((rel, got))
            digest = hashlib.sha256(
                "".join(f"{p}:{s}\n" for p, s in sorted(pairs)).encode("utf-8")
            ).hexdigest()
            if mf.get("digest") != digest:
                a_errors.append("清单整包摘要与实测不符")
            bound = ((ledger.get("governance_meta") or {})
                     .get("installed_assets") or {}).get("digest")
            if bound != digest:
                a_errors.append("账本 installed_assets.digest 与实测摘要不一致")
        add("installed_assets_binding", not a_errors,
            (f"资产 {len(pairs)} 份 · 摘要 {digest[:12]}" if not a_errors
             else f"错误={a_errors[:5]}"))

    # 27. 绑定问题必须有派生 issue（v2.3.0）：issue_set = h(binding_status)。
    #     issue 若是手工维护的第二事实源，就能被删、被改状态——「声明权=伪造权」
    #     原路返回。故要求：每个非 bound 能力恰好一条 source=derived 的 open
    #     issue；已 bound 能力的派生 issue 不得仍 open（关闭条件已满足却说谎）。
    #     旧账本无 binding_status 字段视为未启用（na），不误伤未升级项目。
    from derived_issues import BINDING_TYPES as _BINDING_TYPES
    status_by_code = {
        str(c.get("code", "")): c.get("binding_status")
        for c in caps
    }
    has_binding_field = any(
        c.get("binding_status") is not None for c in caps)
    derived_items = [x for x in items
                     if isinstance(x, dict) and x.get("source") == "derived"]
    derived_codes = [str((x.get("derived_from") or {}).get("code", ""))
                     for x in derived_items]
    b_errors: list[str] = []
    if has_binding_field:
        for code, bstatus in status_by_code.items():
            want = bstatus in _BINDING_TYPES
            open_here = any(
                x.get("status") != "done"
                and str((x.get("derived_from") or {}).get("code", "")) == code
                for x in derived_items)
            if want and not open_here:
                b_errors.append(f"{code}:{bstatus}缺issue")
            if not want and open_here:
                b_errors.append(f"{code}:{bstatus or 'bound'}仍open")
        dupes = {c for c in derived_codes if derived_codes.count(c) > 1}
        if dupes:
            b_errors.append(f"重复issue={sorted(dupes)[:3]}")
        add("binding_issues_derived", not b_errors,
            (f"派生 {len(derived_items)} 条 · 非bound "
             f"{sum(1 for s in status_by_code.values() if s in _BINDING_TYPES)} 个"
             if not b_errors else f"错误={b_errors[:5]}"))
    else:
        add("binding_issues_derived", True, "账本里没有 binding_status 字段，绑定门禁无对象可查", status="na")

    # 28. 分析层（v2.11.0）：热力图/趋势/健康度/推荐行动都从这里取数。
    #     若允许手填分数，看板就会变成第二套判定——必须逐字段自证。
    analytics = cm.get("analytics")
    if not isinstance(analytics, dict):
        add("analytics_maturity_valid", True, "账本里还没有 analytics 区（尚未生成分析层），无对象可查", status="na")
    else:
        from build_capability_model import (  # 局部导入：保持旧脚本可单独运行
            ANALYTICS_SCHEMA, HEALTH_DIMENSION_WEIGHTS,
            compute_health_dimensions, round_half_up)

        a_errors: list[str] = []
        cap_by_code = {c.get("code"): c for c in caps}
        if analytics.get("schema") != ANALYTICS_SCHEMA:
            a_errors.append(f"schema={analytics.get('schema')}")
        maturity = analytics.get("maturity") or {}
        for code, row in maturity.items():
            if code not in cap_by_code:
                a_errors.append(f"{code}:未知能力")
                continue
            series = (row or {}).get("series") or []
            if not series:
                a_errors.append(f"{code}:空序列")
                continue
            last = series[-1]
            cap = cap_by_code[code]
            if last.get("level") != cap.get("level") or last.get("tier") != cap.get("evidence_tier"):
                a_errors.append(f"{code}:末点≠当前")
            for pt in series:
                lv = pt.get("level")
                if not isinstance(lv, int) or not 0 <= lv <= 5:
                    a_errors.append(f"{code}:等级越界 {lv}")
                    break
        change = analytics.get("change_summary") or {}
        for key in ("level_transitions", "added", "removed"):
            if key not in change:
                a_errors.append(f"差异缺 {key}")
        for tr in change.get("level_transitions") or []:
            if tr.get("code") not in cap_by_code:
                a_errors.append(f"差异能力未知 {tr.get('code')}")
        health = analytics.get("health") or {}
        dims = health.get("dimensions") or {}
        if set(dims) != set(HEALTH_DIMENSION_WEIGHTS):
            a_errors.append("健康度维度集合不符")
        expected = compute_health_dimensions(cm, ledger)
        expected_dims = expected["dimensions"]
        # 旧账本（生成器早于 coverage/status）只走名义权重旧公式，不追加新义务。
        legacy = ("coverage" not in health
                  and not any("status" in (row or {}) for row in dims.values()))
        weighted = 0.0
        weight_base = 0.0
        na_dims: list[str] = []
        for name, row in dims.items():
            row = row or {}
            score, weight = row.get("score"), row.get("weight")
            if abs(float(weight) - HEALTH_DIMENSION_WEIGHTS.get(name, -1)) > 1e-9:
                a_errors.append(f"{name}:权重不符")
            if legacy:
                if not isinstance(score, (int, float)) or not 0 <= score <= 100:
                    a_errors.append(f"{name}:分数越界 {score}")
                    continue
                weighted += float(score) * float(weight)
                weight_base += float(weight)
                continue
            status, effective = row.get("status"), row.get("effective_weight")
            if status not in ("ok", "na"):
                a_errors.append(f"{name}:status 非法 {status}")
                continue
            expected_row = expected_dims.get(name) or {}
            if status == "na":
                na_dims.append(name)
                if score is not None:
                    a_errors.append(f"{name}:na 却保留 score={score}")
                if effective is None or abs(float(effective)) > 1e-9:
                    a_errors.append(f"{name}:na 的 effective_weight 非 0")
                if expected_row.get("score") is not None:
                    a_errors.append(f"{name}:n/a 与账本真相不符（实有资料）")
                continue
            if not isinstance(score, (int, float)) or not 0 <= score <= 100:
                a_errors.append(f"{name}:分数越界 {score}")
                continue
            if effective is None or abs(float(effective) - float(weight)) > 1e-9:
                a_errors.append(f"{name}:ok 的 effective_weight≠weight")
                continue
            if expected_row.get("status") != "ok":
                a_errors.append(f"{name}:ok 与账本真相不符（应为 n/a）")
            elif abs(float(score) - float(expected_row.get("score", -1))) > 0.15:
                a_errors.append(f"{name}:分数与重算不符")
            weighted += float(score) * float(weight)
            weight_base += float(weight)
        if legacy:
            expected_overall = round_half_up(weighted, 1) if weight_base > 0 else None
        else:
            expected_overall = (round_half_up(weighted / weight_base, 1)
                                if weight_base > 0 else None)
            expected_na = {n for n, r in expected_dims.items()
                           if r.get("status") == "na"}
            coverage = health.get("coverage") or {}
            score_null = {n for n, r in dims.items()
                          if (r or {}).get("score") is None}
            if set(na_dims) != score_null or set(na_dims) != expected_na:
                a_errors.append("覆盖度 n/a 集合与重算不符")
            if coverage.get("applied") != len(dims) - len(na_dims) \
                    or coverage.get("total") != len(dims):
                a_errors.append("coverage.applied/total 不符")
            if abs(float(coverage.get("weight_base", -1))
                   - round_half_up(weight_base, 4)) > 1e-4:
                a_errors.append("coverage.weight_base 不符")
            summary_coverage = (cm.get("summary") or {}).get("health_coverage")
            if summary_coverage != coverage:
                a_errors.append("summary.health_coverage 与分析层不一致")
        recorded_overall = health.get("overall")
        if expected_overall is None:
            if recorded_overall is not None:
                a_errors.append(f"overall 应为 n/a，记录={recorded_overall}")
        elif not isinstance(recorded_overall, (int, float)) \
                or abs(float(recorded_overall) - expected_overall) > 0.15:
            a_errors.append(
                f"overall 不符：记录={recorded_overall} 实算={expected_overall}")
        summary_dims = (cm.get("summary") or {}).get("health_dimensions") or {}
        expected_summary = {k: v.get("score") for k, v in dims.items()}
        if summary_dims != expected_summary:
            a_errors.append("summary.health_dimensions 与分析层不一致")
        for action in analytics.get("recommended_actions") or []:
            if action.get("code") not in cap_by_code:
                a_errors.append(f"推荐行动能力未知 {action.get('code')}")
            if float(action.get("health_gain", -1)) < 0:
                a_errors.append(f"推荐增益非法 {action.get('code')}")
        for task in cm.get("next_queue") or []:
            if "health_impact" in task and float(task["health_impact"]) < 0:
                a_errors.append(f"队列增益非法 {task.get('code')}")
        add("analytics_maturity_valid", not a_errors,
            (f"序列 {len(maturity)} 条 · 增益 {len(analytics.get('recommended_actions') or [])} 项"
             if not a_errors else f"错误={a_errors[:5]}"))

    # 29. D3 投影（v2.12.0）：追溯树与时间轴是导航索引，不能被手改成第二事实源。
    #     新字段缺失视为旧账本 na；一旦启用，逐节点与当前账本对照。
    if not isinstance(analytics, dict) or not isinstance(analytics.get("lineage"), dict):
        add("analytics_d3_projection_valid", True,
            "账本的 analytics 里还没有 lineage 区，无追溯投影可查", status="na")
    else:
        from build_capability_model import LINEAGE_SCHEMA  # 局部导入，兼容旧脚本

        d_errors: list[str] = []
        lineage = analytics.get("lineage") or {}
        if lineage.get("schema") != LINEAGE_SCHEMA:
            d_errors.append(f"lineage schema={lineage.get('schema')}")
        trees = lineage.get("trees") or {}
        known_decisions = {e.get("id") for e in entries if e.get("id")}
        node_count = 0
        for code, tree in trees.items():
            cap = cap_by_code.get(code)
            if cap is None:
                d_errors.append(f"{code}:树指向未知能力")
                continue
            if not isinstance(tree, dict) or tree.get("kind") != "capability":
                d_errors.append(f"{code}:根节点类型错误")
                continue
            ids: set[str] = set()
            stack = [tree]
            states = 0
            while stack:
                node = stack.pop()
                if not isinstance(node, dict):
                    d_errors.append(f"{code}:节点非对象")
                    continue
                node_count += 1
                nid = node.get("id")
                if not nid or nid in ids:
                    d_errors.append(f"{code}:节点 id 缺失或重复 {nid}")
                    continue
                ids.add(nid)
                if node.get("kind") not in ("capability", "decision", "evidence", "state"):
                    d_errors.append(f"{code}:节点 kind 非法 {node.get('kind')}")
                if node.get("kind") == "decision":
                    did = node.get("decision_id")
                    if did not in known_decisions:
                        d_errors.append(f"{code}:决策引用未知 {did}")
                if node.get("kind") == "state":
                    states += 1
                    if (node.get("level") != cap.get("level")
                            or node.get("tier") != cap.get("evidence_tier")):
                        d_errors.append(f"{code}:状态节点≠当前能力")
                children = node.get("children")
                if not isinstance(children, list):
                    d_errors.append(f"{code}:children 非数组 {nid}")
                    continue
                stack.extend(children)
            if states != 1:
                d_errors.append(f"{code}:状态节点数={states}")

        timeline = analytics.get("timeline")
        if not isinstance(timeline, list):
            d_errors.append("时间轴缺失")
        else:
            last_seq = 0
            for point in timeline:
                seq = point.get("seq")
                if not isinstance(seq, int) or seq <= last_seq:
                    d_errors.append(f"时间轴 seq 非递增 {seq}")
                    break
                last_seq = seq
                if not isinstance(point.get("change_count"), int):
                    d_errors.append(f"时间轴 change_count 非法 {seq}")
                    break
        add("analytics_d3_projection_valid", not d_errors,
            (f"追溯树 {len(trees)} 棵 / 节点 {node_count} 个 / 时间轴 "
             f"{len(timeline or [])} 点" if not d_errors else f"错误={d_errors[:5]}"))

    # 30. 目标编排（v2.13.0）：目标是新的事实源一等公民，必须自证方向锁、
    #     预算单调与终态纪律。旧账本无 goals 判 na；一旦启用逐条校验，
    #     agent 私自改 description/criteria 会因方向锁不匹配被抓到。
    goals = ledger.get("goals")
    if not isinstance(goals, dict) or not goals.get("items"):
        add("goal_loop_valid", True, "账本里还没有 goals（没有登记过目标），无对象可查", status="na")
    else:
        import hashlib as _hl
        import json as _json

        def _lock(desc, crit):
            blob = _json.dumps({"description": desc, "success_criteria": crit},
                               ensure_ascii=False, sort_keys=True, separators=(",", ":"))
            return _hl.sha256(blob.encode("utf-8")).hexdigest()

        g_errors: list[str] = []
        if goals.get("schema") != "goals/1":
            g_errors.append(f"goals.schema={goals.get('schema')}")
        seen_ids: set[str] = set()
        for goal in goals.get("items", []):
            if not isinstance(goal, dict):
                g_errors.append("goal 非对象")
                continue
            gid = str(goal.get("goal_id", ""))
            if not gid or gid in seen_ids:
                g_errors.append(f"goal_id 缺失或重复：{gid}")
            seen_ids.add(gid)
            status = goal.get("status")
            if status not in ("active", "paused", "achieved", "deactivated"):
                g_errors.append(f"{gid}:状态非法 {status}")
            mx, cur = goal.get("max_loops"), goal.get("current_loop")
            if not isinstance(mx, int) or isinstance(mx, bool) or not 1 <= mx <= 100:
                g_errors.append(f"{gid}:max_loops 非法 {mx}")
                continue
            if not isinstance(cur, int) or isinstance(cur, bool) or not 0 <= cur <= mx:
                g_errors.append(f"{gid}:current_loop 越界 {cur}/{mx}")
            # 终态纪律：已达成的必须停在合法轮次；失活的可未用尽预算（方向/验证失败）
            if status == "achieved" and cur < 1:
                g_errors.append(f"{gid}:achieved 但 current_loop=0")
            if status in ("achieved", "deactivated") and not goal.get("stop_reason"):
                g_errors.append(f"{gid}:终态缺 stop_reason")
            # 方向锁：当前描述/判据的摘要必须与创建时一致（唯一解入口是 goal-approve）
            expected = _lock(goal.get("description", ""), goal.get("success_criteria", []))
            if expected != goal.get("direction_lock"):
                g_errors.append(f"{gid}:方向锁不匹配（疑似 agent 改目标）")
            crit = goal.get("success_criteria")
            if not isinstance(crit, list) or not crit:
                g_errors.append(f"{gid}:success_criteria 为空")
            else:
                cids = [str(c.get("id", "")) for c in crit if isinstance(c, dict)]
                if len(cids) != len(crit) or any(not x for x in cids):
                    g_errors.append(f"{gid}:判据 id 缺失/重复")
                # v2.14.0：判据指标必须可机读且参数自洽，未知 metric 一律 fail。
                allowed = ("cap_level", "queue_empty", "invariant_all",
                           "method_version", "level_progress")
                for c in crit:
                    if not isinstance(c, dict):
                        g_errors.append(f"{gid}:判据非对象")
                        continue
                    m, op = str(c.get("metric", "")), str(c.get("op", ""))
                    if m not in allowed:
                        g_errors.append(f"{gid}:未知 metric={m}")
                    if m == "method_version":
                        if not str(c.get("target", "")) or not all(
                                p.isdigit() for p in str(c["target"]).split(".")):
                            g_errors.append(f"{gid}:method_version.target 非法")
                        if op not in ("gte", "gt", "eq", "ne", "lte", "lt",
                                      ">=", ">", "==", "!=", "<=", "<"):
                            g_errors.append(f"{gid}:method_version.op 非法")
                    if m == "level_progress":
                        if not str(c.get("target", "")):
                            g_errors.append(f"{gid}:level_progress 缺 code")
                        base = c.get("baseline")
                        if not isinstance(base, int) or isinstance(base, bool) or base < 0:
                            g_errors.append(f"{gid}:level_progress.baseline 非法")
            # 调整提议字段完整；已批准的提议才允许方向锁变化（锁已在上面核对）
            for p in goal.get("proposals", []):
                if not isinstance(p, dict):
                    g_errors.append(f"{gid}:提议非对象")
                    continue
                if p.get("status") not in ("pending", "approved", "rejected"):
                    g_errors.append(f"{gid}:{p.get('id')} 提议状态非法")
                for key in ("original_goal", "proposed_change", "rationale", "impact"):
                    if not str(p.get(key, "")):
                        g_errors.append(f"{gid}:{p.get('id')} 提议缺 {key}")
                if p.get("status") == "approved" and not p.get("approved_by"):
                    g_errors.append(f"{gid}:{p.get('id')} 已批准但无批准人")
        add("goal_loop_valid", not g_errors,
            (f"目标 {len(seen_ids)} 个 · 均锁方向" if not g_errors
             else f"错误={g_errors[:5]}"))

    # 31. 健康投影测试明细（v2.16.0）：sync-tests 更新 test_results 后若未重算
    #     生成器，analytics 的 detail 会停留在旧分子/分母。分数可能仍是 100%，
    #     但投影已经说谎，必须 fail-closed。
    tr_projection = ledger.get("test_results")
    if policy_err:
        add("analytics_test_results_detail_valid", False,
            f"投影宣告非法：{policy_err}")
    elif opted_out and tr_projection is not None:
        add("analytics_test_results_detail_valid", False,
            "已宣告 opt-out 却仍存在 test_results 投影")
    elif opted_out:
        add("analytics_test_results_detail_valid", True,
            "已宣告 opt-out：测试证据未投影", status="na")
    elif not isinstance(tr_projection, dict) or not isinstance(analytics, dict):
        add("analytics_test_results_detail_valid", True,
            "账本里还没有 test_results 投影或 analytics 区，无对象可查", status="na")
    else:
        from build_capability_model import round_half_up  # 局部导入：共用口径

        t_errors: list[str] = []
        cases = tr_projection.get("cases")
        summary = tr_projection.get("summary") or {}
        health_projection = analytics.get("health") or {}
        dims = health_projection.get("dimensions") or {}
        row = dims.get("test_pass_rate") or {}
        detail = row.get("detail")
        score = row.get("score")
        status = row.get("status")
        legacy = ("coverage" not in health_projection
                  and not any("status" in (x or {}) for x in dims.values()))
        if isinstance(cases, list) and cases:
            passed_count = sum(
                1 for c in cases
                if isinstance(c, dict) and c.get("status") == "pass")
            expected_detail = f"{passed_count}/{len(cases)}"
            expected_score = round_half_up(100 * passed_count / len(cases), 1)
            if status in ("na", None) and not (status is None and legacy):
                t_errors.append(f"有 cases 却标 status={status}")
            if score is None:
                t_errors.append("有 cases 却 score=null")
            elif abs(float(score) - expected_score) > 1e-9:
                t_errors.append(f"score={score}≠{expected_score}")
            if detail != expected_detail:
                t_errors.append(f"detail={detail}≠{expected_detail}")
            if summary.get("total") != len(cases):
                t_errors.append(f"summary.total={summary.get('total')}≠{len(cases)}")
            if summary.get("passed") != passed_count:
                t_errors.append(f"summary.passed={summary.get('passed')}≠{passed_count}")
        elif cases == [] or cases is None:
            if status != "na":
                t_errors.append(f"无 cases 却标 status={status}")
            if score is not None:
                t_errors.append(f"无 cases 却保留 score={score}")
            if detail != "n/a (未投影)":
                t_errors.append(f"detail={detail}≠n/a (未投影)")
            if not legacy and row.get("effective_weight") not in (0, 0.0):
                t_errors.append("n/a 的 effective_weight 非 0")
            if summary.get("total") != 0:
                t_errors.append(f"summary.total={summary.get('total')}≠0")
            if summary.get("passed") != 0:
                t_errors.append(f"summary.passed={summary.get('passed')}≠0")
            expected_detail = "n/a (未投影)"
        else:
            expected_detail = "n/a (schema 非法)"
            t_errors.append("test_results.cases 非数组")
        add("analytics_test_results_detail_valid", not t_errors,
            (f"测试明细一致：{expected_detail}" if not t_errors
             else f"错误={t_errors[:5]}"))

    # 32. 测试记录证据有效性（v2.30.0）：L4 证据必须与当前源码/测试报告对得上。
    #     四路并重 + 三态：无记录声明 → na；旧格式（缺机器字段）→ na；
    #     R2 优先对 source_digest（旧记录回退 source_sha256）；
    #     任一路对不上 → fail；范围内每份记录都对账通过 → pass。
    rec_status, rec_detail = check_test_record_evidence(
        repo_root, registry, caps, gov_dir)
    add("test_record_evidence_valid", rec_status == "pass", rec_detail,
        status=rec_status)

    # 35. agent_notes：只校验附注自身的结构与确认纪律，任何派生计算不读它。
    if "agent_notes" not in ledger:
        add("agent_notes_valid", True, "账本里还没有 agent_notes 区（没人写过附注），无对象可查", status="na")
    else:
        n_errors = note_errors(ledger, registry)
        add("agent_notes_valid", not n_errors, f"错误={n_errors[:5]}")

    # 30 的后置复核：achieved 是人批准的终态记录，校验器不改写它；但「当初达成」
    # 不等于「现在仍达成」。全部检查跑完后按当前账本复算已达成目标的判据，
    # 任一回退即把 goal_loop_valid 判红并点名目标与判据——偏差由工具暴露，不靠人盯。
    regressions = _goal_regressions(ledger, caps, results)
    if regressions:
        for row in results:
            if row["id"] == "goal_loop_valid":
                row.update(ok=False, status="fail",
                           detail=f"已达成目标判据回退={regressions[:5]}"
                                  + (f"；{row['detail']}" if row["status"] == "fail" else ""))
    return results


def _version_tuple(value) -> tuple[int, ...]:
    """与 scripts/goal_ledger.version_tuple 同语义（本文件须独立可复制，不跨目录 import）。"""
    parts = [int("".join(ch for ch in p if ch.isdigit()) or 0)
             for p in str(value or "").strip().split(".")]
    while parts and parts[-1] == 0:
        parts.pop()
    return tuple(parts)


def _goal_regressions(ledger: dict, caps: list, results: list[dict]) -> list[str]:
    """复算 status=achieved 目标的判据，返回已回退的「目标:判据(原因)」。

    口径与 goal_ledger.evaluate_criteria 一致；invariant_all 用本次其它检查的结果
    （排除 goal_loop_valid 自身，na 不算失败）。未知 metric 已由第 30 条拦截，这里跳过。
    """
    goals = ledger.get("goals")
    if not isinstance(goals, dict):
        return []
    by_code = {c.get("code"): c for c in caps if isinstance(c, dict)}
    fails = [r["id"] for r in results
             if r["status"] == "fail" and r["id"] != "goal_loop_valid"]
    queue = (ledger.get("capability_model") or {}).get("next_queue") or []
    current_version = (ledger.get("governance_meta") or {}).get("method_version", "0")

    def _level(code) -> int:
        try:
            return int((by_code.get(str(code)) or {}).get("level"))
        except (TypeError, ValueError):
            return -1

    out: list[str] = []
    for goal in goals.get("items") or []:
        if not isinstance(goal, dict) or goal.get("status") != "achieved":
            continue
        gid = goal.get("goal_id", "")
        for c in goal.get("success_criteria") or []:
            if not isinstance(c, dict):
                continue
            metric, op, cid = str(c.get("metric", "")), str(c.get("op", "")), c.get("id", "")
            gte = op in (">=", "gte")
            met, why = True, ""
            try:
                if metric == "invariant_all":
                    met, why = not fails, f"invariant fail={fails[:3]}"
                elif metric == "cap_level":
                    lv, need = _level(c.get("target")), int(c.get("value", 3))
                    met, why = (lv >= need if gte else lv == need), f"level={lv}"
                elif metric == "level_progress":
                    delta = max(_level(c.get("target")), 0) - int(c.get("baseline", 0))
                    need = int(c.get("value", 1))
                    met, why = (delta >= need if gte else delta == need), f"delta={delta}"
                elif metric == "queue_empty":
                    met, why = not queue, f"next_queue={len(queue)}"
                elif metric == "method_version":
                    a, b = _version_tuple(current_version), _version_tuple(c.get("target"))
                    met = {"gte": a >= b, ">=": a >= b, "gt": a > b, ">": a > b,
                           "eq": a == b, "==": a == b, "ne": a != b, "!=": a != b,
                           "lte": a <= b, "<=": a <= b, "lt": a < b, "<": a < b}.get(op, False)
                    why = f"method_version={current_version}"
            except (TypeError, ValueError):
                met, why = False, "判据参数非法"
            if not met:
                out.append(f"{gid}:{cid}({why})")
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--root", default=".", help="仓库根目录（默认当前目录）")
    ap.add_argument("--ledger", help="账本路径（默认 <root>/governance/DECISION_LEDGER.json）")
    ap.add_argument("--registry", help="registry.json 路径（默认 <root>/governance/registry.json）")
    ap.add_argument("--board", help="看板 HTML 路径（默认由 board_path.resolve 解析）")
    ap.add_argument("--json", action="store_true", help="输出 JSON")
    ap.add_argument("--strict", action="store_true", help="有 fail 时返回退出码 1")
    ap.add_argument("--require-active", action="store_true",
                    help="na（能力未启用）也算失败，用于逐步收紧治理成熟度")
    args = ap.parse_args()

    repo_root = Path(args.root).resolve()
    ledger_path = Path(args.ledger) if args.ledger else repo_root / "governance" / "DECISION_LEDGER.json"
    reg_path = Path(args.registry) if args.registry else repo_root / "governance" / "registry.json"
    # --board 显式指定 与「默认解析不到看板」是两种语义，必须分开传给 verify()：
    # 前者是配置错误（fail），后者是合法未启用（na）。见 verify() 的 board_specified。
    board_specified = bool(args.board)
    board_path = Path(args.board) if args.board else board_resolve(repo_root)
    if managed_by_blueprint(repo_root) and not is_default_registry(repo_root, reg_path):
        print(drift_message("--registry 指向别的档"), file=sys.stderr)
        raise SystemExit(2)

    try:
        ledger = json.loads(Path(ledger_path).read_text())
    except (OSError, json.JSONDecodeError) as exc:
        print(f"无法读取账本: {exc}")
        raise SystemExit(2)
    registry = json.loads(reg_path.read_text()) if reg_path.exists() else None

    results = verify(repo_root, ledger, registry, board_path, ledger_path.parent,
                     board_specified=board_specified)
    passed = sum(1 for r in results if r["status"] == "pass")
    na = sum(1 for r in results if r["status"] == "na")
    failed = sum(1 for r in results if r["status"] == "fail")
    inactive = [r["id"] for r in results if r["status"] == "na"]
    blocking = failed + (na if args.require_active else 0)

    if args.json:
        print(json.dumps({
            "passed": passed, "failed": failed, "na": na,
            "all_ok": failed == 0,
            "all_active": na == 0,
            "activation": {"inactive": inactive,
                           "note": "na = 能力未启用，不计入 pass；--require-active 可判失败"},
            "checks": results,
        }, ensure_ascii=False, indent=2))
    else:
        for r in results:
            mark = {"pass": "PASS", "fail": "FAIL", "na": "NA  "}[r["status"]]
            print(f"[{mark}] {r['id']}" + (f" — {r['detail']}" if r["detail"] else ""))
        print(f"\n{passed}/{len(results)} 检查通过" +
              (f"，{failed} 失败" if failed else "") +
              (f"，{na} 未启用（na）" if na else ""))
        if inactive:
            print("未启用：" + "；".join(
                f"{r['id']}（{(r['detail'] or '该能力未启用').strip()[:70]}）"
                for r in results if r["status"] == "na"))
            print("  na 的含意：该能力还没接上数据或没启用，不是失败也不算通过；"
                  "补上对应证据后会自动变成 pass，--require-active 可把它判成失败。")

    if args.strict and blocking:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
