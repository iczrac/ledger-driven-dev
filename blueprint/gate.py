"""确认门：画图纸之前，人必须点头。

为什么需要这一层
----------------
用户亲自纠正过：「画图纸前要先和我确认清晰要画什么图纸」。此前
``blueprint/cli.py`` 的出图命令（scan / render / map / focus / diff）**零校验**——
任何人拿一个 graph.json 就能出图，工具不问「这张图画的是不是你要的东西」。
于是出现了一个典型病灶：**确认门造好了，但没人消费它**。

本模块提供唯一口径的确认门判定：

- 读 ``intent.json``，用 ``render_intent.confirmation_summary()`` 判定三态：
  ``confirmed``（已点头且未失锁）/ ``stale``（复述或目标被改动，原确认失效）/
  ``unconfirmed``（压根没点头）。
- 出图命令一律调用 ``require_confirmation()``：指定了 intent 文件就用它；
  未指定时**默认消费当前目录的 intent.json**（受治理仓库不带参数出图同样过门）；
  当前目录也没有 intent.json 才降级为「未走确认门」提示（未走复述流程的仓库）。

三态 → 动作
-----------
=============  ==========================================================
状态           动作
=============  ==========================================================
confirmed      放行（记录谁点头、什么时候）
stale          **阻断**。复述或目标被改动后，原点头不再作数；
               必须重新点头才能出图。这正是「方向锁」的精神。
unconfirmed    **阻断**。人没点头，不得出图。
=============  ==========================================================

纪律
----
- 本模块**纯只读**：不写 intent.json，不落盘任何东西。
- 判定只看 intent.json 里的数据，**不推断、不补全**。缺字段就是没点头。
- 阻断时退出码为 2（与项目「失锁=2」口径一致：intent_confirm.py --check 失锁也是 2）。
- 绝不放宽：任何情况下都不因为「看起来差不多」而放行。

安全边界（诚实的自我限定，勿夸大）
------------------------------------
确认凭据是**自证哈希**（复述与目标各自的 sha256），**不是密码学签名**。
因此：

- ✅ 本门能挡住：**意外漂移**（复述或目标被改动但没重新点头）、
  **流程未走完**（压根没点头）、**记录损坏**（文件坏、根不是对象、
  缺批准人、摘要对不上）。
- ❌ 本门**挡不住**：**有 intent.json 写权限的人主动伪造**——他改了复述后
  可以自己重算两段摘要，把 confirmation 改成「看起来已点头」，门会放行。

这不是实现缺陷，是「无密钥自证哈希」的固有性质，加密签名也不解决
（密钥同样在本地）。**真正的问责载体是 git 历史**：intent.json 已入版本库，
任何改动都会在 `git log` 里留下改动人与改动物。本门解决的是
「机器可查的流程纪律」，不是「防恶意篡改」。

**不要把本门描述成安全机制**。它是流程门。
"""
from __future__ import annotations

import json
from pathlib import Path

from .render_intent import confirmation_summary

GATE_SCHEMA = "blueprint-gate/1"

# 阻断时使用的退出码（与 intent_confirm.py --check 的失锁码一致）。
EXIT_BLOCKED = 2
# 参数错误（intent 文件不存在 / 不可读 / 根不是对象）。
EXIT_USAGE = 1

STATE_CONFIRMED = "confirmed"
STATE_STALE = "stale"
STATE_UNCONFIRMED = "unconfirmed"


def _state_of(summary: dict) -> str:
    """把 confirmation_summary 的布尔字段压成三态字符串。"""
    if summary.get("stale"):
        return STATE_STALE
    if summary.get("confirmed"):
        return STATE_CONFIRMED
    return STATE_UNCONFIRMED


def load_intent(path: str | Path) -> dict:
    """读 intent.json。根必须是对象，否则抛 ValueError（fail-closed）。"""
    p = Path(path)
    if not p.is_file():
        raise ValueError(f"intent 文件不存在：{p}")
    try:
        data = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise ValueError(f"读取 intent 失败：{exc}") from exc
    if not isinstance(data, dict):
        raise ValueError("intent 根必须是 JSON 对象")
    return data


def evaluate(intent: dict) -> dict:
    """确认门判定（纯函数）。返回结构化结论，不做放行决策以外的副作用。

    字段说明：
    - ``state``：confirmed / stale / unconfirmed
    - ``blocked``：是否阻断出图
    - ``reasons``：阻断原因（人话，直接可读）
    - ``approved_by`` / ``approved_at``：点头人与时间（未确认时为空串）
    - ``restatement_sha256`` / ``goal_sha256``：当前两段摘要（供人核对）
    """
    summary = confirmation_summary(intent)
    state = _state_of(summary)
    reasons: list[str] = []
    if state == STATE_STALE:
        for reason in summary.get("stale_reasons", []):
            if reason == "restatement":
                reasons.append("复述已被改动，原确认失效：请重新确认后出图")
            elif reason == "goal":
                reasons.append("目标 / 判据已被改动，原确认失效：请重新确认后出图")
            else:
                reasons.append(f"确认记录不完整（{reason}）：请重新确认后出图")
    elif state == STATE_UNCONFIRMED:
        if not summary.get("has_confirmation"):
            reasons.append("人尚未点头：先出确认图并请人确认，再画图纸")
        else:
            reasons.append("确认记录不可用：请重新确认后出图")

    return {
        "schema": GATE_SCHEMA,
        "state": state,
        "blocked": state != STATE_CONFIRMED,
        "reasons": reasons,
        "approved_by": summary.get("approved_by", ""),
        "approved_at": summary.get("approved_at", ""),
        "restatement_sha256": summary.get("restatement_sha256", ""),
        "goal_sha256": summary.get("goal_sha256", ""),
        "confirmed_restatement_sha256": summary.get("confirmed_restatement_sha256", ""),
        "confirmed_goal_sha256": summary.get("confirmed_goal_sha256", ""),
        "stale_reasons": list(summary.get("stale_reasons", [])),
        "blueprints_filled": list(summary.get("blueprints_filled", [])),
    }


def require_confirmation(intent_path: str | Path) -> dict:
    """出图前的硬门。返回判定结论；调用方按 ``blocked`` 决定是否放行。

    不抛异常——判定结果本身是数据，由调用方决定怎么呈现。
    """
    try:
        intent = load_intent(intent_path)
    except ValueError as exc:
        return {
            "schema": GATE_SCHEMA,
            "state": STATE_UNCONFIRMED,
            "blocked": True,
            "reasons": [f"intent 无法读取：{exc}"],
            "approved_by": "",
            "approved_at": "",
            "restatement_sha256": "",
            "goal_sha256": "",
            "confirmed_restatement_sha256": "",
            "confirmed_goal_sha256": "",
            "stale_reasons": [],
            "blueprints_filled": [],
        }
    return evaluate(intent)


def gate_note(result: dict) -> str:
    """人读的一行说明（放行 / 阻断各一句）。"""
    if not result.get("blocked"):
        return (f"确认门通过：{result.get('approved_by', '')} 于 "
                f"{result.get('approved_at', '')} 点头，复述与目标摘要与点头时一致")
    reasons = result.get("reasons") or ["确认状态不可判定"]
    return "确认门阻断：" + "；".join(reasons)
