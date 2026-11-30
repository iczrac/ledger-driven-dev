"""把「整体目标 × 现状」快照渲染成单文件 HTML（零外部依赖，可离线打开）。

这一页要回答的问题只有一个
--------------------------
**目标说要达成的，现在到了没有？** 所以页面只做三件事：

1. 两张大卡并排：左边目标（人点头的一句话 + 确认信息），右边现状（账本派生的
   完成度 / 等级分布 / 决策数 / 护栏）；
2. 判据对照逐行：每条判据的「期望 ←→ 当前」并排，达成绿、未达成红；
3. 诚实标注目标来源：目标目前来自 ``intent.json``，**尚未登记进账本
   goals.items**，页脚写明，不让人误以为已经单一事实源。

配色沿用项目既有四态色板（绿=达成 / 红=未达成 / 灰=未登记），不另发明。
页面里每个数字都来自模型，页脚给模型摘要，同输入必得同输出。
"""
from __future__ import annotations

import json
from xml.sax.saxutils import escape

_PAGE_BG = "#f7fafd"
_CARD_BG = "#ffffff"
_BORDER = "#d7e3ef"
_ACCENT = "#4b83c4"
_HERO_BG = "#123a5e"
_HERO_SUB = "#bcd6ef"
_INK = "#1b2430"
_MUTED = "#5c6b7a"
_TINT = "#f3f7fb"
_GREEN_FG, _GREEN_BG = "#2e7d32", "#e8f5e9"
_RED_FG, _RED_BG = "#c62828", "#ffebee"
_AMBER_FG, _AMBER_BG = "#ef6c00", "#fff8e1"

_CSS = """
*{box-sizing:border-box}
body{margin:0;padding:18px 22px 32px;font-family:"PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif;color:#1b2430;background:#f7fafd}
.hero{background:#123a5e;color:#fff;border-radius:10px;padding:14px 18px}
.hero h1{margin:0 0 4px;font-size:21px}
.hero .sub{margin:0;font-size:12px;color:#bcd6ef}
.cards{display:grid;grid-template-columns:repeat(2,minmax(320px,1fr));gap:12px;margin:14px 0}
.card{background:#fff;border:1px solid #d7e3ef;border-radius:10px;padding:14px 16px}
.card h2{margin:0 0 8px;font-size:14px;color:#123a5e}
.goaltext{font-size:15px;line-height:1.7;font-weight:500}
.kv{font-size:12px;line-height:1.9;color:#5c6b7a}
.kv b{color:#1b2430}
.big{font-size:26px;font-weight:500;color:#123a5e;line-height:1.3}
.bigsmall{font-size:12px;color:#5c6b7a}
.badge{display:inline-block;font-size:11px;border-radius:9px;padding:2px 9px;margin-left:6px}
.pill{display:inline-block;font-size:11px;border-radius:9px;padding:2px 8px;margin:0 5px 5px 0;background:#eaf2fc;color:#185fa5}
.warn{background:#fff8e1;border:1px solid #ef6c00;color:#633806;border-radius:8px;padding:9px 12px;font-size:12px;line-height:1.7;margin:12px 0}
table{width:100%;border-collapse:collapse;background:#fff;border:1px solid #d7e3ef;border-radius:10px;overflow:hidden;font-size:12px}
th{background:#eaf2fc;color:#123a5e;text-align:left;padding:9px 11px;font-weight:500}
td{padding:10px 11px;border-top:1px solid #eef3f8;vertical-align:top;line-height:1.7}
td.op{width:72px;text-align:center;font-weight:500}
.met{color:#2e7d32}
.unmet{color:#c62828}
.mono{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:11px;color:#5c6b7a}
.foot{margin-top:14px;font-size:11px;color:#5c6b7a;line-height:1.9}
.foot code{font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
"""

_JS = """
function toggleCriteria(){
  var t=document.getElementById('criteria-table');
  var b=document.getElementById('toggle-btn');
  if(t.className.indexOf('hidden')>=0){t.className='';b.textContent='收起判据明细';}
  else{t.className='hidden';b.textContent='展开判据明细';}
}
"""


def _esc(value: object) -> str:
    return escape(str(value if value is not None else ""), {'"': "&quot;", "'": "&apos;"})


def _verdict_badge(met: bool, label: str) -> str:
    fg, bg = (_GREEN_FG, _GREEN_BG) if met else (_RED_FG, _RED_BG)
    return (f'<span class="badge" style="background:{bg};color:{fg}">'
            f'{_esc(label)}</span>')


def _goal_card(model: dict) -> str:
    goal = model.get("goal") or {}
    gate = model.get("gate") or {}
    verdict = model.get("verdict") or {}
    locked = bool(gate.get("locked"))
    lock_txt = "摘要一致，确认仍作数" if locked else "摘要已变，确认失效"
    lock_fg, lock_bg = (_GREEN_FG, _GREEN_BG) if locked else (_RED_FG, _RED_BG)
    return (
        '<div class="card"><h2>目标 · 人已点头</h2>'
        f'<div class="goaltext">{_esc(goal.get("description"))}</div>'
        '<div class="kv" style="margin-top:10px">'
        f'批准人 <b>{_esc(goal.get("approved_by") or "—")}</b> · '
        f'时间 <b>{_esc(goal.get("approved_at") or "—")}</b></div>'
        f'<div class="kv"><span class="badge" style="background:{lock_bg};color:{lock_fg}">'
        f'{_esc(lock_txt)}</span>'
        f'{_verdict_badge(bool(verdict.get("all_met")), _esc(verdict.get("met_count", 0)) + "/" + _esc(verdict.get("total", 0)) + " 判据达成")}'
        '</div></div>'
    )


def _current_card(model: dict) -> str:
    cur = model.get("current") or {}
    verify = model.get("verify") or {}
    completion = cur.get("completion")
    completion_txt = f"{float(completion) * 100:.0f}%" if completion not in ("", None) else "尚未生成"
    dist = cur.get("level_distribution") or {}
    pills = "".join(
        f'<span class="pill">{_esc(k)} · {_esc(v)}</span>'
        for k, v in sorted(dist.items()))
    v_txt = (f'{verify.get("pass", 0)} pass / {verify.get("fail", 0)} fail / '
             f'{verify.get("na", 0)} na') if verify.get("available") else "护栏未提供"
    return (
        '<div class="card"><h2>现状 · 账本派生</h2>'
        f'<div class="big">{_esc(completion_txt)}</div>'
        '<div class="bigsmall">整体完成度（由真实证据派生）</div>'
        '<div class="kv" style="margin-top:8px">'
        f'能力点 <b>{_esc(cur.get("capabilities", 0))}</b> · '
        f'决策 <b>{_esc(cur.get("decisions", 0))}</b> · '
        f'待办 <b>{_esc(cur.get("work_items", 0))}</b></div>'
        f'<div class="kv">方法版本 <b>{_esc(cur.get("method_version") or "—")}</b> · '
        f'护栏 <b>{_esc(v_txt)}</b></div>'
        f'<div>{pills or "<span class=mono>等级分布尚未生成</span>"}</div>'
        '</div>'
    )


def render_goal_snapshot(model: dict) -> str:
    verdict = model.get("verdict") or {}
    criteria = (model.get("goal") or {}).get("criteria") or []
    registered = bool(model.get("registered"))

    parts: list[str] = [
        '<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n<meta charset="utf-8">',
        f'<title>整体目标 × 现状 · {_esc(verdict.get("met_count", 0))}/{_esc(verdict.get("total", 0))} 判据达成</title>',
        f'<style>{_CSS}</style>',
        '</head>\n<body>',
    ]
    parts.append('<header class="hero">')
    parts.append('<h1>整体目标 × 现状 · 对照</h1>')
    parts.append(
        '<p class="sub">目标来自人点头确认的意图，现状来自账本派生事实；'
        '每条判据的达成度由既有判据函数实算，不靠人工写绿。</p>')
    parts.append('</header>')

    parts.append('<div class="cards">')
    parts.append(_goal_card(model))
    parts.append(_current_card(model))
    parts.append('</div>')

    # 诚实标注：目标尚未登记进账本 goals.items，别让人误以为单一事实源。
    if not registered:
        parts.append(
            '<div class="warn"><b>诚实边界</b>：目标目前来自 '
            '<code>intent.json</code>（人已确认），<b>尚未登记进账本 '
            '<code>goals.items</code></b>。因此本页不是"账本单一事实源"视图；'
            '登记入口的存在与授权问题已记录，待批准后再切换口径。'
            '现状侧与判据求值则全部来自账本，未受影响。</div>')

    parts.append('<div class="bar" style="margin:8px 0 10px">'
                 '<button type="button" id="toggle-btn" onclick="toggleCriteria()" '
                 'style="font:inherit;font-size:12px;padding:5px 12px;border:1px solid #4b83c4;'
                 'background:#fff;color:#123a5e;border-radius:6px;cursor:pointer">'
                 '收起判据明细</button></div>')
    parts.append('<table id="criteria-table">')
    parts.append('<thead><tr><th style="width:150px">判据</th><th>目标（期望）</th>'
                 '<th style="width:72px">结果</th><th>现状（实算）</th></tr></thead>')
    parts.append('<tbody>')
    for row in criteria:
        fg, bg = ((_GREEN_FG, _GREEN_BG) if row.get("met") else (_RED_FG, _RED_BG))
        parts.append(
            '<tr>'
            f'<td><b>{_esc(row.get("metric_label") or row.get("metric"))}</b>'
            f'<div class="mono">{_esc(row.get("id"))}</div></td>'
            f'<td>{_esc(row.get("expect"))}</td>'
            f'<td class="op" style="background:{bg};color:{fg}">'
            f'{_esc(row.get("label"))}</td>'
            f'<td>{_esc(row.get("current"))}</td>'
            '</tr>')
    parts.append('</tbody></table>')

    parts.append('<footer class="foot">')
    parts.append('<div><b>数据来源</b>：'
                 + "、".join(f'<code>{_esc(p)}</code>'
                            for p in sorted((model.get("sources") or {})))
                 + '</div>')
    if model.get("sources"):
        parts.append('<div><b>输入文件摘要（sha256）</b>：<br>'
                     + "".join(f'<code>{_esc(p)}</code> {_esc(d)}<br>'
                               for p, d in sorted((model.get("sources") or {}).items()))
                     + '</div>')
    parts.append(f'<div><b>模型摘要（sha256）</b>：<code>{_esc(model.get("digest"))}</code>'
                 '　——同输入必得同摘要；摘要变了说明事实源变了。</div>')
    parts.append('<div><b>怎么读</b>：左边是人点头的目标，右边是账本派生的现状；'
                 '判据表逐条给期望与实算现状。未达成不是失败，是真实的下一步。</div>')
    parts.append('</footer>')
    parts.append(f'<script>{_JS}</script>')
    parts.append('</body>\n</html>\n')
    return "\n".join(parts)


def render_goal_snapshot_json(model: dict) -> str:
    return json.dumps(model, ensure_ascii=False, indent=2, sort_keys=False) + "\n"
