"""可视化确认门：把 intent.json 的「复述」渲染成可核对的六段确认图。

为什么需要这一层
----------------
复述门（scripts/intent_restate.py）判的是「机器能不能把复述锚定回证据」，
它判不了「人有没有点头」。本模块把人点头这件事变成一张可再生、可核对、
可留痕的图：画图纸之前先确认要画什么，目标就是「对账链上的期望终点」。

新 schema（intent-confirmation/1，全部可选字段，向后兼容）
-----------------------------------------------------------
在 intent-restate/0 的既有键之外，可选增加：

    goal: {
      description: "<目标一句话>",
      success_criteria: [
        {"id": "c1", "metric": "invariant_all", "op": "eq", "target": true},
        {"id": "c2", "metric": "level_progress", "target": "METHOD.GOV.XXX",
         "baseline": 3, "op": "gte"}
      ]
    }
    blueprints: [
      {"id": "goal", "name": "目标图", "audience": "你",
       "question": "要达成什么 / 怎么算达成"},
      {"id": "map", "name": "架构地图", "audience": "开发者 / AI",
       "question": "系统长什么样 / 改这里波及谁"},
      {"id": "evidence", "name": "证据图", "audience": "审计 / 你",
       "question": "哪个绿灯名不副实 / 靠什么撑着"},
      {"id": "work", "name": "工作图", "audience": "AI 执行者",
       "question": "下一步做什么 / 按什么顺序 / 为什么"}
    }
    confirmation: {
      approved_by: "<批准人>", at: "<ISO 时间>",
      restatement_sha256: "<点头时复述的摘要>",
      goal_sha256: "<点头时目标+判据的摘要>"
    }

旧 intent.json 没有这些键时照常渲染，缺的段落显示「待填」；缺 confirmation
显示「待确认」，人点头那格用警示色。图上的目标 / 图名 / 受众 / 问题一律取自
intent 数据，渲染器只提供六段标题、传导链与对账口径的固定模板文字。

零第三方依赖；产出单文件 SVG（XML 合法、无绝对路径）。
"""
from __future__ import annotations

import hashlib
import json
from xml.sax.saxutils import escape

CONFIRMATION_SCHEMA = "intent-confirmation/1"

# 四个图位的 id 属于 schema 槽位（不是图名）；图名 / 受众 / 问题全部取 intent 数据。
BLUEPRINT_SLOTS = ("goal", "map", "evidence", "work")
_SLOT_MARKERS = ("①", "②", "③", "④")

# 对账口径：护栏 30 定义的五个 metric。这一栏是固定模板说明。
RECONCILE_METRICS = (
    ("invariant_all", "不变量全绿：每条不变量都有真实证据支撑"),
    ("cap_level", "能力分型：声明 / 实现 / 验证的级别可复算"),
    ("level_progress", "层级进度：能力从哪一级推进到哪一级"),
    ("queue_empty", "队列清空：下一步工作项是否出清"),
    ("method_version", "方法版本：结论锚定到哪个方法版本"),
)

PENDING = "待填"
UNCONFIRMED = "待确认"
STALE_TEXT = "复述已被改动，原确认失效"
GOAL_STALE_TEXT = "目标 / 判据已被改动，原确认失效"

_FONT = "font-family='PingFang SC,Microsoft YaHei,Noto Sans CJK SC,sans-serif'"
_INK = "#1b2430"
_MUTED = "#5c6b7a"
_NAVY = "#123a5e"
_BLUE = "#4b83c4"
_BLUE_FILL = "#eaf2fc"
_GREEN = "#2e7d32"
_GREEN_FILL = "#e8f5e9"
_RED = "#c62828"
_RED_FILL = "#ffebee"
_ORANGE = "#e2681a"
_ORANGE_FILL = "#fff7ed"
_WIDTH = 1480
_MARGIN = 30
_GAP = 24
_COL_W = (_WIDTH - 2 * _MARGIN - _GAP) // 2
_LINE_H = 21


def _esc(value: object) -> str:
    return escape(str(value if value is not None else ""),
                  {'"': "&quot;", "'": "&apos;"})


def _short(value: object, limit: int) -> str:
    text = str(value if value is not None else "")
    return text if len(text) <= limit else text[:limit - 1] + "…"


def _units(text: str) -> int:
    """粗略显示宽度：中日韩字符算 2，其余算 1（不引入 unicodedata 依赖）。"""
    return sum(2 if ord(ch) > 0x2E80 else 1 for ch in text)


def _wrap(text: str, max_units: int) -> list[str]:
    """按显示宽度折行；空内容落「待填」，保证任何输入都画得出来。"""
    if not text.strip():
        return [PENDING]
    lines: list[str] = []
    current = ""
    used = 0
    for ch in text:
        if ch == "\n":
            lines.append(current)
            current, used = "", 0
            continue
        width = 2 if ord(ch) > 0x2E80 else 1
        if used + width > max_units and current:
            lines.append(current)
            current, used = "", 0
        current += ch
        used += width
    if current:
        lines.append(current)
    return lines or [PENDING]


def _canonical(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(",", ":"))


def restatement_sha256(intent: dict) -> str:
    """当前复述的摘要：按原始字符串精确取值，任何改动都会失锁。"""
    text = intent.get("restatement") if isinstance(intent, dict) else None
    return hashlib.sha256(str(text if text is not None else "").encode("utf-8")).hexdigest()


def goal_sha256(intent: dict) -> str:
    """目标 + 成功判据的摘要：判据的 id / metric / op / target / baseline 都纳入。"""
    goal = intent.get("goal") if isinstance(intent, dict) else None
    goal = goal if isinstance(goal, dict) else {}
    criteria = goal.get("success_criteria")
    payload = {
        "description": goal.get("description") or "",
        "success_criteria": criteria if isinstance(criteria, list) else [],
    }
    return hashlib.sha256(_canonical(payload).encode("utf-8")).hexdigest()


def confirmation_summary(intent: dict) -> dict:
    """渲染器与点头脚本共用的唯一口径：确认状态 + 三段摘要 + 失锁原因。"""
    intent = intent if isinstance(intent, dict) else {}
    conf = intent.get("confirmation")
    conf = conf if isinstance(conf, dict) else {}
    current_r = restatement_sha256(intent)
    current_g = goal_sha256(intent)
    signed_r = conf.get("restatement_sha256")
    signed_g = conf.get("goal_sha256")
    reasons: list[str] = []
    if conf:
        if not signed_r:
            reasons.append("confirmation.restatement_sha256 缺失")
        elif signed_r != current_r:
            reasons.append("restatement")
        if not signed_g:
            reasons.append("confirmation.goal_sha256 缺失")
        elif signed_g != current_g:
            reasons.append("goal")
    approved_by = conf.get("approved_by")
    confirmed = bool(approved_by) and not reasons
    blueprints = intent.get("blueprints")
    blueprints = blueprints if isinstance(blueprints, list) else []
    slot_ids = {b.get("id") for b in blueprints if isinstance(b, dict)}
    goal = intent.get("goal") if isinstance(intent.get("goal"), dict) else {}
    return {
        "schema": CONFIRMATION_SCHEMA,
        "intent_schema": intent.get("schema") or "",
        "restatement_sha256": current_r,
        "goal_sha256": current_g,
        "confirmed_restatement_sha256": signed_r or "",
        "confirmed_goal_sha256": signed_g or "",
        "confirmed": confirmed,
        "has_confirmation": bool(conf),
        "approved_by": str(approved_by or ""),
        "approved_at": str(conf.get("at") or ""),
        "stale": bool(reasons),
        "stale_reasons": reasons,
        "restatement_filled": bool(str(intent.get("restatement") or "").strip()),
        "goal_filled": bool(str(goal.get("description") or "").strip()),
        "blueprints_filled": [slot for slot in BLUEPRINT_SLOTS if slot in slot_ids],
    }


def _criteria(intent: dict) -> list[dict]:
    goal = intent.get("goal") if isinstance(intent.get("goal"), dict) else {}
    items = goal.get("success_criteria")
    return [c for c in items if isinstance(c, dict)] if isinstance(items, list) else []


def _criterion_line(item: dict) -> str:
    cid = item.get("id") or PENDING
    metric = item.get("metric") or PENDING
    op = item.get("op") or ""
    target = item.get("target")
    target = PENDING if target is None else _canonical(target)
    baseline = item.get("baseline")
    suffix = f" · 基线 {_canonical(baseline)}" if baseline is not None else ""
    return f"{cid} · {metric} {op} {target}{suffix}"


def _goal_lines(intent: dict) -> list[str]:
    goal = intent.get("goal") if isinstance(intent.get("goal"), dict) else {}
    description = str(goal.get("description") or "").strip()
    lines = _wrap(description, 62) if description else [PENDING]
    criteria = _criteria(intent)
    if not criteria:
        lines.append(f"成功判据：{PENDING}")
    else:
        lines.extend(_criterion_line(c) for c in criteria)
    return lines


def _blueprint_lines(intent: dict) -> list[str]:
    items = intent.get("blueprints")
    items = items if isinstance(items, list) else []
    by_id = {b.get("id"): b for b in items if isinstance(b, dict)}
    lines: list[str] = []
    for slot, mark in zip(BLUEPRINT_SLOTS, _SLOT_MARKERS):
        item = by_id.get(slot)
        item = item if isinstance(item, dict) else {}
        name = str(item.get("name") or "").strip() or PENDING
        audience = str(item.get("audience") or "").strip() or PENDING
        question = str(item.get("question") or "").strip() or PENDING
        lines.append(f"{mark} {name} · 受众：{audience} · 回答：{question}")
    return lines


def _reconcile_lines(intent: dict) -> list[str]:
    criteria = _criteria(intent)
    lines: list[str] = []
    for metric, note in RECONCILE_METRICS:
        refs = [str(c.get("id") or PENDING) for c in criteria
                if c.get("metric") == metric]
        suffix = f" ← {'、'.join(refs)}" if refs else ""
        lines.append(f"{metric}：{note}{suffix}")
    return lines


def _text_lines(x: int, y: int, lines: list[str], *, size: int = 13,
                color: str = _INK, weight: str = "400", max_units: int = 64) -> list[str]:
    out = [f'  <text x="{x}" y="{y}" font-size="{size}" fill="{color}" '
           f'font-weight="{weight}">']
    for index, line in enumerate(lines):
        dy = 0 if index == 0 else _LINE_H
        out.append(f'    <tspan x="{x}" dy="{dy}">{_esc(_short(line, max_units))}'
                   f'<title>{_esc(line)}</title></tspan>')
    out.append('  </text>')
    return out


def _card(x: int, y: int, h: int, index: int, title: str,
          lines: list[str], *, state: str = "normal", badge: str = "") -> list[str]:
    """画一段卡片。state: normal / pending / confirmed / stale。"""
    palette = {
        "normal": (_BLUE_FILL, _BLUE, _NAVY),
        "pending": (_ORANGE_FILL, _ORANGE, _ORANGE),
        "confirmed": (_GREEN_FILL, _GREEN, _GREEN),
        "stale": (_RED_FILL, _RED, _RED),
    }
    fill, stroke, accent = palette[state]
    body = [
        f'  <rect x="{x}" y="{y}" width="{_COL_W}" height="{h}" rx="8" '
        f'fill="{fill}" stroke="{stroke}" stroke-width="{1.5 if state != "normal" else 1}"/>',
        f'  <text x="{x + 14}" y="{y + 26}" font-size="15" font-weight="700" '
        f'fill="{accent}">{index}. {_esc(title)}</text>',
    ]
    if badge:
        body.append(f'  <text x="{x + _COL_W - 14}" y="{y + 26}" font-size="12" '
                    f'font-weight="700" text-anchor="end" fill="{accent}">'
                    f'{_esc(badge)}</text>')
    body.extend(_text_lines(x + 14, y + 52, lines))
    return body


def _chain_lines(intent: dict, summary: dict) -> list[str]:
    """传导链：人点头 → 定图纸 → 展开工作项 → 对账。第一格随确认状态变色。"""
    if summary["stale"]:
        reasons = summary["stale_reasons"]
        if any("goal" in reason for reason in reasons) and not any(
                "restatement" in reason for reason in reasons):
            head = f"人点头 · 失锁（{GOAL_STALE_TEXT}）"
        else:
            head = f"人点头 · 失锁（{STALE_TEXT}）"
    elif summary["confirmed"]:
        head = f"人点头 · 已确认 · {summary['approved_by']} · {summary['approved_at']}"
    else:
        head = f"人点头 · {UNCONFIRMED}"
    return [head, "↓", "定图纸（待这一步）", "↓", "展开工作项（待这一步）",
            "↓", "对账（已验证）"]


def _footer(summary: dict, y: int) -> tuple[list[str], int]:
    if summary["stale"]:
        reasons = summary["stale_reasons"]
        labels: list[str] = []
        if any("restatement" in reason for reason in reasons):
            labels.append(STALE_TEXT)
        if any("goal" in reason for reason in reasons):
            labels.append(GOAL_STALE_TEXT)
        if not labels:
            labels.append(STALE_TEXT)
        fill, stroke, color = _RED_FILL, _RED, _RED
        title = f"[警示] {'；'.join(labels)}：{'、'.join(reasons)}"
        detail = (f"复述：原 {_short(summary['confirmed_restatement_sha256'], 12)} / "
                  f"当前 {_short(summary['restatement_sha256'], 12)}；"
                  f"目标：原 {_short(summary['confirmed_goal_sha256'], 12)} / "
                  f"当前 {_short(summary['goal_sha256'], 12)}；请人重新确认后才能定图纸。")
    elif summary["confirmed"]:
        fill, stroke, color = _GREEN_FILL, _GREEN, _GREEN
        title = f"已确认 · {summary['approved_by']} · {summary['approved_at']}"
        detail = (f"复述摘要 {summary['restatement_sha256'][:16]}… · "
                  f"目标摘要 {summary['goal_sha256'][:16]}…（与点头时一致）")
    else:
        fill, stroke, color = _ORANGE_FILL, _ORANGE, _ORANGE
        title = f"{UNCONFIRMED} · 人尚未点头，本图不可作为定图纸依据"
        detail = (f"当前复述摘要 {summary['restatement_sha256'][:16]}… · "
                  f"目标摘要 {summary['goal_sha256'][:16]}…；"
                  f"确认后写入 intent.json 的 confirmation 字段。")
    body = [
        f'  <rect x="{_MARGIN}" y="{y}" width="{_WIDTH - 2 * _MARGIN}" height="62" '
        f'rx="8" fill="{fill}" stroke="{stroke}" stroke-width="2"/>',
        f'  <text x="{_MARGIN + 14}" y="{y + 24}" font-size="15" font-weight="700" '
        f'fill="{color}">{_esc(title)}</text>',
        f'  <text x="{_MARGIN + 14}" y="{y + 46}" font-size="12" '
        f'fill="{_INK}">{_esc(detail)}</text>',
    ]
    return body, y + 62


def render_confirmation(intent: dict) -> str:
    """把 intent 渲染成六段确认图（单文件 SVG 字符串）。

    六段标题 / 传导链 / 对账口径是固定模板文字；原话、复述、目标、图名、
    受众、问题与确认状态全部来自 intent 数据。缺失字段显示「待填」。
    """
    intent = intent if isinstance(intent, dict) else {}
    s = confirmation_summary(intent)
    raw_lines = _wrap(str(intent.get("raw_intent") or ""), 62)
    restate_lines = _wrap(str(intent.get("restatement") or ""), 62)
    goal_lines = _goal_lines(intent)
    blueprint_lines = _blueprint_lines(intent)
    chain = _chain_lines(intent, s)
    reconcile = _reconcile_lines(intent)

    if s["stale"]:
        chain_state = "stale"
        goal_state = "stale" if "goal" in s["stale_reasons"] else "normal"
        badge = "失锁"
    elif s["confirmed"]:
        chain_state, goal_state, badge = "confirmed", "confirmed", "已确认"
    else:
        chain_state, goal_state, badge = "pending", "normal", UNCONFIRMED

    row_h = [
        max(len(raw_lines), len(restate_lines)) * _LINE_H + 72,
        max(len(goal_lines), len(blueprint_lines)) * _LINE_H + 72,
        max(len(chain), len(reconcile)) * _LINE_H + 72,
    ]
    y = 96
    body = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{_WIDTH}" '
        f'viewBox="0 0 {_WIDTH}" {_FONT}>',
        f'  <rect width="{_WIDTH}" height="100%" fill="#ffffff"/>',
        f'  <rect x="0" y="0" width="{_WIDTH}" height="76" fill="{_NAVY}"/>',
        '  <text x="30" y="30" font-size="19" font-weight="700" fill="#ffffff">'
        '画图纸前的复述确认图 · 六段对齐</text>',
        f'  <text x="30" y="54" font-size="12" fill="#bcd6ef">'
        f'{_esc(CONFIRMATION_SCHEMA)} · 目标＝对账链上的期望终点 · '
        f'所有目标 / 图名 / 受众 / 问题取自 intent 数据</text>',
        f'  <text x="{_WIDTH - 30}" y="34" font-size="14" font-weight="700" '
        f'text-anchor="end" fill="#ffffff">{_esc(badge)}</text>',
    ]
    right_x = _MARGIN + _COL_W + _GAP
    body.extend(_card(_MARGIN, y, row_h[0], 1, "原话", raw_lines))
    body.extend(_card(right_x, y, row_h[0], 2, "我方复述", restate_lines))
    y += row_h[0] + _GAP
    body.extend(_card(_MARGIN, y, row_h[1], 3, "目标", goal_lines, state=goal_state))
    body.extend(_card(right_x, y, row_h[1], 4, "方法方向 · 四张图", blueprint_lines))
    y += row_h[1] + _GAP
    body.extend(_card(_MARGIN, y, row_h[2], 5, "传导链", chain, state=chain_state,
                      badge="机器判的≠人点的"))
    body.extend(_card(right_x, y, row_h[2], 6, "对账口径", reconcile))
    y += row_h[2] + _GAP
    footer, y = _footer(s, y)
    body.extend(footer)
    body.append('</svg>\n')
    # 高度只在收尾时一次性算出，避免边画边改 viewBox 造成漂移。
    body[0] = (f'<svg xmlns="http://www.w3.org/2000/svg" width="{_WIDTH}" '
               f'height="{y}" viewBox="0 0 {_WIDTH} {y}" {_FONT}>')
    body[1] = f'  <rect width="{_WIDTH}" height="{y}" fill="#ffffff"/>'
    return "\n".join(body)
