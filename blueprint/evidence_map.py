"""证据图：把「哪个绿灯名不副实」变成一张能驱动迭代的图。

为什么需要这一层
----------------
现有 32 条护栏查「证据在不在、对不对得上」，全绿。但 ``scripts/evidence_strength.py``
揭示了另一个维度：三个 L5 能力点（BOARD.11 / VISUAL.12 / WORKBENCH.13）**共用同一
对实现与测试文件**，三份测试记录除标题外逐字相同——它们的「绿灯」靠的是看板骨架
检查，不是自己的证据。更关键的是：**这三个失败点没有任何 work_items / next_queue
对应**，治理链路看不见它们，所以永远不会被人排进下一轮。

本模块做两件事，且不重造判定：

1. 直接消费 :func:`scripts.evidence_strength.evaluate` 的 ``verdict`` / ``s1..s3``，
   只做翻译与人话建议；
2. 把每个失败点**关联到账本已有工作项与队列**，让图能回答「这个红灯进待办了吗」。
   没有就如实标「未进待办」，并给出下一步建议——**但不自动写工作项**：账本写入
   必须走网关 + 人批准，图只指出问题，不替人拍板。

纪律
----
纯标准库、只读输入、不写文件；同一输入必得同一摘要；配色复用证据四态色板；
判定不在这里实现（改判定请改 evidence_strength.py，图随之变）。
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path
from typing import Any

_ROOT = Path(__file__).resolve().parents[1]
for _p in (str(_ROOT), str(_ROOT / "scripts")):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from evidence_strength import evaluate as strength_evaluate  # noqa: E402

SCHEMA = "blueprint-evidence-map/1"

#: 三道判据的固定顺序与中文说法（措辞取自 evidence_strength.py 的 S1/S2/S3）。
CHECKS: tuple[tuple[str, str], ...] = (
    ("s1", "证据独特"),
    ("s2", "载体行使"),
    ("s3", "断言归属"),
)

#: 判定 → 健康档。颜色在渲染器复用既有四态色板，不另发明。
HEALTH_OF: dict[str, tuple[str, str, str]] = {
    "fail": ("attention", "名不副实", "bound_mismatch"),
    "na": ("idle", "未启用", "missing"),
    "pass": ("solid", "证据扎实", "bound_match"),
}
HEALTH_ORDER: tuple[str, ...] = ("attention", "idle", "solid")

#: 给人看的下一步建议——只建议，不落盘、不替人批准。
_NEXT_ACTION = {
    ("fail", False): "未进待办：建议由人批准建立工作项，先拆开共用证据",
    ("fail", True): "已在待办：按工作项对账闭环",
    ("na", False): "尚未声明 L4 记录：先补契约与测试声明",
    ("na", True): "已在待办：按工作项补记录",
    ("pass", False): "证据扎实，保持",
    ("pass", True): "证据扎实，待办按原计划推进",
}


class EvidenceMapError(ValueError):
    """输入不自洽时抛出——fail-closed，不画一张假装自洽的图。"""

    def __init__(self, problems: Any) -> None:
        self.problems = [str(p) for p in problems]
        super().__init__("；".join(self.problems))


def _ledger_caps(ledger: dict) -> dict[str, dict]:
    out: dict[str, dict] = {}
    model = (ledger or {}).get("capability_model") or {}
    for project in model.get("projects") or []:
        for module in project.get("modules") or []:
            for cap in module.get("caps") or []:
                if isinstance(cap, dict) and cap.get("code"):
                    out[str(cap["code"])] = dict(cap)
    return out


def _work_index(ledger: dict) -> dict[str, list[dict]]:
    out: dict[str, list[dict]] = {}
    for item in (ledger or {}).get("work_items") or []:
        if isinstance(item, dict) and item.get("scope"):
            out.setdefault(str(item["scope"]), []).append({
                "id": str(item.get("id") or ""),
                "status": str(item.get("status") or ""),
                "severity": str(item.get("severity") or ""),
                "title": str(item.get("title") or ""),
            })
    return out


def build_evidence_map(*, root: Path | str, registry: dict, ledger: dict,
                       sources: dict[str, str] | None = None) -> dict:
    """组装证据图模型（``blueprint-evidence-map/1``）。

    :param root: 仓库根（诊断要读源码与测试档，必须是真实路径）
    :param registry: ``registry.json``（能力点声明）
    :param ledger: 主账本（等级 / 待办 / 队列）
    :param sources: 输入文件摘要，页脚标可复算信息
    :raises EvidenceMapError: 诊断能力码与账本能力码对不上时（fail-closed）
    """
    problems: list[str] = []
    root_path = Path(root).resolve()
    diagnosed = strength_evaluate(root_path, registry) or []
    led = _ledger_caps(ledger)
    work = _work_index(ledger)
    queue = {
        str(q.get("code")): q
        for q in ((ledger or {}).get("capability_model") or {}).get("next_queue") or []
        if isinstance(q, dict) and q.get("code")
    }

    diag_codes = {str(x.get("code") or "") for x in diagnosed}
    for code in sorted(diag_codes - set(led)):
        problems.append(f"诊断里有能力点 {code}，账本 capability_model 里没有")
    for code in sorted(set(led) - diag_codes):
        problems.append(f"账本有能力点 {code}，证据强度诊断里没有")
    if problems:
        raise EvidenceMapError(problems)

    rows: list[dict] = []
    for item in diagnosed:
        code = str(item.get("code") or "")
        cap = led.get(code) or {}
        verdict = str(item.get("verdict") or "")
        health, health_label, color_key = HEALTH_OF.get(
            verdict, ("idle", "未启用", "missing"))
        work_items = work.get(code) or []
        in_queue = code in queue
        q = queue.get(code)
        has_plan = bool(work_items) or in_queue
        checks = [
            {
                "id": sid,
                "title": title,
                "status": str(item.get(sid) or ""),
                "detail": str(item.get(f"{sid}_detail") or ""),
            }
            for sid, title in CHECKS
        ]
        exercised = item.get("exercised") or {}
        rows.append({
            "code": code,
            "name": str(cap.get("name") or item.get("domain") or code),
            "domain": str(item.get("domain") or ""),
            "level": str(cap.get("level_code") or ""),
            "tier": str(cap.get("evidence_tier") or ""),
            "binding_status": str(cap.get("binding_status") or ""),
            "verdict": verdict,
            "health": health,
            "health_label": health_label,
            "color_key": color_key,
            "checks": checks,
            "cases": int(item.get("cases") or 0),
            "own_methods": int(item.get("own_methods") or 0),
            "carrier_ratio": float(item.get("carrier_ratio") or 0.0),
            "impl": [str(x) for x in (item.get("impl") or [])],
            "tests": [str(x) for x in (item.get("tests") or [])],
            "competitors": [str(x) for x in (item.get("competitors") or [])],
            "exercised": {
                str(k): [str(p) for p in v]
                for k, v in (exercised.items() if isinstance(exercised, dict) else [])
            },
            "carrier_form": str(item.get("carrier_form") or ""),
            "work_items": work_items,
            "in_queue": in_queue,
            "queue": ({"code": code,
                       "action": str(q.get("action") or ""),
                       "level": str(q.get("level") or ""),
                       "target_level": str(q.get("target_level") or "")} if q else None),
            "in_plan": has_plan,
            "next_action": _NEXT_ACTION[(verdict, has_plan)],
        })

    # 首屏排序：红灯在前，其次未启用，最后扎实；同档按用例数多的在前。
    rank = {h: i for i, h in enumerate(HEALTH_ORDER)}
    rows.sort(key=lambda r: (rank.get(r["health"], 99), -r["cases"], r["code"]))

    counts = {h: len([r for r in rows if r["health"] == h]) for h in HEALTH_ORDER}
    unplanned = [r["code"] for r in rows
                 if r["verdict"] == "fail" and not r["in_plan"]]
    model = {
        "schema": SCHEMA,
        "root": ".",
        "health_order": list(HEALTH_ORDER),
        "checks": [{"id": sid, "title": title} for sid, title in CHECKS],
        "rows": rows,
        "summary": {
            "total": len(rows),
            "health": counts,
            "unplanned_failures": len(unplanned),
            "unplanned_codes": unplanned,
        },
        "sources": dict(sources or {}),
    }
    model["digest"] = _digest(model)
    return model


def to_plan(model: dict, *, intent: str = "证据图红灯转工作项") -> dict:
    """证据图 → ``planner-plan/1`` 形状的待办方案（纯函数，不写盘）。

    只挑**没进待办的 fail 红灯**：它们正是治理链路看不见、永远不会排进下一轮
    的那些。待办类型选 ``confirm_owner``——红灯的根因是「证据归属不清、被别人
    的测试档冒领」，先要人确认归属，再谈重取/绑定。落账口径、关闭条件、确定性
    id 全部由 :mod:`scripts.work_item` 既有实现负责，这里不复刻。

    :param model: :func:`build_goal_snapshot` 之外的 :func:`build_evidence_map` 产物
    :param intent: 写进方案的目的说明（会进工作项的 derived_from）
    :returns: ``planner-plan/1`` 字典；可直接交 ``planner work-items`` 预演/落账
    """
    from planner.plan import SCHEMA as PLAN_SCHEMA, TODO_CONFIRM_OWNER

    targets: list[dict] = []
    for row in model.get("rows") or []:
        if row.get("verdict") != "fail" or row.get("in_plan"):
            continue
        code = str(row.get("code") or "")
        fails = [c for c in (row.get("checks") or []) if c.get("status") == "fail"]
        reason = "；".join(f"{c['title']}：{c['detail']}" for c in fails)
        competitors = row.get("competitors") or []
        targets.append({
            "code": code,
            "name": str(row.get("name") or code),
            "why": f"证据强度三判据未过（{reason}）",
            "files": list(row.get("impl") or []) + list(row.get("tests") or []),
            "evidence": {"ok": 0, "stale": 0, "path_only": 0, "missing": 0},
            "evidence_state_source": "evidence-strength",
            "todos": [{
                "kind": TODO_CONFIRM_OWNER,
                "target": code,
                "detail": (
                    f"证据图判红：与竞争者 {', '.join(competitors) or '（无）'} 共用证据；"
                    f"{reason}。先由人确认证据归属，再决定重取/绑定。"
                ),
            }],
        })
    return {
        "schema": PLAN_SCHEMA,
        "intent": intent,
        "matched": bool(targets),
        "confidence": "high" if targets else "none",
        "targets": targets,
        "suggestions": [],
        "impact": {"components": [], "modules": [], "capabilities": [], "detail": {}},
        "order": [
            {"step": i, "code": t["code"], "name": t["name"],
             "because": "证据图红灯且未进待办"}
            for i, t in enumerate(targets, 1)
        ],
        "source": {"evidence_map_digest": model.get("digest", "")},
    }


def _digest(model: dict) -> str:
    payload = {k: v for k, v in model.items() if k != "digest"}
    blob = json.dumps(payload, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def file_digest(path: str | Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_evidence_map(model: dict) -> list[str]:
    """模型自检：返回问题清单，空列表＝通过。"""
    problems: list[str] = []
    if not isinstance(model, dict):
        return ["模型必须是对象"]
    if model.get("schema") != SCHEMA:
        problems.append(f"schema 应为 {SCHEMA}")
    for row in model.get("rows") or []:
        code = str(row.get("code") or "")
        verdict = str(row.get("verdict") or "")
        if verdict not in HEALTH_OF:
            problems.append(f"{code}: 非法判定 {verdict!r}")
        want = HEALTH_OF.get(verdict, ("idle", "", "missing"))[0]
        if row.get("health") != want:
            problems.append(f"{code}: 健康档与判定对不上")
        for check in row.get("checks") or []:
            if check.get("status") not in ("pass", "fail", "na"):
                problems.append(f"{code}: 非法判据状态 {check.get('status')!r}")
        codes = [c["id"] for c in model.get("checks") or []]
        if [c["id"] for c in row.get("checks") or []] != codes:
            problems.append(f"{code}: 三道判据不齐或顺序变了")
    summary = model.get("summary") or {}
    health = summary.get("health") or {}
    if sum(health.values()) != len(model.get("rows") or []):
        problems.append("健康档计数与行数对不上")
    if model.get("digest") != _digest(model):
        problems.append("数据摘要与模型内容对不上（模型被手改过？）")
    return problems
