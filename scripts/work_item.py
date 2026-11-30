#!/usr/bin/env python3
"""规划待办 → 账本工作项：把 planner 的待办清单落成 ``work_items`` 的纯函数层。

第一性原理
----------
``planner/plan.py`` 能把一句人话变成待办清单（``build_todos``），但那些待办
**只活在印出来的 JSON 里**：从不进入账本 ``work_items[]``。于是看板看不到
「下一步做什么」，``goal_loop`` 的 ``queue_empty`` 判据也算不出真值，
AI 执行者拿不到可落地的工单——**造好了但没接上**。

本模块补这条线，但**不开后门**：账本写入的唯一入口仍是网关
（``scripts/agent_gateway.py`` 的 ``work-item-sync`` 动作：单写者 + CAS +
人批准 + 审计链）。本模块只负责「算」，不负责「写」——不读文件、不写盘、
不 import 网关（避免循环依赖）。

纯函数纪律
----------
- 同一份 plan 重复跑得到同一批 id：id 是 ``f(能力码, 待办类型, 目标)`` 的
  确定性摘要，**不用时间戳、不用随机数**；
- 幂等：同一个 todo 已落过账就不重复落（判据是 **id 存在性**，理由见
  :func:`sync_work_items`）；``derived_from.fingerprint`` 只用来**报漂移**，
  漂移既不产生重复条目，也不覆盖已落账的人填字段；
- fail-closed：plan 结构坏 / 待办类型未知 / 关闭条件缺失 → 抛 ValueError，
  由调用方拒绝落账，**绝不落一条坏数据进账本**。

关闭条件（close_condition）
--------------------------
四种待办各有各的关闭条件——不抄成同一个 ``capability_verified``：

======================= ============================== ====================
待办类型                 close_condition                 判据
======================= ============================== ====================
补证据文件               ``file_exists``                 文件回到仓库里
重跑取证                 ``manual`` / evidence_retaken    摘要要重新取过
补摘要绑定               ``manual`` / evidence_digest_bound 摘要要绑上
确认归属                 ``manual`` / owner_confirmed     归属只能人确认
======================= ============================== ====================

为什么不用 ``capability_verified``：它的判据是「能力已升为 verified」，而
verified 与「这条证据的摘要是否新鲜」**不是一回事**。本仓里
``METHOD.GOV.BOARD.11`` 已是 verified，它的证据却是 ``path_only``——拿
``capability_verified`` 当关闭条件，工作项一落账就「条件已满足却仍 open」，
账本自己先判红。故：能用机器判的用 ``file_exists``，其余三种诚实写成人工判定，
并各自写明要人工确认什么（``gate`` 字段）。

严重度（severity）
------------------
规则是「不修这条，账本的哪句话会说谎」：

- 补证据文件 / 重跑取证 → ``high``：账本声称证据文件在（或内容还是那份），
  实际不是 → 说谎；
- 补摘要绑定 → ``med``：账本只声称路径，没声称内容 → 没说谎，只是没证明；
- 确认归属 → ``low``：账本没说归属，只是没落点。

退出码不适用（纯库）；错误一律抛 ValueError，由调用方 fail-closed。
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:          # 允许从任意工作目录 import 本包
    sys.path.insert(0, str(_ROOT))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from planner.plan import (            # noqa: E402  （待办类型的唯一定义处）
    TODO_ADD_FILE,
    TODO_BIND_DIGEST,
    TODO_CONFIRM_OWNER,
    TODO_KINDS,
    TODO_RETAKE,
    SCHEMA as PLAN_SCHEMA,
)

from work_panel import cap_index, valid_scopes   # noqa: E402  （能力码口径不重造）

# 规划产出的待办用独立 source：不与绑定门禁的 "derived" 混在一起——
# 绑定门禁只管 source=derived 的条目，规划待办不该被它改写或顺手关掉。
SOURCE_PLANNED = "planned"

# 工作项 id 前缀：与 W-BIND-（绑定门禁）、W-TODO-／W-ISSUE-（人工增删）分开。
ID_PREFIX = "W-PLAN-"

# 待办类型 → id 里的语义前缀 + 严重度 + 关闭条件的 gate 名。
KIND_TOKEN = {
    TODO_RETAKE: "RETAKE",
    TODO_BIND_DIGEST: "BIND",
    TODO_ADD_FILE: "FILE",
    TODO_CONFIRM_OWNER: "OWNER",
}

SEVERITY = {
    TODO_ADD_FILE: "high",
    TODO_RETAKE: "high",
    TODO_BIND_DIGEST: "med",
    # 「归属不清」不是小事：证据强度实测里三个 L5 能力点（BOARD.11 /
    # VISUAL.12 / WORKBENCH.13）共用同一份证据，正是归属被冒领——它们的
    # 绿灯是假的。落点不明就动手 = 改错地方，所以与缺文件/重取证据同级。
    TODO_CONFIRM_OWNER: "high",
}

# 关闭条件：kind 只用账本工作台认识的三种（manual / capability_verified /
# file_exists），差别写在 gate 与附加字段上。
CLOSE_CONDITION = {
    TODO_ADD_FILE: {"kind": "file_exists"},
    TODO_RETAKE: {"kind": "manual", "gate": "evidence_retaken"},
    TODO_BIND_DIGEST: {"kind": "manual", "gate": "evidence_digest_bound"},
    TODO_CONFIRM_OWNER: {"kind": "manual", "gate": "owner_confirmed"},
}

# 计划里出现的目标类型：这几个待办的 target 是文件路径；确认归属的 target
# 是能力码本身（不挂 path 引用）。
PATH_TARGET_KINDS = (TODO_RETAKE, TODO_BIND_DIGEST, TODO_ADD_FILE)

# 确认凭据的四个字段（留空也算「没有确认」，不留空串假装有）。
CONFIRMATION_FIELDS = ("approved_by", "at", "restatement_sha256", "goal_sha256")

OWNER_NOTE = "规划待办自动生成，待认领；完成后按关闭条件关闭"


def _canonical(payload) -> str:
    """规范化 JSON：同输入必得同输出（可复算的前提）。"""
    return json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))


def _sha256(text: str, length: int = 64) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:length]


def work_item_id(code: str, kind: str, target: str) -> str:
    """稳定可复算的 id：``W-PLAN-<能力码>-<待办类型>-<摘要8位>``。

    摘要只由（能力码, 待办类型, 目标）决定：同一份 plan 重跑得到同一个 id，
    同一能力的不同待办类型也不会撞。没有时间戳、没有随机数。
    """
    digest = _sha256(_canonical({"code": code, "kind": kind, "target": target}), 8)
    token = KIND_TOKEN.get(kind)
    if token is None:
        raise ValueError(f"未知待办类型 {kind!r}（合法：{list(TODO_KINDS)}）")
    return f"{ID_PREFIX}{str(code).replace('.', '-')}-{token}-{digest}"


def fingerprint(item: dict) -> str:
    """条目内容的摘要：用于**报漂移**，不用于判重。"""
    return _sha256(_canonical({
        "code": item.get("scope", ""),
        "kind": item.get("derived_from", {}).get("todo_kind", ""),
        "target": item.get("derived_from", {}).get("target", ""),
        "detail": item.get("detail", ""),
        "severity": item.get("severity", ""),
        "close_condition": item.get("close_condition", {}),
    }))


def _close_condition(kind: str, code: str, target: str) -> dict:
    spec = CLOSE_CONDITION.get(kind)
    if spec is None:
        raise ValueError(f"未知待办类型 {kind!r}（合法：{list(TODO_KINDS)}）")
    cond = dict(spec)
    if cond["kind"] == "file_exists":
        cond["path"] = str(target)
    else:
        cond["target"] = str(target)
        cond["capability"] = str(code)
    return cond


def _confirmation(confirmation: dict | None) -> dict:
    """确认快照：调用方传入，没传就留空字段（不假装有确认）。"""
    conf = confirmation if isinstance(confirmation, dict) else {}
    out: dict = {}
    for field in CONFIRMATION_FIELDS:
        value = conf.get(field, "")
        out[field] = str(value) if isinstance(value, (str, int, float)) else ""
    return out


def build_work_items(plan: dict, *, source: str = SOURCE_PLANNED,
                     confirmation: dict | None = None) -> list[dict]:
    """``planner-plan/1`` → 账本工作项条目（纯函数，不读文件不写盘）。

    结构坏 / 待办类型未知 / 关闭条件缺失 → 抛 ValueError（调用方 fail-closed，
    绝不落一条坏数据进账本）。同一份 plan 里重复的 todo（同一 id）只留第一条。
    """
    if not isinstance(plan, dict):
        raise ValueError("plan 必须是对象")
    if plan.get("schema") != PLAN_SCHEMA:
        raise ValueError(f"plan schema 应为 {PLAN_SCHEMA}，实际 {plan.get('schema')!r}")
    targets = plan.get("targets")
    if not isinstance(targets, list):
        raise ValueError("plan.targets 必须是数组")

    conf = _confirmation(confirmation)
    intent = str(plan.get("intent", ""))
    items: list[dict] = []
    seen: set[str] = set()

    for target in targets:
        if not isinstance(target, dict):
            raise ValueError("plan.targets 元素必须是对象")
        code = target.get("code")
        if not isinstance(code, str) or not code.strip():
            raise ValueError("plan.targets[].code 必须是非空字符串")
        code = code.strip()
        todos = target.get("todos")
        if not isinstance(todos, list):
            raise ValueError(f"{code}: todos 必须是数组")
        for todo in todos:
            if not isinstance(todo, dict):
                raise ValueError(f"{code}: todo 必须是对象")
            kind = todo.get("kind")
            if kind not in TODO_KINDS:
                raise ValueError(
                    f"{code}: 未知待办类型 {kind!r}（合法：{list(TODO_KINDS)}）")
            target_path = todo.get("target")
            if not isinstance(target_path, str) or not target_path.strip():
                raise ValueError(f"{code}: todo.target 必须是非空字符串")
            target_path = target_path.strip()
            detail = todo.get("detail")
            detail = detail.strip() if isinstance(detail, str) else ""

            wid = work_item_id(code, kind, target_path)
            if wid in seen:                     # 同一份 plan 里重复的 todo
                continue
            seen.add(wid)

            refs = [{"kind": "capability", "value": code}]
            if kind in PATH_TARGET_KINDS:
                refs.append({"kind": "path", "value": target_path})

            item = {
                "id": wid,
                "kind": "todo",
                "scope": code,
                "status": "open",
                "severity": SEVERITY[kind],
                "title": f"{kind}：{target_path}（{code}）",
                "detail": detail,
                "owner": "",
                "owner_note": OWNER_NOTE,
                "refs": refs,
                "source": source,
                "derived_from": {
                    "code": code,
                    "todo_kind": kind,
                    "target": target_path,
                    "plan_schema": PLAN_SCHEMA,
                    "intent": intent,
                    "rule": "planner 规划待办 → 账本工作项 (v1.0.0)",
                },
                "close_condition": _close_condition(kind, code, target_path),
                "confirmation": conf,
            }
            item["derived_from"]["fingerprint"] = fingerprint(item)
            items.append(item)
    return items


def _existing_index(ledger: dict) -> dict:
    out: dict = {}
    for item in ledger.get("work_items") or []:
        if isinstance(item, dict) and isinstance(item.get("id"), str):
            out[item["id"]] = item
    return out


def plan_work_items(ledger: dict, plan: dict, *,
                    source: str = SOURCE_PLANNED,
                    confirmation: dict | None = None) -> dict:
    """账本 + 规划 → 落账预演报告（纯函数，**不改账本**）。

    报告分四类，一类都不静默吞掉：

    - ``created``：要新建的条目；
    - ``skipped``：id 已存在（同一个 todo 已落过账，不重复落）；
    - ``stale``：id 已存在但内容摘要变了（漂移，报出来但不覆盖）；
    - ``rejected``：能力码在账本里不存在（落进去会让账本自己判红，拒绝）。
    """
    items = build_work_items(plan, source=source, confirmation=confirmation)
    existing = _existing_index(ledger)
    codes = set(cap_index(ledger))
    scopes = valid_scopes(ledger)

    created: list[dict] = []
    skipped: list[str] = []
    stale: list[str] = []
    rejected: list[dict] = []
    for item in items:
        wid = item["id"]
        code = item["scope"]
        if code not in codes or code not in scopes:
            rejected.append({"id": wid, "code": code,
                             "reason": f"能力码 {code} 不在账本能力清单里"})
            continue
        old = existing.get(wid)
        if old is not None:
            skipped.append(wid)
            old_fp = (old.get("derived_from") or {}).get("fingerprint")
            if old_fp and old_fp != item["derived_from"]["fingerprint"]:
                stale.append(wid)
            continue
        created.append(item)

    return {
        "schema": "planner-work-items/1",
        "source": source,
        "planned": len(items),
        "created": created,
        "created_count": len(created),
        "skipped": skipped,
        "skipped_count": len(skipped),
        "stale": stale,
        "stale_count": len(stale),
        "rejected": rejected,
        "rejected_count": len(rejected),
    }


def sync_work_items(ledger: dict, plan: dict, *,
                    source: str = SOURCE_PLANNED,
                    confirmation: dict | None = None) -> tuple[dict, dict]:
    """账本 + 规划 → (新账本, 报告)。**只写新增的**，其余原样保留。

    幂等判据是 **id 存在性**：id 由（能力码, 待办类型, 目标）确定性算出，
    同一个 todo 永远同一个 id；id 已在账本里 = 这个 todo 已经落过账 = 不重复落。
    为什么不用「内容指纹」判重：内容（detail 文案）会随规划器措辞变化，
    拿它当主键会让同一个 todo 反复长出新条目——那是重复工单，不是幂等。
    指纹只用来**报漂移**：同一 id 但内容变了，说明规划侧改了说法，
    报出来让人决定要不要更新，**不自动覆盖**已落账条目（人填的字段不能被机器抹掉）。
    """
    report = plan_work_items(ledger, plan, source=source, confirmation=confirmation)
    if report["created"]:
        items = ledger.get("work_items")
        if not isinstance(items, list):
            items = []
        items.extend(report["created"])
        ledger["work_items"] = items
    return ledger, report
