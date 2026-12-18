"""整体「目标 × 现状」快照：把人点头的目标与账本派生的现状摆在一起。

为什么需要这一层
----------------
模块图样板（``blueprint/module_row.py``）里「目标」那一列是空的——账本
``goals.items`` 目前是空数组，**不能拿现状或规划冒充目标**。但人确实已经
在 ``intent.json`` 里定义并点头确认了本轮目标（带机读成功判据与确认摘要）。

本模块把这两件事分开处理，不撒谎：

* **目标侧**读 ``intent.json`` 的 ``goal`` + ``confirmation``，并经
  :func:`blueprint.gate.evaluate` 判定确认门是否仍作数（人没点头 / 摘要失锁
  就如实标出，不给绿）；
* **现状侧**读账本 ``DECISION_LEDGER.json`` 的派生事实（完成度、等级分布、
  决策数、能力数、方法版本、护栏结果），判据达成度由既有的
  :func:`scripts.goal_ledger.evaluate_criteria` 实算，不在本模块重造判定。

**目标来源随登记状态切换**：未登记时读 intent（人已确认）并在页面上标出
诚实边界；经网关正式登记进账本后自动切到账本口径，intent 只用于过确认门
与一致性核对。模型始终用 ``registered`` 记录当前是哪一种，图上也写明，
避免看着像单一事实源其实不是。

纪律
----
纯标准库、只读输入、不写文件；同一输入必得同一摘要；判据引用不存在的能力
或护栏未提供时 fail-closed（判未达成），不猜一个绿出来。
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from blueprint.gate import evaluate as gate_evaluate  # noqa: E402
from scripts.goal_ledger import evaluate_criteria  # noqa: E402

SCHEMA = "blueprint-goal-snapshot/1"

#: 判据指标 → 人话说法（措辞沿用 goals/1 的指标定义，不另发明）。
METRIC_LABEL: dict[str, str] = {
    "cap_level": "能力等级",
    "queue_empty": "队列清空",
    "invariant_all": "护栏全绿",
    "method_version": "方法版本",
    "level_progress": "层级进度",
}

#: 达成度档次。颜色在渲染器复用项目既有四态色板，不另发明。
#: met=True 绿；met=False 红；evaluate_criteria 返回 met=False 一律如实显示。
VERDICT_LABEL = {True: "已达成", False: "未达成"}

#: 指标 → 期望值的人话。只做格式翻译，不改判据语义。
_METRIC_EXPECT = {
    "cap_level": lambda c: f"能力 {c.get('target')} 等级 ≥ {c.get('value')}",
    "queue_empty": lambda c: "next_queue 为空（没有待办积压）",
    "invariant_all": lambda c: "护栏检查全部通过（无 fail）",
    "method_version": lambda c: f"方法版本 ≥ {c.get('target')}",
    "level_progress": lambda c: (
        f"{c.get('target')} 从基线 {c.get('baseline')} 提升 "
        f"≥ {c.get('value')} 级"),
}


class GoalSnapshotError(ValueError):
    """输入不自洽时抛出——fail-closed，不画一张假装自洽的图。"""

    def __init__(self, problems: Any) -> None:
        self.problems = [str(p) for p in problems]
        super().__init__("；".join(self.problems))


def _expect_text(criterion: dict) -> str:
    metric = str(criterion.get("metric") or "")
    fn = _METRIC_EXPECT.get(metric)
    if fn:
        try:
            return fn(criterion)
        except (TypeError, ValueError):
            pass
    return f"{metric or '未知'} {json.dumps(criterion, ensure_ascii=False)}"


def _summary_of(ledger: dict) -> dict:
    """现状页眉的一行统计，全部来自账本派生字段。"""
    cm = (ledger or {}).get("capability_model") or {}
    sm = cm.get("summary") or {}
    caps = [c for p in cm.get("projects", []) for m in p.get("modules", [])
            for c in m.get("caps", []) if isinstance(c, dict)]
    gov = (ledger or {}).get("governance_meta") or {}
    return {
        "completion": sm.get("overall_completion", ""),
        "level_distribution": dict(sm.get("level_distribution") or {}),
        "decisions": len((ledger or {}).get("entries") or []),
        "capabilities": len(caps),
        "method_version": gov.get("method_version", ""),
        "work_items": len((ledger or {}).get("work_items") or []),
        "queue": len(cm.get("next_queue") or []),
    }


# 取决于本机运行时状态（被 .gitignore 的 .workbuddy/ 安装副本与 ASSET_MANIFEST.json）的检查：
# 本机装了判 pass、干净 clone 没装判 na。提交的快照若把它算进去，干净 clone 永远重算不出同一份。
# 所以只在「没坏」时一律记 na；真的判 fail（本机副本被改坏）仍如实计入。
ENV_DEPENDENT_CHECKS = frozenset({"installed_assets_binding"})


def _canonical_checks(checks: list[dict]) -> list[dict]:
    out = []
    for r in checks:
        if r.get("id") in ENV_DEPENDENT_CHECKS and str(r.get("status")) != "fail":
            r = {**r, "status": "na"}
        out.append(r)
    return out


def _verify_facts(checks: list[dict] | None) -> dict:
    if not isinstance(checks, list):
        return {"available": False, "pass": 0, "fail": 0, "na": 0,
                "fails": [], "note": "护栏结果未提供"}
    checks = _canonical_checks(checks)
    passed = sum(1 for r in checks if str(r.get("status")) == "pass")
    failed = sum(1 for r in checks if str(r.get("status")) == "fail")
    na = sum(1 for r in checks if str(r.get("status")) == "na")
    return {
        "available": True,
        "pass": passed, "fail": failed, "na": na,
        "fails": [str(r.get("id")) for r in checks
                  if str(r.get("status")) == "fail"],
        "note": "",
    }


def build_goal_snapshot(*, intent: dict, ledger: dict,
                        verify_checks: list[dict] | None = None,
                        sources: dict[str, str] | None = None) -> dict:
    """组装「整体目标 × 现状」快照（``blueprint-goal-snapshot/1``）。

    :param intent: ``intent.json``（人已点头的目标在 ``goal`` 段）
    :param ledger: 主账本 ``DECISION_LEDGER.json``
    :param verify_checks: 护栏检查结果 ``[{id,status,detail}]``，喂给
        ``invariant_all`` 判据；不传则该判据 fail-closed 判未达成
    :param sources: 输入文件摘要（{相对路径: sha256}），页脚标可复算信息
    :raises GoalSnapshotError: 目标缺描述 / 缺机读判据 / 账本目标与目标冲突
    """
    problems: list[str] = []
    goal = (intent or {}).get("goal") or {}
    description = str(goal.get("description") or "").strip()
    criteria = goal.get("success_criteria") or []
    if not description:
        problems.append("intent.goal.description 为空：没有目标可画")
    if not isinstance(criteria, list) or not criteria:
        problems.append("intent.goal.success_criteria 为空：没有可复算的判据")
    if any(not isinstance(c, dict) for c in criteria):
        problems.append("success_criteria 存在非对象项")

    # 账本里若已登记目标，以账本为准；两者并存时如实报冲突，不私自选一个。
    ledger_goals = ((ledger or {}).get("goals") or {}).get("items") or []
    registered_goals = [g for g in ledger_goals if isinstance(g, dict)]
    if len(registered_goals) > 1:
        problems.append(f"账本登记了 {len(registered_goals)} 个目标：需人工澄清哪个是整体目标")
    if registered_goals and description:
        rg = registered_goals[0]
        if str(rg.get("description") or "").strip() != description:
            problems.append("账本 goals.items 的目标描述与 intent.goal 不一致：请人重新确认")
    if problems:
        raise GoalSnapshotError(problems)

    gate = gate_evaluate(intent)
    if gate.get("state") != "confirmed":
        problems.append(f"确认门状态为 {gate.get('state')}：{gate.get('reasons')}")
        raise GoalSnapshotError(problems)

    # 目标已登记进账本后，目标侧一律改读账本——intent 只用来过确认门与
    # 核对一致性。这样图才真正是「账本单一事实源」视图，而不是两份数据
    # 恰好相同的侥幸。上面的冲突校验保证切换时不会悄悄换掉目标内容。
    registered = bool(registered_goals)
    if registered:
        rg = registered_goals[0]
        description = str(rg.get("description") or "").strip()
        if rg.get("success_criteria"):
            criteria = rg["success_criteria"]

    # 判据实算：只喂护栏结果给 invariant_all，其余从账本读。
    eval_goal = {"description": description, "success_criteria": criteria}
    if verify_checks is not None:
        eval_goal["_verify_detail"] = {"checks": verify_checks}
    verdict = evaluate_criteria(ledger, eval_goal)

    crit_rows: list[dict] = []
    for raw, result in zip(criteria, verdict.get("criteria") or []):
        metric = str(raw.get("metric") or "")
        crit_rows.append({
            "id": str(raw.get("id") or ""),
            "metric": metric,
            "metric_label": METRIC_LABEL.get(metric, metric),
            "expect": _expect_text(raw),
            "current": str(result.get("reason") or ""),
            "met": bool(result.get("met")),
            "label": VERDICT_LABEL[bool(result.get("met"))],
        })

    summary = _summary_of(ledger)
    verify = _verify_facts(verify_checks)
    model = {
        "schema": SCHEMA,
        "root": ".",
        "goal": {
            "description": description,
            "criteria": crit_rows,
            "approved_by": gate.get("approved_by") or "",
            "approved_at": gate.get("approved_at") or "",
            "goal_sha256": gate.get("goal_sha256") or "",
            "confirmed_goal_sha256": gate.get("confirmed_goal_sha256") or "",
        },
        "gate": {
            "state": gate.get("state"),
            "locked": gate.get("goal_sha256") == gate.get("confirmed_goal_sha256"),
        },
        "registered": registered,
        "verdict": {
            "met_count": verdict.get("met_count", 0),
            "total": verdict.get("total", 0),
            "all_met": bool(verdict.get("all_met")),
        },
        "current": summary,
        "verify": verify,
        "sources": dict(sources or {}),
    }
    model["digest"] = _digest(model)
    return model


def file_digest(path: str | Path) -> str:
    """输入文件的 sha256（页脚的可复算信息）。"""
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def _digest(model: dict) -> str:
    payload = {k: v for k, v in model.items() if k != "digest"}
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def check_goal_snapshot(model: dict) -> list[str]:
    """模型自检：返回问题清单，空列表＝通过。"""
    problems: list[str] = []
    if not isinstance(model, dict):
        return ["模型必须是对象"]
    if model.get("schema") != SCHEMA:
        problems.append(f"schema 应为 {SCHEMA}")
    if model.get("root") != ".":
        problems.append("root 应为 '.'")
    for row in model.get("goal", {}).get("criteria") or []:
        if not isinstance(row.get("met"), bool):
            problems.append(f"判据 {row.get('id')} 的 met 不是布尔")
        if not row.get("expect") or not row.get("current"):
            problems.append(f"判据 {row.get('id')} 缺期望或现状")
    v = model.get("verdict") or {}
    rows = model.get("goal", {}).get("criteria") or []
    if int(v.get("met_count", -1)) != len([r for r in rows if r.get("met")]):
        problems.append("达成计数与判据明细对不上")
    if model.get("digest") != _digest(model):
        problems.append("数据摘要与模型内容对不上（模型被手改过？）")
    return problems
